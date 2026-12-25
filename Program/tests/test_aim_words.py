"""What they're working toward, in chat (companion/life/aim_words.py): the one line the companion reads about their
aim, in the wording that passed the A/B, and the first text when a stage is reached."""
import re
from datetime import date, timedelta

import pytest
from conftest import Chunk, reconcile, send, set_life
from test_aims import TODAY, chapter, connect, give, happen, logged, make, shown, stage_today, walk_to

from companion.characters import require_current
from companion.life import aim_words, aims, hobbies, openers

HEADING = ('## What you are working toward (fictional, yours: one long aim that takes months or years. It comes up '
           'when the talk touches it, the way anyone mentions what they want, and stays out of it otherwise. Keep to '
           'how far along you are, say so only when asked, and never invent a step that is not listed)')
AIM = 'being the one trusted with the big jobs at work'


@pytest.fixture
def nell(client, monkeypatch):
    return make(client, monkeypatch, 'Nell is a registered nurse in Baltimore.')


def lines(client, clock):
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        return [text for _key, text in aim_words.context_lines(connection, companion['active_timeline_id'],
                                                                clock.now(), 'UTC')]


def due(client, clock):
    with connect(client, write=False) as connection:
        return aim_words.news_due(connection, require_current(connection), clock.now())


def test_the_wording_says_a_step_to_them_and_when_in_words_not_dates():
    assert aim_words.to_them('was promoted at work') == 'were promoted at work'
    assert aim_words.to_them('a place of their own') == 'a place of your own'
    assert aim_words.to_them('started buying a place with you') == 'started buying a place with the user'
    assert aim_words.as_mine('put by half of the money for a place of their own') == \
        'put by half of the money for a place of my own'
    today = date(2026, 10, 5)
    assert [aim_words.when(today - timedelta(days=gap), today) for gap in (0, 1, 3, 13, 14, 40, 100, 300)] == \
        ['today', 'yesterday', '3 days ago', '13 days ago', 'last month', 'in August', 'in June', 'in December 2025']
    assert aim_words.when(date(2026, 10, 1), date(2026, 10, 20)) == 'earlier this month'
    assert aim_words.month(date(2026, 10, 1), date(2026, 10, 20), 'this month') == 'this month'
    assert aim_words.month(date(2025, 11, 20), date(2026, 2, 3)) == 'in November'


def test_every_aim_in_the_bank_reads_right_when_said_to_them():
    """In the bank "they" and "them" only ever mean the companion, so the chat can say "you"."""
    said = {entry['id']: aim_words.to_them(entry['text']) for entry in aims.entries()}
    assert said['trusted-with-the-big-jobs'] == 'being the one trusted with the big jobs at work'
    assert said['better-job'] == 'a better job than the one you have'
    assert said['joints-without-nails'] == 'joints clean enough to need no nails'
    assert said['own-accounts'] == 'understanding your own accounts with nobody there to explain'
    assert not [text for text in said.values() if re.search(r"\b(?:their|theirs|they|them|themselves)\b", text)]


def test_the_aim_has_a_section_of_its_own_just_before_the_people_in_their_life(client, nell, provider, clock):
    reconcile(client)
    give(client, 'trusted-with-the-big-jobs', day=date(2026, 3, 9))
    provider.replies.append([Chunk('Hey!'), Chunk('', 'stop')])
    send(client, 'How was your week?', 'client-aim-1')
    prompt = provider.requests[-1]['prompt']
    line = f'- {AIM.capitalize()}. You set your mind on it in March and you are just beginning. You are not there yet.'
    assert f'{HEADING}\n{line}\n\n## People in your life' in prompt
    assert prompt.count('## What you are working toward') == 1
    # Headings only: how they come across can use the word itself ("That's the ambition.").
    assert not [line for line in prompt.splitlines() if line.startswith('#') and 'ambition' in line]
    # Off: nobody is working toward anything, and the chat says nothing of it.
    set_life(client, aims_realism=0)
    provider.replies.append([Chunk('Hey!'), Chunk('', 'stop')])
    send(client, 'And today?', 'client-aim-2')
    assert '## What you are working toward' not in provider.requests[-1]['prompt']


def test_the_line_keeps_to_how_far_along_they_are_and_what_last_moved_it(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    opening = f'- {AIM.capitalize()}. You set your mind on it this month and you are'
    assert lines(client, clock) == [f'{opening} just beginning. You are not there yet.']
    happen(client, 'project', TODAY + timedelta(days=1), 'wrapped up the rota; it went well')
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert lines(client, clock) == [f'{opening} just beginning: today you wrapped up the rota, and it went well. You '
                                    'are not there yet.']
    start = clock.now().date()
    stage_today(client, clock, aim, start)
    assert shown(client)['aim']['stage'] == 1
    assert lines(client, clock) == [f'{opening} gaining ground: today you wrapped up ward audit 0, and it went well. '
                                    'You are not there yet.']
    # A bad turn that held it up is said as one, with nothing made of it.
    with connect(client) as connection:
        held = (clock.now().date() + timedelta(days=30)).isoformat()
        connection.execute('UPDATE aims SET hold_until=? WHERE id=?', (held, aim['id']))
        connection.execute("INSERT INTO aim_log (id, timeline_id, aim_id, local_date, kind, text, stage, details, "
                           "created_at) VALUES ('setback-1', ?, ?, ?, 'setback', ?, 1, '{}', ?)",
                           (aim['timeline_id'], aim['id'], (clock.now().date() + timedelta(days=2)).isoformat(),
                            'wrapped up the winter rota, and it was a rough one', '2026-10-30T00:00:00Z'))
    clock.advance(timedelta(days=5))
    assert lines(client, clock) == [f'{opening} gaining ground. It was set back 3 days ago: you wrapped up the winter '
                                    'rota, and it was a rough one. You are not there yet.']


def test_an_aim_they_achieved_stays_in_the_chat_for_a_month_as_done(client, nell, clock):
    reconcile(client)
    give(client, 'promotion', day=date(2025, 3, 9), stage=3)
    happen(client, 'promotion', TODAY + timedelta(days=1), 'promoted at work, with a raise of about 10%')
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert shown(client)['aim'] is None
    done = '- A promotion at work. You set your mind on it in March 2025 and you got there: {when} you were promoted ' \
           'at work.'
    assert lines(client, clock) == [done.format(when='today')]
    clock.advance(timedelta(days=aim_words.KEPT_DAYS))
    assert lines(client, clock) == [done.format(when='last month')]
    clock.advance(timedelta(days=1))
    assert lines(client, clock) == []


def test_a_stage_reached_today_is_a_first_text_that_says_what_happened(client, nell, clock):
    reconcile(client)
    give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    happen(client, 'project', TODAY + timedelta(days=1), 'wrapped up the rota; it went well')
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert due(client, clock) == []  # A step that reaches no stage is not news.
    start = clock.now().date()
    stage_today(client, clock, give(client, 'trusted-with-the-big-jobs', day=start, months=[30, 30]), start)
    [trigger] = due(client, clock)
    [stage] = logged(client, 'stage')
    assert trigger.key == f"aim:{stage['id']}" and trigger.kind == 'aim_news'
    assert trigger.reason == (
        f'Something moved today in what you are working toward ({AIM}): you wrapped up ward audit 0, and it went '
        'well. That puts you properly under way, not there yet. Tell the user what happened in your own words, the '
        'way you would tell someone close, without summing up how far along you are.')
    assert trigger.template == f'Today I wrapped up ward audit 0, and it went well. One step closer to {AIM}.'
    with connect(client, write=False) as connection:
        found = openers.candidates(connection, require_current(connection), clock.now())
    assert trigger.key in [item.key for item in found]
    # News for a day: yesterday's still goes out, the day after it has passed. Never in the night, never with it Off.
    clock.advance(timedelta(days=1))
    assert 'Something moved yesterday in' in due(client, clock)[0].reason
    assert due(client, clock)[0].template.startswith('Yesterday I wrapped up')
    clock.advance(timedelta(days=1))
    assert due(client, clock) == []
    clock.advance(timedelta(days=-2, hours=23 - clock.now().hour))
    assert due(client, clock) == []
    clock.advance(timedelta(hours=-10))
    set_life(client, aims_realism=0)
    assert due(client, clock) == []


def test_achieving_it_is_a_first_text_and_a_life_chapter_that_moved_it_is_told_as_its_own_news(client, nell, clock):
    reconcile(client)
    give(client, 'promotion', stage=3)
    happen(client, 'promotion', TODAY + timedelta(days=1), 'promoted at work, with a raise of about 10%')
    walk_to(client, clock, TODAY + timedelta(days=1))
    [trigger] = due(client, clock)
    assert trigger.reason == (
        'You got there today: what you have been working toward (a promotion at work) is done. What did it: you were '
        'promoted at work. Tell the user what happened in your own words, the way you would tell someone close. Do '
        'not add to what happened.')
    assert trigger.template == 'I did it. Today I was promoted at work.'
    # Going back to school is told as the chapter it is (openers.chapter_news), not a second time as a stage.
    day = TODAY + timedelta(days=30)
    give(client, 'qualification', day=TODAY + timedelta(days=2))
    chapter(client, 'school', day, 'Nell went back to school for night classes in bookkeeping',
            {'stage': 'enrolled', 'next_on': '2026-12-01', 'course': 'night classes in bookkeeping'})
    walk_to(client, clock, day)
    assert shown(client)['aim']['stage'] == 1 and due(client, clock) == []


def test_a_pastime_milestone_that_reaches_a_stage_is_told_once(client, nell, clock, monkeypatch):
    reconcile(client)
    aim = give(client, 'in-front-of-people')
    with connect(client) as connection:
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        for index in range(aim['per_stage']):
            hobbies.log(connection, cello, TODAY + timedelta(days=1 + index), 'milestone', clock.now(),
                        text=f'played piece {index} all the way through')
    walk_to(client, clock, TODAY + timedelta(days=aim['per_stage']))
    monkeypatch.setattr(hobbies, 'NEWS', True)
    monkeypatch.setattr(hobbies, 'NEWS_SHARE', 1.0)
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        [news] = hobbies.news_due(connection, companion, clock.now())
        found = openers.candidates(connection, companion, clock.now())
    [trigger] = due(client, clock)
    assert trigger.key == news.key and trigger.key.startswith('hobby-news:')
    assert 'in what you are working toward (playing the cello in front of people): you played piece' in trigger.reason
    keys = [item.key for item in found]
    assert keys.count(trigger.key) == 2 and found[keys.index(trigger.key)].kind == 'aim_news'
