"""A new companion's life dealt by rules: no text model needed, and nobody added after the draft was shown."""
import asyncio
import json

import pytest
from test_drafting import GOOD, connect, replying

from companion import consequences, dealt, drafting
from companion.identity import CLIENT_HEADER
from companion.life import kids
from companion.models import CharacterDefinition
from companion.world import catalog, intimacy, looks


def deal(client, **picks):
    response = client.post('/api/companion/draft/deal', json=picks)
    assert response.status_code == 200, response.text
    return response.json()['definition']


@pytest.fixture
def parent(monkeypatch):
    """Kids are on, and the engine gives everyone it may a child."""
    rolled = consequences.roll
    monkeypatch.setattr(kids, 'ACTIVE', True)
    monkeypatch.setattr(consequences, 'roll', lambda seed, found: int(found[1]['odds'] > 0) if seed.startswith('kids:has')
                        else rolled(seed, found))


def test_a_whole_person_without_a_model(client):
    found = deal(client, home_city='baltimore', timezone='UTC')
    assert found['name'] and found['identity'] and found['personality'] and found['voice'] and found['background']
    assert found['home_city'] == 'baltimore' and found['timezone'] == 'America/New_York'
    assert found['schedule'] and found['family_told'] and not found['history_together']
    assert client.post('/api/companion', json=found).status_code == 200


def test_the_picks_win(client):
    for age, low, high in (('twenties', 20, 29), ('sixty or older', 60, 120)):
        for pronouns in ('she/her', 'he/him'):
            found = deal(client, name='Ro Vance', age=age, pronouns=pronouns, home_city='baltimore', relationship='mentor')
            assert found['name'] == 'Ro Vance' and found['relationship'] == 'mentor'
            assert low <= intimacy.own_age(found) <= high
            assert looks.pronouns_of(found) == pronouns


def test_an_idea_and_vibe_lead(client):
    found = deal(client, idea='A registered nurse who is trying to get back into running', vibe='Blunt', home_city='baltimore')
    assert 'registered nurse who is trying to get back into running.' in found['identity']
    assert found['money']['career'] == 'registered-nurse'
    assert any(block['kind'] == 'work' for block in found['schedule'])
    assert found['personality'].startswith('Blunt. ')


def test_anywhere_still_gets_a_home(client):
    assert catalog.cities()[deal(client, timezone='America/Chicago')['home_city']]['timezone'].startswith('America/')


def test_every_shipped_city_can_deal_someone(client):
    for city in catalog.cities():
        found = deal(client, home_city=city)
        assert found['home_city'] == city and found['schedule'], city


def rest(client, **form):
    response = client.post('/api/companion/draft/rest', json=form)
    assert response.status_code == 200, response.text
    return response.json()['definition']


def test_a_name_alone_is_enough_for_the_form(client):
    found = rest(client, name='Sam Ortiz', timezone='America/New_York', starting_closeness=3)
    assert found['name'] == 'Sam Ortiz' and found['starting_closeness'] == 3
    assert found['home_city'] and found['identity'] and found['schedule']


@pytest.mark.parametrize('identity, career', [
    ('31. A registered nurse who hates mornings.', 'registered-nurse'),
    ('31. Runs a lighthouse nobody visits.', ''), ('70. Retired and restless.', '')])
def test_the_users_words_stay_and_decide_the_week(client, identity, career):
    found = rest(client, name='Sam', identity=identity, home_city='baltimore', interests=['maps'])
    assert found['identity'] == identity and found['interests'] == ['maps']
    assert found['money']['career'] == career and found['schedule']


def test_someone_with_no_work_said_gets_a_job_that_shows(client):
    found = rest(client, name='Sam', identity='31. Grew up on a boat.', home_city='baltimore')
    assert found['identity'].startswith('31. Grew up on a boat. Works as a')
    assert found['money']['career'] and found['schedule']


def test_a_child_is_in_the_draft_and_the_same_one_after_saving(client, provider, parent):
    connect(client)
    provider.respond = replying(json.dumps(GOOD | {'identity': 'Dana is 44, a night-shift nurse who lives alone.'}))
    draft = client.post('/api/companion/draft', json={'home_city': 'baltimore'}).json()['definition']
    found = kids.described(draft)
    assert len(found['kids']) == 1 and found['kids'][0]['name'] in draft['background']
    assert found['pattern'] == 'weekends'
    client.post('/api/companion', json=draft).raise_for_status()
    client.get('/api/life/circle').raise_for_status()
    view = client.get('/api/life/steps/kids').json()
    drafted, [saved] = found['kids'][0], view['kids']
    # A given name can be two words (Huu Thang), so the family name after it is what is left aside.
    assert f"{saved['name']} ".startswith(f"{drafted['name']} ")
    assert (saved['age'], saved['pronouns']) == (drafted['age'], drafted['pronouns'])


def test_nobody_is_added_after_a_draft_without_children(client, parent):
    draft = deal(client, home_city='baltimore', age='forties')
    draft['background'] = 'Grew up here.'
    client.post('/api/companion', json=draft).raise_for_status()
    client.get('/api/life/circle').raise_for_status()
    assert client.get('/api/life/steps/kids').json()['shown'] is False


@pytest.mark.parametrize('said', ['Never wanted kids.', 'Has two teenage daughters.', 'Wants kids someday.'])
def test_what_is_said_about_children_stands(app, parent, said):
    definition = CharacterDefinition(name='Dana Reyes', identity='41, a nurse.', background=said).model_dump()
    with app.state.database.connect() as connection:
        assert dealt.with_family(connection, definition, None, 'x')['background'] == said


def test_chosen_pronouns_win_over_the_words():
    definition = {'identity': 'She is 30 and her dog is old.', 'pronouns': 'they/them'}
    assert looks.pronouns_of(definition) == 'they/them' and intimacy.who(definition) == 'nonbinary'


def test_cancelling_a_draft_stops_the_model(app, monkeypatch):
    """The page drops the request; the work behind it is cancelled through the app's own middleware."""
    stopped = asyncio.Event()

    async def writing(*args, **kwargs):
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()

    monkeypatch.setattr(drafting, 'draft', writing)

    async def drop():
        messages = [{'type': 'http.request', 'body': b'{}', 'more_body': False}]

        async def receive():
            if messages:
                return messages.pop()
            await asyncio.sleep(0.1)
            return {'type': 'http.disconnect'}

        async def send(message):
            pass

        scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1', 'method': 'POST', 'scheme': 'http',
                 'path': '/api/companion/draft', 'raw_path': b'/api/companion/draft', 'query_string': b'', 'root_path': '',
                 'client': ('127.0.0.1', 1), 'server': ('127.0.0.1', 8775),
                 'headers': [(b'host', b'127.0.0.1:8775'), (b'content-type', b'application/json'),
                             (CLIENT_HEADER.lower().encode(), b'workspace')]}
        await asyncio.wait_for(app(scope, receive, send), 5)

    asyncio.run(drop())
    assert stopped.is_set()
