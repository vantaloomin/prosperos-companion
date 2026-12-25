"""Someone met who becomes part of a companion's life (companion/life/known_people.py)."""
import pytest
from test_groups import companion_named, ok
from test_shared_people import system

from companion import story, story_people
from companion.characters import by_id, current
from companion.life import encounters, known_people, network
from companion.memory import pairs
from companion.world import townsfolk


@pytest.fixture
def companion(client):
    return ok(client.post('/api/companion', json={'name': 'Yasuo Hart', 'timezone': 'America/New_York',
                                                  'home_city': 'baltimore'}))


@pytest.fixture
def yone(client, companion):
    """A townsperson the user has met in the Story and no companion has."""
    database = client.app.state.database
    # Not a namesake of someone in the companion's own circle (a mom called Kelly), whom the chat names as well.
    taken = {person['name'].split()[0] for person in ok(client.get('/api/life/circle'))}
    with database.connect(write=True) as connection:
        data = network.city(connection, current(connection))
        sheet = next(sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'])
                     if sheet['name'] not in taken)
        now = database.clock.now()
        story_people.meet(connection, sheet, data['id'], now.isoformat(), now.date())
    return sheet


def add(client, key, role):
    return ok(client.post('/api/life/circle/shared', json={'person_id': key, 'role': role}))


def known(client) -> list[dict]:
    return [person for person in ok(client.get('/api/life/circle')) if person.get('known')]


def web_link(client, a, b):
    links = ok(client.get('/api/life/web'))['links']
    return next((link['label'] for link in links if {link['source'], link['target']} == {a, b}), None)


def test_someone_met_in_the_story_becomes_a_brother(client, companion, yone):
    offered = ok(client.get('/api/life/circle/shareable'))
    mine = next(person for person in offered if person['id'] == yone['key'])
    assert (mine['full_name'], mine['how'], mine['group']) == (yone['full'], 'You met in Story', "People you've met")

    added = add(client, yone['key'], 'Brother')
    assert (added['name'], added['role'], added['known']['how']) == (yone['name'], 'brother', 'You met in Story')
    assert [person['key'] for person in known(client)] == [yone['key']]
    assert yone['key'] not in {person['id'] for person in ok(client.get('/api/life/circle/shareable'))}
    assert f"- {yone['name']} (brother)" in system(client)
    assert web_link(client, f"companion:{companion['id']}", yone['key']) == 'brother'

    assert ok(client.put(f"/api/life/circle/shared/{added['id']}", json={'role': 'friend'}))['role'] == 'friend'
    ok(client.post(f"/api/life/circle/shared/{added['id']}/remove", json={}))
    assert not known(client) and f"- {yone['name']} (" not in system(client)
    assert client.post(f"/api/life/circle/shared/{added['id']}/remove", json={}).status_code == 404


def test_only_someone_met_can_be_added(client, companion, yone):
    place, slot = yone['key'].rsplit(':', 1)
    data = {'person_id': f"{place}:{'0' if slot == '1' else '1'}", 'role': 'friend'}
    assert client.post('/api/life/circle/shared', json=data).status_code == 404


def test_someone_a_companion_met_is_one_person_in_the_chat(client, companion, yone, monkeypatch):
    monkeypatch.setattr(encounters, 'ACTIVE', True)
    met = {yone['key']: [{'place': 'Daily Grind', 'local_date': '2026-10-01', 'met_at': '2026-10-01T12:00:00Z'}]}
    monkeypatch.setattr(encounters, 'counts', lambda *_args, **_more: met)
    assert "You've crossed paths once" in system(client)
    add(client, yone['key'], 'brother')
    assert "You've crossed paths once" not in system(client) and f"- {yone['name']} (brother)" in system(client)
    assert web_link(client, f"companion:{companion['id']}", yone['key']) == 'brother'


def test_two_companions_can_both_know_them(client, companion, yone):
    billy = companion_named(client, 'Billy Hart')
    add(client, yone['key'], 'brother')
    ok(client.post('/api/companion/cast/focus', json={'companion_id': billy}))
    add(client, yone['key'], 'friend')
    assert web_link(client, f'companion:{billy}', yone['key']) == 'friend'
    assert web_link(client, f"companion:{companion['id']}", yone['key']) == 'brother'


def test_the_story_knows_whose_brother_they_are(client, companion, yone):
    add(client, yone['key'], 'brother')
    database = client.app.state.database
    with database.connect() as connection:
        data = story.city_data(connection, network.city(connection, current(connection))['id'])
        now = database.clock.now()
        found = {'sheet': yone, 'place': yone['place'], 'doing': 'at home', 'mood': '',
                 'in_life': known_people.who_knows(connection, yone['key'])}
        first = companion['version']['definition']['name'].split()[0]
        assert f" {first}'s brother." in story.person_line(found, yone['place'], data)
        view = {'known': {}, 'place': yone['place'], 'data': data, 'now': now}
        assert story.seen(found, view, companion['id']) == f"{yone['name']}, your brother"
        assert 'brother' not in story.seen(found, view, 'someone else')


def test_a_brother_who_becomes_a_companion_is_still_a_brother(client, companion, yone):
    add(client, yone['key'], 'brother')
    drafted = ok(client.get('/api/companion/cast/draft', params={'key': yone['key']}))
    ok(client.post('/api/companion/cast/switch', json={'key': yone['key'], 'definition': drafted['definition']}))
    database = client.app.state.database
    with database.connect() as connection:
        became = current(connection)
        assert became['townsfolk_key'] == yone['key']
        found = pairs.ties(connection, by_id(connection, companion['id']), database.clock.now())
        assert [tie['companion_id'] for tie in found] == [became['id']] and found[0]['how'].endswith("'s brother")
        assert found[0]['feels']['level'] >= pairs.FAMILY_FLOOR
        assert not known_people.rows(connection, companion['id'])


def test_the_app_made_mom_steps_aside_for_someone_met(client, companion, yone):
    made = ok(client.get('/api/life/circle'))[0]
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE circle_people SET role='mom' WHERE id=?", (made['id'],))
    added = add(client, yone['key'], 'mom')
    assert made['name'] in [item['name'] for item in added['made_room']]
    listed = {person['id']: person for person in ok(client.get('/api/life/circle?include_removed=true'))}
    assert listed[made['id']]['made_room_for'] == yone['full']
    ok(client.post(f"/api/life/circle/shared/{added['id']}/remove", json={}))
    assert made['id'] in {person['id'] for person in ok(client.get('/api/life/circle'))}


def test_they_keep_the_name_they_were_met_by(client, companion, yone):
    with client.app.state.database.connect(write=True) as connection:  # Met while another companion's chat was open.
        connection.execute("UPDATE story_people SET name=? WHERE key=?", (f"{yone['name']} Metlast", yone['key']))
    assert add(client, yone['key'], 'friend')['full_name'] == f"{yone['name']} Metlast"
