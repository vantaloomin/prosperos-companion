"""Moments when you're out: the world drops a small moment into time together in person."""
import re
from datetime import UTC, datetime, timedelta

import pytest
from conftest import send, set_life, show

from companion.life import body, composer, out_moments
from companion.providers.chat import Chunk

EVENINGS = [{'key': 'work', 'label': 'Work', 'kind': 'work', 'start': '09:00', 'end': '17:00', 'days': [0, 1, 2, 3, 4]},
            {'key': 'evening', 'label': 'Evening', 'kind': 'leisure', 'start': '17:00', 'end': '23:00'},
            {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '23:00', 'end': '07:00'}]


@pytest.fixture
def mira(client, monkeypatch, provider):
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    monkeypatch.setattr(composer, 'QUIET_SHARE', 0)
    monkeypatch.setattr(composer, 'PLAN_SHARE', 0)
    monkeypatch.setattr(composer, 'THREAD_SHARE', 0)
    monkeypatch.setattr(out_moments, 'ACTIVE', True)
    response = client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC', 'schedule': EVENINGS,
                                                    'home_city': 'Baltimore', 'interests': ['seafood', 'jazz']})
    assert response.status_code == 200, response.text
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    set_life(client, automatic_events=True, phrase_with_model=False, catch_up_max_events=6,
             catch_up_lookback_hours=168)
    return response.json()


@pytest.fixture
def certain(monkeypatch):
    """Every exchange the limits allow brings a moment."""
    monkeypatch.setattr(out_moments, 'STEP', (0.0, 1.0, 1.0, 1.0))


def outing(client):
    [found] = client.get('/api/life/outings').json()['outings']
    return found


def moments(client):
    with client.app.state.database.connect() as connection:
        return [dict(row) for row in connection.execute('SELECT * FROM outing_moments ORDER BY created_at')]


def dinner_tonight(client, provider, clock):
    """Dinner planned at noon; the clock then stands at 19:02, two minutes in."""
    provider.replies.append([Chunk('Yes!'), Chunk('', 'stop')])
    send(client, 'Dinner tonight?', 'asking-out')
    clock.advance(timedelta(hours=7, minutes=2))
    return outing(client)


def talk(client, clock, count, prefix, minutes=5):
    for index in range(count):
        send(client, f'So anyway, number {index}.', f'{prefix}-moment-{index}')
        clock.advance(timedelta(minutes=minutes))


# --- The bank ----------------------------------------------------------------------------------------------------

def test_the_bank_is_well_formed():
    bank = out_moments.bank()
    families = {*bank['families'], out_moments.ANYWHERE}
    kinds = {kind for family in bank['families'].values() for kind in family['kinds']} | {'tavern', 'stadium'}
    ids = [item['id'] for item in bank['moments']]
    assert len(ids) == len(set(ids))
    for item in bank['moments']:
        assert item['family'] in families and item['tone'] in out_moments.TONES, item['id']
        assert set(item['eras']) <= {'any', 'modern', 'future', 'jazz-age', 'industrial', 'old'}, item['id']
        assert set(item.get('kinds', ())) <= kinds, item['id']
        assert set(item.get('sky', ())) <= {'clear', 'cloudy', 'overcast', 'fog', 'rain', 'storm', 'snow'}, item['id']
        assert item.get('cast') in (None, 'friend', 'local'), item['id']
        assert item['text'].endswith('.') and ('{who}' in item['text']) == bool(item.get('cast')), item['id']
        # Nobody's doing: a moment never says what the companion or the user does ("the two of you" is where it lands).
        assert not re.search(r'\b(?:you|your)\b', item['text'].replace('the two of you', '')), item['id']
        assert '\u2019' not in item['text'], item['id']  # Straight apostrophes, as the rest of the app writes them.
    for family in families:  # At least a hundred to a family (project rule for data banks).
        assert sum(item['family'] == family for item in bank['moments']) >= 100, family
    texts = [(item['family'], item['text']) for item in bank['moments']]
    assert len(texts) == len(set(texts))


def test_every_kind_of_place_has_gentle_moments_in_every_era():
    """Wherever they are and whatever the city's era, there is a pool to deal from that does not hang on the hour, the
    season, the weather or someone walking in, even on Now and then (no mishaps) and aboard a ship."""
    bank = out_moments.bank()
    kinds = {family: [*found['kinds']] for family, found in bank['families'].items()}
    kinds['eating'] += ['tavern', 'market']
    kinds['outdoors'] += ['landmark']
    kinds['active'] += ['spot']  # A pastime's own spot (companion/life/hobbies.py).
    always = [item for item in bank['moments'] if item['tone'] != 'mishap' and not any(
        item.get(key) for key in ('hours', 'seasons', 'sky', 'earth', 'cast'))]
    for family, places in kinds.items():
        for kind in places:
            for era in ('modern', 'future', 'jazz-age', 'industrial', 'old'):
                pool = [item for item in always if item['family'] == family and out_moments.in_era(item['eras'], era)
                        and (not item.get('kinds') or kind in item['kinds'])]
                assert len(pool) >= 8, (family, kind, era, len(pool))


def test_strangers_close_by_are_never_dealt_at_home():
    item = {'family': 'anywhere', 'public': True}
    assert out_moments.fits_place(item, {'family': 'eating', 'kind': 'cafe'})
    assert out_moments.fits_place(item, {'family': None, 'kind': 'scene'})  # On the move, or days away together.
    assert not out_moments.fits_place(item, {'family': 'home', 'kind': 'your-home'})
    assert any(found.get('public') for found in out_moments.bank()['moments'])


def test_the_family_follows_the_place_they_are_at():
    assert out_moments.family_of('dinner', 'restaurant') == 'eating'
    assert out_moments.family_of('dinner', 'tavern') == 'eating' and out_moments.family_of('drinks', 'tavern') == 'drinks'
    assert out_moments.family_of('walk', 'landmark') == 'outdoors' and out_moments.family_of('museum', 'landmark') == 'culture'
    assert out_moments.family_of('dinner', 'park') == 'outdoors'  # The chat took dinner to the park.
    assert out_moments.family_of('visit-yours', 'your-home') == 'home' and out_moments.family_of('dinner', 'home') == 'home'
    assert out_moments.family_of('hobby', 'fitness') == 'active' and out_moments.family_of('hobby', None) == 'active'
    assert out_moments.family_of('dinner', 'scene') is None  # On the bus: anywhere moments only.


# --- Pacing ------------------------------------------------------------------------------------------------------

def test_the_pressure_climbs_with_each_exchange():
    start = datetime(2026, 10, 5, 19, 0, tzinfo=UTC)
    every_five = [start + timedelta(minutes=5 * index) for index in range(30)]
    step = out_moments.STEP[2]
    assert [out_moments.pressure(every_five[:count], step) for count in (1, 2, 3)] == [0.0, 0.0, 0.0]
    assert out_moments.pressure(every_five[:4], step) == pytest.approx(step)
    assert out_moments.pressure(every_five[:10], step) == pytest.approx(step * 7)
    # An exchange after a pause counts for more, up to a point.
    slow = [start + timedelta(minutes=12 * index) for index in range(5)]
    assert out_moments.pressure(slow, step) == pytest.approx(step * 2 * 2.4)
    long_pause = [*every_five[:4], every_five[3] + timedelta(hours=2)]
    assert out_moments.pressure(long_pause, step) == pytest.approx(step * (1 + out_moments.MOST_GAPS))
    assert out_moments.pressure(every_five * 3, 0.05) == 1.0


def chance_by(count: int, level: int) -> float:
    """The chance of at least one moment within `count` exchanges five minutes apart."""
    start, none = datetime(2026, 10, 5, 19, 0, tzinfo=UTC), 1.0
    for size in range(1, count + 1):
        none *= 1 - out_moments.pressure([start + timedelta(minutes=5 * index) for index in range(size)],
                                         out_moments.STEP[level])
    return 1 - none


def test_the_slider_sets_how_often():
    """At the twelve exchanges an hour of the long dates in the tester's world: true to life is about one on an
    hour-long date and close to certain on a two-hour one; now and then, some long dates; eventful, nearly always."""
    assert 0.6 < chance_by(12, 2) < 0.8 and chance_by(24, 2) > 0.97
    assert chance_by(12, 1) < 0.25 and 0.4 < chance_by(24, 1) < 0.75
    assert chance_by(12, 3) > 0.9
    assert chance_by(40, 0) == 0


def test_a_moment_lands_on_a_date_and_is_saved_with_the_outing(client, mira, provider, clock, certain):
    dinner = dinner_tonight(client, provider, clock)
    talk(client, clock, 3, 'early')
    assert moments(client) == []  # Never in the first few exchanges.
    talk(client, clock, 1, 'fourth')
    [moment] = moments(client)
    assert moment['outing_id'] == dinner['id'] and moment['scene_key'] == f"outing:{dinner['id']}"
    found = out_moments.by_id()[moment['moment_id']]
    assert found['family'] in ('eating', 'anywhere') and moment['family'] == found['family']
    assert moment['chance'] == 1.0 and 0 < moment['odds'] < 1
    # At most one an hour, however long they talk.
    talk(client, clock, 9, 'more')
    assert len(moments(client)) == 1
    clock.advance(timedelta(minutes=20))  # 20:27, more than an hour after the first.
    talk(client, clock, 1, 'later')
    assert len(moments(client)) == 2
    assert moments(client)[1]['moment_id'] != moment['moment_id']  # Not the same one twice.
    # Today lists them on the outing, without their odds until Hidden values shows odds.
    shown = outing(client)['moments']
    assert [item['text'] for item in shown] == [row['text'] for row in moments(client)]
    assert shown[0]['time'] == moments(client)[0]['created_at'][11:16]  # On the companion's clock (UTC here).
    assert 'odds' not in shown[0] and 'chance' not in shown[0]
    show(client, show_odds=True)
    assert outing(client)['moments'][0]['chance'] == 1.0


def test_never_a_second_before_they_answered_the_first(client, mira, provider, clock, certain, monkeypatch):
    dinner_tonight(client, provider, clock)
    talk(client, clock, 4, 'first')
    assert len(moments(client)) == 1
    with client.app.state.database.connect(write=True) as connection:  # The reply to it never came.
        seq = connection.execute('SELECT m.seq FROM outing_moments o JOIN messages m ON m.id=o.message_id').fetchone()[0]
        connection.execute("UPDATE messages SET status='failed', active=0 WHERE role='companion' AND seq>?", (seq,))
    monkeypatch.setattr(out_moments, 'HOUR', timedelta(0))
    provider.error = RuntimeError('down')
    for index in range(5):
        client.post('/api/conversation/messages', json={'text': 'Hello?', 'client_id': f'unanswered-{index}'})
        clock.advance(timedelta(minutes=5))
    assert len(moments(client)) == 1
    provider.error = None
    talk(client, clock, 5, 'answered')
    assert len(moments(client)) == 2


def test_nothing_over_text_or_with_the_slider_off(client, mira, provider, clock, certain):
    talk(client, clock, 8, 'apart')  # Texting, apart.
    assert moments(client) == []
    set_life(client, moments_out=0)
    dinner_tonight(client, provider, clock)
    talk(client, clock, 8, 'off')
    assert moments(client) == []
    assert client.get('/api/life/settings').json()['moments_out'] == 0


# --- What fits ---------------------------------------------------------------------------------------------------

FACTS = {'family': 'outdoors', 'kind': 'park', 'era': 'modern', 'hour': 15, 'season': 'summer', 'sky': 'clear',
         'turned': False, 'earth': True, 'low': False, 'drama': 1, 'level': 2}


def fitting(**changed) -> set[str]:
    found = {**FACTS, **changed}
    return {item['id'] for item in out_moments.bank()['moments'] if out_moments.fits(item, found)}


def test_a_moment_fits_the_place_the_era_and_the_hour():
    here = fitting()
    assert {'out-loose-dog', 'out-bell', 'any-clock'} <= here
    assert not {'eat-special-gone', 'home-thud', 'out-big-wave', 'any-moth'} & here  # Another family, kind or hour.
    assert 'out-big-wave' in fitting(kind='beach') and 'any-moth' in fitting(hour=21)
    assert 'out-cyclist' in here and 'out-cyclist' not in fitting(era='old')
    assert 'drink-band' in fitting(family='drinks', kind='bar', era='future')  # The future keeps today's.
    assert 'drink-fiddler' in fitting(family='drinks', kind='tavern', era='old')
    assert 'out-ducklings' in here and 'out-ducklings' not in fitting(season='winter')
    # Days away together, or on the bus: anywhere moments only.
    assert all(out_moments.by_id()[found]['family'] == 'anywhere' for found in fitting(family=None, kind=None))


def test_weather_moments_are_true():
    assert not {'out-rain-starts', 'out-thunder', 'out-snow-starts'} & fitting()
    assert 'out-rain-starts' not in fitting(sky='rain')  # The third day of rain: it did not start just now.
    assert 'out-rain-starts' in fitting(sky='rain', turned=True)
    assert 'out-thunder' in fitting(sky='storm') and 'home-rain-window' in fitting(
        family='home', kind='home', sky='rain', turned=True)
    # Aboard a ship there is no sky, no weather and no birds.
    aboard = fitting(earth=False, sky=None, season=None)
    assert 'out-bell' in aboard and not {'out-loose-dog', 'out-birds', 'out-rain-starts', 'any-dog-bark'} & aboard


def test_now_and_then_deals_gentle_moments_only_and_drama_weighs_mishaps():
    tones = {out_moments.by_id()[found]['tone'] for found in fitting(level=1)}
    assert tones == {'plain', 'lucky'}
    gust, dog = out_moments.by_id()['out-gust'], out_moments.by_id()['out-loose-dog']
    quiet, soap = {**FACTS, 'drama': 0}, {**FACTS, 'drama': 3}
    assert out_moments.weight(gust, quiet) < out_moments.weight(gust, FACTS) < out_moments.weight(gust, soap)
    assert out_moments.weight(dog, quiet) > out_moments.weight(dog, FACTS)
    assert out_moments.weight(gust, {**FACTS, 'low': True}) == out_moments.weight(gust, FACTS) / 2
    # Where the place has its own moments, the anywhere ones come up less.
    clock = out_moments.by_id()['any-clock']
    assert out_moments.weight(clock, FACTS) < out_moments.weight(clock, {**FACTS, 'family': None})
    walk_in = out_moments.by_id()['out-friend-passes']
    assert out_moments.weight(walk_in, {**FACTS, 'level': 3}) == 2 * out_moments.weight(walk_in, FACTS)


# --- Who walks in ------------------------------------------------------------------------------------------------

def only(monkeypatch, *ids):
    bank = out_moments.bank()
    monkeypatch.setattr(out_moments, 'bank', lambda: {**bank, 'moments': [
        item for item in bank['moments'] if item['id'] in ids]})


def circle(client):
    return client.get('/api/life/circle').json()


def test_someone_they_both_know_walks_in(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-friend-table')
    assert circle(client)  # Their circle is made the first time it is read.
    dinner_tonight(client, provider, clock)
    talk(client, clock, 4, 'walk-in')
    [moment] = moments(client)
    person = out_moments.view(moment)['person']
    known = {item['id']: item for item in circle(client)}
    assert person['kind'] == 'circle' and person['id'] in known
    first = known[person['id']]['name'].split()[0]
    # The screen says whose friend it is; the companion is told "your".
    assert moment['text'].startswith('Their ') and moment['told'].startswith('Your ')
    assert f' {first} ' in moment['text'] and "Mira's" not in moment['text']  # The name once, the possessive first.
    assert moment['text'].endswith('then heads to a table at the back with them.')


def test_nobody_walks_in_who_could_not(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-friend-table')
    from companion.life import casting
    monkeypatch.setattr(casting, 'in_town', lambda row: False)  # Everyone they know lives elsewhere.
    assert circle(client)
    dinner_tonight(client, provider, clock)
    talk(client, clock, 6, 'nobody')
    assert moments(client) == []


def test_a_moment_that_could_give_a_secret_away_is_never_dealt(client, mira, provider, clock, certain, monkeypatch):
    from companion.life import deck
    monkeypatch.setattr(deck, 'kept_quiet', lambda connection, companion, text: True)
    dinner_tonight(client, provider, clock)
    talk(client, clock, 6, 'secret')
    assert moments(client) == []


# --- Settings ----------------------------------------------------------------------------------------------------

def test_an_easy_life_gets_them_now_and_then_on_upgrade():
    from companion import database
    assert database.UPGRADE_MOMENTS == {0: {'moments_out': 1}, 3: {'moments_out': 3}}


# --- Days away together ------------------------------------------------------------------------------------------

def test_days_away_together_get_anywhere_moments(client, monkeypatch, provider, clock, certain):
    from datetime import date
    from zoneinfo import ZoneInfo

    from test_long_distance import FREE_WEEK, planned
    from test_together import mira as someone
    from test_together import says

    from companion.life import away_together, trips
    someone(client, monkeypatch, home_city='Chicago', timezone='America/Chicago', schedule=FREE_WEEK)
    monkeypatch.setattr(trips, 'ACTIVE', True)
    monkeypatch.setattr(trips, 'CHANCE', 0.0)
    monkeypatch.setattr(trips, 'LONG_CHANCE', 0.0)
    monkeypatch.setattr(away_together, 'SOON', 0)
    monkeypatch.setattr(out_moments, 'ACTIVE', True)
    says(provider)
    send(client, 'long weekend in Lisbon? I could use a break with you', 'client-away-moments')
    [trip] = [found for found in planned(client) if found['visit'] == away_together.TOGETHER]
    second_day = datetime.combine(date.fromisoformat(trip['start_date']) + timedelta(days=1),
                                  datetime.min.time().replace(hour=15), ZoneInfo('Europe/Lisbon'))
    clock.advance(second_day - clock.now())
    talk(client, clock, 3, 'lisbon')
    assert moments(client) == []
    talk(client, clock, 1, 'lisbon-fourth')
    [moment] = moments(client)
    assert moment['scene_key'] == f"trip:{trip['id']}" and moment['trip_id'] == trip['id'] and not moment['outing_id']
    assert moment['family'] == 'anywhere'
    # After a long pause the count starts again: nothing in the first exchanges back.
    clock.advance(timedelta(hours=3))
    talk(client, clock, 3, 'lisbon-evening')
    assert len(moments(client)) == 1
    talk(client, clock, 1, 'lisbon-evening-fourth')
    assert len(moments(client)) == 2


def test_a_townsperson_they_have_met_is_there_by_their_own_rules(client, mira, provider, clock, certain, monkeypatch):
    from companion.life import encounters
    from companion.world import catalog, townsfolk
    only(monkeypatch, 'eat-local-nod')
    dinner = dinner_tonight(client, provider, clock)
    data = catalog.city('baltimore')
    sheet = townsfolk.at_place(data, dinner['place']['id'], clock.now().date())[0]
    monkeypatch.setattr(encounters, 'present', lambda *_args, **_kwargs: (None, {sheet['key']: {'doing': 'working'}}))
    # Someone they have never met is a stranger: no hello.
    talk(client, clock, 5, 'stranger')
    assert moments(client) == []
    met = {sheet['key']: [{'place': dinner['place']['id'], 'local_date': '2026-10-01', 'met_at': '2026-10-01T19:00:00Z'}]}
    monkeypatch.setattr(encounters, 'history_for', lambda *_args, **_kwargs: met)
    talk(client, clock, 1, 'local')
    [moment] = moments(client)
    assert out_moments.view(moment)['person'] == {'kind': 'townsfolk', 'key': sheet['key'], 'name': sheet['full'],
                                                  'place': dinner['place']['name'], 'on': f'{clock.now():%Y-%m-%d}'}
    who = 'a regular there' if not sheet['staff'] else f"the {sheet['role']} there"
    assert moment['text'] == moment['told'] == (f"{sheet['name']}, {who}, catches sight of the two of you, nods a "
                                                'hello and goes back to what they were doing.')
