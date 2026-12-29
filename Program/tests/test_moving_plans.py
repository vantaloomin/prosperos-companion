"""A plan with the user moves to another day or time when they say so in chat (companion/life/moving_plans.py)."""
from datetime import date

import pytest
from conftest import send
from test_outings import agenda_entry, listing, mira, reconcile, says  # noqa: F401

from companion.life import moving_plans

TODAY = date(2026, 10, 5)  # A Monday; the plan is on Tuesday.
TUESDAY, FRIDAY = date(2026, 10, 6), date(2026, 10, 9)


def read(text, *planned):
    found = moving_plans.read(text, TODAY, {}, set(planned or (TUESDAY,)))
    return found and (found.day, found.at)


@pytest.mark.parametrize('text', [
    'We said not tomorrow but friday, remember? Same hour, just a few days later.',
    'we said friday, remember?', "We said it's to be changed for friday instead", 'Can we move it to Friday?',
    'can we do friday instead', 'Friday instead?', "Let's push our date to Friday", "It's friday, not tomorrow!",
    "I can't do tomorrow, how about Friday?", "Tomorrow doesn't work for me, can we go Friday?",
    'Could we go stargazing on Friday instead of tomorrow?', "Why don't we make it Friday?",
    "I changed my mind, let's do friday instead", 'What if we moved it to Friday?', "Friday's better for me",
    "I've got work tomorrow, can we do Friday instead?"])
def test_words_that_move_a_plan(text):
    assert read(text) == (FRIDAY, None)


def test_the_new_time_is_read_with_it():
    assert read('Can we move it from Tuesday at 6 to Friday at 8?') == (FRIDAY, '20:00')
    assert read('Friday instead? At 8pm?') == (FRIDAY, '20:00')
    assert read('Can we make it 8 instead?') == (None, '20:00')
    assert read('Can we push it to 9pm?') == (None, '21:00')
    assert read('Can we do the day after tomorrow instead?') == (date(2026, 10, 7), None)


@pytest.mark.parametrize('text', [
    'My boss moved the meeting to Friday.', "I'm working Friday.", "I'll go to the gym Friday instead.",
    "Don't move it to Friday.", 'If it rains we could move it to Friday.', 'What are you doing Friday?',
    'See you tomorrow!', 'Not tomorrow but soon.', 'They changed my shift to Friday.', 'Did we move it to Friday?',
    'Want to get dinner Friday?', "I can't wait for tomorrow!", 'I can make it at 8!'])
def test_words_that_do_not(text):
    assert read(text) is None


def test_the_plan_moves_before_the_reply_and_stays_moved(client, mira, provider):  # noqa: F811
    send(client, 'Want to get dinner tomorrow?', 'client-move-01')
    [before] = listing(client)['outings']
    assert before['local_date'] == '2026-10-06'
    reconcile(client)
    says(provider, "You're right. Friday it is.")
    send(client, 'We said not tomorrow but friday, remember? Same hour, just a few days later.', 'client-move-02')
    [outing] = listing(client)['outings']
    assert (outing['id'], outing['local_date'], outing['at_time']) == (before['id'], '2026-10-09', before['at_time'])
    assert outing['place']['name'] == before['place']['name']
    notes = provider.requests[-1]['prompt']
    assert 'You agreed to move it' in notes and 'is now Friday October 9 at 19:00, not Tuesday October 6' in notes
    send(client, 'Great!', 'client-move-03')
    notes = provider.requests[-1]['prompt']
    assert 'You agreed to move it' not in notes and 'You two moved it from Tuesday October 6' in notes
    reconcile(client)
    assert agenda_entry(client, 'evening@2026-10-09')[0]['with_user']
    assert not (agenda_entry(client, 'evening@2026-10-06')[0] or {}).get('with_user')
    send(client, 'We said friday, right?', 'client-move-04')  # Already there: nothing moves or is booked again.
    assert [item['local_date'] for item in listing(client)['outings']] == ['2026-10-09']


def test_a_day_they_cannot_make_is_told(client, mira, provider):  # noqa: F811
    send(client, 'Want to get dinner tomorrow?', 'client-move-05')
    send(client, 'Want to get drinks Friday?', 'client-move-06')
    send(client, 'Can we move dinner to Friday?', 'client-move-07')
    assert len(listing(client)['outings']) == 2
    found = {item['activity']: item for item in listing(client)['outings']}
    assert (found['dinner']['local_date'], found['dinner']['asked_date']) == ('2026-10-10', '2026-10-09')
    assert found['drinks']['local_date'] == '2026-10-09'
    assert "They asked for Friday October 9, but you can't make that day" in provider.requests[-1]['prompt']
    # Another time that day the companion is at work: it stays, and the reply says so.
    send(client, 'Can we move drinks to 2pm?', 'client-move-08')
    assert len(listing(client)['outings']) == 2
    found = {item['activity']: item for item in listing(client)['outings']}
    assert (found['drinks']['local_date'], found['drinks']['at_time']) == ('2026-10-09', '20:00')
    assert 'So it stays Friday October 9 at 20:00' in provider.requests[-1]['prompt']


def test_only_the_plan_spoken_of_moves(client, mira, provider):  # noqa: F811
    send(client, 'Want to get dinner tomorrow?', 'client-move-09')
    send(client, 'Want to get coffee with me Saturday?', 'client-move-10')
    send(client, 'Can we do coffee on Sunday instead?', 'client-move-11')
    assert len(listing(client)['outings']) == 2
    found = {item['activity']: item['local_date'] for item in listing(client)['outings']}
    assert found == {'dinner': '2026-10-06', 'coffee': '2026-10-11'}
    # Something else asked for is a plan of its own.
    send(client, "Let's go for a walk Thursday instead", 'client-move-12')
    found = {item['activity']: item['local_date'] for item in listing(client)['outings']}
    assert found['dinner'] == '2026-10-06' and 'walk' in found


def test_a_yes_to_their_offer_and_a_day_they_confirm_move_it_too(client, mira, provider):  # noqa: F811
    says(provider, 'Looks like rain tomorrow. How about Thursday instead?')
    send(client, 'Want to get dinner tomorrow?', 'client-move-13')
    send(client, 'Sure, sounds good', 'client-move-14')
    assert [item['local_date'] for item in listing(client)['outings']] == ['2026-10-08']
    # Words no rule reads as a move, and the companion's own answer settles it.
    says(provider, 'Friday it is, then.')
    send(client, 'hmm thinking friday for dinner', 'client-move-15')
    assert [item['local_date'] for item in listing(client)['outings']] == ['2026-10-09']
