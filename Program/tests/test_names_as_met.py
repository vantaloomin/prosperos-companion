"""Someone met keeps the surname they were met by, whoever's chat is open (companion/life/network.py `called`)."""
import pytest
from test_cast import ok
from test_import_known import definition_of, met_in_story
from test_social_circle import make

from companion import story_people
from companion.characters import current
from companion.life import network
from companion.world import townsfolk


def sheet_now(client, key):
    with client.app.state.database.connect() as connection:
        return townsfolk.find(network.city(connection, current(connection)), key)


@pytest.mark.parametrize('resident', [False, True])
def test_a_surname_stays_when_a_companion_who_shares_it_opens(client, clock, resident):
    mira = make(client, 'Warm and curious.')
    sheet = met_in_story(client, clock)
    if resident:
        database = client.app.state.database
        with database.connect(write=True) as connection:
            data = network.city(connection, current(connection))
            sheet = townsfolk.residents(data, data['neighborhoods'][0]['id'])[0]
            story_people.meet(connection, sheet, data['id'], database.now(), clock.now().date())
    surname = sheet['full'].removeprefix(f"{sheet['name']} ")
    ok(client.post('/api/companion/another', json={'name': f'Tove {surname}', 'timezone': 'America/New_York',
                                                    'home_city': 'baltimore'}))
    assert definition_of(client)['name'] == f'Tove {surname}'  # Theirs is the chat that is open.
    assert sheet_now(client, sheet['key'])['full'] == sheet['full']
    drafted = ok(client.get('/api/companion/cast/draft', params={'key': sheet['key']}))
    assert drafted['definition']['name'] == sheet['full']
    ok(client.post('/api/companion/cast/focus', json={'companion_id': mira['id']}))
    assert sheet_now(client, sheet['key'])['full'] == sheet['full']


def test_a_stranger_still_never_has_the_companions_surname_and_another_town_is_not_mixed_up(client, clock):
    make(client, 'Warm and curious.')
    sheet = met_in_story(client, clock)
    with client.app.state.database.connect(write=True) as connection:
        data = network.city(connection, current(connection))
        surname = sheet['full'].removeprefix(f"{sheet['name']} ")
        assert townsfolk.find({**data, 'called': {}, 'kin': [surname]}, sheet['key'])['full'] != sheet['full']
        assert townsfolk.find({**data, 'called': {sheet['key']: 'Somebody Else'}}, sheet['key'])['full'] == sheet['full']
