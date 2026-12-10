"""Coming along and parting ways in the Story (companion/story_partings.py): whoever the user is with comes along
on a picked move as on a written one, the user can go on without one of them, part ways and stay put, and someone
who came home with them stays the night."""
from datetime import timedelta

import pytest
from test_story import ok, say
from test_story_secrets import lines_say, set_scene

from companion import story, story_cast, story_homes, story_partings
from companion.database import many


@pytest.fixture
def scene(client, monkeypatch, provider):
    """Mira works her shift at Club Charles; Sam is there on his own time. Monday noon."""
    provider.respond = lines_say()
    return set_scene(client, monkeypatch)


def go(client, place_id, **body):
    return ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place_id, **body}))


def with_you(client) -> dict:
    return {item['name']: item for item in ok(client.get('/api/story'))['scene']['with_you']}


def tail(found, count):
    return [(row['role'], row['text']) for row in found['messages'][-count:]]


def rows(client, sql):
    with client.app.state.database.connect() as connection:
        return many(connection, sql)


def test_whoever_the_user_is_with_comes_along_on_a_picked_move(client, scene, provider):
    # Before a word is said nobody is with the user: someone at work stays, and so does someone not spoken with.
    assert with_you(client) == {}
    say(client, 'I sit down next to Sam.', 'along-0001')
    found = with_you(client)
    assert (found['Mira']['working'], found['Mira']['coming']) == (True, False)
    assert (found['Sam']['working'], found['Sam']['coming']) == (False, True)

    moved = go(client, story.HOME)
    assert tail(moved, 1) == [('scene', 'You and Sam arrive home.')]  # No "Sam is here." again: he never left.
    assert moved['scene']['around'] == ['Sam'] and moved['scene']['place']['home']
    assert [item['here'] for item in moved['companions']] == [False, True]  # Mira stayed at work.
    # Their time together goes on at the new place, so his chat knows where the two are.
    visits = rows(client, 'SELECT place_name, along, ended_at FROM story_visits ORDER BY started_at, rowid')
    assert [(row['place_name'], row['along'], row['ended_at'] is None) for row in visits if row['along']] == \
        [('your place', 1, True)]

    asked = provider.respond.asked
    say(client, 'I put the kettle on.', 'along-0002')
    assert 'Mira' not in asked or len(asked['Mira']) == 1  # Only Sam is here to answer.
    notes = asked['Sam'][-1]['notes']
    assert "You are Sam, in person with the user at the user's own home." in notes
    assert 'You and the user came here together.' in notes and 'You were here first' not in notes
    assert 'did not know they were coming' not in notes
    # He reads the story from where he came in at the bar, the move included.
    assert 'User: I sit down next to Sam.' in notes and "[The user and Sam arrive at the user's home.]" in notes
    assert story_cast.line({'role': 'scene', 'text': "You're home."}) == '[The user is home.]'
    narrator = provider.requests[-2]['prompt']
    assert 'Sam Reyes, they/them, here with the user; the two of them came here together.' in narrator


def test_the_user_can_go_on_without_someone_and_nobody_at_work_comes(client, scene, provider):
    say(client, 'I sit down next to Sam.', 'apart-0001')
    # Unticked: the story says the two part, then where the user went.
    moved = go(client, story.HOME, coming=[])
    assert tail(moved, 2) == [('cast', 'You and Sam part ways.'), ('scene', "You're home.")]
    assert moved['messages'][-2]['speaker'] == scene['Sam'] and moved['scene']['around'] == []
    assert rows(client, 'SELECT 1 FROM story_cast') == []

    # Asked for or not, someone at work stays, with no line about it, and so does someone not spoken with.
    back = go(client, 'club-charles')
    assert {item['name'] for item in back['scene']['companions']} == {'Mira', 'Sam'}
    moved = go(client, story.HOME, coming=[scene['Mira'], scene['Sam']])
    assert tail(moved, 1) == [('scene', "You're home.")] and moved['scene']['around'] == []
    go(client, 'club-charles')
    say(client, 'I wave at Mira and sit down next to Sam.', 'apart-0002')
    moved = go(client, story.HOME, coming=[scene['Mira'], scene['Sam']])
    assert tail(moved, 1) == [('scene', 'You and Sam arrive home.')] and moved['scene']['around'] == ['Sam']
    # Another city: nobody comes, and nothing says they parted.
    moved = ok(client.put('/api/story/scene', json={'city_id': 'new-york'}))
    assert moved['scene']['companions'] == [] and moved['messages'][-1]['text'].startswith('You arrive at ')
    assert 'part ways' not in moved['messages'][-2]['text']


def test_a_companions_home_is_a_shortcut_while_they_are_coming(client, scene, provider, monkeypatch):
    home = {'id': story_homes.place_id(scene['Sam']), 'name': "Sam's place", 'neighborhood': 'station-north',
            'kind': 'home', 'summary': '', 'host': scene['Sam'], 'host_name': 'Sam', 'spots': []}
    monkeypatch.setattr(story_homes, 'everyones', lambda *_args: [home])
    monkeypatch.setattr(story_homes, 'found', lambda _connection, _data, wanted: home if wanted == home['id'] else None)
    say(client, 'I sit down next to Sam.', 'home-0001')
    found = with_you(client)
    assert found['Sam']['home'] == {'city_id': 'baltimore', 'place_id': home['id'], 'name': "Sam's place"}
    assert found['Mira']['home'] is None
    moved = go(client, home['id'])
    assert tail(moved, 1) == [('scene', "You and Sam arrive at Sam's place, Station North.")]
    assert moved['scene']['with_you'][0]['home'] is None  # They are there already.


def test_parting_ways_and_staying_put(client, scene, provider):
    asked = provider.respond.asked
    # Nobody parts from someone they have not said a word to.
    assert [item.get('with_you') for item in ok(client.get('/api/story'))['companions']] == [False, False]
    assert client.post('/api/story/part', json={'companion_id': scene['Sam']}).status_code == 409
    say(client, 'I sit down next to Sam.', 'part-0001')
    assert [item.get('with_you') for item in ok(client.get('/api/story'))['companions']] == [True, True]
    parted = ok(client.post('/api/story/part', json={'companion_id': scene['Sam']}))
    assert tail(parted, 1) == [('cast', 'You and Sam part ways.')] and parted['messages'][-1]['speaker'] == scene['Sam']
    assert [item['name'] for item in parted['scene']['companions']] == ['Mira']
    # His day still has him here, so the story can go to him, but he is not in the scene.
    sam = next(item for item in parted['companions'] if item['name'] == 'Sam')
    assert sam['here'] is False and sam['place']['id'] == 'club-charles'
    visit = rows(client, f"SELECT ended_at FROM story_visits WHERE companion_id='{scene['Sam']}'")
    assert visit and all(row['ended_at'] for row in visit)
    say(client, 'I order a coffee.', 'part-0002')
    assert len(asked['Sam']) == 1 and len(asked['Mira']) == 2
    assert all(row['text'] != 'Sam is here.' for row in ok(client.get('/api/story'))['messages'][-4:])

    # Someone at work goes back to it.
    parted = ok(client.post('/api/story/part', json={'companion_id': scene['Mira']}))
    assert tail(parted, 1) == [('cast', 'Mira goes back to work.')] and parted['scene']['companions'] == []
    refused = client.post('/api/story/part', json={'companion_id': scene['Mira']})
    assert refused.status_code == 409 and refused.json()['detail'] == "They aren't here with you."

    # Going to him brings him back, though the story never left the place.
    back = ok(client.post('/api/story/find', json={'key': f"companion:{scene['Sam']}"}))
    assert tail(back, 1) == [('cast', 'Sam is here.')]
    assert [item['name'] for item in back['scene']['companions']] == ['Sam']
    # And going somewhere else and back finds everyone where their day has them.
    go(client, 'patterson-park')
    assert {item['name'] for item in go(client, 'club-charles')['scene']['companions']} == {'Mira', 'Sam'}


def test_someone_who_came_home_with_the_user_stays_the_night(client, scene, provider, clock, monkeypatch):
    say(client, 'I sit down next to Sam.', 'night-0001')
    # His day has him nowhere the story goes from here on: he is with the user because he came along.
    place_now = story_cast.place_now
    monkeypatch.setattr(story_cast, 'place_now', lambda connection, companion, data, now: None
                        if companion['id'] == scene['Sam'] else place_now(connection, companion, data, now))
    go(client, story.HOME)
    night = []
    monkeypatch.setattr(story_homes, 'resting', lambda _connection, companion, _now: bool(night) and companion['id'] == scene['Sam'])
    # An hour of quiet: someone who came along is still there (someone whose day moved on would have gone).
    clock.instant = clock.now() + timedelta(hours=1)
    assert ok(client.get('/api/story'))['scene']['around'] == ['Sam']
    # Their night: they stay over, however long nothing is said, and are not asked to go anywhere.
    night.append(True)
    clock.instant = clock.now() + timedelta(hours=7)
    found = ok(client.get('/api/story'))
    assert found['scene']['around'] == ['Sam'] and found['scene']['with_you'][0]['coming'] is False
    say(client, 'I wake up.', 'night-0002')
    assert "staying the night at the user's home." in provider.requests[-2]['prompt']
    assert "It is your night, and you are staying over at the user's home with them." in provider.respond.asked['Sam'][-1]['notes']
    # In the morning their day takes them out, once the scene has gone quiet.
    night.clear()
    clock.instant = clock.now() + timedelta(hours=3)
    assert ok(client.get('/api/story'))['scene']['around'] == []
    say(client, 'I make breakfast.', 'night-0003')
    assert ('cast', 'Sam has gone.') in tail(ok(client.get('/api/story')), 4)


def test_a_written_move_leaves_behind_the_ones_the_parting_names(client, scene, provider):
    say(client, 'I sit down between Mira and Sam.', 'said-0001')
    say(client, 'I say goodnight to Mira and walk home with Sam.', 'said-0002')
    found = ok(client.get('/api/story'))['scene']
    assert found['place']['home'] and found['around'] == ['Sam']
    notes = provider.respond.asked['Sam'][-1]['notes']
    assert 'You and the user came here together.' in notes
    # The chat of the one who came along is told the two came together, not who found whom.
    assert story_partings.came_along({'along': 0, 'place_id': 'club-charles'}, story.HOME)
    assert not story_partings.came_along({'along': 0, 'place_id': None}, story.HOME)


def test_who_a_parting_line_leaves_behind():
    mira, sam = ({'id': 'm', 'name': 'Mira', 'full': 'Mira'}, {'id': 's', 'name': 'Sam', 'full': 'Sam Reyes'})

    def left(text, present=(mira, sam)):
        return [item['name'] for item in story_partings.left_by(text, list(present))]
    # One companion: as before, the two part or they do not.
    assert left('"Goodnight, Mira." I walk home.', [mira]) == ['Mira']
    assert left('Mira and I walk back to my place.', [mira]) == []
    assert left('I say goodnight and we walk home together.', [mira]) == []
    # Several: the ones the parting names, never one the line takes along by name.
    assert left('I say goodnight to Mira and walk home with Sam.') == ['Mira']
    assert left('I say goodnight to Mira and head home.') == ['Mira']
    assert left('I leave Sam there and walk home.') == ['Sam']
    assert left('"Goodnight, Sam." Mira and I walk home.') == ['Sam']
    assert left('I say goodnight and walk home.') == ['Mira', 'Sam']
    assert left('I tell Sam I am going home alone.') == ['Mira', 'Sam']
    assert left('We all walk back to my place.') == []
    assert left('I say goodnight to the barista and we walk home.') == []


def test_the_visit_is_told_as_going_there_together():
    from companion import story_visits
    visit = {'place_name': 'Lupa', 'place_id': 'lupa', 'companion_id': 'abc', 'came': 'user', 'along': 1,
             'doing': story_partings.WITH_USER, 'outing_id': None}
    assert 'The two of you came here together.' in story_visits.now_text(visit, [])
    assert story_visits.came_text(visit) == 'you and the user went to Lupa together'
    assert story_visits.came_text(visit | {'along': 0}) == 'the user came by Lupa while you were there on your own time'
