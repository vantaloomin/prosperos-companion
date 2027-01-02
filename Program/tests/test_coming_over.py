"""The companion coming to the user's place as agreed in the chat (companion/life/coming_over.py): what they say, a yes
to their offer, and after their shift."""
from datetime import date, timedelta

import pytest
from conftest import send
from test_another_way import again
from test_together import mira, notes, says, where

from companion.characters import current
from companion.life import calls, coming_over, outings, pacing, together

LATE_SHIFT = [{'key': 'work', 'label': 'Handling the pits', 'kind': 'work', 'start': '15:00', 'end': '22:00',
               'days': [0, 1, 2, 3, 4]},
              {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '01:30', 'end': '09:30'}]


@pytest.fixture
def nearby(client, monkeypatch, clock):
    mira(client, monkeypatch, schedule=LATE_SHIFT)
    clock.advance(timedelta(hours=6))  # Monday 18:00, at the pits until 22:00.


def visits(client):
    return client.get('/api/life/outings').json()['outings']


def test_what_says_they_are_coming_over():
    for text in ("i'm on my way to you", "i'll come over after the last bout", "give me twenty and i'm coming over",
                 'heading over now', "can't wait. i'll be right over", "i'll be at your door by 11",
                 "I'm coming over, want anything?", "after that i'm on my way to you"):
        assert coming_over.coming(text, False), text
    for text in ('on my way', "omw, don't lock the door", "I'll be there in twenty.", 'coming!', 'no, i am coming.',
                 'leaving now. keep the couch warm'):
        assert coming_over.coming(text, True) and not coming_over.coming(text, False), text


def test_talk_of_visits_moves_nobody():
    for text in ('I like coming over', "maybe i'll come over", "when i'm coming over i bring pears",
                 "i'll be over here, flexing", "i'm on my way home", "one of these days i'll come over",
                 "if you want i'll come over", "i'm not coming over tonight", 'should i come over?',
                 "i'm coming over there to fight you", "i'll be there for you", "boring errand but it's on my way.",
                 "you're lucky i like this shift, or i'd be on my way over to defend my title",
                 'he said "i\'m on my way to you" and never came'):
        assert coming_over.coming(text, True) is None, text


def test_on_my_way_from_work_moves_them(client, nearby, provider, clock):
    """Agreed in the chat, and still "in the pits" (Dove, 2026-12-23)."""
    says(provider, "the boys can close without me. i'm on my way to you.")
    send(client, "I miss you, can't you come here?", 'client-coming-1')
    [visit] = visits(client)
    assert (visit['activity'], visit['at_time'], visit['until_time'], visit['state']) == (
        'visit-yours', '18:00', '21:00', 'now')
    assert where(client)['text'] == 'At your place'
    assert (client.get('/api/chats').json()['chats'][0]['status'].get('away') or {}).get('glyph') != 'briefcase'
    says(provider)
    send(client, 'you came!', 'client-coming-2')
    assert "Right now you are over at the user's place" in notes(provider)
    assert 'Right now you are: Handling the pits' not in notes(provider)
    with client.app.state.database.connect() as connection:
        companion = current(connection)
        assert pacing.block_now(connection, companion, clock.now())[0].get('with_user')
        later = pacing.block_now(connection, companion, clock.now() + timedelta(hours=3, minutes=30))
        assert later[0]['kind'] == 'work' and not later[0].get('with_user')


def test_talk_of_coming_over_leaves_them_at_work(client, nearby, provider):
    says(provider, 'i like it too. your couch beats the office.')
    send(client, 'I like when you come over', 'client-coming-3')
    says(provider, "i'm coming over with venison energy and zero shame")
    send(client, 'how will you eat all those noodles', 'client-coming-4')
    assert visits(client) == [] and where(client)['state'] == 'apart'


def test_asked_over_after_the_shift_is_a_visit_when_it_ends(client, nearby, provider, clock):
    says(provider, "deal. i'll come over right after.")
    send(client, "Come over when you're done?", 'client-coming-5')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time'], visit['until_time'], visit['state']) == (
        '2026-10-05', '22:00', '01:00', 'planned')
    assert "You can't" not in notes(provider)
    clock.advance(timedelta(hours=4, minutes=5))
    assert where(client)['text'] == 'At your place'


def test_tonight_with_a_shift_on_is_after_it_and_not_another_day(client, nearby, provider):
    says(provider)
    send(client, 'wanna come over tonight?', 'client-coming-6')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time']) == ('2026-10-05', '22:00')


def test_a_no_for_now_and_their_own_yes_for_later(client, nearby, provider):
    says(provider, "can't leave the floor yet, but i'll come by after close.")
    send(client, 'can you come over?', 'client-coming-7')
    assert "You can't: you are at handling the pits until 22:00" in notes(provider)
    [visit] = visits(client)
    assert (visit['at_time'], visit['state']) == ('22:00', 'planned')
    says(provider, "i'll come over after close, like i said.")
    send(client, 'good', 'client-coming-8')
    assert len(visits(client)) == 1


def test_a_yes_to_their_offer_books_it(client, nearby, provider):
    says(provider, 'long night. want me to come over after close?')
    send(client, 'I am so tired', 'client-coming-9')
    assert visits(client) == []
    says(provider, 'good.')
    send(client, 'Yes please', 'client-coming-10')
    assert [visit['at_time'] for visit in visits(client)] == ['22:00']


def test_a_no_to_their_offer_books_nothing(client, nearby, provider):
    says(provider, 'want me to come over after close?')
    send(client, 'I am so tired', 'client-coming-11')
    says(provider, 'sleep then.')
    send(client, 'Ok but not tonight, another time', 'client-coming-12')
    assert visits(client) == []


def test_tomorrow_after_close_is_tomorrow(client, nearby, provider):
    says(provider, "so: tomorrow, after close. i'll be on your street closer to midnight than eleven.")
    send(client, 'when are you coming over again?', 'client-coming-13')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time']) == ('2026-10-07', '00:00')  # Midnight, as they said.


def test_a_day_named_earlier_in_the_message_counts(client, nearby, provider):
    says(provider, "light day tomorrow, that's the deal.\n\nan errand, then the pits at three. after that i'm on my "
                   'way to you')
    send(client, 'there is cheese here anyway', 'client-coming-14')
    assert [visit['local_date'] for visit in visits(client)] == ['2026-10-06']


def test_in_twenty_minutes_they_are_on_the_way_first(client, nearby, provider, clock):
    says(provider, 'closing the book. be there in twenty.')
    send(client, "I'm waiting for you", 'client-coming-15')
    assert where(client)['state'] == 'apart' and visits(client)[0]['at_time'] == '18:20'
    clock.advance(timedelta(minutes=21))
    assert where(client)['text'] == 'At your place'


def test_another_reply_takes_the_visit_back(client, nearby, provider):
    says(provider, "i'm on my way to you.")
    sent = send(client, 'miss you', 'client-coming-16')
    assert len(visits(client)) == 1
    says(provider, 'miss you too. working till ten.')
    again(client, sent['message']['id'])
    assert visits(client) == [] and where(client)['state'] == 'apart'


def test_a_late_visit_runs_past_midnight_to_bedtime(client, nearby, provider, clock):
    """Off at 23:00 used to leave them one hour together (Vanta, 2026-12-23)."""
    clock.advance(timedelta(hours=5))  # Monday 23:00, off since 22:00.
    says(provider, 'on my way.')
    send(client, 'come over?', 'client-coming-20')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time'], visit['until_time'], visit['state']) == (
        '2026-10-05', '23:00', '01:30', 'now')
    clock.advance(timedelta(hours=1, minutes=30))  # Tuesday 00:30.
    assert where(client)['text'] == 'At your place'
    says(provider)
    send(client, 'still here?', 'client-coming-21')
    assert "at the user's place" in notes(provider) and 'until about 01:30' in notes(provider)
    clock.advance(timedelta(hours=1, minutes=1))
    assert where(client)['state'] == 'apart' and visits(client)[0]['state'] == 'done'


def test_staying_longer_goes_past_midnight_until_bedtime(client, nearby, clock, provider):
    clock.advance(timedelta(hours=4))  # 22:00, until 01:00.
    says(provider)
    send(client, 'come over?', 'client-coming-22')
    [visit] = visits(client)
    assert visit['until_time'] == '01:00' and not visit['longer_ok']  # Bed at 01:30.
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE outings SET until_time='23:30' WHERE id=?", (visit['id'],))
    assert visits(client)[0]['longer_ok']
    client.post(f"/api/life/outings/{visit['id']}/longer").raise_for_status()
    [visit] = visits(client)
    assert (visit['until_time'], visit['state'], visit['longer_ok']) == ('00:30', 'now', True)
    client.post(f"/api/life/outings/{visit['id']}/longer").raise_for_status()
    [visit] = visits(client)
    assert (visit['until_time'], visit['longer_ok']) == ('01:30', False)  # Bedtime.
    clock.advance(timedelta(hours=2, minutes=10))  # 00:10
    assert where(client)['text'] == 'At your place'


def test_only_visits_at_home_pass_midnight():
    late = {'local_date': '2026-10-05', 'at_time': '23:00', 'until_time': '01:30', 'ended_at': None}
    start, end = outings.window({**late, 'activity': 'visit-yours'}, 'UTC')
    assert end - start == timedelta(hours=2, minutes=30)
    assert outings.longer_end({**late, 'activity': 'drinks', 'until_time': '23:30'}) is None


def test_a_visit_planned_late_ends_at_bedtime(client, nearby):
    with client.app.state.database.connect() as connection:
        companion = current(connection)
    assert together.planned_until(companion, date(2026, 10, 10), '19:00', 'visit-yours') == '22:00'
    assert together.planned_until(companion, date(2026, 10, 10), '23:15', 'visit-yours') == '01:30'


def test_a_call_still_ends_by_midnight(client, nearby, clock):
    clock.advance(timedelta(hours=5, minutes=30))  # 23:30.
    with client.app.state.database.connect() as connection:
        assert calls.until_at(current(connection), clock.now(), 1.0).strftime('%H:%M') == '23:59'


NO_TONIGHT = ("oh. lune, you know what you just said, right? your house.\n\nthat's not a small thing\n\nbut no, not "
              "tonight. it's half past midnight, i just got home, and me clomping in at one in the morning would have "
              "minie barking. i'm not starting the year by wrecking your sleep")


def test_what_says_no():
    for text in (NO_TONIGHT, 'Not tonight.', 'nah, not now, i smell like the ring', 'no, luna, not tonight', 'rain check.',
                 "i can't come over tonight", "sorry, i can't make it", "i'll stay home, go sleep", 'another night, promise',
                 "I'm not coming over.", "tempting, but i should stay in", 'not tonight, love'):
        assert coming_over.declines(text), text
    for text in ('not tonight?', "i'm not arguing with you, not tonight", "i'm not coming empty-handed", 'on my way',
                 "i'm staying in your bed till noon", "i can't come over without bread, give me ten", "no way, yes!",
                 '"not tonight," he used to say', 'not now that you have soup', "i'll pass you the salt",
                 "i can't believe you asked. coming"):
        assert not coming_over.declines(text), text


def test_an_offer_left_to_them_settles_nothing_until_they_take_it(client, nearby, provider, clock):
    """He said no, and was "at your place until 01:31" all the same, just past midnight on New Year (Dove, 2027-01-01)."""
    clock.instant = clock.now().replace(month=12, day=31, hour=23) + timedelta(hours=1, minutes=16)
    offer = ('I\'m going to shower and bed. If you feel too lonely you can just come over for the night, you got the key for '
             "that reason, and join us and we'll go to your ma from my place.")
    says(provider, NO_TONIGHT)
    send(client, offer, 'client-coming-no-1')
    assert visits(client) == [] and where(client)['state'] == 'apart'
    assert "over at the user's place" not in notes(provider)
    says(provider, 'okay. on my way.')
    send(client, 'You can always come over, you know', 'client-coming-no-2')
    assert [visit['state'] for visit in visits(client)] == ['now']


def test_their_no_takes_back_the_visit(client, nearby, provider, clock):
    clock.advance(timedelta(hours=5))  # 23:00, home.
    says(provider, 'yeah? the door is mine tonight, huh')
    user = send(client, 'come over?', 'client-coming-no-3')['message']
    assert where(client)['state'] == 'together'
    first = client.get('/api/conversation').json()['messages'][-1]
    clock.advance(timedelta(minutes=1))
    says(provider, NO_TONIGHT)
    again(client, user['id'])
    assert visits(client) == [] and where(client)['state'] == 'apart'  # Not on Today as called off, either.
    # Paging back to the version that had them there has them there.
    client.post(f"/api/conversation/replies/{first['id']}/choose", json={}).raise_for_status()
    assert where(client)['state'] == 'together'


def test_a_no_for_now_can_still_be_a_yes_for_tomorrow(client, nearby, provider, clock):
    clock.advance(timedelta(hours=5))
    says(provider, "not tonight, i'm dead on my feet. tomorrow i'll come over after close.")
    send(client, 'come over?', 'client-coming-no-4')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time'], visit['state']) == ('2026-10-06', '22:00', 'planned')


LATE_NIGHT = [{'key': 'fight', 'label': 'Fight night', 'kind': 'work', 'start': '16:00', 'end': '00:30', 'days': [5, 6]},
              {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '01:30', 'end': '09:30'}]


@pytest.mark.parametrize('reply', [
    # Three of his versions of one reply, at 00:16 on New Year's Day (Dove, 2027-01-01). The first had him at her place
    # at once, the last "after his shift" on Saturday night.
    "but no, not tonight. i'm not starting the year by wrecking your sleep\n\nhere's the better version — i'll be there "
    "early, before the girls' breakfast even, with bread under my arm.",
    "But no, not tonight.\n\nHere's what I'll do instead — I'll be at your gate before the girls are even up, bread under "
    'my arm.',
    "tonight i'd be arriving at one in the morning, loud.\n\nso here's tomorrow instead. i'll be at your gate before the "
    'girls are even up, bread under one arm'])
def test_early_said_past_midnight_is_this_morning(client, monkeypatch, provider, clock, reply):
    mira(client, monkeypatch, schedule=LATE_NIGHT)
    clock.instant = clock.now().replace(year=2027, month=1, day=1, hour=0, minute=16)
    says(provider, reply)
    send(client, 'If you feel too lonely you can just come over for the night', 'client-coming-early')
    [visit] = visits(client)
    assert (visit['local_date'], visit['at_time'], visit['state']) == ('2027-01-01', '09:30', 'planned')
    assert where(client)['state'] == 'apart'


def test_what_says_a_morning():
    for text in ("i'll be there early", "i'll come over before you're up", "i'll be at your gate first thing",
                 "i'll come over tomorrow morning", "i'll come over in the morning", "i'll be at your door for breakfast"):
        assert coming_over.MORNING.search(text), text
    for text in ("i'll come over early tonight", "i'd be there at one in the morning", "i'll come over after work",
                 "good morning! i'm coming over", "i'll come over, 2 in the morning be damned"):
        assert not coming_over.MORNING.search(text), text


def test_a_no_with_no_time_books_nothing(client, nearby, provider, clock):
    clock.advance(timedelta(hours=5))
    says(provider, "not tonight, love. i'll come over, promise.")
    send(client, 'come over?', 'client-coming-no-5')
    assert visits(client) == []
