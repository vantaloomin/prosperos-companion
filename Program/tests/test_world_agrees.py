"""The world agrees with itself (1.7.1): where their day has them, the hours they say, their family's ages, whose
"his" a post means, and the names of their time off (the contradictions the 1.7.0 review found)."""
import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import reconcile
from test_their_hours import WORK, my_zone

from companion import story, story_homes
from companion.characters import current
from companion.clock import stamp
from companion.errors import DomainError
from companion.life import circle, composer, elders, money, out_by_day, said_hours, together
from companion.world.source import CatalogWorld

BAKER = [{'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '19:30', 'end': '03:15'},
         {'key': 'work', 'label': 'Bakery shift', 'kind': 'work', 'days': [1, 2, 3, 4, 5], 'start': '04:00',
          'end': '12:00'}]
COREY = {'name': 'Corey Mobley', 'home_city': 'baltimore',
         'identity': 'Corey Mobley is 36 and works at a bakery. He is close to his mom Denise and his grandfather Otis.'}


def day_row(client, entry, block, now):
    """Their written day right now, in place of whatever the simulation wrote."""
    with client.app.state.database.connect(write=True) as connection:
        companion = current(connection)
        timeline = companion['active_timeline_id']
        connection.execute("DELETE FROM life_agenda WHERE timeline_id=? AND subject='companion'", (timeline,))
        connection.execute(
            'INSERT INTO life_agenda (id, timeline_id, subject, slot_key, starts_at, ends_at, local_date, block, entry, '
            "basis, created_at) VALUES ('x', ?, 'companion', ?, ?, ?, ?, ?, ?, 'routine', ?)",
            (timeline, f'work@{now.date()}', stamp(now - timedelta(hours=1)), stamp(now + timedelta(hours=2)),
             now.date().isoformat(), json.dumps(block), json.dumps(entry), stamp(now)))
        return companion


def test_a_companion_with_no_city_has_no_place_and_no_error(client):
    my_zone(client)
    assert client.post('/api/companion', json={'name': 'Sam', 'timezone': 'America/New_York'}).status_code == 200
    reconcile(client)
    assert client.get('/api/life/where').status_code == 200
    with client.app.state.database.connect() as connection, pytest.raises(DomainError):
        story.city_data(connection, '')


def test_a_holiday_at_the_familys_is_not_at_home(client, clock):
    my_zone(client)
    client.post('/api/companion', json={'name': 'Jen', 'timezone': 'America/New_York', 'home_city': 'baltimore'})
    reconcile(client)
    now = clock.now()
    block = {'key': 'work', 'label': 'Christmas Day (day off)', 'kind': 'leisure', 'holiday': 'Christmas Day'}
    entry = {'activity': 'tradition', 'place': None, 'with': {'id': 'd', 'name': 'Denise'},
             'summary': "Jen spent Christmas Day at their mom Denise's, the way they always do."}
    companion = day_row(client, entry, block, now)
    with client.app.state.database.connect() as connection:
        assert story_homes.elsewhere(connection, companion, now)
        found = together.why_not(connection, companion, now)
        assert found['why'] == 'out' and found['label'] == 'with Denise'
    # Hosting it, they are home.
    companion = day_row(client, {**entry, 'summary': 'Jen hosted Christmas Day at their place, the way they always do.'},
                        block, now)
    with client.app.state.database.connect() as connection:
        assert not story_homes.elsewhere(connection, companion, now)
        assert out_by_day.visit_now(connection, companion, now) is None


@pytest.mark.parametrize(('label', 'kind', 'entry', 'out'), [
    ("Dinner at Mom's", 'social', {}, True), ('Call with mom', 'social', {}, False), ('Groceries', 'errand', {}, True),
    ('Laundry', 'errand', {}, False), ('Evening', 'leisure', {}, False),
    ('Evening', 'social', {'activity': 'home-cooking'}, False), ('Evening', 'leisure', {'place': {'name': 'Gym'}}, True)])
def test_what_counts_as_out(label, kind, entry, out):
    assert out_by_day.is_out({'label': label, 'kind': kind}, entry) is out


def test_the_day_strip_shows_the_day_as_it_is(client, clock):
    my_zone(client)
    client.post('/api/companion', json={'name': 'Corey', 'timezone': 'America/New_York', 'schedule': [
        {**block, 'days': list(range(7))} for block in WORK]})
    clock.instant = datetime(2026, 12, 25, 16, 0, tzinfo=UTC)
    reconcile(client)
    day_row(client, {}, {'key': 'work', 'label': 'Christmas Day (day off)', 'kind': 'leisure',
                         'holiday': 'Christmas Day'}, clock.now())
    shown = [(slot['block']['label'], slot['block']['kind']) for slot in client.get('/api/life/routine').json()['today']]
    assert ('Christmas Day (day off)', 'leisure') in shown and 'Studio' not in [label for label, _kind in shown]


def test_a_baker_in_your_own_zone_keeps_a_bakers_hours(client):
    my_zone(client)
    made = client.post('/api/companion', json={'name': 'Corey', 'timezone': 'America/New_York', 'schedule': BAKER,
                                               'identity': 'Work starts at 4 AM.'}).json()['version']['definition']
    assert made['their_hours'] is None and made['schedule'][1]['start'] == '04:00'


def test_the_hours_they_say_move_with_their_week():
    sheet = {'identity': 'Work starts at 4 AM and ends at noon. The bus is at 5 AM.',
             'routine': 'Up at 3:15 a.m., in by four in the morning (04:00-12:00).'}
    later = said_hours.moved(sheet, BAKER, 120)
    assert later == {'identity': 'Work starts at 6 AM and ends at 2 PM. The bus is at 5 AM.',
                     'routine': 'Up at 5:15 a.m., in by six in the morning (06:00-14:00).'}
    assert said_hours.moved(sheet, BAKER, 0) == {}
    from companion.life import their_hours
    back = said_hours.moved(later, their_hours.shifted(BAKER, 120), -120)
    assert back['routine'] == sheet['routine']


def test_a_named_grandparent_is_older_than_their_children():
    people = circle.build(COREY, CatalogWorld(), 't1', 7)
    ages = {person['name']: person['details'].get('age') for person in people}
    otis = next(person for person in people if person['name'] == 'Otis')
    assert ages['Otis'] >= max(36 + 36, ages['Denise'] + 18)
    assert otis['details']['career'] == 'Retired' and not otis['details'].get('employer')


def test_an_older_circle_is_mended_once_and_what_the_user_gave_stays(client, clock):
    client.post('/api/companion', json={**COREY, 'timezone': 'America/New_York'})
    reconcile(client)
    database, world, now = client.app.state.database, client.app.state.life.world, clock.now()

    def young(connection, **more):
        row = next(row for row in circle.people(connection, current(connection)['active_timeline_id'])
                   if row['name'] == 'Otis')
        details = {**json.loads(row['details']), 'age': 62, 'career': 'Line cook', **more}
        connection.execute('UPDATE circle_people SET details=? WHERE id=?', (json.dumps(details), row['id']))
        return row['id']

    def otis(connection, person_id):
        circle.ensure(connection, current(connection), world, now)
        return json.loads(circle.person(connection, person_id)['details'])
    with database.connect(write=True) as connection:
        person_id = young(connection)
        found = otis(connection, person_id)
        assert found['age'] >= 72 and found['career'] == 'Retired'
        revision = circle.person(connection, person_id)['revision']
        assert otis(connection, person_id) == found and circle.person(connection, person_id)['revision'] == revision
        young(connection, edited=['age'])
        assert otis(connection, person_id)['age'] == 62
        young(connection, edited=['job'])
        found = otis(connection, person_id)
        assert found['age'] >= 72 and found['career'] == 'Line cook'


def test_an_aunt_or_uncle_is_older_than_the_companion():
    sheet = {**COREY, 'identity': 'Corey Mobley is 36. He grew up with his aunt Rosa and his uncle Henry.'}
    for home in ('baltimore', ''):
        for run in range(12):
            people = {person['name']: person for person in
                      circle.build({**sheet, 'home_city': home}, CatalogWorld(), f't{run}', 7)}
            assert {people['Rosa']['role'], people['Henry']['role']} == {'aunt', 'uncle'}
            if home:
                assert all(36 + 16 <= people[name]['details']['age'] <= 36 + 36 for name in ('Rosa', 'Henry'))
    given = {'name': 'Rosa', 'role': 'aunt', 'career': 'baker', 'schedule': [], 'details': {'age': 29, 'career': 'Baker'}}
    [mended] = elders.fitted([given], sheet, None, 36, 's')
    assert mended['details']['age'] >= 36 + 16 and (mended['career'] or mended['details']['career'] == 'Retired')
    # An age the sheet gives stays, as does one only a little older than them.
    assert elders.fit(given, 36, [], None, 's', {'age': 29}) is None
    assert elders.fit({**given, 'details': {'age': 41}}, 36, [], None, 's', {}) is None


def test_a_grandparents_age_stays_within_reason():
    assert all(75 <= elders.draw(f's{n}', 30, [58]) <= 95 for n in range(50))
    assert elders.draw('s', 36, [80]) >= 98


@pytest.mark.parametrize(('summary', 'own', 'said'), [
    ('Corey Mobley spent the afternoon visiting his grandfather, as usual. He brought pastries.', 'he/him',
     'I spent the afternoon visiting my grandfather, as usual. I brought pastries.'),
    ("Corey Mobley spent Christmas Day at his mom Denise's, the way they always do.", 'he/him',
     "I spent Christmas Day at my mom Denise's, the way I always do."),
    ('Corey Mobley took her sister to lunch.', 'she/her', 'I took my sister to lunch.'),
    ('Corey Mobley walked in Patterson Park with their dad.', 'they/them', 'I walked in Patterson Park with my dad.'),
    # Once somebody else is in the sentence, "his" and "her" may be theirs.
    ('Corey Mobley helped Henry move his couch.', 'he/him', 'I helped Henry move his couch.'),
    ('Corey Mobley helped a friend with his taxes.', 'he/him', 'I helped a friend with his taxes.'),
    ("Corey Mobley went by Rosa's and walked her home.", 'she/her', "I went by Rosa's and walked her home."),
    ('Corey Mobley and Henry took his car.', 'he/him', 'Henry and I took his car.'),
])
def test_whose_it_is_in_a_post(summary, own, said):
    assert composer.mine(summary, 'Corey Mobley', own) == said


def test_timetable_names_do_not_show():
    assert composer.span({'label': 'Free time after work', 'kind': 'leisure', 'start': '18:00'}) == 'evening'
    assert composer.span({'label': 'Christmas Day (day off)', 'kind': 'leisure', 'holiday': 'Christmas Day'}) == 'holiday'
    assert composer.span({'label': 'Night shift', 'kind': 'work', 'start': '22:00'}) == 'night shift'
    assert composer.span({'label': 'Day off', 'kind': 'leisure', 'start': '10:00'}) == 'day off'
    slot = {'key': 'free@2026-10-09', 'local_date': '2026-10-09', 'block': {
        'key': 'free', 'label': 'Free time after work', 'kind': 'leisure', 'start': '18:00', 'end': '21:00'}}
    plans = [composer.plan_ahead({'name': 'Corey'}, CatalogWorld(), f's{n}', [slot]) for n in range(60)]
    told = [plan['summary'] for plan in plans if plan]
    assert told and all(text.endswith(' on Friday, in the evening.') for text in told)


@pytest.mark.parametrize(('identity', 'unit'), [
    ('She rents half of a narrow rowhouse with a roommate, Jessie, a dental hygienist.', 'shared'),
    ('He lives in a small studio apartment over a bar.', 'studio'), ('They live in a two-bedroom flat.', 'two_bedroom'),
    ('He runs a pottery studio near home.', None), ('She used to live with roommates; the apartment is hers now.', None),
    ('She lives alone in a small rowhouse in Canton.', None)])
def test_the_home_is_the_one_their_words_describe(identity, unit):
    assert money.said_unit({'identity': identity}) == unit
    if unit:
        sheet = {'name': 'Jennifer', 'home_city': 'baltimore', 'identity': identity}
        assert money.profile(sheet).unit == unit
