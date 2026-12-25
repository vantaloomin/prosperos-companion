"""Story mode: a narrator for the user's own story around the cities, apart from the companion (companion/story.py)."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from conftest import Chunk, send
from test_drafting import connect
from test_social_circle import make

from companion import story, story_people
from companion.memory.context import NOTE_CLOSE


def test_the_story_is_there_in_every_world_with_no_switch(client):
    assert client.get('/api/story').status_code == 200
    assert 'story_mode' not in client.get('/api/settings').json()


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def say(client, text, client_id):
    return ok(client.post('/api/story/messages', json={'text': text, 'client_id': client_id}))


def busy_place(client, clock):
    """A Baltimore place with someone there now, moving the clock on by hours until there is one."""
    for _hour in range(48):
        with client.app.state.database.connect() as connection:
            data = story.city_data(connection, 'baltimore')
            moment = story.local_moment(data, clock.now())
            for place in data['places']:
                if people := story.present(connection, data, place['id'], moment):
                    return place, people
        clock.instant = clock.now() + timedelta(hours=1)
    raise AssertionError('Nobody is anywhere in Baltimore for two days.')


def test_the_story_starts_in_the_companions_city_and_needs_a_model(client, clock):
    make(client, 'Warm and curious.')
    opened = ok(client.get('/api/story'))
    assert opened['ready'] is False and opened['messages'] == []
    scene = opened['scene']
    assert scene['city']['name'] == 'Baltimore' and scene['place']['kind'] == 'cafe'
    assert scene['local_time'] and any(place['id'] == scene['place']['id'] for place in scene['places'])

    refused = client.post('/api/story/messages', json={'text': 'I look around.', 'client_id': 'story-0001'})
    assert refused.status_code == 409 and refused.json()['code'] == 'no_connection'
    # The message is kept, and is answered when it is sent again with a model connected.
    connect(client)
    sent = say(client, 'I look around.', 'story-0001')
    assert sent['reply']['role'] == 'narrator' and sent['reply']['status'] == 'complete'
    assert [message['role'] for message in ok(client.get('/api/story'))['messages']] == ['user', 'narrator']
    assert ok(client.get('/api/story'))['ready'] is True


def test_the_narrator_is_given_the_scene_and_the_companion_never_sees_the_story(client, clock, provider):
    make(client, 'Warm and curious.')
    connect(client)
    place, people = busy_place(client, clock)
    moved = ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}))
    assert moved['scene']['place']['id'] == place['id'] and moved['messages'][-1]['role'] == 'scene'
    # The screen says who is around without names the user has not been given.
    around = moved['scene']['around']
    assert len(around) == len(people) and all(person['sheet']['full'] not in ' '.join(around) for person in people)

    provider.replies = [[Chunk('The door chimes behind you.'), Chunk('', 'stop')]]
    say(client, 'I order a coffee and the secret password is plum.', 'story-0001')
    request = provider.requests[-1]
    assert 'You are the narrator of an open-ended story' in request['system']
    assert f"Place: {place['name']}" in request['prompt'] and 'Weather:' in request['prompt']
    # Named spots inside the place are detail for the narrator and the screen (companion/world/inside.py).
    spots = moved['scene']['place']['spots']
    assert spots and f"Spots here, for detail only (nobody moves between them): {', '.join(spots)}." in request['prompt']
    assert all(person['sheet']['full'] in request['prompt'] for person in people)
    # The scene stands with the latest line, not in the system prompt, so the start of the prompt can be reused.
    assert 'Place:' not in request['system'] and f'{NOTE_CLOSE}\n[You arrive at' in request['messages'][0]['content']
    assert 'secret password is plum' in request['messages'][-1]['content']

    send(client, 'Hi Mira!', 'client-0001')
    chat = provider.requests[-1]
    assert 'plum' not in chat['system'] and all('plum' not in message['content'] for message in chat['messages'])
    assert 'narrator' not in chat['system']


def test_moving_to_another_city_and_unknown_places(client, clock):
    make(client, 'Warm and curious.')
    moved = ok(client.put('/api/story/scene', json={'city_id': 'new-york'}))
    assert moved['scene']['city']['name'] == 'New York' and moved['messages'][-1]['text'].endswith('New York.')
    # Choosing where the story already is adds nothing.
    again = ok(client.put('/api/story/scene', json={'city_id': 'new-york', 'place_id': moved['scene']['place']['id']}))
    assert len(again['messages']) == 1
    assert client.put('/api/story/scene', json={'city_id': 'new-york', 'place_id': 'nowhere'}).status_code == 404
    assert client.put('/api/story/scene', json={'city_id': 'atlantis'}).status_code == 404


def test_the_narrator_stays_in_the_story_unless_the_user_steps_out(client, clock, provider):
    connect(client)
    provider.replies = [[Chunk('As an AI language model, I cannot taste coffee. '), Chunk('The coffee is bitter.'),
                         Chunk('', 'stop')]]
    first = say(client, 'I taste the coffee.', 'story-0001')
    assert first['reply']['text'] == 'The coffee is bitter.'
    # Sending the same message again returns the same reply, without asking the model twice.
    count = len(provider.requests)
    assert say(client, 'I taste the coffee.', 'story-0001')['reply']['id'] == first['reply']['id']
    assert len(provider.requests) == count

    provider.replies = [[Chunk("I'm an AI language model writing the narrator."), Chunk('', 'stop')]]
    honest = say(client, 'OOC: what are you?', 'story-0002')
    assert 'AI language model' in honest['reply']['text']
    assert 'out of character' in provider.requests[-1]['system']


def test_a_failed_reply_can_be_told_again_and_the_pages_cleared(client, clock, provider):
    connect(client)
    provider.replies = [[Chunk('', 'stop')]]
    failed = say(client, 'I wave at the barista.', 'story-0001')
    assert failed['reply']['status'] == 'failed' and failed['reply']['error']
    provider.replies = [[Chunk('The barista waves back.'), Chunk('', 'stop')]]
    retold = ok(client.post('/api/story/retry'))
    assert retold['reply']['text'] == 'The barista waves back.'
    roles = [(message['role'], message['status']) for message in ok(client.get('/api/story'))['messages']]
    assert roles == [('user', 'complete'), ('narrator', 'complete')]

    cleared = ok(client.delete('/api/story'))
    assert cleared['messages'] == [] and cleared['scene']['place']
    assert client.post('/api/story/retry').status_code == 409


def test_people_named_in_the_story_are_met_and_remembered(client, clock, provider):
    make(client, 'Warm and curious.')
    connect(client)
    place, people = busy_place(client, clock)
    ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}))
    them = people[0]['sheet']
    provider.replies = [[Chunk('Nobody looks up.'), Chunk('', 'stop')],
                        [Chunk(f'"I\'m {them["name"]}," they say, wiping the counter. "New here?"'), Chunk('', 'stop')]]
    say(client, 'I sit down.', 'story-0001')
    assert ok(client.get('/api/story'))['people'] == []
    say(client, 'I say hello and give my name.', 'story-0002')
    story_now = ok(client.get('/api/story'))
    [met] = story_now['people']
    assert met['key'] == them['key'] and met['name'] == them['full'] and met['meetings'] == 1
    assert met['notes'] == [f'"I\'m {them["name"]}," they say, wiping the counter.'] and met['doing']
    assert any(item.startswith(f"{them['name']}, ") for item in story_now['scene']['around'])

    # Next time they are in the scene, the narrator remembers; another mention the same day is not another meeting.
    provider.replies = [[Chunk(f'{them["name"]} nods.'), Chunk('', 'stop')]]
    say(client, f'I wave at {them["name"]}.', 'story-0003')
    assert 'The user has met them once and knows their name' in provider.requests[-1]['prompt']
    assert 'From before: "I\'m' in provider.requests[-1]['prompt']
    assert ok(client.get('/api/story'))['people'][0]['meetings'] == 1

    # They can become the main character, with the story's meeting in their profile.
    drafted = ok(client.get('/api/companion/cast/draft', params={'key': them['key']}))
    assert 'Has met the user in person once.' in drafted['definition']['history_together']
    switched = ok(client.post('/api/companion/cast/switch', json={'key': them['key'],
                                                                  'definition': drafted['definition']}))
    assert switched['version']['name'] == them['full']

    # Clearing the pages never clears who the user has met: they are the world's (tests/test_story_chapters.py).
    cleared = ok(client.delete('/api/story'))
    # They are a companion by now, so they are listed as one.
    assert cleared['messages'] == [] and cleared['people'] == []
    with client.app.state.database.connect() as connection:
        assert list(story_people.known(connection)) == [them['key']]


def test_finding_someone_goes_to_where_they_are(client, clock, provider):
    connect(client)
    place, people = busy_place(client, clock)
    ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}))
    them = people[0]['sheet']
    provider.replies = [[Chunk(f'{them["name"]} smiles.'), Chunk('', 'stop')]]
    say(client, 'Hi!', 'story-0001')
    ok(client.put('/api/story/scene', json={'city_id': 'new-york'}))
    found = ok(client.post('/api/story/find', json={'key': them['key']}))
    assert found['scene']['place']['id'] == place['id'] and found['scene']['city']['id'] == 'baltimore'
    assert client.post('/api/story/find', json={'key': 'town:baltimore:nowhere:0'}).status_code == 404
    # Once they have gone home, there is nowhere to go.
    for _hour in range(24):
        clock.instant = clock.now() + timedelta(hours=1)
        person = ok(client.get('/api/story'))['people'][0]
        if person['place'] is None:
            refused = client.post('/api/story/find', json={'key': them['key']})
            assert refused.status_code == 409 and person['doing'] in refused.json()['detail']
            break
    else:
        raise AssertionError('They never went home.')


def test_a_person_line_does_not_say_their_job_twice():
    from companion.world import catalog, townsfolk
    data = catalog.city('baltimore')
    place = next(item for item in data['places'] if item['kind'] == 'restaurant')
    sheet = next(item for item in townsfolk.at_place(data, place['id']) if item['staff'])
    line = story.person_line({'sheet': sheet, 'doing': f"working as the {sheet['role']}", 'mood': 'fine'},
                             {'id': place['id']}, data)
    assert f"working as the {sheet['role']}. " in line and f", {sheet['role']}." not in line


def test_the_story_in_the_companions_city_keeps_the_companions_clock(client, clock):
    # 1.5 proof run: a tester set her companion in a Tokyo-time city to her own Paris time; the story ran on the
    # city's clock, so it was evening in the scene while he slept, and he was never in it at the hour she played.
    make(client, 'Warm and curious.', timezone='Europe/Paris')
    scene = ok(client.get('/api/story'))['scene']
    assert scene['city']['name'] == 'Baltimore'
    paris = clock.now().astimezone(ZoneInfo('Europe/Paris')).isoformat(timespec='minutes')[:16]
    assert scene['local_time'] == paris
    # Another city keeps its own clock.
    moved = ok(client.put('/api/story/scene', json={'city_id': 'chicago'}))['scene']
    assert moved['local_time'] == clock.now().astimezone(ZoneInfo('America/Chicago')).isoformat()[:16]


def test_your_own_home_is_a_place_the_story_can_go(client, clock, provider):
    make(client, 'Warm and curious.')
    connect(client)
    opened = ok(client.get('/api/story'))['scene']
    # Every persona has a home in the world (companion/life/where.py): "Go home" goes there.
    assert opened['home'] == {'city_id': 'baltimore', 'place_id': story.HOME, 'name': 'Your home', 'here': False}
    assert all(place['id'] != story.HOME for place in opened['places'])
    moved = ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': story.HOME}))
    scene = moved['scene']
    assert scene['place']['id'] == story.HOME and scene['place']['name'] == 'Your home' and scene['place']['home']
    assert scene['place']['neighborhood'] and scene['place']['spots'] == [] and scene['home']['here'] is True
    assert scene['around'] == [] and moved['messages'][-1]['text'] == "You're home."
    # Going home again adds nothing.
    assert len(ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': story.HOME}))['messages']) == 1

    provider.replies = [[Chunk('The door clicks shut behind you.'), Chunk('', 'stop')]]
    say(client, 'I put the kettle on.', 'story-0001')
    system = provider.requests[-1]['prompt']
    assert f"Place: The user's own home, in {scene['place']['neighborhood']}, Baltimore. They live here." in system
    assert '- Nobody else is here.' in system and 'passers-by.' not in system.split('## Scene')[1]
    assert 'Spots here' not in system and 'Your home' not in system
    # The map's pin for the story is on their home.
    pins = {place['id']: place['pins'] for place in ok(client.get('/api/life/map'))['places']}
    assert 'scene' in pins[story.HOME] and sum('scene' in found for found in pins.values()) == 1


def test_the_story_goes_home_from_another_city_and_not_to_a_home_that_is_not_there(client, clock):
    make(client, 'Warm and curious.')
    away = ok(client.put('/api/story/scene', json={'city_id': 'new-york'}))['scene']
    assert away['home']['city_id'] == 'baltimore' and away['home']['here'] is False
    assert client.put('/api/story/scene', json={'city_id': 'new-york', 'place_id': story.HOME}).status_code == 404
    back = ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': story.HOME}))['scene']
    assert back['city']['id'] == 'baltimore' and back['home']['here'] is True
    # A home moved to another city leaves the story at that city's opening place, not at a home that is gone.
    world = ok(client.get('/api/worlds'))['world']
    ok(client.put(f"/api/worlds/{world['id']}/home", json={'city_id': 'chicago'}))
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['id'] != story.HOME and scene['home'] == {
        'city_id': 'chicago', 'place_id': story.HOME, 'name': 'Your home', 'here': False}


def test_the_story_follows_the_user_home_by_what_they_write(client, clock, provider):
    make(client, 'Warm and curious.')
    connect(client)
    start = ok(client.get('/api/story'))['scene']['place']
    provider.replies = [[Chunk('You pull your coat tighter and set off at a brisk pace.'), Chunk('', 'stop')]]
    say(client, '*She simply walks home, as fast as possible*', 'story-0001')
    # The narrator tells this very reply at home, and the screen is there with it.
    assert "Place: The user's own home, in" in provider.requests[-1]['prompt']
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['id'] == story.HOME and scene['home']['here'] is True
    # Picking the place they walked away from takes them back: the user's own choice wins.
    back = ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': start['id']}))
    assert back['scene']['place']['id'] == start['id'] and back['messages'][-1]['text'].startswith('You arrive at')
    # From home, a place named in a line is walked to, and home again after it.
    ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': story.HOME}))
    with client.app.state.database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        home = story.home_place(connection, data)
    from companion.life import scene_now
    near = next(place for place in data['places'] if scene_now.near(data, home, place)
                and scene_now.known_place(data, place['name'], home) is place)
    say(client, f"I walk over to {near['name']}.", 'story-0002')
    assert ok(client.get('/api/story'))['scene']['place']['id'] == near['id']
    say(client, 'I pay and head back to my place.', 'story-0003')
    assert ok(client.get('/api/story'))['scene']['place']['id'] == story.HOME
