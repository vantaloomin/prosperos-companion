"""Moments when you're out, in chat (companion/life/out_moments.py, 1.6): the companion is told the moment after the
user's words it followed, the chat shows it as a line under that message, and the user can take it out."""
# ruff: noqa: F811 - the fixtures come from test_out_moments
from conftest import Chunk, send
from test_out_moments import certain, dinner_tonight, mira, moments, only, outing, talk  # noqa: F401

from companion.life import out_moments

SPECIAL = 'The server comes by to say the kitchen has just run out of the special.'


def last_turn(provider):
    return provider.requests[-1]['messages'][-1]['content']


def test_the_companion_is_told_after_the_users_words_and_it_stays_with_them(client, mira, provider, clock, certain,
                                                                            monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    assert 'Just then' not in last_turn(provider)
    sent = send(client, 'So how was the week?', 'the-moment-0001')
    [moment] = moments(client)
    assert moment['text'] == SPECIAL
    # The reply that reacts: in brackets after the user's words, the last thing read, with how to take it.
    assert last_turn(provider).endswith(f'So how was the week?\n\n{out_moments.NOW.format(moment=SPECIAL)}')
    # The chat shows it under the message it followed.
    assert sent['message']['moment'] == {'id': moment['id'], 'text': SPECIAL}
    shown = client.get('/api/conversation').json()['messages']
    assert [item.get('moment') for item in shown if item['id'] == sent['message']['id']] == [sent['message']['moment']]
    assert all('moment' not in item for item in shown if item['role'] != 'user')
    # Afterwards it is kept as something that happened, with the user's message, and never in the companion's turn.
    send(client, 'And the new guy?', 'the-moment-0002')
    messages = provider.requests[-1]['messages']
    kept = f'So how was the week?\n\n{out_moments.KEPT.format(moment=SPECIAL)}'
    assert any(item['role'] == 'user' and item['content'].endswith(kept) for item in messages[:-1])
    assert 'React to it' not in last_turn(provider)
    assert all('Just then' not in item['content'] for item in messages if item['role'] == 'assistant')


def test_another_reply_to_the_same_message_is_told_it_again(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    sent = send(client, 'So how was the week?', 'the-moment-0001')
    again = client.post(f"/api/conversation/messages/{sent['message']['id']}/alternatives", json={})
    assert again.status_code == 200, again.text
    assert last_turn(provider).endswith(out_moments.NOW.format(moment=SPECIAL))
    assert len(moments(client)) == 1  # Still the one moment.


def test_someone_who_walks_in_is_theirs_on_screen_and_yours_to_the_companion(client, mira, provider, clock, certain,
                                                                             monkeypatch):
    only(monkeypatch, 'eat-friend-table')
    assert client.get('/api/life/circle').json()
    dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    sent = send(client, 'So how was the week?', 'the-moment-0001')
    assert sent['message']['moment']['text'].startswith('Their ')
    assert '[Just then, where the two of you are: Your ' in last_turn(provider)


def test_taking_a_moment_out(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    sent = send(client, 'So how was the week?', 'the-moment-0001')
    moment = sent['message']['moment']
    assert client.post('/api/life/moments/nope/remove').status_code == 404
    removed = client.post(f"/api/life/moments/{moment['id']}/remove")
    assert removed.status_code == 200 and removed.json() == {'id': moment['id'], 'removed': True}
    assert client.post(f"/api/life/moments/{moment['id']}/remove").status_code == 200  # Twice is fine.
    # Gone from the chat, from Today and from what the companion is told.
    shown = client.get('/api/conversation').json()['messages']
    assert all('moment' not in item for item in shown)
    assert outing(client)['moments'] == []
    again = client.post(f"/api/conversation/messages/{sent['message']['id']}/alternatives", json={})
    assert again.status_code == 200, again.text
    assert 'Just then' not in last_turn(provider)
    # It still counts for the pacing: not another one straight away.
    talk(client, clock, 2, 'after')
    assert len(moments(client)) == 1
    # Undo puts it back as it was: in the chat, on Today and in what the companion is told.
    assert client.post('/api/life/moments/nope/restore').status_code == 404
    back = client.post(f"/api/life/moments/{moment['id']}/restore")
    assert back.status_code == 200 and back.json() == {'id': moment['id'], 'text': moment['text'], 'removed': False}
    shown = client.get('/api/conversation').json()['messages']
    assert [item['moment'] for item in shown if 'moment' in item] == [moment]
    assert [item['id'] for item in outing(client)['moments']] == [moment['id']]
    send(client, 'Anyway.', 'the-moment-0002')
    kept = f"So how was the week?\n\n{out_moments.KEPT.format(moment=moment['text'])}"
    assert kept in [item['content'] for item in provider.requests[-1]['messages']]


def test_a_moment_is_part_of_the_transcript(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    provider.replies.append([Chunk('Typical. Fine, the week.'), Chunk('', 'stop')])
    sent = send(client, 'So how was the week?', 'the-moment-0001')
    # Search finds it under the message it followed.
    found = client.get('/api/conversation/search', params={'q': 'out of the special'}).json()['results']
    assert [(item['id'], item['role'], item['text']) for item in found] == [(sent['message']['id'], 'moment', SPECIAL)]
    both = client.get('/api/conversation/search', params={'q': 'the week'}).json()['results']
    assert [item['role'] for item in both][:2] == ['companion', 'user']
    # The export has it as a line with no speaker, between the message and the reply.
    timeline = client.get('/api/conversation').json()['timeline_id']
    text = client.get(f'/api/export/chat/{timeline}', params={'format': 'md'}).text
    said, line, reply = (text.index('So how was the week?'), text.index(f'*{SPECIAL}'),
                         text.index('Typical. Fine, the week.'))
    assert said < line < reply
