"""The first time, the last time: questions answered by date (companion/memory/first_last.py)."""
from datetime import UTC, datetime, timedelta

import pytest
from conftest import send

from companion.memory import first_last
from companion.memory.first_last import Found, asked, lines

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)


@pytest.mark.parametrize(('text', 'which', 'words'), [
    ('When did we first go to the noodle place?', 'first', {'noodl'}),
    ('when was the last time we had sushi?', 'last', {'sushi'}),
    ("remember the first time you came to mine and didn't tell me", 'first', {'usersplac'}),
    ('What was our first date like?', 'first', {'dat'}),
    ('do you remember our first kiss', 'first', {'kiss'}),
    ('How long has it been since we went swimming?', 'last', {'swim'}),
    ('what was the last thing you cooked for me?', 'last', {'cook'}),
])
def test_a_question_says_which_time_and_what_about(text, which, words):
    found = asked(text)
    assert (found.which, set(found.about)) == (which, words)


@pytest.mark.parametrize(('text', 'which', 'kind'), [
    ('When did we last talk?', 'last', 'talk'), ('do you remember when we first talked?', 'first', 'talk'), ('when did we first meet?', 'first', 'meet'),
    ('when was the last time we saw each other?', 'last', 'in person'),
    ('when did we first meet in person?', 'first', 'in person')])
def test_talking_and_meeting_are_about_the_two_of_them(text, which, kind):
    found = asked(text)
    assert (found.which, found.kind) == (which, kind)


@pytest.mark.parametrize('text', [
    'Did you sleep last night?', 'what did you do last weekend?', 'You texted me first today!', "what's your last name?",
    'Last night was our first date.', "What's our first stop tomorrow?", 'is this your first time here?',
    'when was the last time?', 'who will be the first to swim?', '', 'I ate the last piece of cake'])
def test_other_talk_of_first_and_last_asks_nothing(text):
    assert asked(text) is None


def test_the_words_a_companion_looks_up_need_no_question_around_them():
    assert asked('first time at the pits') is None
    assert asked('first time at the pits', loose=True).about == {'pit'}


def memory(identity, value, **extra):
    return {'id': identity, 'subject': 'Moment', 'value': value, 'layer': 'shared_experience', 'applies_from': None,
            'stated_at': '2026-11-01T12:00:00+00:00', **extra}


def message(identity, at, text, role='user', reply_to=None):
    return {'id': identity, 'role': role, 'text': text, 'created_at': f'2026-{at}:00+00:00', 'reply_to': reply_to}


NOODLES = [message('m1', '10-01T10:00', 'someone said the noodle place is good'),
           message('m2', '10-20T10:00', 'more noodles today'),
           message('m3', '11-20T10:00', 'I dreamt of noodles', 'companion'),
           message('m4', '12-01T17:50', 'noodles again'),
           message('m5', '12-01T18:00', 'when did we last have noodles?')]


def test_real_events_go_before_talk_and_each_line_says_which_it_is():
    found = Found([memory('late', 'Dinner at the noodle place on Friday, November 13.'),
                   memory('early', 'Lunch at the noodle place on Friday, October 9.')], NOODLES,
                  events={'late': ['2026-11-13'], 'early': ['2026-10-09']})
    first = lines(asked('when did we first go to the noodle place?'), found, NOW, 'UTC')
    assert [identity for identity, _text in first] == ['early', 'late', 'm1']
    assert first[0][1].startswith('- The first time this happened, as far as you know (Friday 2026-10-09): Lunch')
    assert first[1][1].startswith('- Then again (Friday 2026-11-13)')
    assert 'came up in chat (Thursday 2026-10-01 10:00, the user said)' in first[2][1]
    last = lines(asked('when did we last go to the noodle place?'), found, NOW, 'UTC')
    assert [identity for identity, _text in last] == ['late', 'early', 'm3']


def test_when_something_was_told_is_answered_from_the_chat():
    found = Found([memory('lunch', 'Lunch at the noodle place')], NOODLES, events={'lunch': ['2026-10-09']})
    for text in ('when did I first tell you about noodles?', 'when did we first talk about noodles?'):
        assert [identity for identity, _text in lines(asked(text), found, NOW, 'UTC')] == ['m1', 'm2', 'm3']


def test_the_talk_under_way_and_earlier_questions_do_not_count():
    messages = [*NOODLES[:3], message('q', '11-25T10:00', 'when was the last time we had noodles?'),
                message('a', '11-25T10:01', 'noodles? ages ago', 'companion', 'q'), *NOODLES[3:]]
    found = lines(asked('when did we last have noodles?'), Found([], messages), NOW, 'UTC')
    assert [identity for identity, _text in found] == ['m3', 'm2', 'm1']
    assert 'before this talk' in found[0][1] and found[1][1].startswith('- The time before that')


def test_nothing_is_said_when_a_word_never_came_up():
    assert lines(asked('when did we last go skydiving?'), Found([], NOODLES), NOW, 'UTC') == []
    assert lines(asked('when did we first eat noodles on Mars?'), Found([], NOODLES), NOW, 'UTC') == []


def test_a_line_found_by_one_word_names_it():
    messages = [*NOODLES[:3], message('r', '11-02T10:00', 'the river is high')]
    found = lines(asked('when did we first go to the noodle place by the river?'), Found([], messages), NOW, 'UTC')
    assert [identity for identity, _text in found] == ['r'] and '“river” came up in chat' in found[0][1]


def test_a_memory_that_calls_it_the_first_goes_first():
    found = Found([memory('non', 'Our first non-date, a walk', stated_at='2026-10-02T10:00:00+00:00'),
                   memory('date', 'The user had a first date with you last night')], [])
    assert [identity for identity, _text in lines(asked('remember our first date?'), found, NOW, 'UTC')] == ['date']


def test_first_and_last_talk_and_time_in_person():
    found = Found([memory('walk', 'A walk together at the wall on Friday, November 6.', subject='A walk together')],
                  NOODLES, events={'walk': ['2026-11-02', '2026-11-06']})
    assert [item[0] for item in lines(asked('when did we last talk?'), found, NOW, 'UTC')] == ['m3']
    [walk, said] = lines(asked('when did we first meet?'), found, NOW, 'UTC')
    assert walk == ('walk', '- The first time you two were together in person, as far as you know (Monday '
                            '2026-11-02): A walk together'), 'a memory of several days never tells the wrong one'
    assert said[0] == 'm1'


def prompt_after(client, provider, clock, text):
    clock.advance(timedelta(days=1))
    for index in range(1, 25):
        send(client, f'Those pancakes were nice, number {index}', f'client-{index:04d}')
        clock.advance(timedelta(hours=4))
    send(client, text, 'client-0099')
    return provider.requests[-1]['prompt']


def test_the_first_mention_reaches_the_prompt_with_its_label(client, connected, provider, clock):
    send(client, 'My aunt makes pancakes with buckwheat', 'client-0000')
    prompt = prompt_after(client, provider, clock, 'When was the first time I told you about pancakes?')
    assert 'The first time this came up in chat' in prompt and 'pancakes with buckwheat' in prompt


def test_a_deleted_message_never_comes_back(client, connected, provider, clock):
    send(client, 'My aunt makes pancakes with buckwheat', 'client-0000')
    with client.app.state.database.connect() as connection:
        connection.execute("UPDATE messages SET active=0 WHERE text LIKE '%buckwheat%'")
    prompt = prompt_after(client, provider, clock, 'When was the first time I told you about pancakes?')
    assert 'The first time this came up in chat' in prompt and 'buckwheat' not in prompt


def test_an_edited_memory_keeps_the_day_of_its_event(client, connected):
    database = client.app.state.database
    with database.connect() as connection:
        connection.execute('PRAGMA foreign_keys=OFF')
        row = dict(connection.execute('SELECT id, active_timeline_id FROM companions LIMIT 1').fetchone())
        for identity, follows in (('old', None), ('new', 'old')):
            connection.execute(
                'INSERT INTO memories (id, companion_id, timeline_id, layer, subject, value, reality, authority, status, '
                "stated_at, supersedes_id, created_at, updated_at) VALUES (?,?,?,'shared_experience','Walk','A walk',"
                "'real','stated',?,'2026-10-01',?,'2026-10-01','2026-10-01')",
                (identity, row['id'], row['active_timeline_id'], 'superseded' if follows is None else 'active', follows))
        connection.execute(
            'INSERT INTO trips (id, companion_id, timeline_id, start_date, end_date, city_id, city_name, kind, '
            "created_at, memory_id) VALUES ('t',?,?,'2026-09-05','2026-09-06','x','X','getaway','2026-09-01','old')",
            (row['id'], row['active_timeline_id']))
        assert first_last.event_days(connection, [{'id': 'new'}]) == {'new': ['2026-09-05']}
