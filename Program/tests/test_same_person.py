"""A companion who is someone the user had already met is one person, not two (companion/same_person.py)."""
import pytest
from conftest import send
from test_cast import chatty, met_someone, ok, switch  # noqa: F401 - `chatty` is a fixture
from test_import_known import met_in_story

from companion import cast, characters, same_person, story_people
from companion.database import many
from companion.life import encounters
from companion.world import intimacy

pytestmark = pytest.mark.usefixtures('chatty')


def another(client, name, **more):
    return ok(client.post('/api/companion/another', json={'name': name, 'home_city': 'baltimore',
                                                          'timezone': 'America/New_York', **more}))


def met_twice_over(client, clock, monkeypatch, name=None, **more):
    """Mira, someone met only in the story, and a companion with their name made while the app could not tell."""
    mira, _person = met_someone(client, clock)
    sheet = met_in_story(client, clock, {person['key'] for person in ok(client.get('/api/life/townsfolk'))})
    with monkeypatch.context() as patch:
        patch.setattr(same_person, 'recognise', lambda *_args: None)
        twin = another(client, name or sheet['full'], **more)
    return mira, sheet, twin


def story_names(client):
    found = ok(client.get('/api/story'))
    return [item['name'] for item in found['companions']], {item['key']: item for item in found['people']}


def web_nodes(client, sheet):
    return [node for node in ok(client.get('/api/life/web'))['nodes'] if node['name'] == sheet['full']]


def test_someone_met_who_became_a_companion_is_listed_once(client, clock):
    met_someone(client, clock)
    sheet = met_in_story(client, clock, {person['key'] for person in ok(client.get('/api/life/townsfolk'))})
    assert sheet['key'] in story_names(client)[1]
    switch(client, sheet['key'])
    companions, people = story_names(client)
    assert sheet['name'] in companions and sheet['key'] not in people
    assert [node['kind'] for node in web_nodes(client, sheet)] == ['companion']
    # Also once they live in another city: the town they left has no second one of them.
    database = client.app.state.database
    with database.connect(write=True) as connection:
        connection.execute("UPDATE character_versions SET definition=json_set(definition, '$.home_city', 'london') "
                           'WHERE id=(SELECT active_version_id FROM companions WHERE townsfolk_key=?)', (sheet['key'],))
        from companion import story
        assert sheet['key'] in story.town_cast(connection, story.city_data(connection, 'baltimore'))['own']


def test_joining_the_two_keeps_the_chat_and_the_meetings_and_can_be_taken_back(client, clock, monkeypatch):
    mira, sheet, twin = met_twice_over(client, clock, monkeypatch, history_together='We trained together.', flaws=['Proud.'])
    send(client, 'Hello you.', 'client-0001')
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    database = client.app.state.database
    offer = {'id': twin['id'], 'name': sheet['full']}
    assert story_names(client)[1][sheet['key']]['same_as'] == offer
    assert [(node['kind'], node.get('same_as')) for node in web_nodes(client, sheet)] == [('companion', None), ('townsperson', offer)]
    with database.connect() as connection:
        private = intimacy.for_companion(connection, twin['id'], twin['version']['definition'])
        before = {table: many(connection, f'SELECT * FROM {table} ORDER BY id') for table in ('messages', 'timelines')}

    joined = ok(client.post('/api/companion/cast/join', json={'key': sheet['key'], 'companion_id': twin['id']}))
    assert joined['id'] == twin['id'] and joined['townsfolk_key'] == sheet['key']
    after = joined['version']['definition']
    assert after['history_together'] == 'We trained together. Has met the user in person once.'
    assert {key: value for key, value in after.items() if key != 'history_together'} == \
        {key: value for key, value in twin['version']['definition'].items() if key != 'history_together'}
    companions, people = story_names(client)
    assert companions.count(sheet['name']) == 1 and sheet['key'] not in people
    assert [node['kind'] for node in web_nodes(client, sheet)] == ['companion']
    assert [member['name'] for member in ok(client.get('/api/companion/cast'))['members'] if member['main']] == ['Mira']
    with database.connect() as connection:
        assert {table: many(connection, f'SELECT * FROM {table} ORDER BY id') for table in before} == before
        assert story_people.known(connection)[sheet['key']]['notes'] == ['They shook hands.']
        # They stay who the user has been talking to: nothing drawn for the townsperson takes over.
        assert intimacy.for_companion(connection, twin['id'], after) == private
        assert characters.made_from(characters.by_id(connection, twin['id'])) is None
    # Taking back a start would delete them; a joined companion was there before.
    assert client.post('/api/companion/cast/undo', json={'companion_id': twin['id']}).status_code == 409
    assert client.post('/api/companion/cast/join', json={'key': sheet['key'], 'companion_id': mira['id']}).status_code == 409

    parted = ok(client.post('/api/companion/cast/part', json={'companion_id': twin['id']}))
    assert parted['townsfolk_key'] is None and parted['version']['definition'] == twin['version']['definition']
    assert story_names(client)[1][sheet['key']]['same_as'] == offer
    assert client.post('/api/companion/cast/part', json={'companion_id': twin['id']}).status_code == 409


def test_two_people_who_only_share_a_name_are_never_joined_by_the_app(client, clock, monkeypatch):
    _mira, sheet, twin = met_twice_over(client, clock, monkeypatch)
    ok(client.get('/api/story'))
    build = client.post('/api/life/reconcile', json={})
    assert build.status_code == 200
    with client.app.state.database.connect() as connection:
        assert characters.by_id(connection, twin['id'])['townsfolk_key'] is None
        there = same_person.apart(connection)
        data = {'id': 'baltimore', 'town': ''}
        assert same_person.offered(data, sheet, there)['id'] == twin['id']
        # Another city, a town of their own, another full name, or someone from their own circle: not even offered.
        assert same_person.offered(data | {'id': 'london'}, sheet, there) is None
        assert same_person.offered(data | {'town': 'other'}, sheet, there) is None
        assert same_person.offered(data, sheet | {'full': f"{sheet['name']} Otherwise"}, there) is None
        assert same_person.offered(data, sheet | {'host': twin['id']}, there) is None


def test_someone_written_with_the_name_of_someone_met_is_them(client, clock):
    _mira, _person = met_someone(client, clock)
    known = {person['key'] for person in ok(client.get('/api/life/townsfolk'))}
    sheet = met_in_story(client, clock, known)
    made = another(client, sheet['full'], personality='Dry.')
    assert made['townsfolk_key'] == sheet['key'] and made['version']['definition']['personality'] == 'Dry.'
    assert made['version']['definition']['history_together'] == 'Has met the user in person once.'
    # Not them after all: the companion stays, as written.
    parted = ok(client.post('/api/companion/cast/part', json={'companion_id': made['id']}))
    assert parted['id'] == made['id'] and parted['townsfolk_key'] is None
    assert parted['version']['definition']['history_together'] == ''


def test_a_first_name_alone_or_another_city_is_someone_new(client, clock):
    mira, _person = met_someone(client, clock)
    sheet = met_in_story(client, clock, {person['key'] for person in ok(client.get('/api/life/townsfolk'))})
    assert ' ' in sheet['full']
    assert another(client, sheet['name'])['townsfolk_key'] is None
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    assert another(client, sheet['full'], home_city='london', timezone='Europe/London')['townsfolk_key'] is None
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    assert another(client, '')['townsfolk_key'] is None


def test_joining_someone_met_around_town_counts_those_meetings(client, clock, monkeypatch):
    mira, person = met_someone(client, clock)
    with monkeypatch.context() as patch:
        patch.setattr(same_person, 'recognise', lambda *_args: None)
        twin = another(client, person['full'])
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    mine = next(item for item in ok(client.get('/api/life/townsfolk')) if item['key'] == person['key'])
    assert mine['same_as']['id'] == twin['id']
    joined = ok(client.post('/api/companion/cast/join', json={'key': person['key'], 'companion_id': twin['id']}))
    assert 'Has crossed paths with Mira' in joined['version']['definition']['history_together']
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    town = ok(client.get('/api/life/townsfolk'))
    assert person['key'] not in {item['key'] for item in town}
    assert next(item for item in town if item['cast'] == twin['id'])['times'] >= mine['times']
    with client.app.state.database.connect() as connection:
        with pytest.raises(cast.DomainError):
            cast.candidate(connection, person['key'], clock.now())


def test_a_companion_has_one_personality_in_town_and_on_their_character_page(client, clock, monkeypatch):
    """The town drew its own for them, which could say the opposite (Yasuo "Tries anything", 2026-12-26)."""
    mira, person = met_someone(client, clock)
    listed = {item['key']: item for item in ok(client.get('/api/life/townsfolk'))}
    assert listed[person['key']]['temperament'] and listed[person['key']]['companion_id'] is None
    with monkeypatch.context() as patch:
        patch.setattr(same_person, 'recognise', lambda *_args: None)
        twin = another(client, person['full'], personality='Shy, blunt, set in their ways.', flaws=['Never asks for help.'])
    page = ok(client.post('/api/companion/personality', json={'definition': twin['version']['definition']}))
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    ok(client.post('/api/companion/cast/join', json={'key': person['key'], 'companion_id': twin['id']}))
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    town = {item['key']: item for item in ok(client.get('/api/life/townsfolk'))}
    mine = town[f"cast:{twin['id']}"]
    assert mine['personality'] == page and mine['companion_id'] == twin['id']
    assert mine['personality']['sliders']['social'] == {'level': 0, 'source': 'idea'}
    assert (mine['temperament'], mine['quirk'], mine['desire']) == (None, None, None)
    assert mine['flaw'] in (None, 'Never asks for help')
    assert all(town[key] == item for key, item in listed.items() if key in town), 'Everyone else keeps the app\'s pick.'
    one = ok(client.get('/api/life/townsfolk/person', params={'key': mine['key']}))
    assert one['personality'] == page and (one['now'] is None or one['now']['mood'] is None)
    # Mira's own notes on them in chat say the same.
    with client.app.state.database.connect() as connection:
        notes = dict(encounters.context_lines(connection, characters.current(connection), clock.now()))
    told = notes[mine['key']]
    assert 'Prefers familiar places and routines' in told and 'Says what they think even when it stings' in told
    drawn = listed[person['key']]
    assert drawn['temperament'] not in told.split("You've crossed paths")[0] and drawn['quirk'] not in told
    assert all(drawn['quirk'] in notes[key] for key, drawn in listed.items() if key in notes)
