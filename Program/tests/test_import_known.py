"""A card for someone the user already knows: met around town or in the story, or a companion (companion/imports/known.py)."""
import copy

import pytest
from test_bring_characters import CARD, as_json
from test_cast import chatty, met_someone, ok  # noqa: F401 - `chatty` is a fixture
from test_import_picks import MARINARA, books, bring, inspect
from test_story_family import mom  # noqa: F401 - `mom` is a fixture

from companion import story_people
from companion.imports import known
from companion.world import townsfolk

pytestmark = pytest.mark.usefixtures('chatty')


def named(name, card=CARD, **data):
    card = copy.deepcopy(card)
    (card['data']['data'] if card is not CARD and 'type' in card else card['data']).update({'name': name, **data})
    return as_json(card)


def met_in_story(client, clock, skip=()):
    """Someone from town the user has met in their story, and only there."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        from companion.characters import current
        from companion.life import network
        data = network.city(connection, current(connection))
        sheet = next(sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'])
                     if sheet['key'] not in skip)
        story_people.meet(connection, sheet, data['id'], database.now(), clock.now().date(), ['They shook hands.'])
    return sheet


def definition_of(client):
    return ok(client.get('/api/companion'))['companion']['version']['definition']


@pytest.mark.parametrize('card, full, given, same', [
    ('Yasuo', 'Yasuo', 'Yasuo', True), ('yasuo ', 'Yasuo', 'Yasuo', True), ('Yasuo the Unforgiven', 'Yasuo', 'Yasuo', True),
    ('Dana', 'Dana Reyes', 'Dana', True), ('Dana Kim', 'Dana Reyes', 'Dana', False), ('', 'Yasuo', 'Yasuo', False),
    ('Miss Fortune', 'Miss Fortune', 'Miss Fortune', True), ('Miss Ann', 'Miss Fortune', 'Miss Fortune', False)])
def test_whose_name_a_card_has(card, full, given, same):
    assert known.same(card, full, given) is same


def test_a_card_for_someone_met_in_the_story_becomes_them(client, clock):
    _mira, someone = met_someone(client, clock)
    sheet = met_in_story(client, clock, {person['key'] for person in ok(client.get('/api/life/townsfolk'))})
    file = named(sheet['full'], personality='Dry, protective.', description='{{char}} is a night nurse.')
    found = inspect(client, 'card.json', file)
    assert found['already'] is None
    assert found['met'] == [{'key': sheet['key'], 'name': sheet['full'], 'given': sheet['name'], 'how': 'story', 'by': None}]
    before = ok(client.get('/api/companion/cast/draft', params={'key': sheet['key']}))['definition']

    made = bring(client, 'card.json', file)
    after = made['companion']['version']['definition']
    assert made['companion']['townsfolk_key'] == sheet['key'] and made['met']['name'] == sheet['name']
    assert made['stepped_back'] == 'Mira' and made['book']['owner'] == sheet['full']
    # The card says who they are; the life they were met in stays.
    assert after['background'].startswith(f"{sheet['full']} is a night nurse") and after['personality'] == 'Dry, protective.'
    assert after['flaws'] == [] and 'long shift' in after['voice'] and after['sees_self'] == ''
    for key in ('name', 'identity', 'history_together', 'starting_closeness', 'money', 'location', 'relationship', 'looks'):
        assert after[key] == before[key], key
    assert 'Has met the user in person once' in after['history_together']
    # One person everywhere: the story still has the meeting, and nobody was added beside them.
    with client.app.state.database.connect() as connection:
        assert story_people.known(connection)[sheet['key']]['meetings'] == 1
    members = ok(client.get('/api/companion/cast'))['members']
    assert [member['name'] for member in members] == ['Mira', sheet['full']] and members[0]['main']
    # And it can be taken back, like any start.
    assert client.post('/api/companion/cast/undo', json={'companion_id': made['companion']['id']}).status_code == 200
    assert inspect(client, 'card.json', file)['met'][0]['key'] == sheet['key']


def test_someone_met_around_town_and_the_users_word_that_it_is_someone_else(client, clock):
    mira, someone = met_someone(client, clock)
    file = named(someone['full'])
    met = inspect(client, 'card.json', file)['met']
    assert met[0]['key'] == someone['key'] and (met[0]['how'], met[0]['by']) == ('town', 'Mira')
    new = bring(client, 'card.json', file, {'who': 'new'})
    assert new['met'] is None and new['companion']['townsfolk_key'] is None
    # Now a companion has the name too, and the person Mira met can still be picked.
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    picked = bring(client, 'card.json', file, {'who': someone['key']})
    assert picked['companion']['townsfolk_key'] == someone['key']
    assert bring(client, 'card.json', file, {'who': 'town:nowhere:x:1'}, 404)


def test_a_cards_own_age_and_silence_on_pronouns(client, clock):
    _mira, someone = met_someone(client, clock)
    before = ok(client.get('/api/companion/cast/draft', params={'key': someone['key']}))['definition']
    made = bring(client, 'card.json', named(someone['full'], description='{{char}} is a 41-year-old sailor.', personality=''))
    after = made['companion']['version']['definition']
    assert not after['identity'][:1].isdigit() and after['looks']['age'] is None and 'age' not in after['looks']['drawn']
    from companion.world import looks
    assert looks.pronouns_of(after) == looks.pronouns_of(before)


@pytest.mark.parametrize('text, gives', [
    ('He is thirty years old.', True), ('A 41-year-old sailor', True), ('Age: 29', True), ('in his early thirties', True),
    ('23 yo', True), ('He has guarded the bridge for years.', False), ('An old friend of the user.', False)])
def test_a_card_that_gives_an_age(text, gives):
    assert bool(known.AGE.search(text)) is gives


def test_a_card_for_a_companion_updates_them_and_keeps_the_rest(client, companion):
    before = definition_of(client)
    file = named(before['name'], MARINARA)
    found = inspect(client, 'card.json', file)
    assert found['already']['id'] == companion['id'] and found['met'] == []
    made = bring(client, 'card.json', file)
    assert made['updated'] == {'id': companion['id'], 'name': before['name']} and made['companion'] is None
    assert made['stepped_back'] is None and made['book']['owner'] == before['name'] and 'Dana lore' in books(client)
    now = ok(client.get('/api/companion'))['companion']
    after = now['version']['definition']
    assert now['id'] == companion['id'] and now['version']['number'] == companion['version']['number'] + 1
    assert after['appearance'] == 'Short dark hair.' and 'Grew up by the docks.' in after['background']
    for key in ('name', 'identity', 'schedule', 'relationship', 'history_together', 'timezone'):
        assert after[key] == before[key], key
    assert len(ok(client.get('/api/companion/cast'))['members']) == 1


# Someone who lives here, whom the user has not met ------------------------------------------------------

def in_grandport(client):
    return ok(client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC', 'home_city': 'grandport',
                                                  'personality': 'Warm and curious.'}))


@pytest.mark.parametrize('alone', [False, True])
def test_a_card_for_a_well_known_person_not_met_yet_is_them(client, alone):
    """A pack's Yasuo and the card's stood side by side until the two had met (found building #768)."""
    if alone:
        with client.app.state.database.connect(write=True) as connection:
            connection.execute("UPDATE persona SET home_city_id='grandport' WHERE id=1")
    else:
        in_grandport(client)
    file = named('Freydis', description='{{char}} is a clerk who counts everything twice.', personality='Wry.')
    found = inspect(client, 'card.json', file)['met']
    assert [(item['name'], item['how'], item['by']) for item in found] == [('Freydis', 'known', 'Grandport')]
    made = bring(client, 'card.json', file)
    after = made['companion']['version']['definition']
    assert made['companion']['townsfolk_key'] == found[0]['key'] and made['met']['name'] == 'Freydis'
    # Their life here, the card's words, and nothing shared with the user yet.
    assert after['home_city'] == 'grandport' and 'guild clerk' in after['identity'] and after['personality'] == 'Wry.'
    assert after['history_together'] == '' and after['starting_closeness'] == 1
    with client.app.state.database.connect() as connection:
        from companion import story, story_family
        from companion.characters import current
        from companion.life import network
        assert current(connection)['id'] == made['companion']['id']
        data = network.city(connection, current(connection))
        assert found[0]['key'] in story.town_cast(connection, data)['own']
        assert found[0]['key'] in {sheet['key'] for sheet in story_family.notables(data)}
    if not alone:
        assert client.post('/api/companion/cast/undo', json={'companion_id': made['companion']['id']}).status_code == 200
        assert inspect(client, 'card.json', file)['met'] == found
        assert bring(client, 'card.json', file, {'who': 'new'})['companion']['townsfolk_key'] is None


def test_a_card_for_someone_in_a_companions_circle_is_them_by_their_full_name(client, mom):  # noqa: F811
    assert inspect(client, 'card.json', named('Lestara'))['met'] == []  # A first name alone could be anyone's.
    file = named('Lestara Lee')
    found = inspect(client, 'card.json', file)['met']
    assert [(item['key'], item['how'], item['by']) for item in found] == [(mom['key'], 'circle', "Mira's mom")]
    made = bring(client, 'card.json', file, {'who': mom['key']})
    after = made['companion']['version']['definition']
    assert made['companion']['townsfolk_key'] == mom['key'] and after['starting_closeness'] == 1
    assert after['history_together'] == "You have not met in person yet. Lestara is Mira's mom."


def test_a_card_for_someone_only_another_companion_has_met(client, clock):
    mira, someone = met_someone(client, clock)
    other = ok(client.post('/api/companion/another', json={'name': 'Tove Brandt', 'timezone': 'America/New_York',
                                                            'home_city': 'baltimore'}))
    assert other['id'] != mira['id']
    file = named(someone['full'])
    found = inspect(client, 'card.json', file)['met']
    assert (found[0]['key'], found[0]['how'], found[0]['by']) == (someone['key'], 'town', 'Mira')
    made = bring(client, 'card.json', file)['companion']
    assert made['townsfolk_key'] == someone['key'] and 'Mira' in made['version']['definition']['history_together']
