"""Whose moment a line of the Story is (companion/story_visits.py `there`): "Keep as a shared moment" follows who was
in the scene, whoever is open in Chat."""
import pytest
from conftest import set_life
from test_story import ok, say
from test_story_secrets import lines_say, set_scene

from companion.database import many

PARK = {'city_id': 'baltimore', 'place_id': 'patterson-park', 'coming': []}


@pytest.fixture
def scene(client, monkeypatch, provider):
    found = set_scene(client, monkeypatch)
    provider.respond = lines_say()
    return found


def there(client, last: int = 3) -> list[tuple]:
    """(who said it, who was there) for the newest replies."""
    replies = [row for row in ok(client.get('/api/story'))['messages'] if row['role'] in ('narrator', 'companion')]
    return [(row['name'], set(row['there'])) for row in replies[-last:]]


@pytest.mark.parametrize('counts', [True, False])
def test_everyone_in_the_scene_was_there_and_a_line_names_its_speaker_first(client, scene, counts):
    set_life(client, story_counts=counts)
    say(client, 'I sit down. "Evening, both of you."', 'story-0001')
    both = set(scene.values())
    assert sorted(there(client), key=str) == sorted([(None, both), ('Mira', both), ('Sam', both)], key=str)
    for row in ok(client.get('/api/story'))['messages']:
        if row['role'] == 'companion':
            assert row['there'][0] == row['speaker']


def test_it_stays_so_after_the_story_goes_on_and_nobody_was_there_for_a_walk_alone(client, scene):
    say(client, 'I sit down. "Evening, both of you."', 'story-0001')
    ok(client.put('/api/story/scene', json=PARK))
    say(client, 'I walk under the trees.', 'story-0002')
    both = set(scene.values())
    found = there(client, 4)
    assert [who for _name, who in found[:3]] == [both] * 3 and found[3] == (None, set())


def test_a_line_for_one_of_them_alone_is_that_ones_moment(client, scene):
    say(client, 'I sit down. "Evening, both of you."', 'story-0001')
    say(client, 'I lean in and whisper to Sam, "Meet me outside."', 'story-0002')
    assert there(client, 2) == [(None, {scene['Sam']}), ('Sam', {scene['Sam']})]


def test_cleared_pages_do_not_say_who_was_there_for_the_next_ones(client, scene):
    say(client, 'I sit down. "Evening, both of you."', 'story-0001')
    ok(client.delete('/api/story'))
    ok(client.put('/api/story/scene', json=PARK))
    say(client, 'I walk under the trees.', 'story-0002')
    assert there(client, 1) == [(None, set())]


def test_a_moment_is_kept_with_a_companion_who_is_not_open_in_chat(client, scene):
    body = {'layer': 'shared_experience', 'subject': 'The good chair', 'value': 'Sam saved you the good chair.'}
    kept = ok(client.post('/api/memories', json=body | {'companion_id': scene['Sam']}))
    # Kept again it is the same memory, so Undo of the second leaves the first alone.
    assert kept['created'] and not ok(client.post('/api/memories', json=body | {'companion_id': scene['Sam']}))['created']
    assert ok(client.get('/api/memories')) == []  # Mira is open in Chat.
    with client.app.state.database.connect() as connection:
        assert many(connection, 'SELECT companion_id FROM memories WHERE id=?', (kept['id'],)) == \
            [{'companion_id': scene['Sam']}]
    ok(client.post(f"/api/memories/{kept['id']}/delete", json={'delete_sources': False}))  # Undo, Mira still open.
    with client.app.state.database.connect() as connection:
        assert many(connection, 'SELECT id FROM memories') == []
