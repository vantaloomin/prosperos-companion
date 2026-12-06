"""Texting style and pacing: bursts, lowercase, the odd *correction, and replies at the companion's pace."""
from datetime import timedelta

import pytest
from conftest import send, set_life

from companion import texting
from companion.clock import parse
from companion.life import pacing
from companion.providers.chat import Chunk

OFFICE = [{'key': 'work', 'label': 'Office', 'kind': 'work', 'start': '09:00', 'end': '17:00'},
          {'key': 'evening', 'label': 'Evening', 'kind': 'leisure', 'start': '17:00', 'end': '23:00'},
          {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '23:00', 'end': '07:00'}]


def says(provider, text):
    provider.replies.append([Chunk(text), Chunk('', 'stop')])


@pytest.fixture
def office(client, provider, monkeypatch):
    monkeypatch.setattr(pacing, 'ACTIVE', True)
    response = client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC', 'schedule': OFFICE,
                                                     'texting': {'bursts': True, 'lowercase': True}})
    assert response.status_code == 200, response.text
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    return response.json()


def way(monkeypatch, name):
    monkeypatch.setattr(pacing, 'WAYS', ((name, 1),))


def test_lowercase_keeps_links_and_typos_are_corrected():
    assert texting.lowercase('Saw THEO at https://Example.com/A today') == 'saw theo at https://Example.com/A today'
    changed = [texting.typo('I absolutely loved the restaurant tonight', f'seed-{index}') for index in range(200)]
    fixed = [text for text in changed if '\n\n*' in text]
    assert 5 < len(fixed) < 60
    for text in fixed:
        wrong, correction = text.split('\n\n*')
        assert correction in 'I absolutely loved the restaurant tonight' and correction not in wrong


def test_the_style_reaches_the_model_and_the_saved_reply(client, office, provider, clock):
    clock.instant = clock.now().replace(hour=19)
    says(provider, 'Hey! That sounds GREAT.\n\nTell me more about Theo.')
    reply = send(client, 'Guess what happened', 'client-text-01')['reply']
    assert reply['text'] == 'hey! that sounds great.\n\ntell me more about theo.'
    assert 'How you text: send several short texts' in provider.requests[-1]['prompt']
    assert reply['held_until'] is None


def test_at_work_a_holding_text_stays_and_the_full_reply_follows(client, office, provider, clock, monkeypatch):
    way(monkeypatch, 'line')
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'Okay so here is my full answer.')
    result = send(client, 'Quick question', 'client-text-02')
    note, full = result['reply'], result['follow_up']
    assert note['text'] in pacing.LINES['work'] and note['held_until'] is None
    assert note['reply_to'] == result['message']['id'] and note['status'] == 'complete'
    assert full['text'] == 'okay so here is my full answer.' and full['reply_to'] is None
    assert full['seq'] > note['seq'] and f'"{note["text"]}"' in provider.requests[-1]['prompt']
    waits = parse(full['held_until']) - clock.now()
    assert timedelta(minutes=8) <= waits <= timedelta(minutes=45)
    clock.advance(waits)
    messages = client.get('/api/conversation').json()['messages']
    assert [message['text'] for message in messages] == ['Quick question', note['text'], full['text']]


def test_writing_again_after_a_holding_text_gets_one_full_reply_that_hears_it(client, office, provider, clock,
                                                                               monkeypatch):
    way(monkeypatch, 'line')
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'Happy Tuesday!! (written before your ok)')
    first = send(client, 'Happy tuesday', 'client-text-11')
    clock.advance(timedelta(minutes=1))
    says(provider, 'Happy Tuesday!! Sorry, finally free.')
    second = send(client, 'Ok', 'client-text-12')
    assert second['dropped'] == [first['follow_up']['id']] and 'follow_up' not in second
    reply = second['reply']
    assert reply['reply_to'] == second['message']['id'] and reply['held_until'] == first['follow_up']['held_until']
    assert 'answer everything they have said since' in provider.requests[-1]['prompt']
    sent = [message['content'] for message in provider.requests[-1]['messages']]
    assert first['reply']['text'] in sent and 'Ok' in sent[-1] and not any('before your ok' in text for text in sent)
    clock.advance(timedelta(hours=1))
    messages = client.get('/api/conversation').json()['messages']
    assert [message['text'] for message in messages] == ['Happy tuesday', first['reply']['text'], 'Ok',
                                                          'happy tuesday!! sorry, finally free.']


def test_at_work_a_reply_can_be_a_quick_note_now(client, office, provider, clock, monkeypatch):
    way(monkeypatch, 'quick')
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'busy, tell you later!')
    reply = send(client, 'How is your day?', 'client-text-03')['reply']
    assert reply['held_until'] is None and 'Reply with a quick short note' in provider.requests[-1]['prompt']
    assert 'office' in provider.requests[-1]['prompt']


def test_asleep_it_waits_until_morning_and_later_replies_keep_their_order(client, office, provider, clock, monkeypatch):
    clock.instant = clock.now().replace(hour=2)
    says(provider, 'mm, sleepy reply')
    first = send(client, 'You up?', 'client-text-04')['reply']
    assert first['held_line'] is None and first['held_until'].startswith(clock.now().date().isoformat() + 'T07:00')
    clock.advance(timedelta(hours=8))
    way(monkeypatch, 'later')
    says(provider, 'morning!')
    second = send(client, 'Hello??', 'client-text-05')['reply']
    assert second['held_until'] >= first['held_until']
    clock.advance(timedelta(hours=9))
    says(provider, 'free now')
    assert send(client, 'Evening', 'client-text-06')['reply']['held_until'] is None


def test_a_quick_correction_gets_one_reply_that_answers_both(client, office, provider, clock, monkeypatch):
    """A reply written now and shown later (at work) is dropped unseen when they write again before it shows: one
    reply, at the time the first would have shown, answers the text and its correction, and it can be rerolled."""
    way(monkeypatch, 'later')
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'luna, always first (written before your correction)')
    first = send(client, 'Luna is always first.', 'client-text-13')
    clock.advance(timedelta(minutes=1))
    says(provider, 'minie outranks you now?')
    second = send(client, 'I mean Minie is always first.', 'client-text-14')
    assert second['dropped'] == [first['reply']['id']] and 'follow_up' not in second
    reply = second['reply']
    assert reply['reply_to'] == second['message']['id'] and reply['held_until'] == first['reply']['held_until']
    assert 'Answer them together in one reply' in provider.requests[-1]['prompt']
    sent = [message['content'] for message in provider.requests[-1]['messages']]
    assert not any('before your correction' in text for text in sent)
    clock.advance(timedelta(hours=1))
    messages = client.get('/api/conversation').json()['messages']
    assert [message['text'] for message in messages] == ['Luna is always first.', 'I mean Minie is always first.',
                                                          'minie outranks you now?']
    says(provider, 'another take')
    again = client.post(f"/api/conversation/messages/{second['message']['id']}/alternatives")
    assert again.status_code == 200, again.text


def test_writing_again_once_they_are_free_answers_everything_at_once(client, office, provider, clock, monkeypatch):
    way(monkeypatch, 'later')
    clock.instant = clock.now().replace(hour=16, minute=50)
    says(provider, 'at work reply')
    held = send(client, 'Ping', 'client-text-07')['reply']
    assert parse(held['held_until']) > clock.now()
    clock.instant = clock.now().replace(hour=16, minute=55)
    set_life(client, paced_replies=False)
    says(provider, 'here')
    result = send(client, 'Ping again', 'client-text-08')
    assert result['dropped'] == [held['id']] and result['reply']['held_until'] is None
    messages = client.get('/api/conversation').json()['messages']
    assert [message['text'] for message in messages] == ['Ping', 'Ping again', 'here']


def test_a_held_reply_is_announced_when_it_shows(client, office, provider, clock, monkeypatch):
    way(monkeypatch, 'later')
    client.put('/api/notifications/settings', json={'enabled': True, 'preview': 'full', 'quiet_start': '00:00',
                                                    'quiet_end': '00:00'})
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'Sorry, here now.')
    send(client, 'Ping', 'client-text-09')
    assert client.post('/api/notifications/next', json={'focused': False}).json()['notification'] is None
    clock.advance(timedelta(hours=1))
    shown = client.post('/api/notifications/next', json={'focused': False}).json()['notification']
    assert shown['kind'] == 'message' and shown['body'] == 'sorry, here now.'
    assert client.post('/api/notifications/next', json={'focused': False}).json()['notification'] is None


def test_a_held_reply_read_in_the_open_app_is_not_announced_later(client, office, provider, clock, monkeypatch):
    """The app had focus when the reply showed, the user read it, and then looked away: no late notification."""
    way(monkeypatch, 'later')
    client.put('/api/notifications/settings', json={'enabled': True, 'preview': 'full', 'quiet_start': '00:00',
                                                    'quiet_end': '00:00'})
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'Sorry, here now.')
    reply = send(client, 'Ping', 'client-text-11')['reply']
    clock.advance(timedelta(hours=1))
    assert client.post('/api/notifications/next', json={'focused': True}).json()['held'] == 'focused'
    timeline = client.get('/api/chats').json()['chats'][0]['thread_id']
    client.post('/api/chats/read', json={'thread_id': timeline, 'seq': reply['seq']})
    clock.advance(timedelta(minutes=13))
    assert client.post('/api/notifications/next', json={'focused': False}).json()['notification'] is None


def test_paced_replies_are_on_by_default_and_can_be_turned_off(client, office, provider, clock):
    assert client.get('/api/life/settings').json()['paced_replies'] is True
    set_life(client, paced_replies=False)
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'right here')
    assert send(client, 'Hi', 'client-text-10')['reply']['held_until'] is None


def test_out_loud_drops_the_habits_and_puts_capitals_back():
    assert texting.out_loud({'voice': 'Texts in all lowercase, typos everywhere.'}) == texting.OUT_LOUD
    assert texting.out_loud({'voice': 'Fixes typos with a *correction.', 'texting': {}}) == texting.OUT_LOUD
    assert texting.out_loud({'texting': {'bursts': True}}) == texting.OUT_LOUD
    assert texting.out_loud({'voice': 'Warm, wordy, loves a pun.'}) is None
    assert texting.line({'texting': {'lowercase': True}}, True).startswith('How you text:')
    assert texting.line({'texting': {'lowercase': True}}, False) == texting.OUT_LOUD
    said = texting.spoken("*leans back* i'm starving. what's good?\n\n“the ziti,” she said. see https://Example.com/a")
    assert said == "*Leans back* I'm starving. What's good?\n\n“The ziti,” she said. See https://Example.com/a"
    assert texting.spoken('Already has Capitals, so i stay') == 'Already has Capitals, so i stay'


def test_only_quote_marks_around_the_whole_message_are_taken_off():
    """A first text that ended on a quote lost its closing mark ('i told her "yeah, that's the one', tester
    2026-12-06): only a pair around all of it goes."""
    assert texting.unquoted('  "So?? How did the bank interview go?"\n') == 'So?? How did the bank interview go?'
    ending = 'kiri asked who the girl was. i told her "yeah, that\'s the one"'
    assert texting.unquoted(ending) == ending
    both = '"no thorns" she said. then "promise"'
    assert texting.unquoted(both) == both
    assert texting.unquoted('"') == '"' and texting.unquoted('') == ''
