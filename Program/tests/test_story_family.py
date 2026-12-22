"""Finding people in the Story (tester, 2026-12-22): the city's well-known people, a companion's own people, who is at
a place before the user goes there, and someone the user writes in by name (companion/story_family.py, story_around.py)."""
from datetime import timedelta

import pytest
from conftest import Chunk
from test_drafting import connect
from test_social_circle import make
from test_story import ok, say
from test_townsfolk import with_notables

from companion import story, story_family, story_people
from companion.clock import stamp
from companion.database import decode, encode, identifier, many, one
from companion.world import catalog, townsfolk


def told(provider, *texts):
    provider.replies = [[Chunk(text), Chunk('', 'stop')] for text in texts]


def people_of(client):
    with client.app.state.database.connect() as connection:
        return story_family.everyone(connection, story.city_data(connection, 'baltimore'))


@pytest.fixture
def mom(client, clock):
    """Mira's mother, Lestara, who lives in town: her sheet."""
    make(client, 'Warm and curious.')
    ok(client.get('/api/life/circle'))
    with client.app.state.database.connect(write=True) as connection:
        row = one(connection, "SELECT * FROM circle_people WHERE status='active' ORDER BY id LIMIT 1")
        details = decode(row['details']) | {'pronouns': 'she/her', 'age': 58, 'local': True, 'city': 'Baltimore',
                                            'full_name': 'Lestara Lee', 'note': 'Sews for half the street.'}
        details.pop('late', None)
        connection.execute("UPDATE circle_people SET name='Lestara', role='parent', details=? WHERE id=?",
                           (encode(details), row['id']))
        connection.execute("DELETE FROM birth_dates WHERE person_key=?", (row['id'],))
    return next(sheet for sheet in people_of(client) if sheet['key'] == row['seed'])


def out_at(client, sheet, now, place_id, kind='leisure'):
    """Her own day has her at this place for the next hours (None: nowhere)."""
    with client.app.state.database.connect(write=True) as connection:
        place = catalog.find(catalog.city('baltimore'), place_id) if place_id else None
        connection.execute('DELETE FROM life_agenda WHERE subject=?', (sheet['person_id'],))
        connection.execute(
            'INSERT INTO life_agenda (id, timeline_id, subject, slot_key, starts_at, ends_at, local_date, block, entry, '
            'basis, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (identifier(), sheet['timeline_id'], sheet['person_id'], 'here', stamp(now), stamp(now + timedelta(hours=3)),
             now.date().isoformat(), encode({'kind': kind}),
             place and encode({'place': {'id': place['id'], 'name': place['name']}}), 'test', stamp(now)))


def go(client, place_id):
    return ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place_id}))


def a_place(client):
    return catalog.city('baltimore')['places'][3]['id']


# A companion's own people --------------------------------------------------------------------------------

def test_a_companions_mother_out_at_a_place_is_in_the_scene_there_and_is_met(client, clock, provider, mom):
    connect(client)
    place = a_place(client)
    out_at(client, mom, clock.now(), place)
    assert mom['role'] == "Mira's mom" and mom['full'] == 'Lestara Lee'
    scene = go(client, place)['scene']
    assert "Lestara, Mira's mom" in scene['around']
    told(provider, 'Lestara looks up from her tea.')
    say(client, 'I sit down.', 'story-0001')
    assert "- Mira's mom: Lestara Lee, she/her, 58, here on their own time" in provider.requests[0]['prompt']
    assert 'Sews for half the street.' in provider.requests[0]['prompt']
    [met] = [item for item in ok(client.get('/api/story'))['people'] if item['key'] == mom['key']]
    assert met['name'] == 'Lestara Lee' and met['role'] == "Mira's mom" and met['here'] and met['place']['id'] == place
    # Never someone to ask out here.
    assert met['ask'] is None
    say(client, 'I ask Lestara to go out with me sometime.', 'story-0002')
    assert not ok(client.get('/api/story'))['people'][0]['matched']


def test_at_work_asleep_or_at_home_they_are_nowhere_the_story_can_go(client, clock, mom):
    for kind in ('work', 'sleep', 'leisure'):
        out_at(client, mom, clock.now(), None, kind)
        [found] = [item for item in ok(client.get('/api/story/around'))['find'] if item['key'] == mom['key']]
        assert found['place'] is None and found['doing'] in ('at work', 'asleep', 'at home')
        assert client.post('/api/story/find', json={'key': mom['key']}).status_code == 409


def test_children_the_late_and_people_who_live_elsewhere_are_not_in_the_story(client, mom):
    for change in ({'age': 12}, {'late': '2020-01-01'}, {'local': False}, {'city': 'Lisbon'}):
        with client.app.state.database.connect(write=True) as connection:
            row = one(connection, 'SELECT details FROM circle_people WHERE id=?', (mom['person_id'],))
            connection.execute('UPDATE circle_people SET details=? WHERE id=?',
                               (encode(decode(row['details']) | change), mom['person_id']))
        assert mom['key'] not in {sheet['key'] for sheet in people_of(client)}, change
        with client.app.state.database.connect(write=True) as connection:
            connection.execute('UPDATE circle_people SET details=? WHERE id=?', (row['details'], mom['person_id']))


def test_a_companion_with_them_reads_who_they_are_to_them(client, mom):
    assert story_family.seen(mom, mom['host']) == 'Lestara, your mom'
    assert story_family.seen(mom, 'someone-else') == "Lestara, Mira's mom"


# Who is where --------------------------------------------------------------------------------------------

def test_who_is_where_is_what_each_scene_would_have(client, clock, mom):
    place = a_place(client)
    out_at(client, mom, clock.now(), place)
    for _hour in range(3):
        around = ok(client.get('/api/story/around'))['places']
        with client.app.state.database.connect() as connection:
            data, now = story.city_data(connection, 'baltimore'), clock.now()
            there = {item['id']: story.around(connection, data, item['id'], now) for item in data['places']}
            for item in story.companions(connection, story.scene(connection, now)):
                if item['place'] and item['place']['id'] in there:
                    assert item['name'] in around[item['place']['id']]['names']
                    there[item['place']['id']].append(item)
        assert {key: len(item['names']) + item['others'] for key, item in around.items()} == \
            {key: len(found) for key, found in there.items() if found}
        clock.instant = clock.now() + timedelta(hours=5)
    assert client.get('/api/story/around').status_code == 200


def test_a_stranger_at_a_place_is_only_counted_and_someone_known_is_named(client, clock, mom):
    place = a_place(client)
    out_at(client, mom, clock.now(), place)
    found = ok(client.get('/api/story/around'))
    assert len(found['find']) == ok(client.get('/api/story'))['to_find'] > 0
    assert found['places'][place]['names'] == ['Lestara Lee']
    assert next(item for item in found['find'] if item['key'] == mom['key'])['place']['id'] == place
    moved = ok(client.post('/api/story/find', json={'key': mom['key']}))
    assert moved['scene']['place']['id'] == place
    # Someone in the scene is no longer someone to look for.
    assert mom['key'] not in {item['key'] for item in ok(client.get('/api/story/around'))['find']}


@pytest.fixture
def notable_city(monkeypatch):
    """Baltimore with Tess, who owns a bar, and Ned, who goes there."""
    data = with_notables()
    monkeypatch.setattr(story, 'city_data', lambda connection, city_id: data | {'town': '', 'you': None, 'kept': []})
    return data


def test_a_well_known_person_is_named_and_their_place_says_when_they_come(client, clock, notable_city):
    ned = townsfolk.find(notable_city, townsfolk.notable_keys(notable_city)['old-ned'])
    ok(client.get('/api/story'))
    for _hour in range(24 * 8):
        moment = story.local_moment(notable_city, clock.now())
        at = townsfolk.whereabouts(ned, notable_city, moment)['place']
        scene = go(client, ned['place']['id'])['scene']
        usually = [item['name'] for item in scene['usually']]
        here = bool(at) and at['id'] == ned['place']['id']
        assert (ned['full'] in usually) != here
        assert any(line.startswith('Ned, ') for line in scene['around']) == here
        if here:
            break
        clock.instant = clock.now() + timedelta(hours=1)
    assert here
    assert ned['full'] in ok(client.get('/api/story/around'))['places'][ned['place']['id']]['names']


def test_a_well_known_person_is_found_wherever_their_day_takes_them(client, clock, notable_city, monkeypatch):
    """Their goal can have them across town: the picker, their own row and the scene there agree."""
    key = townsfolk.notable_keys(notable_city)['old-ned']
    ned = townsfolk.find(notable_city, key)
    far = next(place for place in notable_city['places'] if place['id'] != ned['place']['id'])
    theirs = townsfolk.whereabouts
    monkeypatch.setattr(townsfolk, 'whereabouts', lambda sheet, data, moment: theirs(sheet, data, moment) | (
        {'place': townsfolk.view(far), 'at_place': False} if sheet['key'] == key else {}))
    [row] = [item for item in ok(client.get('/api/story/around'))['find'] if item['key'] == key]
    assert row['place']['id'] == far['id'] and row['first'] == 'Ned' and row['usual']['place'] == ned['place']['name']
    assert ned['full'] in ok(client.get('/api/story/around'))['places'][far['id']]['names']
    scene = ok(client.post('/api/story/find', json={'key': key}))['scene']
    assert scene['place']['id'] == far['id'] and any(line.startswith('Ned, ') for line in scene['around'])


# Written in by the user ----------------------------------------------------------------------------------

def test_someone_the_user_calls_by_name_is_met_and_stays_while_the_narrator_has_them_there(client, clock, provider, mom):
    connect(client)
    out_at(client, mom, clock.now(), None)
    go(client, a_place(client))
    told(provider, 'Lestara turns from the stall. "You made it," says Lestara.')
    say(client, 'I wave at Lestara.', 'story-0001')
    opened = ok(client.get('/api/story'))
    [met] = opened['people']
    assert met['key'] == mom['key'] and met['here'] and met['doing'] == 'here with you' and met['place'] is None
    assert "Lestara, Mira's mom" in opened['scene']['around']
    provider.requests.clear()
    told(provider, 'The two of you walk on.', 'Rain.', 'More rain.', 'Still raining.')
    say(client, 'I walk on.', 'story-0002')
    assert "- Mira's mom: Lestara Lee" in provider.requests[0]['prompt']
    # Not once the narrator has gone on without her.
    for n in range(3, 6):
        say(client, 'I walk on.', f'story-000{n}')
    assert "Lestara, Mira's mom" not in ok(client.get('/api/story'))['scene']['around']
    assert [item['key'] for item in ok(client.get('/api/story'))['people']] == [mom['key']]


def test_telling_it_again_without_them_takes_the_meeting_back(client, clock, provider, mom):
    connect(client)
    out_at(client, mom, clock.now(), None)
    go(client, a_place(client))
    told(provider, 'Lestara waves back.')
    say(client, 'I wave at Lestara.', 'story-0001')
    assert ok(client.get('/api/story'))['people']
    told(provider, 'Nobody by that name is in sight.')
    ok(client.post('/api/story/retry'))
    assert ok(client.get('/api/story'))['people'] == []


@pytest.mark.parametrize('said, reply', [
    ('I think of Lestara.', 'Lestara is a long way from here.'),
    ('I think of Lestara.', '"Lestara makes the best tea," says the barista.'),
    ('I look around.', 'Lestara waves.'),  # The user never named her: she is whoever the narrator made up.
])
def test_being_talked_about_is_not_being_there(client, clock, provider, mom, said, reply):
    connect(client)
    out_at(client, mom, clock.now(), None)
    go(client, a_place(client))
    told(provider, reply)
    say(client, said, 'story-0001')
    opened = ok(client.get('/api/story'))
    assert opened['people'] == [] and "Lestara, Mira's mom" not in opened['scene']['around']


def test_someone_who_leaves_is_gone_and_one_who_moves_on_is_left_behind(client, clock, provider, mom):
    connect(client)
    out_at(client, mom, clock.now(), None)
    go(client, a_place(client))
    told(provider, 'Lestara waves.', 'Lestara leaves with her basket.')
    say(client, 'I wave at Lestara.', 'story-0001')
    say(client, 'I say goodbye.', 'story-0002')
    assert "Lestara, Mira's mom" not in ok(client.get('/api/story'))['scene']['around']
    told(provider, 'Lestara waves.')
    say(client, 'I call Lestara back.', 'story-0003')
    assert "Lestara, Mira's mom" in ok(client.get('/api/story'))['scene']['around']
    other = catalog.city('baltimore')['places'][5]['id']
    assert "Lestara, Mira's mom" not in go(client, other)['scene']['around']


def test_a_name_two_people_share_brings_neither(client, clock, mom):
    twin = mom | {'key': 'circle:other:1', 'full': 'Lestara Moore'}
    with client.app.state.database.connect() as connection:
        assert story_family.callable_by_name(connection, [mom, twin], []) == []
        assert story_family.callable_by_name(connection, [mom], []) == [mom]


def test_pages_written_before_are_read_once(client, clock, provider, mom):
    connect(client)
    out_at(client, mom, clock.now(), None)
    go(client, a_place(client))
    told(provider, 'Lestara waves.')
    say(client, 'I wave at Lestara.', 'story-0001')
    with client.app.state.database.connect(write=True) as connection:
        connection.execute('DELETE FROM story_people')
        connection.execute('UPDATE story_scene SET looked_back=0')
    [met] = ok(client.get('/api/story'))['people']
    assert met['key'] == mom['key'] and met['meetings'] == 1
    # Once only: starting over with her afterwards holds.
    ok(client.post('/api/story/forget', json={'keys': [mom['key']]}))
    assert ok(client.get('/api/story'))['people'] == []
    with client.app.state.database.connect() as connection:
        assert many(connection, 'SELECT looked_back FROM story_scene') == [{'looked_back': 1}]
        assert story_people.known(connection) == {}
