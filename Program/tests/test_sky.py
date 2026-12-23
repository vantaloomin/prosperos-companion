"""One sky over the two of them: the chat, the moments, the scene and the weather at the chat's edges agree."""
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import send, set_life

from companion import story
from companion.characters import current
from companion.database import decode, encode
from companion.life import agenda, body, composer, out_moments, outings, sky, together
from companion.providers.chat import Chunk
from companion.world import catalog, skies

DAY = [{'key': 'day', 'label': 'A free day', 'kind': 'leisure', 'start': '07:00', 'end': '23:00'},
       {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '23:00', 'end': '07:00'}]
LOOKED_UP = {'high_f': 71, 'low_f': 60, 'rain': False, 'sky': 'clear', 'note': 'Sunny',
             'observed': {'source': 'Weather', 'tool': 'now', 'retrieved_at': '2026-10-05T12:00:00.000000Z'}}


@pytest.fixture
def mira(client, monkeypatch, provider):
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    for name in ('QUIET_SHARE', 'PLAN_SHARE', 'THREAD_SHARE'):
        monkeypatch.setattr(composer, name, 0)
    made = client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC', 'schedule': DAY,
                                               'home_city': 'Baltimore'})
    assert made.status_code == 200, made.text
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    set_life(client, automatic_events=True, phrase_with_model=False)
    return made.json()


def at_dinner(client, provider, clock):
    provider.replies.append([Chunk('Yes!'), Chunk('', 'stop')])
    send(client, 'Dinner tonight?', 'asking-out')
    clock.advance(timedelta(hours=7, minutes=2))


def record(client, weather):
    """Today's weather on every slot of the companion's day, as a lookup leaves it."""
    client.post('/api/life/reconcile', json={'mode': 'return'})
    database = client.app.state.database
    with database.connect(write=True) as connection:
        companion = current(connection)
        today = database.clock.now().date().isoformat()
        for row in connection.execute("SELECT id, block FROM life_agenda WHERE subject='companion' AND local_date=?",
                                      (today,)).fetchall():
            connection.execute('UPDATE life_agenda SET block=? WHERE id=?',
                               (encode({**decode(row['block']), 'weather': weather}), row['id']))
        return companion


def test_the_chat_the_moments_and_the_scene_read_one_sky(client, mira, provider, clock, monkeypatch):
    at_dinner(client, provider, clock)
    monkeypatch.setattr(skies, 'day_weather', lambda *_args: {'sky': 'rain', 'days': 1, 'high_f': 50, 'low_f': 41,
                                                              'rain': True})
    companion = record(client, LOOKED_UP)
    now = client.app.state.database.clock.now()
    with client.app.state.database.connect() as connection:
        told = agenda.day_on(connection, companion['active_timeline_id'], now.date().isoformat())['weather']
        found = out_moments.facts(connection, companion, out_moments.outing_scene(connection, companion, now), now)
        scene = outings.scene(connection, companion, together.together_now(connection, companion, now), now)
    assert told['sky'] == found['sky'] == 'clear' and found['earth'] and not found['turned']
    assert 'clear skies' in scene and 'rain' not in scene
    shown = client.get('/api/life/where').json()['weather']  # Evening or not goes by the hour this runs at.
    assert (shown['sky'], shown['indoors']) == ('clear', True)
    story = client.get('/api/story').json()['scene']  # The Story in the same city says the same.
    assert 'clear skies' in story['weather'] and story['sky']['sky'] == 'clear'


def test_nothing_shows_apart_on_a_call_or_aboard_a_ship(client, mira, provider, clock, monkeypatch):
    assert client.get('/api/life/where').json()['weather'] is None
    client.post('/api/life/calls', json={})
    assert client.get('/api/life/where').json()['weather'] is None
    assert sky.seen(None, True, datetime(2026, 10, 5, 19, tzinfo=UTC), None) is None


def test_a_dinner_ended_shows_nothing(client, mira, provider, clock):
    at_dinner(client, provider, clock)
    where = client.get('/api/life/where').json()
    assert where['state'] == 'together' and where['weather']['indoors'] is True
    client.post(f"/api/life/outings/{where['outing']['id']}/home", json={})
    assert client.get('/api/life/where').json()['weather'] is None


def test_a_day_away_has_the_other_citys_weather(client, mira, clock):
    """Away together the sleep block still carries home's weather, looked up or not: the trip's comes first."""
    database = client.app.state.database
    companion = record(client, LOOKED_UP)
    away = {'high_f': 40, 'low_f': 30, 'rain': True, 'sky': 'rain', 'days': 2, 'season': 'autumn'}
    today = database.clock.now().date()
    with database.connect(write=True) as connection:
        row = connection.execute("SELECT id, block FROM life_agenda WHERE subject='companion' AND local_date=? AND "
                                 "json_extract(block, '$.kind')='leisure'", (today.isoformat(),)).fetchone()
        connection.execute('UPDATE life_agenda SET block=? WHERE id=?',
                           (encode({**decode(row['block']), 'trip': 'a-trip', 'weather': away}), row['id']))
        assert sky.over(connection, companion, today)['sky'] == 'rain'


def test_a_real_lookup_counts_where_nothing_is_recorded(client, mira, monkeypatch):
    monkeypatch.setattr('companion.mcp.weather.observed_for', lambda *_args: LOOKED_UP)
    with client.app.state.database.connect() as connection:
        found = sky.worked_out(connection, catalog.city('baltimore'), date(2026, 10, 5))
        assert found['sky'] == 'clear' and found['season']
        assert not (sky.worked_out(connection, catalog.city('camelot'), date(2026, 10, 5)) or {}).get('observed')
        assert sky.worked_out(connection, {**catalog.city('camelot'), 'enclosed': True}, date(2026, 10, 5)) is None


def test_indoors_comes_from_the_place_itself():
    data = catalog.city('baltimore')
    by_setting = {setting: next(place for place in data['places'] if place['setting'] == setting)
                  for setting in ('indoor', 'outdoor')}
    # The outing's place has no setting of its own: the city's entry says.
    assert sky.indoors({'id': by_setting['indoor']['id'], 'kind': 'park'}, data)
    assert not sky.indoors({'id': by_setting['outdoor']['id'], 'kind': 'restaurant'}, data)
    # A bit of both, or nothing said: the main kind.
    assert sky.indoors({'kind': 'cafe', 'setting': 'mixed'}) and not sky.indoors({'kind': 'garden', 'setting': 'mixed'})
    assert sky.indoors({'id': '~yours', 'kind': 'your-home'}, data) and sky.indoors({'kind': 'home'}) and sky.indoors(None)


@pytest.mark.parametrize('move, inside', [('transit', True), ('way', False), ('outside', False)])
def test_on_the_move(client, mira, monkeypatch, move, inside):
    monkeypatch.setattr(sky, 'over', lambda *_args: {'sky': 'snow'})
    with client.app.state.database.connect() as connection:
        found = {'state': 'together', 'outing': {'place': {'id': '~scene', 'kind': 'scene'}, 'scene': {'kind': move}}}
        assert sky.shown(connection, current(connection), found, datetime(2026, 1, 5, 12, tzinfo=UTC)) == {
            'sky': 'snow', 'indoors': inside, 'evening': False}


def test_a_day_with_no_sky_named_says_only_wet():
    noon = datetime(2026, 10, 5, 12, tzinfo=UTC)
    assert sky.seen({'rain': True}, False, noon, None)['sky'] == 'rain' and sky.seen({'rain': False}, False, noon, None) is None


def test_the_switch_is_on_until_turned_off(client):
    assert client.get('/api/settings').json()['show_weather'] is True
    assert client.put('/api/settings', json={'show_weather': False}).json()['show_weather'] is False
    assert client.get('/api/settings').json()['weather_sound'] is False
    assert client.put('/api/settings', json={'weather_sound': True}).json()['weather_sound'] is True


def test_evening_follows_the_sunset_in_the_city():
    new_york = {'lat': 40.71, 'lon': -74.01}

    def at(month, hour, minute=0):
        return datetime(2026, month, 21, hour, minute, tzinfo=ZoneInfo('America/New_York'))
    assert sky.evening(new_york, at(12, 16, 30)) and not sky.evening(new_york, at(12, 18))  # Sunset about 4:32 PM.
    assert sky.evening(new_york, at(6, 21)) and not sky.evening(new_york, at(6, 18))  # Sunset about 8:31 PM.
    assert sky.evening(None, at(12, 18)) and sky.evening({**new_york, 'enclosed': True}, at(12, 18))
    assert not sky.evening({'lat': 80.0, 'lon': 0.0}, at(12, 12))  # No sunset in the polar night: the fixed hours.


def test_a_made_up_city_on_the_users_clock_has_its_evening_in_the_evening():
    """Its map can be on the far side of the world (a sunset at 9:25 in the morning in Paris), and its clock is theirs."""
    ionia = {'lat': 10.0, 'lon': 140.0}
    at = lambda hour: datetime(2026, 12, 24, hour, tzinfo=ZoneInfo('Europe/Paris'))  # noqa: E731
    assert not sky.evening(ionia, at(9)) and sky.evening(ionia, at(18))
    drafted = {'lat': 0.0, 'lon': 0.0}
    noon = datetime(2026, 12, 24, 13, tzinfo=ZoneInfo('America/New_York'))
    assert not sky.evening(drafted, noon) and sky.evening(drafted, noon.replace(hour=18))


def test_together_in_the_story_the_chat_has_the_storys_weather(client, mira, monkeypatch):
    monkeypatch.setattr(skies, 'day_weather', lambda *_args: {'sky': 'rain', 'days': 1, 'high_f': 50, 'low_f': 41,
                                                              'rain': True})
    monkeypatch.setattr(together, 'story_only', lambda _found: True)
    park = next(item for item in client.get('/api/story').json()['scene']['places'] if item['kind'] == 'park')
    client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': park['id']})
    weather = client.get('/api/life/where').json()['weather']
    assert (weather['sky'], weather['indoors']) == ('rain', False)
    with client.app.state.database.connect() as connection:
        assert story.weather_now(connection, client.app.state.database.clock.now()) == weather


def test_the_story_page_draws_the_weather_by_the_kind_of_place(client, mira, monkeypatch):
    monkeypatch.setattr(skies, 'day_weather', lambda *_args: {'sky': 'rain', 'days': 1, 'high_f': 50, 'low_f': 41,
                                                              'rain': True})
    places = client.get('/api/story').json()['scene']['places']
    for kind, inside in (('park', False), ('cafe', True)):
        place = next(item for item in places if item['kind'] == kind)
        moved = client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}).json()
        assert moved['scene']['sky'] == {'sky': 'rain', 'indoors': inside, 'evening': moved['scene']['sky']['evening']}
