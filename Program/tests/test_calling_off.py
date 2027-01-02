"""A dinner becomes a lunch, and a plan comes off, when the user says so in chat (companion/life/plan_meals.py,
companion/life/calling_off.py), and the user meets someone for the first time once (companion/life/their_people.py)."""
from datetime import date, timedelta

import pytest
from conftest import send
from test_outings import listing, says
from test_their_people import advance, at, invite, invites, make, meetups, set_step  # noqa: F401

from companion.characters import current
from companion.database import encode
from companion.life import calling_off, moving_plans, their_people

TODAY = date(2026, 12, 30)  # A Wednesday; the family dinner is on Friday the 1st.
PLAN = {'id': 'a', 'activity': 'meet-family', 'local_date': '2027-01-01', 'at_time': '18:30', 'message_id': 'm',
        'place': {'name': "Lestara's place", 'people': [{'id': 'p', 'name': 'Lestara', 'role': 'mother'}]}}


def meal(text, *plans):
    found = moving_plans.read_meal(text, TODAY, {}, list(plans or (PLAN,)))
    return found and (found.meal, found.at, found.day)


@pytest.mark.parametrize('text', [
    'Can we make it lunch instead?', 'can you change it for lunch?', "Could we do lunch at your ma's on friday instead of dinner?",
    'Can you ask your ma if we can change dinner for lunch?', 'we said lunch, remember?', "I'd rather have lunch than dinner",
    "I can't do dinner, can we do lunch?", 'Could we go to your ma for lunch on Friday?', 'Lunch would be better for me',
    "I have a date that evening, can we move it to lunch?", "You said you'd change it to lunch!", 'not dinner, lunch!',
    'Could you tell Lestara we come for lunch?'])
def test_words_that_make_it_a_lunch(text):
    assert meal(text) == ('lunch', None, None)


def test_the_time_and_the_day_are_read_with_the_meal():
    assert meal('Can we make it lunch at 1 instead?') == ('lunch', '13:00', None)
    assert meal("Can we do lunch at your ma's on Saturday instead of dinner?") == ('lunch', None, date(2027, 1, 2))
    assert meal('Can we make it dinner instead?', {**PLAN, 'at_time': '12:30'}) == ('dinner', None, None)


@pytest.mark.parametrize('text', [
    "Did your ma like the lunch you made?", "I'll have soup for lunch instead.", "Don't change it to lunch.",
    'Did you change it to lunch?', 'What did you have for lunch?', "Let's get lunch on Saturday instead", 'Lunch was better than dinner.',
    'My shift moved to lunch.', "You're out on sunday instead of having lunch with her as usual", "Want to get lunch tomorrow?", 'If it rains we could make it lunch.', "See you at your ma's for dinner!"])
def test_words_that_do_not_make_it_a_lunch(text):
    assert meal(text) is None


@pytest.mark.parametrize(('text', 'how'), [
    ("I'm not sure about the 8th", 'unsure'), ("I wasn't sure about the 8th", 'unsure'), ("Not sure I can make it on the 8th", 'unsure'),
    ("I don't know yet if I can come on friday", 'unsure'), ("I can't make it on the 8th, sorry", 'off'), ("sorry, can't do Friday", 'off'),
    ("I won't be able to come Friday", 'off'), ("Let's cancel the dinner at your ma's", 'off'),
    ("I'm not sure what to wear on the 8th", None), ("I can't wait for the 8th!", None), ("My sister can't make it on the 8th", None),
    ("Don't cancel the dinner", None), ("I don't want to cancel friday", None), ("Would you cancel our weekend?", None), ("I'm not sure your ma will like me", None), ("Why can't we do friday?", None),
    ("I can't make it at 6 on friday", None)])
def test_words_that_turn_a_plan_down(text, how):
    assert calling_off.turned_down(moving_plans.plain(text)) == how


@pytest.fixture
def dinner(client, clock, invites):  # noqa: F811
    """The invitation to their family's, and the dinner it booked."""
    make(client)
    set_step(client, 'their_people')
    advance(client, clock)
    clock.advance(timedelta(days=7))
    _trigger, outing = invite(client, clock)
    return outing


def notes(provider):
    return provider.requests[-1]['prompt']


def family(client):
    return [item for item in listing(client)['outings'] if item['activity'] == 'meet-family']


def test_the_family_dinner_becomes_a_lunch(client, provider, clock, dinner):
    says(provider, "Lunch it is. I'll tell ma.")
    send(client, "Can you ask your mom to make it a lunch instead?", 'client-off-01')
    [outing] = family(client)
    assert (outing['id'], outing['local_date']) == (dinner['id'], dinner['local_date'])
    assert (outing['at_time'], outing['until_time'], outing['place']['meal']) == ('12:30', '15:30', 'lunch')
    assert 'You agreed to move it: lunch at' in notes(provider) and 'It is lunch now, not dinner' in notes(provider)
    send(client, 'Great!', 'client-off-02')
    assert 'You two moved it from 18:30' in notes(provider)
    at(clock, outing, '12:45')
    send(client, 'Hi everyone!', 'client-off-03')
    assert 'out together, in person: lunch at' in notes(provider)
    assert 'over lunch at' in their_people.memory_text(outing, 'Mira')['value']


def test_the_companions_own_lunch_it_is_settles_it(client, provider, dinner):
    says(provider, 'Yeah, lunch works. I will tell her.')
    send(client, "thinking lunch with your mom would be nice", 'client-off-04')
    assert family(client)[0]['at_time'] == '12:30'


def test_a_dinner_out_becomes_a_lunch_out(client, provider, dinner):
    send(client, 'Want to get dinner tomorrow?', 'client-off-05')
    send(client, 'Can we do lunch tomorrow instead of dinner?', 'client-off-06')
    found = [item for item in listing(client)['outings'] if item['activity'] != 'meet-family']
    assert len(found) == 1 and family(client)[0]['at_time'] == '18:30'
    assert found[0]['activity'] == 'lunch-out' or 'So it stays' in notes(provider)


def test_not_sure_takes_an_invitation_off_and_yes_puts_it_back(client, provider, clock, dinner):
    day = date.fromisoformat(dinner['local_date'])
    send(client, f"I'm not sure about {day:%A}", 'client-off-07')
    assert (family(client)[0]['state'], family(client)[0]['called_off_how']) == ('cancelled', 'unsure')
    assert 'Not settled: dinner at' in notes(provider) and 'no pressing' in notes(provider)
    send(client, 'How was your day?', 'client-off-08')
    assert 'Do not speak of it as set' in notes(provider) and 'no pressing' not in notes(provider)
    advance(client, clock)
    assert meetups(client)[0]['status'] == 'dropped'
    send(client, f'I can make {day:%A} after all!', 'client-off-09')
    assert family(client)[0]['state'] == 'planned' and 'it is on again' in notes(provider)
    assert [row['status'] for row in meetups(client)] == ['booked']
    with client.app.state.database.connect() as connection:
        found = connection.execute('SELECT COUNT(*) AS n FROM people_impressions').fetchone()
    assert found['n'] == len(dinner['place']['people'])


def test_cannot_make_it_takes_a_plan_off_and_a_new_day_moves_it(client, provider, dinner):
    send(client, "I can't make it to your mom's, sorry", 'client-off-10')
    assert family(client)[0]['state'] == 'cancelled' and '- Off: dinner at' in notes(provider)
    send(client, 'Want to get drinks tomorrow?', 'client-off-11')
    send(client, "I can't do tomorrow, how about Saturday?", 'client-off-12')
    drinks = next(item for item in listing(client)['outings'] if item['activity'] == 'drinks')
    assert drinks['state'] == 'planned'


def test_not_sure_about_a_plan_of_their_own_leaves_it(client, provider, dinner):
    send(client, 'Want to get drinks tomorrow?', 'client-off-13')
    send(client, "I'm not sure about tomorrow", 'client-off-14')
    assert {item['state'] for item in listing(client)['outings']} == {'planned'}


def story_plan(client, clock, dinner):
    """The same evening as a storyline's plan instead of the step's."""
    with client.app.state.database.connect(write=True) as connection:
        place = {key: value for key, value in dinner['place'].items() if key != 'meetup'}
        connection.execute('UPDATE outings SET place=? WHERE id=?', (encode(place), dinner['id']))
        connection.execute("UPDATE people_meetups SET status='planned', outing_id=NULL, people='[]'")
        connection.execute('UPDATE people_impressions SET meetup_id=NULL')


def test_a_first_meeting_is_booked_once(client, clock, dinner):
    with client.app.state.database.connect() as connection:
        companion = current(connection)
        person = dinner['place']['people'][0]['id']
        assert their_people.first_meeting_ahead(connection, companion, person, clock.now())
    story_plan(client, clock, dinner)
    assert invite(client, clock, 'second') == (None, None)
    advance(client, clock)
    [row] = meetups(client)
    assert (row['status'], row['outing_id']) == ('booked', dinner['id'])


def test_a_second_dinner_is_no_first_meeting_once_they_have_met(client, clock, dinner):
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE people_impressions SET met_on='2026-10-01'")
    advance(client, clock)
    assert family(client)[0]['place']['first'] is False
