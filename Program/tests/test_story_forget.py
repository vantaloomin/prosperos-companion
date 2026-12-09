"""Choosing who to forget from the Story (companion/story_forget.py): nobody goes unless the user says so, the choice
can be taken back until the story goes on, and someone forgotten is a stranger the next time."""
from datetime import timedelta

from conftest import Chunk
from test_drafting import connect
from test_social_circle import make
from test_story import busy_place, ok, say


def told(provider, *texts):
    provider.replies = [[Chunk(text), Chunk('', 'stop')] for text in texts]


def meet(client, clock, provider, count=1):
    """The story at a Baltimore place with `count` people there, each met by name in one reply."""
    for _hour in range(72):
        place, people = busy_place(client, clock)
        if len(people) >= count:
            break
        clock.instant = clock.now() + timedelta(hours=1)
    ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}))
    sheets = [person['sheet'] for person in people[:count]]
    told(provider, ' '.join(f'"I\'m {sheet["name"]}," says one of them.' for sheet in sheets))
    say(client, 'I say hello to everyone.', 'story-0001')
    return sheets


def keys(opened):
    return [person['key'] for person in opened['people']]


def test_nobody_is_forgotten_unless_chosen_and_the_choice_can_be_taken_back(client, clock, provider):
    connect(client)
    [them] = meet(client, clock, provider)
    opened = ok(client.post('/api/story/chapter'))
    # A chapter ending changes nobody: they stay, and the page knows the chapter they were met in.
    assert keys(opened) == [them['key']] and opened['people'][0]['chapter'] == 1 and opened['forgotten'] == []

    gone = ok(client.post('/api/story/forget', json={'keys': [them['key'], 'nobody-by-this-key']}))
    assert gone['people'] == [] and gone['forgotten'] == [{'key': them['key'], 'name': them['full']}]
    # A stranger again on the page: the scene no longer names them.
    assert not any(item.startswith(f"{them['name']}, ") for item in gone['scene']['around'])

    back = ok(client.delete('/api/story/forget'))
    assert back['forgotten'] == [] and back['people'] == opened['people']


def test_someone_forgotten_is_a_stranger_to_the_narrator_and_starts_anew_when_met_again(client, clock, provider):
    connect(client)
    [them] = meet(client, clock, provider)
    ok(client.post('/api/story/forget', json={'keys': [them['key']]}))
    told(provider, f'"{them["name"]}, was it?" you ask. "{them["name"]}," they say again.')
    say(client, 'I ask their name again.', 'story-0002')
    assert 'The user has met them' not in provider.requests[-1]['prompt']
    # The story went on, so the choice stands; meeting them again is a first meeting.
    opened = ok(client.get('/api/story'))
    assert opened['forgotten'] == [] and [(person['key'], person['meetings']) for person in opened['people']] == [(them['key'], 1)]
    assert ok(client.delete('/api/story/forget'))['people'] == opened['people']
    with client.app.state.database.connect() as connection:
        assert connection.execute('SELECT COUNT(*) FROM story_forgotten').fetchone()[0] == 0


def test_the_choice_cannot_be_taken_back_once_the_story_goes_on(client, clock, provider):
    connect(client)
    first, second = meet(client, clock, provider, 2)
    ok(client.post('/api/story/forget', json={'keys': [first['key']]}))
    # Another choice before the story goes on is taken back with it.
    assert [item['key'] for item in ok(client.post('/api/story/forget', json={'keys': [second['key']]}))['forgotten']] \
        == sorted([first['key'], second['key']], key=lambda key: (first if key == first['key'] else second)['full'])
    assert len(ok(client.delete('/api/story/forget'))['people']) == 2

    ok(client.post('/api/story/forget', json={'keys': [first['key']]}))
    told(provider, 'The room goes quiet.')
    say(client, 'I sit down.', 'story-0002')
    after = ok(client.delete('/api/story/forget'))
    assert after['forgotten'] == [] and keys(after) == [second['key']]
    # The next choice lets the old one go for good.
    ok(client.post('/api/story/forget', json={'keys': [second['key']]}))
    with client.app.state.database.connect() as connection:
        assert [row[0] for row in connection.execute('SELECT key FROM story_forgotten')] == [second['key']]


def test_a_yes_given_in_the_story_goes_with_them_and_a_match_from_the_dating_app_stays(client, clock, provider):
    connect(client)
    first, second = meet(client, clock, provider, 2)
    database = client.app.state.database
    with database.connect(write=True) as connection:
        for sheet, source in ((first, 'story'), (second, 'app')):
            connection.execute('INSERT INTO dating_swipes (person_key, city_id, town, liked, matched, created_at, source) '
                               "VALUES (?, 'baltimore', '', 1, 1, ?, ?)", (sheet['key'], database.now(), source))
    assert all(person['matched'] for person in ok(client.get('/api/story'))['people'])
    ok(client.post('/api/story/forget', json={'keys': [first['key'], second['key']]}))
    with database.connect() as connection:
        assert [row[0] for row in connection.execute('SELECT person_key FROM dating_swipes')] == [second['key']]
    back = ok(client.delete('/api/story/forget'))
    assert len(back['people']) == 2 and all(person['matched'] for person in back['people'])


def test_a_companion_is_never_forgotten(client, clock, provider):
    make(client, 'Warm and curious.')
    connect(client)
    [them] = meet(client, clock, provider)
    drafted = ok(client.get('/api/companion/cast/draft', params={'key': them['key']}))
    ok(client.post('/api/companion/cast/switch', json={'key': them['key'], 'definition': drafted['definition']}))
    refused = client.post('/api/story/forget', json={'keys': [them['key']]})
    assert refused.status_code == 409 and 'is a companion now' in refused.text
    assert client.post('/api/story/forget', json={'keys': []}).status_code == 422
    with client.app.state.database.connect() as connection:
        assert connection.execute('SELECT COUNT(*) FROM story_people').fetchone()[0] == 1


def test_people_can_be_forgotten_with_the_pages_and_brought_back_after(client, clock, provider):
    connect(client)
    first, second = meet(client, clock, provider, 2)
    cleared = ok(client.delete('/api/story'))
    # The pages are gone, so nobody was met in a chapter that is still there. Everyone stays all the same.
    assert cleared['messages'] == [] and len(cleared['people']) == 2
    assert {person['chapter'] for person in cleared['people']} == {None}
    gone = ok(client.post('/api/story/forget', json={'keys': [first['key']]}))
    assert keys(gone) == [second['key']] and [item['key'] for item in gone['forgotten']] == [first['key']]
    assert len(ok(client.delete('/api/story/forget'))['people']) == 2


def test_a_reply_told_again_does_not_bring_back_someone_forgotten(client, clock, provider):
    connect(client)
    [them] = meet(client, clock, provider)
    told(provider, f'{them["name"]} laughs. "{them["name"]} never forgets a face," they say.', 'Nobody looks up.')
    say(client, 'I wave across the room.', 'story-0002')
    assert ok(client.get('/api/story'))['people'][0]['notes'][-1].endswith('they say.')
    ok(client.post('/api/story/forget', json={'keys': [them['key']]}))
    # The reply had changed what is kept of them; told again, it puts back only people the user still keeps.
    ok(client.post('/api/story/retry'))
    opened = ok(client.get('/api/story'))
    assert opened['people'] == [] and [item['key'] for item in opened['forgotten']] == [them['key']]
    assert keys(ok(client.delete('/api/story/forget'))) == [them['key']]


def test_who_was_met_in_which_chapter(client, clock, provider):
    connect(client)
    first, second = meet(client, clock, provider, 2)
    clock.instant = clock.now() + timedelta(hours=1)
    ok(client.post('/api/story/chapter'))
    told(provider, f'{second["name"]} nods at you.')
    say(client, f'I nod at {second["name"]}.', 'story-0002')
    opened = ok(client.get('/api/story'))
    assert {person['key']: person['chapter'] for person in opened['people']} == {first['key']: 1, second['key']: 2}
