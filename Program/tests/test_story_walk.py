"""The story goes where its own lines take the user, and nowhere else (companion/life/story_moves.py), and says so in a
line that can be taken back (companion/story_walk.py)."""
from datetime import timedelta

import pytest
from conftest import Chunk
from test_drafting import connect
from test_scene_now import HOME, chicago
from test_social_circle import make
from test_story import ok, say
from test_story_cast import script
from test_story_homes import barkeep, go, her_place  # noqa: F401

from companion import story, story_cast, story_visits, story_walk
from companion.life import story_moves

# A user who writes "she" and "Luna" (companion/story_voice.py), as the tester who found these does.
LUNA = {'names': ['Luna'], 'pronoun': 'she', 'third': True, 'starred': False}
SETT = {'id': 'sett', 'name': "Sett's place"}
WALKS = {
    'user': ('Luna walks to the riverwalk.', 'She smiles at Sett and walks to the riverwalk.', 'I walk to the riverwalk.',
             'Luna and Sett walk to the riverwalk.', 'Sett and Luna walk to the riverwalk.',
             'She runs in the direction of the Chicago Riverwalk, knowing the way and not wanting to miss her chance.',
             'She follows him, and observes around, the Chicago Riverwalk, the sand, the lamps above.',
             'She does not look back and walks to the riverwalk.', 'She enters the Chicago Riverwalk.',
             'Slowly, without a word, she walks to the riverwalk.', 'With Sett beside her, she walks to the riverwalk.',
             'Tired, walks to the riverwalk.', '*She walks to the riverwalk* You too sir.',
             'I leave the bar and make my way to the riverwalk.', 'I watch the rain, and then I go to the riverwalk.'),
    'narrator': ('You walk to the riverwalk.', 'Sett walks you to the riverwalk.', 'She walks to the riverwalk, slowly.',
                 'Back at the riverwalk, you find the lamps lit.', 'You sit a *long* while, then you head to the riverwalk.'),
}
GOES_HOME = ('She drives straight home, turning the music on and singing along.',
             'She waves before stepping into the car, breathing there for a while before driving away back to her house.',
             'She rises, before leaving, avoiding the voices, walking in silence back to her car, and then back to her '
             'house in the meadows.', 'Sett drives her home.', 'She gets up to go home.')
STAYS = {
    'user': ("Her eyes move to the Chicago Riverwalk's direction at a loud roar and cheers.", 'Her eyes move to the riverwalk.',
             'Her eyes widen and move to the riverwalk.', "Luna's gaze goes to the riverwalk.",
             "Once he starts walking towards his building she shuts all the car's interior lights.",
             'Sett walks to the riverwalk.', 'He walks to the riverwalk.', 'She watches Sett walk to the riverwalk.',
             'The crowd moves to the riverwalk.', 'Kaze walks to the riverwalk.', "She doesn't walk to the riverwalk.",
             'She walks to the riverwalk tomorrow.', 'If he comes, she walks to the riverwalk.', 'She wants to go home.',
             'How strong she felt when she pictured herself as the lioness, walking to the Chicago Riverwalk.',
             'She thinks of the walk home.', 'She follows him home.', 'She thinks about going home.'),
    'narrator': ('The lane goes down to the riverwalk.', 'He takes her hand and walks to the riverwalk.',
                 'His eyes go to Luna, and then to the riverwalk.', 'The note followed her home in her ribs.',
                 'Lestara nods and heads to the riverwalk.', 'A mother is walking home through the mist.'),
}


def test_only_the_user_going_somewhere_moves_the_story():
    data, start = chicago()
    place = next(item for item in data['places'] if item['id'] == start['id'])

    def after(role, text):
        return story_moves.place_after(data, place, [{'id': 'l', 'role': role, 'text': text}], HOME,
                                       ('Sett', 'Lestara'), {'Sett': SETT, '': SETT}, LUNA)
    for role, texts in WALKS.items():
        for text in texts:
            assert after(role, text)['name'] == 'Chicago Riverwalk', text
    for text in GOES_HOME:
        assert after('user', text) is HOME, text
    for role, texts in STAYS.items():
        for text in texts:
            assert after(role, text) is place, text
    assert after('user', 'She goes to his place.') is SETT and after('user', "She walks back to Sett's flat.") is SETT


def test_a_place_goes_by_what_it_is_or_its_whole_name():
    hoods = [{'id': 'a', 'name': 'A', 'lat': 0.0, 'lon': 0.0}, {'id': 'b', 'name': 'B', 'lat': 1.0, 'lon': 1.0}]
    here, shrine, far = ({'id': name, 'name': name, 'neighborhood': hood, 'kind': 'park'} for name, hood in
                         (('Tea House', 'a'), ('Shrine of the River Spirit', 'a'), ('Lantern Market', 'b')))
    data = {'places': [here, shrine, far], 'neighborhoods': hoods}

    def after(text):
        return story_moves.place_after(data, here, [{'id': 'l', 'role': 'user', 'text': text}])['name']
    assert after('I walk to the shrine.') == 'Shrine of the River Spirit'
    assert after('I walk to the spirit and bow.') == 'Tea House'  # Someone there, not the shrine.
    assert after('I take my car and drive to the Lantern Market.') == 'Lantern Market'  # Across the city, by its name.


@pytest.fixture
def out(client):
    """The story at a cafe, with a place near it the lines can walk to: (story now, that place)."""
    make(client, 'Warm and curious.')
    connect(client)
    from companion.life import scene_now
    with client.app.state.database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        start = story.place_now(connection)[1]
    near = next(item for item in data['places'] if scene_now.near(data, start, item) and item['id'] != start['id'])
    return start, near


def scene_of(client) -> dict:
    return ok(client.get('/api/story'))['scene']


def test_the_story_says_where_its_lines_took_the_user_and_the_user_can_stay(client, provider, out):
    start, near = out
    provider.replies = [[Chunk('The street is quiet.'), Chunk('', 'stop')]]
    sent = say(client, f"I walk over to {near['name']}.", 'walk-0001')
    assert sent['reply']['role'] == 'narrator' and [row['role'] for row in sent['replies']] == ['narrator', 'cast']
    line = ok(client.get('/api/story'))['messages'][-1]
    assert line['text'].startswith(f"You arrive at {near['name']},") and line['speaker'] == story_walk.MARK
    found = scene_of(client)
    assert found['place']['id'] == near['id'] and found['stay'] == {'line': line['id'], 'name': start['name'], 'home': False}

    # Another reply tells it again with one line for it, and staying takes the line back.
    provider.replies = [[Chunk('The street is loud.'), Chunk('', 'stop')]]
    ok(client.post('/api/story/retry', json={}))
    rows = ok(client.get('/api/story'))['messages']
    assert [row['speaker'] for row in rows].count(story_walk.MARK) == 1
    stayed = ok(client.post('/api/story/stay'))
    assert stayed['scene']['place']['id'] == start['id'] and stayed['scene']['stay'] is None
    assert all(row['speaker'] != story_walk.MARK for row in stayed['messages'])
    assert client.post('/api/story/stay').status_code == 409
    # The old line moves nobody now; a new one does.
    provider.replies = [[Chunk('A bus goes by.'), Chunk('', 'stop')]]
    say(client, 'I look around.', 'walk-0002')
    assert scene_of(client)['place']['id'] == start['id']
    say(client, f"I walk over to {near['name']}.", 'walk-0003')
    assert scene_of(client)['place']['id'] == near['id']
    # Once the story goes on, it has gone there.
    say(client, 'I sit down.', 'walk-0004')
    assert scene_of(client)['stay'] is None and scene_of(client)['place']['id'] == near['id']


def test_a_line_said_differently_moves_the_story_after_staying(client, provider, out):
    start, near = out
    provider.replies = [[Chunk('The street is quiet.'), Chunk('', 'stop')]]
    sent = say(client, 'I walk home.', 'anew-0001')
    assert scene_of(client)['place']['home'] and scene_of(client)['stay']['home'] is False
    ok(client.post('/api/story/stay'))
    ok(client.put(f"/api/story/messages/{sent['message']['id']}", json={'text': f"I walk over to {near['name']}."}))
    assert scene_of(client)['place']['id'] == near['id'] and scene_of(client)['stay']['name'] == start['name']


def test_clearing_the_pages_leaves_the_story_where_its_lines_had_walked(client, provider, out):
    # The place went back to the last one picked, and lines after staying moved nobody once the pages were cleared.
    start, near = out
    provider.replies = [[Chunk('The street is quiet.'), Chunk('', 'stop')]]
    say(client, 'I look around.', 'clear-0001')
    say(client, 'I walk home.', 'clear-0002')
    ok(client.post('/api/story/stay'))
    say(client, f"I walk over to {near['name']}.", 'clear-0003')
    ok(client.delete('/api/story'))
    assert scene_of(client)['place']['id'] == near['id']
    say(client, 'I walk home.', 'clear-0004')
    assert scene_of(client)['place']['home']


def test_a_reply_edited_to_go_nowhere_takes_the_line_with_it(client, provider, out):
    start, near = out
    provider.replies = [[Chunk(f"You walk over to {near['name']}."), Chunk('', 'stop')]]
    sent = say(client, 'I let my feet decide.', 'edit-0001')
    assert scene_of(client)['place']['id'] == near['id']
    ok(client.put(f"/api/story/messages/{sent['reply']['id']}", json={'text': 'You stay where you are.'}))
    assert scene_of(client)['place']['id'] == start['id'] and scene_of(client)['stay'] is None
    assert all(row['speaker'] != story_walk.MARK for row in ok(client.get('/api/story'))['messages'])


def test_a_place_walked_to_stays_the_place_however_long_the_scene_goes_on(client, provider, clock, out):
    # The lines were read 60 back: a long scene forgot the walk and jumped to the place picked before it.
    start, near = out
    provider.replies = [[Chunk('It is quiet.'), Chunk('', 'stop')]]
    say(client, f"I walk over to {near['name']}.", 'long-0001')
    with client.app.state.database.connect(write=True) as connection:
        for _n in range(70):
            story.add(connection, clock.now().isoformat(), 'user', 'I nod.', {'city_id': 'baltimore', 'place_id': start['id']})
    assert scene_of(client)['place']['id'] == near['id']


def test_stepping_out_of_the_story_goes_nowhere(client, provider, out):
    start, near = out
    provider.replies = [[Chunk('Sure.'), Chunk('', 'stop')]]
    say(client, f"OOC: then I walk to {near['name']}, right?", 'ooc-00001')
    assert scene_of(client)['place']['id'] == start['id']


def test_staying_has_whoever_was_there_with_the_user_as_before(client, barkeep, provider, clock):  # noqa: F811
    home = her_place(client)
    clock.instant = clock.now() + timedelta(hours=7)  # 19:00, at her place.
    go(client, home['id'])
    script(provider, 'The kettle hums.', '"Hi you."')
    say(client, 'I sit down with her.', 'stay-0001')
    with client.app.state.database.connect() as connection:
        before = [dict(row) for row in connection.execute('SELECT companion_id, since_seq FROM story_cast')]
    script(provider, 'The street is cold.')
    say(client, 'I go to Club Charles.', 'stay-0002')  # Her own home: she stays there when the user walks out.
    assert scene_of(client)['place']['id'] == 'club-charles' and scene_of(client)['companions'] == []
    stayed = ok(client.post('/api/story/stay'))
    assert stayed['scene']['place']['id'] == home['id'] and stayed['scene']['around'] == ['Mira']
    with client.app.state.database.connect() as connection:
        after = [dict(row) for row in connection.execute('SELECT companion_id, since_seq FROM story_cast')]
        assert after[0]['companion_id'] == before[0]['companion_id'] and after[0]['since_seq'] <= before[0]['since_seq'] + 1
        assert len(story_visits.open_visits(connection)) == 1
        said = [row['text'] for row in story_cast.visible(connection, after[0]['companion_id'])]
    assert 'I sit down with her.' in said  # She has not forgotten the evening.
