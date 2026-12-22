"""Who knows what was said at the last place (companion/story_walk.py `after`): someone met at the new one does not (a
tester, 1.6.3), and whoever came along still does (a tester, before 1.6.1)."""
from datetime import timedelta

import pytest
from test_story import ok, say
from test_story_partings import go, scene  # noqa: F401
from test_story_walk import out  # noqa: F401

from companion import story, story_people, story_walk

NEW = 'had never met the user before this place'


@pytest.fixture
def stranger(client, out, monkeypatch):  # noqa: F811
    """One townsperson at the near place and nobody at the first one: (story's places, their sheet)."""
    start, near = out
    database = client.app.state.database
    with database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        moment = story.local_moment(data, database.clock.now())
        them = next(person for place in data['places'] for person in story.present(connection, data, place['id'], moment))
    monkeypatch.setattr(story, 'present', lambda _c, _d, place_id, _m: [them] if place_id == near['id'] else [])
    return start, near, them['sheet']


def asked(provider) -> str:
    """What the narrator was last asked, from the user's words on."""
    return provider.requests[-1]['messages'][-1]['content']


def test_someone_met_at_the_next_place_knows_nothing_of_the_last_one(client, provider, clock, stranger):
    start, near, them = stranger
    say(client, 'I hide a letter under the bench.', 'else-0001')
    assert NEW not in asked(provider)  # The story begins here: there is nothing from before.
    # The line that goes there: they know what is in it, and nothing from before it.
    say(client, f"I walk over to {near['name']} and wave.", 'else-0002')
    assert f"If {them['full']} speaks: {them['full']} {NEW}" in asked(provider) and 'in the message above' in asked(provider)
    # The next ones: from the line that went there on, since they may have answered it.
    say(client, f"\"Hi, {them['full'].split()[0]}.\"", 'else-0003')
    assert f"since the user wrote \"I walk over to {near['name']} and wave.\"" in asked(provider)
    # Met by now, and still new: the first place is no more theirs than it was.
    with client.app.state.database.connect() as connection:
        assert them['key'] in story_people.known(connection)
    say(client, 'I sit down.', 'else-0004')
    assert NEW in asked(provider)
    # Another reply is told the same.
    ok(client.post('/api/story/retry', json={}))
    assert NEW in asked(provider)
    # Back another time they are someone the user knows, with what they remember of it.
    clock.advance(timedelta(minutes=5))
    go(client, start['id'])
    go(client, near['id'])
    say(client, 'I wave.', 'else-0005')
    assert NEW not in asked(provider)


def test_a_picked_move_counts_from_the_line_that_says_they_arrived(client, provider, stranger):
    _start, near, them = stranger
    say(client, 'I hide a letter under the bench.', 'pick-0001')
    arrived = go(client, near['id'])['messages'][-1]['text']
    say(client, 'I look for a seat.', 'pick-0002')
    assert f'since "[{arrived}]"' in asked(provider) and them['full'] in asked(provider)
    say(client, 'OOC: who is here?', 'pick-0003')
    assert NEW not in asked(provider)  # Out of the story nobody is speaking.


def test_a_companion_who_comes_along_in_the_users_own_words_still_knows_the_first_place(client, scene, provider):  # noqa: F811
    say(client, 'I sit down next to Sam and tell him about the letter.', 'both-0001')
    say(client, 'Sam and I walk home together.', 'both-0002')
    say(client, '"What did you make of the letter?" I ask Sam.', 'both-0003')
    now = ok(client.get('/api/story'))['scene']
    assert now['place']['home'] and 'Sam' in now['around']
    assert 'User: I sit down next to Sam and tell him about the letter.' in provider.respond.asked['Sam'][-1]['notes']


def test_a_companions_own_people_have_heard_of_the_user():
    came = {'created_at': '2026-07-17T12:00:00Z'}
    ana, lee, mom = ({'sheet': {'key': key, 'full': key.title(), 'kind': kind}} for key, kind in
                     (('ana', 'resident'), ('lee', 'resident'), ('mom', 'circle')))
    known = {'lee': {'first_met_at': '2026-07-16T12:00:00Z'}, 'ana': {'first_met_at': '2026-07-17T12:05:00Z'}}
    assert story_walk.newly_met({'people': [ana, lee, mom], 'known': known}, came) == ['Ana']
