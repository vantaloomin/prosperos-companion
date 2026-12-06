"""Bystanders (tester, 2026-12-06): on a date in the Story, the diners the narrator named in passing knew the user
and not the companion sitting with them."""
from test_story import ok, say
from test_story_cast import at_work, script
from test_story_visits import barkeep, leave  # noqa: F401

from companion import story, story_people


def around(client, monkeypatch):
    """Two townsfolk put at the bar with Mira, whoever the hour's rules would have there."""
    database = client.app.state.database
    with database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        moment = story.local_moment(data, database.clock.now())
        people = [person for place in data['places'] for person in story.present(connection, data, place['id'], moment)]
    monkeypatch.setattr(story, 'present', lambda *_args: people[:2])
    return [person['sheet'] for person in people[:2]]


def met(client):
    return {person['key'] for person in ok(client.get('/api/story'))['people']}


def links(client, key):
    web = ok(client.get('/api/life/web'))
    names = {node['id']: node['name'] for node in web['nodes']}
    return {(names[link['source'] if link['target'] == key else link['target']], link['label'])
            for link in web['links'] if key in (link['source'], link['target'])}


def test_someone_the_narrator_only_names_beside_a_companion_is_not_met(client, barkeep, provider, monkeypatch):  # noqa: F811
    at_work(client)
    them = around(client, monkeypatch)[0]
    script(provider, f'The bar hums. At the far end, {them["name"]} nurses a drink and minds their own business.',
           'Mira grins. "You came."')
    say(client, 'I lean on the bar. "Mira, how is the night going?"', 'story-0001')
    assert met(client) == set()


def test_someone_met_beside_a_companion_knows_the_companion_too(client, barkeep, provider, monkeypatch):  # noqa: F811
    at_work(client)
    them, other = around(client, monkeypatch)[:2]
    # The narrator has them give their name: then they have met, and Mira was there.
    script(provider, f'"I\'m {them["name"]}," says the regular on the next stool, tipping a glass your way.',
           'Mira laughs. "Don\'t encourage them."')
    say(client, 'I nod to the person beside me. "Mira, who is this?"', 'story-0001')
    assert met(client) == {them['key']}
    assert links(client, them['key']) == {('You', 'met in your story'), ('Mira', 'met at Club Charles')}
    # Or the user uses their name.
    script(provider, 'The room is loud tonight.', 'Mira shrugs.')
    say(client, f'I wave at {other["name"]}.', 'story-0002')
    assert met(client) == {them['key'], other['key']}


def test_someone_met_without_the_companion_knows_only_the_user(client, barkeep, provider, monkeypatch):  # noqa: F811
    at_work(client)
    them = around(client, monkeypatch)[0]
    leave(client)
    database = client.app.state.database
    with database.connect(write=True) as connection:
        story_people.meet(connection, them, 'baltimore', database.now(), database.clock.now().date())
    assert links(client, them['key']) == {('You', 'met in your story')}
