"""Another reply is written from the world as it is now: what the user ended, corrected or deleted since the earlier
versions were written is not told again, in the reason of a first text or in the earlier versions quoted."""
from datetime import timedelta

from conftest import reconcile, send, set_life
from test_reply_versions import again, first_text, says
from test_storylines import social  # noqa: F401 - a fixture

from companion.life import first_text_reason, storylines

CONNECTION = {'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model', 'api_key': 'secret-key'}
BEAT = 'A new coworker keeps taking credit for your work in meetings.'
# How the storyline and the texts about it put it; "credit" alone can also be one of her seeded pet peeves.
TOLD = ('taking credit', 'took credit', 'credit problem', 'credit thing', 'new guy')


def asked(provider) -> str:
    """Everything the model was sent for the latest reply."""
    request = provider.requests[-1]
    return '\n'.join([request['system'], *(message['content'] for message in request['messages'])])


def storyline_text(client, provider, monkeypatch, clock) -> tuple[dict, dict]:
    """Mira texts about the first beat of a storyline at work; returns (the message, the storyline)."""
    monkeypatch.setattr(storylines, 'START', (1, 1, 1, 1))
    monkeypatch.setattr(storylines, 'STORIES', (storylines.find_story('credit_taker'),))
    client.put('/api/connection', json=CONNECTION).raise_for_status()
    set_life(client, texts_first=True)
    reconcile(client)
    clock.instant = clock.now().replace(hour=19)
    says(provider, 'ugh. the new guy took credit for my report again')
    sent = client.post('/api/life/texts/check').json()
    assert sent['kind'] == 'storyline', sent
    return sent['message'], client.get('/api/life/storylines').json()[0]


def test_another_version_of_a_first_text_tells_the_beat_while_the_storyline_runs(client, social, provider, clock,  # noqa: F811
                                                                                 monkeypatch):
    message, _item = storyline_text(client, provider, monkeypatch, clock)
    says(provider, 'so the new guy did it again')
    again(client, message['id'])
    ask = provider.requests[-1]['messages'][-1]['content']
    assert BEAT in ask and 'Your earlier one was:\n"ugh. the new guy took credit for my report again"' in ask


def test_another_version_after_the_storyline_ended_tells_none_of_it(client, social, provider, clock, monkeypatch):  # noqa: F811
    message, item = storyline_text(client, provider, monkeypatch, clock)
    says(provider, 'so the new guy did it again', 'hey you. how is your evening going?', 'evening! how was today?')
    second = again(client, message['id'])['reply']
    assert client.post(f"/api/life/storylines/{item['id']}/end").status_code == 200
    third = again(client, second['id'])['reply']
    assert third['text'] == 'hey you. how is your evening going?' and third['version_of'] == message['id']
    # Neither the reason kept with the first text nor the versions written from it reach the model again.
    sent = asked(provider)
    assert not [words for words in TOLD if words in sent] and 'Another reply' not in sent
    assert first_text_reason.PLAIN in provider.requests[-1]['messages'][-1]['content']
    # A version after that is another take on the check-in, and quotes only the check-in.
    again(client, third['id'])
    sent = asked(provider)
    assert not [words for words in TOLD if words in sent]
    assert 'Your earlier one was:\n"hey you. how is your evening going?"' in sent


def follow_up_text(client, provider, clock) -> tuple[dict, dict]:
    """Mira asks how the interview went; returns (the message, the plan's memory)."""
    memory = first_text(client, provider).json()
    clock.advance(timedelta(hours=5))
    says(provider, 'So?? How did the bank interview go?')
    sent = client.post('/api/life/texts/check').json()
    assert sent['state'] == 'sent', sent
    return sent['message'], memory


def test_another_version_reads_a_corrected_memory_as_it_is_now(client, connected, provider, clock):
    message, memory = follow_up_text(client, provider, clock)
    response = client.post(f"/api/memories/{memory['id']}/correct", json={
        'value': 'Interview at the museum on Sunday', 'expected_revision': memory['revision']})
    assert response.status_code == 200, response.text
    says(provider, 'How did the museum interview go?', 'Well? The museum?')
    second = again(client, message['id'])['reply']
    ask = provider.requests[-1]['messages'][-1]['content']
    assert 'Interview at the museum on Sunday' in ask and 'bank' not in ask and 'Another reply' not in ask
    # The next one is another take on the corrected version only.
    again(client, second['id'])
    ask = provider.requests[-1]['messages'][-1]['content']
    assert 'Your earlier one was:\n"How did the museum interview go?"' in ask and 'bank' not in ask


def test_another_version_after_the_memory_was_deleted_is_a_check_in(client, connected, provider, clock):
    message, memory = follow_up_text(client, provider, clock)
    assert client.post(f"/api/memories/{memory['id']}/delete", json={}).status_code == 200
    says(provider, 'Hey you. How was your day?')
    again(client, message['id'])
    ask = provider.requests[-1]['messages'][-1]['content']
    assert first_text_reason.PLAIN in ask and 'nterview' not in ask and 'Another reply' not in ask


def remember(client, value: str) -> dict:
    response = client.post('/api/memories', json={'layer': 'user_fact', 'subject': 'Sister', 'value': value})
    assert response.status_code == 200, response.text
    return response.json()


def test_another_reply_does_not_quote_a_version_told_a_memory_since_corrected(client, connected, provider):
    memory = remember(client, 'Her sister is called Ann')
    says(provider, 'Say hi to Ann for me!', 'Tell Anna I said hi!', 'Anna! Give her a hug from me.')
    first = send(client, 'Off to see my sister', 'client-0001')
    assert 'Her sister is called Ann' in asked(provider)
    response = client.post(f"/api/memories/{memory['id']}/correct", json={
        'value': 'Her sister is called Anna', 'expected_revision': memory['revision']})
    assert response.status_code == 200, response.text
    again(client, first['message']['id'])
    sent = asked(provider)
    assert 'Her sister is called Anna' in sent and 'Say hi to Ann for me!' not in sent and 'Another reply' not in sent
    # The version written since is still quoted for the one after it.
    again(client, first['message']['id'])
    sent = asked(provider)
    assert 'Your earlier one was:\n"Tell Anna I said hi!"' in sent and 'Say hi to Ann for me!' not in sent


def test_another_reply_still_quotes_the_earlier_one_when_nothing_changed(client, connected, provider):
    remember(client, 'Her sister is called Ann')
    says(provider, 'Say hi to Ann for me!', 'Ann! Give her a hug from me.')
    first = send(client, 'Off to see my sister', 'client-0001')
    again(client, first['message']['id'])
    assert 'Your earlier one was:\n"Say hi to Ann for me!"' in asked(provider)


def test_another_reply_does_not_quote_a_version_written_as_the_character_was(client, connected, provider):
    says(provider, 'Oh, lovely. Tell me everything.', 'Fine. What happened.')
    first = send(client, 'Guess what happened today', 'client-0001')
    current = client.get('/api/companion').json()['companion']
    response = client.post('/api/companion/versions', json={
        'definition': {**current['version']['definition'], 'personality': 'Gruff, short with people'},
        'expected_version_id': current['active_version_id']})
    assert response.status_code == 200, response.text
    again(client, first['message']['id'])
    assert 'Oh, lovely' not in asked(provider) and 'Another reply' not in asked(provider)
