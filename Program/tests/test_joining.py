"""Asking the companion to come and join the user out in town (companion/life/joining.py): now, or when they are done with
work, and in the Story's scene once they are there."""
from datetime import timedelta

import pytest
from conftest import reconcile, send
from test_coming_over import LATE_SHIFT, visits
from test_story import ok, say
from test_story_plans import script
from test_together import mira, notes, says, where

from companion.characters import current
from companion.life import joining, pacing, waking


@pytest.fixture
def out(client, monkeypatch, clock):
    """Monday 18:00: Mira is at the pits until 22:00, and the user's story is at a place in town."""
    mira(client, monkeypatch, schedule=LATE_SHIFT)
    clock.advance(timedelta(hours=6))
    return go_out(client)


def go_out(client):
    scene = ok(client.get('/api/story'))['scene']
    place = next(item for item in ok(client.get('/api/life/map'))['places'] if item['id'] != scene['place']['id'] and
                 item['kind'] == 'park' and 'work' not in item['pins'])
    return ok(client.put('/api/story/scene', json={'city_id': scene['city']['id'], 'place_id': place['id']}))['scene']['place']


def test_what_asks_them_to_come_here():
    for text in ('come here', "Can't you come here?", 'Come join me here, I miss you', 'want to join me?',
                 'Yes I meant come here after your evening of course.', "meet me at the shrine when you're done",
                 "I'm at the River Shrine, wanna come?", 'could you come when you finish work?', 'get over here',
                 "why don't you come join me"):
        assert joining.asking(text), text
    for text in ('come over', 'come here to my place', 'I love when you come here', 'people come here to pray',
                 'do you come here often?', "don't come here", 'he came here yesterday', 'come home', 'your mom will come here',
                 "I'm here for the pretty ears", 'friday I come here for dinner', 'thank you for coming here', "at this hour you'll be here"):
        assert joining.asking(text) is None, text


def test_asked_after_work_they_join_the_user_when_the_shift_ends(client, out, provider, clock):
    says(provider, "deal. see you there.")
    send(client, 'Come join me here when you finish work?', 'client-join-1')
    [found] = visits(client)
    assert (found['activity'], found['place']['id'], found['at_time'], found['until_time'], found['state']) == (
        'meet-up', out['id'], '22:00', '01:00', 'planned')
    assert f"time together at {out['name']}" in notes(provider)
    clock.advance(timedelta(hours=4, minutes=5))
    assert where(client)['text'] == f"Together at {out['name']}"


def test_here_in_fifteen_puts_them_in_the_scene_on_the_next_line(client, out, provider, clock):
    """Agreed by text, and the narrator played him with nobody there (Dove, 2026-12-23)."""
    says(provider, "ok i'm here in 15")
    send(client, 'Can you come here?', 'client-join-2')
    assert f"The user asked you to come and join them at {out['name']}. You can't: you are at handling the pits until 22:00" in notes(provider)
    [found] = visits(client)
    assert (found['activity'], found['place']['id'], found['at_time'], found['state']) == ('meet-up', out['id'], '18:15', 'planned')
    clock.advance(timedelta(minutes=1))
    script(provider, 'Footsteps on the path.', '"Told you," Mira says.')
    sent = say(client, 'I sit down and wait.', 'story-join-1')
    assert [row['role'] for row in sent['replies']] == ['narrator', 'companion']
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert 'the user was here first and asked Mira to come; Mira has come to join them' in narrator['prompt']
    assert 'The user was here first and asked you to come' in own['messages'][-1]['content']
    story = ok(client.get('/api/story'))
    assert 'Mira joins you.' in [row['text'] for row in story['messages']]
    assert story['companions'][0]['here'] and story['companions'][0]['invite'] is None
    assert where(client)['text'] == f"Together at {out['name']}"
    with client.app.state.database.connect() as connection:  # They left their shift for it.
        assert pacing.block_now(connection, current(connection), clock.now())[0].get('with_user')
    # It is remembered once it is over.
    clock.advance(timedelta(hours=5))
    reconcile(client)
    assert any(f"Mira came to join you at {out['name']} on" in item['value'] for item in client.get('/api/memories').json())


def test_free_they_come_now(client, monkeypatch, provider, clock):
    mira(client, monkeypatch)
    clock.advance(timedelta(hours=6))
    out = go_out(client)
    says(provider)
    send(client, 'I am out here all alone. Come join me?', 'client-join-3')
    [found] = visits(client)
    assert (found['place']['id'], found['state']) == (out['id'], 'now')
    assert f"Right now you are out with the user, in person: time together at {out['name']}" in notes(provider)


def test_a_place_named_needs_no_story(client, monkeypatch, provider, clock):
    mira(client, monkeypatch)
    clock.advance(timedelta(hours=6))
    place = next(item for item in ok(client.get('/api/life/map'))['places'] if item['kind'] == 'park')
    says(provider)
    send(client, f"I'm at {place['name']}. Want to come join me?", 'client-join-4')
    assert [(found['place']['id'], found['state']) for found in visits(client)] == [(place['id'], 'now')]


def test_come_over_and_to_your_place_are_still_the_users_home(client, out, provider):
    says(provider, "i'm on my way to your place")
    send(client, 'miss you', 'client-join-5')
    assert [found['activity'] for found in visits(client)] == ['visit-yours']


def test_a_story_gone_quiet_is_not_where_the_user_is(client, out, provider, clock):
    clock.advance(timedelta(hours=3, minutes=30))
    says(provider, "on my way")
    send(client, 'come here?', 'client-join-6')
    assert [found['activity'] for found in visits(client)] == ['visit-yours']


def test_a_day_of_its_own_is_a_plan(client, out, provider):
    says(provider)
    send(client, 'Want to join me here for a walk on Saturday?', 'client-join-7')
    assert [found['local_date'] for found in visits(client) if found['activity'] == 'meet-up'] == []


def test_nobody_is_invited_while_they_sleep(client, out, monkeypatch, clock):
    """Out at the end of a late shift, then asleep: no invitation on the map or in the Story, which says so."""
    clock.advance(timedelta(hours=10))
    with client.app.state.database.connect(write=True) as connection:
        companion = current(connection)
        monkeypatch.setattr(waking, 'asleep', lambda *_: '2027-01-01T00:00:00Z')
        assert waking.sound_asleep(connection, companion, clock.now())
        assert joining.invite(connection, companion, clock.now()) is None
        waking.wake(connection, companion, clock.now(), '2027-01-01T00:00:00Z', 'texts')
        assert not waking.sound_asleep(connection, companion, clock.now())
        assert joining.invite(connection, companion, clock.now())
    clock.advance(timedelta(hours=1))
    mira_now = ok(client.get('/api/story'))['companions'][0]
    assert mira_now['asleep'] is True and mira_now['invite'] is None


def test_the_map_and_the_story_offer_the_invitation(client, out, provider):
    pin = next(item for item in ok(client.get('/api/life/map'))['places'] if item['id'] == out['id'])
    assert pin['invite'] is True and pin['working'] is True
    assert ok(client.get('/api/story'))['companions'][0]['invite'] == {'place': out['name'], 'home': False, 'working': True}
    says(provider, 'yes.')
    send(client, f"I'm at {out['name']}. Want to come join me when you're done with work?", 'client-join-8')
    assert [(found['activity'], found['at_time']) for found in visits(client)] == [('meet-up', '22:00')]
