"""Photos in chat: a photo of the companion's current moment, shared with the feed (realism ideas)."""
import asyncio
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from companion.identity import CLIENT_HEADER
from companion.images import memes, prompts
from companion.images.photos import asked_kind, asks_for_photo, described, moment_text, yours
from companion.main import create_app
from companion.memory import context
from companion.providers.chat import Chunk
from companion.providers.vault import MemoryVault
from tests.conftest import life_reply, reconcile, send, set_life
from tests.test_images import FakeAdapter, add_backend, local_comfy


@pytest.fixture
def adapters():
    return {'comfyui': FakeAdapter(), 'codex': FakeAdapter(), 'hosted': FakeAdapter()}


@pytest.fixture
def app(tmp_path, clock, provider, adapters):
    return create_app(tmp_path / 'workspace' / 'companion.sqlite3', clock=clock, vault=MemoryVault(),
                      provider=provider, life_tasks=False, image_adapters=adapters)


@pytest.fixture
def client(app):
    with TestClient(app, headers={CLIENT_HEADER: 'workspace'}) as test_client:
        yield test_client


def drain(client):
    asyncio.run(client.app.state.images.drain())


def ask(client, text='what are you up to?', client_id='ask-0001'):
    return send(client, text, client_id)['reply']


def photo_section(provider) -> str:
    system = provider.requests[-1]['prompt']
    return system.split('## A picture you are sending', 1)[1].split('##', 1)[0] if \
        '## A picture you are sending' in system else ''


def set_appearance(client, appearance):
    current = client.get('/api/companion').json()['companion']
    definition = {**current['version']['definition'], 'appearance': appearance}
    response = client.post('/api/companion/versions', json={'definition': definition,
                                                            'expected_version_id': current['active_version_id']})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize('text', ["What are you up to?", 'whatcha doing', 'wyd', "what're you doing right now",
                                  'send me a pic!', 'Show me a selfie', 'where are you right now?',
                                  'pics or it didn\'t happen'])
def test_asking_what_they_are_up_to_asks_for_a_photo(text):
    assert asks_for_photo(text)


@pytest.mark.parametrize('text', ['What are you doing tomorrow?', 'what have you been up to', 'Where are you from?',
                                  'I sent a picture to my mum', 'Good morning!', 'What are you up to tonight?'])
def test_other_questions_do_not(text):
    assert not asks_for_photo(text)


def test_a_friends_birthday_stays_theirs_when_told_as_you():
    assert yours({'summary': 'Mira took Caleb out for their birthday.', 'name': 'Mira'}) == \
        'You took Caleb out for their birthday.'
    assert yours({'summary': 'Mira went out with Caleb for their birthday.', 'name': 'Mira'}) == \
        'You went out with Caleb for your birthday.'


def test_the_user_in_the_day_stays_the_user_when_told_as_you():
    """"Mira married you" is the user: told to Mira it is "You married the user", never "You married you"."""
    assert yours({'summary': 'Mira Costa married you at St Paul\'s Cathedral.', 'name': 'Mira Costa'}) == \
        "You married the user at St Paul's Cathedral."
    assert yours({'summary': 'Mira went to dinner at Lupa with you.', 'name': 'Mira'}) == \
        'You went to dinner at Lupa with the user.'


def test_the_pictured_moment_is_the_one_the_agenda_holds(client, life, app):
    """A photo composes the slot from the agenda, so the event written later (a birthday outing
    with a friend, say) is the same moment the picture shows."""
    local_comfy(client)
    photo = ask(client)['photo']
    with app.state.database.connect() as connection:
        rows = connection.execute("SELECT entry FROM life_agenda WHERE subject='companion' AND entry IS NOT NULL "
                                  'AND starts_at<=? AND ends_at>?', (app.state.database.now(),) * 2).fetchall()
    assert rows and photo['summary']


def test_a_photo_of_the_current_moment_becomes_the_feed_image(client, life, clock, provider, adapters, monkeypatch):
    # A cold seeded by the companion's random id would turn the pictured moment into a sick day.
    monkeypatch.setattr('companion.life.body.COLD_CHANCE', {'winter': 0, 'other': 0})
    local_comfy(client)
    reply = ask(client)
    photo = reply['photo']
    assert photo['status'] == 'queued' and photo['in_feed'] is False
    # The reply knew what it was sending, told as "you" (the feed keeps the summary about them).
    told = re.sub(r'(^|\. )Mira\b', r'\1You', photo['summary']).replace(' Mira ', ' you ')  # Every mention of Mira.
    assert told in photo_section(provider)
    drain(client)
    shown = client.get(f"/api/images/photos/{reply['id']}").json()
    assert shown['status'] == 'completed' and shown['ref']
    assert len(adapters['comfyui'].requests) == 1
    # Not in the feed until the moment is an event. (A seeded status post can land on this very minute.)
    assert [post for post in client.get('/api/feed').json()['posts'] if post['source'] != 'social'] == []
    # Asking again in the same moment shows the same photo, without making another.
    again = ask(client, 'wyd', 'ask-0002')['photo']
    assert again['post_id'] == photo['post_id'] and again['ref'] == shown['ref']
    assert len(adapters['comfyui'].requests) == 1

    set_life(client, automatic_events=True)
    clock.advance(timedelta(days=1))
    reconcile(client)
    posts = client.get('/api/feed').json()['posts']
    pictured = [post for post in posts if post['id'] == photo['post_id']]
    assert pictured and pictured[0]['image']['ref'] == shown['ref']
    # The same moment; only a model's later rephrasing can change its words.
    assert photo['summary'] in pictured[0]['events'][0]['summary']
    # The event is told once: the digest leaves it to the photo's post.
    event_id = pictured[0]['events'][0]['id']
    assert all(event['id'] != event_id for post in posts if post['id'] != photo['post_id'] for event in post['events'])
    assert client.get(f"/api/images/photos/{reply['id']}").json()['in_feed'] is True
    history = client.get('/api/conversation').json()['messages']
    assert next(message for message in history if message['id'] == reply['id'])['photo']['ref'] == shown['ref']


def test_no_backend_means_no_photo_and_no_promise(client, life, provider):
    reply = ask(client)
    assert reply['status'] == 'complete' and reply['photo'] is None
    assert photo_section(provider) == ''
    # Nothing goes with the reply, and the companion is told not to say a picture is sent or on its way.
    assert context.PICTURES in provider.requests[-1]['prompt']


def test_other_messages_and_other_times_send_no_photo(client, life, provider):
    local_comfy(client)
    assert ask(client, 'Good morning!')['photo'] is None
    assert ask(client, 'What are you doing tomorrow?', 'ask-0002')['photo'] is None


def test_chat_photos_can_be_turned_off(client, life):
    local_comfy(client)
    assert client.put('/api/images/settings', json={'chat_photos': False}).json()['chat_photos'] is False
    assert ask(client)['photo'] is None


def test_paused_life_sends_no_photo(client, life):
    local_comfy(client)
    client.post('/api/pause')
    assert ask(client)['photo'] is None


def test_an_nsfw_moment_goes_to_a_local_backend_only(client, life, adapters):
    set_appearance(client, 'Tall, in lingerie')
    add_backend(client, kind='hosted', provider='google', base_url='https://example.test/v1', model='image',
                api_key='key')
    assert ask(client)['photo'] is None
    assert adapters['hosted'].requests == []
    local_comfy(client)
    photo = ask(client, 'send me a pic', 'ask-0002')['photo']
    drain(client)
    assert adapters['comfyui'].requests and adapters['hosted'].requests == []
    job = client.get(f"/api/images/jobs?post_id={photo['post_id']}").json()['jobs'][0]
    assert job['classification'] == 'nsfw' and job['backend_kind'] == 'comfyui'


def test_a_prohibited_moment_is_refused_everywhere(client, life, adapters):
    set_appearance(client, 'A nude teen')
    local_comfy(client)
    assert ask(client)['photo'] is None
    drain(client)
    assert adapters['comfyui'].requests == []


def test_a_fork_keeps_the_photo_on_the_copied_reply(client, life):
    local_comfy(client)
    reply = ask(client)
    drain(client)
    later = send(client, 'Lovely.', 'later-0001')['message']
    fork = client.post('/api/timelines', json={'message_id': later['id'], 'text': 'Nice!'})
    assert fork.status_code == 200, fork.text
    activated = client.post(f"/api/timelines/{fork.json()['id']}/activate")
    assert activated.status_code == 200, activated.text
    history = client.get('/api/conversation').json()['messages']
    copied = next(message for message in history if message['role'] == 'companion' and message['photo'])
    assert copied['id'] != reply['id'] and copied['photo']['status'] == 'completed'


@pytest.mark.parametrize(('text', 'kind'), [
    ('send me a selfie', 'selfie'), ('can I see your face?', 'selfie'), ('pic of you rn?', 'selfie'),
    ('send me a pic of the view', 'view'), ("show me what you're seeing", 'view'),
    ('send me a meme', 'meme'), ('got any memes?', 'meme'), ('cheer me up', 'meme'), ('make me laugh', 'meme'),
    ('wyd', 'moment'), ('send me a selfie tomorrow', None),
    # A picture that never came is asked for again now, even one promised last night.
    ("Where is the photo? I didn't recieve it.", 'moment'), ("where's the pic from last night?", 'moment'),
    ('the photo never arrived', 'moment'), ('still waiting on that selfie', 'selfie'), ('no pics please', None),
    ('No photo though. But could you try again?', 'moment'), ('no photo?', 'moment')])
def test_which_picture_a_message_asks_for(text, kind):
    assert asked_kind(text) == kind


@pytest.mark.parametrize(('text', 'before', 'kind'), [
    ('could you try again?', 'resending the photo now', 'moment'), ('can you resend it?', 'sky pic, delivered', 'moment'),
    ('could you try again?', 'my code failed to build', None), ('try again', '', None)])
def test_asking_again_after_a_picture_was_spoken_of_asks_for_one(text, before, kind):
    assert asked_kind(text, before) == kind


def test_asking_again_after_a_promised_picture_sends_one(client, life, provider):
    local_comfy(client)
    provider.respond = lambda _system, _messages: [Chunk('third attempt incoming, the photo of the arena.'), Chunk('', 'stop')]
    ask(client, 'Good morning!')
    assert ask(client, 'could you try again?', 'ask-0002')['photo'] is not None


def test_pictures_talked_about_and_none_sent_says_so_beside_the_message(client, life, provider):
    provider.respond = lambda _system, _messages: [Chunk('third attempt incoming, the photo of the arena.'), Chunk('', 'stop')]
    ask(client, 'Good morning!')
    assert context.NO_PHOTO not in provider.requests[-1]['prompt']
    # No backend: nothing can go, and the note says so right beside their message.
    assert ask(client, 'No photo though. But could you try again?', 'ask-0002')['photo'] is None
    assert context.NO_PHOTO in provider.requests[-1]['prompt']


def jobs_for(client, photo):
    return client.get(f"/api/images/jobs?post_id={photo['post_id']}").json()['jobs']


def test_a_selfie_is_a_new_version_of_the_moment_and_each_reply_keeps_its_own(client, life, adapters):
    local_comfy(client)
    plain = ask(client)
    drain(client)
    selfie = ask(client, 'send me a selfie!', 'ask-0002')
    drain(client)
    assert selfie['photo']['post_id'] == plain['photo']['post_id'] and selfie['photo']['kind'] == 'selfie'
    prompt = adapters['comfyui'].requests[-1].prompt
    assert 'fictional selfie' in prompt.split('.')[0] and 'Mira' not in prompt
    first = client.get(f"/api/images/photos/{plain['id']}").json()
    second = client.get(f"/api/images/photos/{selfie['id']}").json()
    assert first['ref'] and second['ref'] and first['ref'] != second['ref']
    # Asking for a selfie again in the same moment shows the same one.
    again = ask(client, 'another selfie?', 'ask-0003')['photo']
    assert again['job_id'] == second['job_id'] and len(adapters['comfyui'].requests) == 2


def test_a_view_leaves_the_companion_out(client, life, adapters):
    set_appearance(client, 'Freckles and a red scarf')
    local_comfy(client)
    photo = ask(client, 'send me a pic of the view', 'ask-0001')['photo']
    assert photo['kind'] == 'view'
    drain(client)
    assert 'red scarf' not in adapters['comfyui'].requests[-1].prompt


def test_a_meme_is_a_joke_that_never_reaches_the_feed(client, life, clock, provider, adapters, monkeypatch):
    # With an image model set up, memes are made by it a share of the time; here, every time.
    monkeypatch.setattr('companion.images.photos.MODEL_SHARE', 1)
    monkeypatch.setattr('companion.images.memes.CHOICE_SHARE', 0)
    local_comfy(client)
    reply = ask(client, 'send me a meme', 'ask-0001')
    photo = reply['photo']
    assert photo['kind'] == 'meme' and photo['top_text'] and photo['bottom_text']
    assert photo['top_text'] in photo_section(provider)
    drain(client)
    assert client.get(f"/api/images/photos/{reply['id']}").json()['status'] == 'completed'
    request = adapters['comfyui'].requests[-1]
    assert photo['top_text'] not in request.prompt  # Captions are drawn by the interface.
    set_life(client, automatic_events=True)
    clock.advance(timedelta(days=1))
    reconcile(client)
    assert all(post['id'] != photo['post_id'] for post in client.get('/api/feed').json()['posts'])
    # Another meme is a new one, not a repeat.
    other = ask(client, 'another meme pls', 'ask-0002')['photo']
    assert other['post_id'] != photo['post_id'] and other['top_text'] != photo['top_text']


def test_memes_are_classified_like_any_picture(client, life, adapters, monkeypatch):
    monkeypatch.setattr('companion.images.photos.MODEL_SHARE', 1)
    set_appearance(client, 'Tall, in lingerie')
    add_backend(client, kind='hosted', provider='google', base_url='https://example.test/v1', model='image',
                api_key='key')
    reply = ask(client, 'send me a meme', 'ask-0001')
    # Either a scene meme with no likeness, safe for the hosted backend, or none at all: never NSFW to Google.
    drain(client)
    for request in adapters['hosted'].requests:
        assert 'lingerie' not in request.prompt
    if reply['photo']:
        assert reply['photo']['kind'] == 'meme'


def test_meme_templates_fit_the_day_and_vary():
    work = {'kind': 'work', 'label': 'Work', 'place': 'the office', 'rain': False}
    chosen = {memes.choose(work, 14, f'seed-{index}')['top'] for index in range(30)}
    assert len(chosen) > 20
    work_lines = {row[0].format(where='the office') for row in memes.bank()['situations']['work']}
    assert len(chosen & work_lines) > 10  # Mostly from their situation, now and then one for any time.
    assert memes.choose(None, 3, 'x')['top']
    bank = memes.bank()['situations']
    recent = [row[0] for row in bank['work'] + bank['anytime']]
    assert memes.choose(work, 14, 'y', recent)['top']


@pytest.fixture
def unasked(monkeypatch):
    """Unasked pictures on, with every chance certain so the rules around them are what is tested."""
    from companion.images import photos
    monkeypatch.setattr(photos, 'UNASKED', True)
    monkeypatch.setattr(photos, 'UNASKED_CHANCE', 1)
    monkeypatch.setattr(photos, 'UNASKED_MEME_CHANCE', 1)
    monkeypatch.setattr(photos, 'UNASKED_SELFIE_SHARE', 0)
    monkeypatch.setattr(photos, 'SHARE_CHANCE', 1)
    monkeypatch.setattr(photos, 'SHARE_SELFIE_SHARE', 0)
    monkeypatch.setattr(photos, 'SHARE_KINDS', {'work', 'study', 'errand', 'social', 'leisure'})
    # A cold turns the slot into rest at home, which is never shared; the companion's seed decides it.
    monkeypatch.setattr('companion.life.body.COLD_CHANCE', {'winter': 0, 'other': 0})
    return photos


def test_a_reply_can_come_with_a_photo_nobody_asked_for(client, life, clock, provider, unasked):
    local_comfy(client)
    reply = ask(client, 'Just got home.', 'say-0001')
    photo = reply['photo']
    assert photo['unasked'] is True and photo['kind'] == 'moment'
    assert 'the user did not ask for it' in photo_section(provider)
    # Not again so soon, and never the same moment twice unasked.
    assert ask(client, 'Nice.', 'say-0002')['photo'] is None
    clock.advance(unasked.UNASKED_GAP)
    later = ask(client, 'Back again.', 'say-0003')['photo']
    assert later is None or later['post_id'] != photo['post_id']
    # Asking still works whatever the unasked limits say.
    assert ask(client, 'wyd', 'ask-0004')['photo'] is not None


def test_unasked_pictures_stop_at_the_daily_limit(client, life, clock, unasked, monkeypatch):
    monkeypatch.setattr(unasked, 'UNASKED_GAP', timedelta(0))
    local_comfy(client)
    sent = [ask(client, 'hmm.', f'say-{index:04}')['photo'] for index in range(8)]
    # One per moment, at most three a day.
    assert 0 < len([photo for photo in sent if photo]) <= unasked.UNASKED_DAILY


def test_sounding_down_can_get_a_meme(client, life, provider, unasked):
    local_comfy(client)
    photo = ask(client, 'ugh, such a rough day', 'say-0001')['photo']
    assert photo['kind'] == 'meme' and photo['unasked'] is True
    assert 'unasked, to cheer them up' in photo_section(provider)


def test_unasked_pictures_can_be_turned_off(client, life, unasked):
    local_comfy(client)
    client.put('/api/images/settings', json={'unprompted_photos': False})
    assert ask(client, 'Just got home.', 'say-0001')['photo'] is None
    assert ask(client, 'wyd', 'ask-0002')['photo'] is not None


def test_no_chance_means_no_unasked_picture(client, life, unasked, monkeypatch):
    monkeypatch.setattr(unasked, 'UNASKED_CHANCE', 0)
    local_comfy(client)
    assert ask(client, 'Just got home.', 'say-0001')['photo'] is None


def share(client):
    return client.app.state.conversation.photos.share()


def test_a_photo_text_waits_until_they_may_text_first(client, life, unasked):
    local_comfy(client)
    set_life(client, texts_first=False)
    assert share(client) is None
    set_life(client, texts_first=True)
    sent = share(client)
    assert sent and sent['role'] == 'companion' and sent['reply_to'] is None
    assert sent['photo']['unasked'] is True and sent['text']
    history = client.get('/api/conversation').json()['messages']
    assert next(message for message in history if message['id'] == sent['id'])['photo']['post_id'] == \
        sent['photo']['post_id']
    # Once a day, and never twice without an answer.
    assert share(client) is None


def test_photo_texts_count_as_first_messages(client, life, unasked):
    local_comfy(client)
    set_life(client, texts_first=True)
    sent = share(client)
    with client.app.state.database.connect() as connection:
        opener = connection.execute('SELECT kind, wording FROM openers WHERE message_id=?', (sent['id'],)).fetchone()
    assert tuple(opener) == ('photo', 'template')


def test_no_photo_text_without_a_backend_or_with_unasked_pictures_off(client, life, unasked):
    set_life(client, texts_first=True)
    assert share(client) is None
    local_comfy(client)
    client.put('/api/images/settings', json={'unprompted_photos': False})
    assert share(client) is None
    assert client.get('/api/conversation').json()['messages'] == []


def test_a_photo_that_failed_can_be_tried_again_from_the_chat(client, life, adapters, monkeypatch):
    """A failed or timed-out photo says so with a reason, and Retry makes it again in the same place."""
    monkeypatch.setattr('companion.life.body.COLD_CHANCE', {'winter': 0, 'other': 0})
    from companion.images.adapters.base import AdapterError
    local_comfy(client)
    adapters['comfyui'].outcomes = [AdapterError('timeout', 'The provider did not answer within the time limit.')]
    reply = ask(client)
    drain(client)
    failed = client.get(f"/api/images/photos/{reply['id']}").json()
    assert failed['status'] == 'failed' and 'time limit' in failed['error']
    retried = client.post(f"/api/images/photos/{reply['id']}/retry")
    assert retried.status_code == 200, retried.text
    assert retried.json()['status'] == 'queued' and retried.json()['job_id'] != failed['job_id']
    drain(client)
    shown = client.get(f"/api/images/photos/{reply['id']}").json()
    assert shown['status'] == 'completed' and shown['ref'] == shown['job_id']
    history = client.get('/api/conversation').json()['messages']
    assert next(message for message in history if message['id'] == reply['id'])['photo']['ref'] == shown['ref']
    assert client.post(f"/api/images/photos/{reply['id']}/retry").status_code == 409


def test_a_photo_tried_again_goes_to_the_main_image_service(client, life, adapters, monkeypatch):
    """Tried again, a chat photo goes to the service that is first now, not back to the one that failed it."""
    monkeypatch.setattr('companion.life.body.COLD_CHANCE', {'winter': 0, 'other': 0})
    from companion.images.adapters.base import AdapterError
    local_comfy(client)
    adapters['comfyui'].outcomes = [AdapterError('failed', 'GPU out of memory')]
    reply = ask(client)
    drain(client)
    assert client.get(f"/api/images/photos/{reply['id']}").json()['status'] == 'failed'
    hosted = add_backend(client, kind='hosted', provider='openrouter', model='m', api_key='k')
    assert client.post(f"/api/images/backends/{hosted['id']}/move", json={'position': 0}).status_code == 200
    retried = client.post(f"/api/images/photos/{reply['id']}/retry")
    assert retried.status_code == 200, retried.text
    drain(client)
    shown = client.get(f"/api/images/photos/{reply['id']}").json()
    assert shown['status'] == 'completed'
    assert len(adapters['hosted'].requests) == 1 and len(adapters['comfyui'].requests) == 1
    assert adapters['hosted'].requests[0].seed == adapters['comfyui'].requests[0].seed


def test_the_photo_note_tells_them_their_moment_as_you():
    """Told about them ("Megan Lawson had a busy shift"), the model echoed it as a caption; told as "you", it doesn't."""
    moment = {'summary': "Megan Lawson is walking Pepper by the harbor, the way they always do. Megan's coat is new.",
              'name': 'Megan Lawson', 'label': 'Free time', 'until': '18:00'}
    text = moment_text(moment)
    assert 'You are walking Pepper by the harbor, the way you always do. Your coat is new.' in text
    assert 'Megan' not in text


def test_a_photo_at_the_users_place_is_a_friends_apartment_to_the_image_model(client, provider, adapters, clock,
                                                                              monkeypatch):
    from tests.test_together import mira
    mira(client, monkeypatch)
    local_comfy(client)
    clock.advance(timedelta(hours=6))  # Monday 18:00, after work.
    send(client, 'wanna come over now?', 'visit-0001')
    reply = ask(client, 'send me a pic!', 'ask-0003')
    drain(client)
    prompt = adapters['comfyui'].requests[-1].prompt
    # The chat keeps its own words; the image model gets a home it can place, and no "you" to draw.
    assert 'came over to your place' in reply['photo']['summary']
    assert "came over to a friend's apartment in " in prompt
    assert 'Your place' not in prompt and not re.search(r'\byour?\b', prompt, re.IGNORECASE)


def test_a_visit_in_a_picture_is_a_friends_apartment_or_their_home():
    cases = [('visit-yours', 'Mira came over to your place. Ended up on the couch.', 'Your place',
              "She came over to a friend's apartment in Hampden. Ended up on the couch."),
             ('dinner-yours', 'Mira came over to your place for dinner. Spent most of it in the kitchen.', 'Your place',
              "She came over to a friend's apartment in Hampden for dinner. Spent most of it in the kitchen."),
             ('visit-yours', 'Mira dropped by your place. Ended up at the kitchen table.', 'Your place',
              "She dropped by a friend's apartment in Hampden. Ended up at the kitchen table."),
             ('visit-in', 'Mira had you over at home. Settled down by the window for a while.', "Mira's place",
              'She had a friend over at home in Hampden. Settled down by the window for a while.')]
    for activity, summary, place, expected in cases:
        moment = {'summary': summary, 'place': place, 'activity': activity, 'mood': 'happy'}
        prompt = prompts.compose('Mira', 'A woman with curly hair.', [prompts.visit_words(moment, 'Hampden')],
                                 'Candid photograph')
        assert expected in prompt, prompt
        assert not re.search(r'\byour?\b|place', prompt, re.IGNORECASE), prompt
    # Worded some other way (a life model's phrasing), the words stay and only the place is said for a picture.
    moment = {'summary': 'Mira spent the evening on your couch.', 'place': 'Your place', 'activity': 'visit-yours'}
    assert prompts.visit_words(moment, 'Hampden') == {**moment, 'place': "a friend's apartment in Hampden"}
    # Not a visit: unchanged.
    out = {'summary': 'Mira went out for dinner at Lupa.', 'place': 'Lupa', 'activity': 'dinner'}
    assert prompts.visit_words(out, 'Hampden') is out


def test_in_person_a_picture_is_the_moment_as_the_user_sees_it(client, provider, adapters, clock, monkeypatch):
    """Out together, a selfie drew the companion twice (at the lens and walking behind): nobody texts a photo to the
    person beside them, so the picture is the scene through the user's eyes, never a selfie."""
    from tests.test_together import mira
    mira(client, monkeypatch)
    local_comfy(client)
    clock.advance(timedelta(hours=6))  # Monday 18:00, after work.
    send(client, 'wanna come over now?', 'visit-0001')
    reply = ask(client, 'Show me a selfie', 'ask-0003')
    drain(client)
    request = adapters['comfyui'].requests[-1]
    assert 'atmospheric candid scene of the place, seen through the eyes of the person spending time with them, them ' \
        'a few steps away' in request.prompt
    assert not re.search(r'selfie|phone|lens', request.prompt, re.IGNORECASE), request.prompt
    assert "came over to a friend's apartment" in request.prompt  # the friend is the user, whose eyes these are
    assert reply['photo']['kind'] == 'moment'
    assert 'as the user sees it, there with you in person' in photo_section(provider)


def test_a_scene_with_the_user_drawn_beside_them_is_seen_from_a_little_way_off():
    moment = {'summary': 'Mira went for a walk.', 'place': 'The Scarred Wall', 'activity': 'walk', 'mood': 'happy'}
    alone = prompts.compose('Mira', 'A woman with curly hair.', [moment], 'Candid photograph', framing='scene')
    both = prompts.compose('Mira', 'A woman with curly hair.', [{**moment, 'user': 'a man with a beard'}],
                           'Candid photograph', framing='scene')
    assert 'seen through the eyes of the person spending time with her, her a few steps away' in alone
    assert 'She is the only person in the picture.' in alone
    assert 'two people spending time together, seen from a little way off' in both
    assert 'Shot at eye level from a few steps away' in alone and 'Shot at eye level from a few steps away' in both


STALL = ("quick photo: two crates by the closed drink stall, half-empty bottle between them, kaito's boots sticking out "
         "in the dark, my hands wrapped around a cup")


@pytest.mark.parametrize(('text', 'said'), [
    (f'{STALL}\n\nyeah, we\'re doing the drink and talk thing.', STALL.split(': ', 1)[1]),
    ('*quick photo: two crates by the stall*', 'two crates by the stall'),
    ('*sends a blurry photo of the empty arena after close*', 'the empty arena after close'),
    ('[pic: the view from the roof at dusk]', 'the view from the roof at dusk'),
    ('📸 me and kaito grinning at the stall', 'me and kaito grinning at the stall'),
    ('Photo attached: the sunset over the docks.', 'the sunset over the docks'),
    ("the photo didn't come out great: blurry mess", ''),
    ('photo: lol', ''),
    ('here, look at this', ''),
])
def test_what_the_reply_says_its_picture_shows(text, said):
    assert described(text) == said


def test_their_words_about_a_photo_are_said_of_them():
    assert prompts.told_of("my hands wrapped around a cup, I'm half asleep", 'he') == \
        "his hands wrapped around a cup, he's half asleep"
    assert prompts.told_of('me and Jo at the stall', 'they') == 'them and Jo at the stall'
    assert prompts.said_framing('two crates by the stall, my hands around a cup', 'moment') == 'photo'
    assert prompts.said_framing('me and kaito at the stall', 'moment') == 'selfie'
    assert prompts.said_framing('the stall at night', 'selfie') == 'selfie'


def test_the_picture_shows_what_the_reply_says_it_shows(client, life, provider, adapters):
    """Sett sent "quick photo: two crates by the closed drink stall, … my hands wrapped around a cup" and the picture
    was a portrait of him reading at home, the slot his day held: the reply had moved on to drinks with a friend. The
    picture now follows the reply's own words, on a post of its own that never joins the feed under the slot's event."""
    def reply(system, messages):
        if 'Rephrase one ordinary moment' in system:
            return life_reply(system, messages)
        return [Chunk(f'{STALL}\n\nyeah, we\'re doing the drink and talk thing.'), Chunk('', 'stop')]
    local_comfy(client)
    plain = ask(client)['photo']
    provider.respond = reply
    sent = ask(client, 'send me a pic!', 'ask-0002')
    drain(client)
    prompt = adapters['comfyui'].requests[-1].prompt
    assert 'snapshot they just took, seen through their own eyes' in prompt
    assert "two crates by the closed drink stall" in prompt and 'their hands wrapped around a cup' in prompt
    assert 'only person' not in prompt
    photo = client.get(f"/api/images/photos/{sent['id']}").json()
    assert photo['status'] == 'completed' and photo['summary'] == STALL.split(': ', 1)[1]
    assert photo['post_id'] != plain['post_id'] and photo['ref'] != plain['ref']
    assert [post for post in client.get('/api/feed').json()['posts'] if post['id'] == photo['post_id']] == []


def test_a_reply_that_never_finished_sends_no_picture(client, life, provider, adapters):
    def fails(system, messages):
        if 'Rephrase one ordinary moment' in system:
            return life_reply(system, messages)
        raise RuntimeError('model down')
    local_comfy(client)
    provider.respond = fails
    sent = send(client, 'send me a pic!', 'ask-0001')['reply']
    drain(client)
    assert sent['photo'] is None and adapters['comfyui'].requests == []


def test_a_photo_text_says_what_it_shows():
    """A first text of "One less thing." with a selfie said nothing (Dove, 2026-12-21)."""
    from companion.images.photos import photo_text
    sam = {'name': 'Sam'}
    errand = {'summary': 'Sam returned three library books.', 'caption': 'One less thing.'}
    assert photo_text(errand, sam) == 'I returned three library books. One less thing.'
    assert photo_text(errand, {**sam, 'texting': {'lowercase': True}}) == 'i returned three library books. one less thing.'
    named = {'summary': 'Sam spent the afternoon as usual: Bathhouse and cards (rest, gambling).',
             'caption': 'Bathhouse and cards.'}
    assert photo_text(named, sam) == 'Bathhouse and cards.'


def test_a_photo_text_waits_for_the_errand_it_tells(clock):
    from companion.images.photos import errand_ahead
    shown = {'starts_at': '2026-12-21T13:00:00.000000+00:00'}
    late = {'admin': {'at': '14:00', 'until': '15:30'}}
    at = clock.now().replace(year=2026, month=12, day=21, hour=13, minute=13)
    assert errand_ahead(late, shown, at, 'Europe/Paris')
    assert not errand_ahead(late, shown, at + timedelta(hours=2), 'Europe/Paris')
    assert not errand_ahead({}, shown, at, 'Europe/Paris')
