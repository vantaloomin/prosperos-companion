"""Talking privately with a companion's own person met in the Story (companion/family_companion.py; tester, 2026-12-22:
"I met Sett's mom, and there is no way to chat with her")."""
from test_drafting import connect
from test_story import ok, say
from test_story_family import a_place, go, mom, out_at, people_of, told  # noqa: F401 - `mom` is a fixture

from companion import group_guests
from companion.characters import by_id
from companion.database import decode, encode, one
from companion.memory import pairs


def meet(client, clock, provider, mom):  # noqa: F811
    connect(client)
    place = a_place(client)
    out_at(client, mom, clock.now(), place)
    go(client, place)
    told(provider, 'Lestara looks up from her tea.')
    say(client, 'I sit down.', 'story-0001')
    return place


def draft(client, key):
    return client.get('/api/companion/cast/draft', params={'key': key})


def note(client, mom, text):  # noqa: F811
    with client.app.state.database.connect(write=True) as connection:
        details = decode(one(connection, 'SELECT details FROM circle_people WHERE id=?', (mom['person_id'],))['details'])
        connection.execute('UPDATE circle_people SET details=? WHERE id=?',
                           (encode(details | {'note': text}), mom['person_id']))


def as_they_are(client, clock, mom):  # noqa: F811
    """How close the two of them start in the circle."""
    with client.app.state.database.connect() as connection:
        return pairs.pair(connection, pairs.companion_key(mom['host']), mom['key'], clock.now())['start']


def test_only_someone_met_can_be_talked_to(client, mom):  # noqa: F811
    assert draft(client, mom['key']).status_code == 404


def test_the_profile_is_who_their_page_says_they_are(client, clock, provider, mom):  # noqa: F811
    meet(client, clock, provider, mom)
    found = ok(draft(client, mom['key']))
    made = found['definition']
    assert found['family'] == 'Mira' and found['person']['role'] == "Mira's mom" and found['person']['age'] == 58
    assert made['name'] == 'Lestara Lee' and "Mira's mom." in made['identity'] and '58-year-old woman' in made['identity']
    assert made['personality'] == 'Sews for half the street.' and made['relationship'] == 'friendship'
    assert "Lestara is Mira's mom" in made['history_together'] and 'You have met in person once' in made['history_together']
    assert 'the user' not in made['history_together'] and made['starting_closeness'] == 2
    # Their own hours, once their page has some.
    week = [{'key': 'work', 'label': 'Seamstress', 'kind': 'work', 'days': [0, 1, 2], 'start': '09:30', 'end': '18:00',
             'themes': ['thread']}]
    with client.app.state.database.connect(write=True) as connection:
        connection.execute('UPDATE circle_people SET schedule=? WHERE id=?', (encode(week), mom['person_id']))
    made = ok(draft(client, mom['key']))['definition']
    assert [(block['key'], block['start']) for block in made['schedule']] == [('work', '09:30')] and made['routine'] == ''
    # With nothing on their page about who they are, they are drawn from their key, the same every time.
    note(client, mom, '')
    drawn = ok(draft(client, mom['key']))['definition']
    assert drawn['flaws'] and 'Lestara is' in drawn['personality']
    assert drawn == ok(draft(client, mom['key']))['definition']


def test_they_get_a_chat_of_their_own_and_are_one_person_from_then_on(client, clock, provider, mom):  # noqa: F811
    place = meet(client, clock, provider, mom)
    assert next(node for node in ok(client.get('/api/life/web'))['nodes'] if node['id'] == mom['key'])['start'] == 'Lestara'
    made = ok(draft(client, mom['key']))
    old, close = mom['host'], as_they_are(client, clock, mom)
    new = ok(client.post('/api/companion/cast/switch', json={'key': mom['key'], 'definition': made['definition']}))
    assert new['version']['definition']['name'] == 'Lestara Lee' and new['townsfolk_key'] == mom['key']
    opened = ok(client.get('/api/story'))
    # A companion now, in the scene by their own day and no longer as someone from Mira's circle.
    assert {item['name'] for item in opened['companions']} == {'Lestara', 'Mira'}
    assert mom['key'] not in {item['key'] for item in opened['people']}
    assert mom['key'] not in {sheet['key'] for sheet in people_of(client)}
    assert "Lestara, Mira's mom" not in opened['scene']['around'] and opened['scene']['place']['id'] == place
    assert draft(client, mom['key']).status_code == 409
    with client.app.state.database.connect() as connection:
        now = clock.now()
        tie = pairs.between(connection, pairs.companion_key(new['id']), pairs.companion_key(old), now)
        assert tie['how'] == "Lestara is Mira's mom" and tie['start'] == close
        # Asked into a group as the companion, not as Mira's guest as well.
        guests = group_guests.candidates(connection, [{'member': pairs.companion_key(old)}], now)
        assert guests and mom['key'] not in {person['key'] for person in guests}
        assert by_id(connection, old)['active_version_id']
    # On the web they are one person too, met with the user as before.
    nodes = ok(client.get('/api/life/web'))['nodes']
    assert [node['kind'] for node in nodes if node['name'].startswith('Lestara')] == ['companion']
    # Their chat and life open like anyone's.
    for path in ('/api/life/circle', '/api/life/today', '/api/companion/cast', '/api/chats'):
        assert client.get(path).status_code in (200, 404), path


def test_what_the_user_says_of_the_two_of_them_wins(client, clock, provider, mom):  # noqa: F811
    meet(client, clock, provider, mom)
    found = ok(draft(client, mom['key']))
    [tie] = found['ties']
    assert tie['how'] == "Lestara is Mira's mom" and tie['level'] == as_they_are(client, clock, mom)
    new = ok(client.post('/api/companion/cast/switch', json={
        'key': mom['key'], 'definition': found['definition'],
        'ties': [{'companion_id': mom['host'], 'level': 2, 'how': 'They have not spoken in years'}]}))
    with client.app.state.database.connect() as connection:
        told_ = pairs.backstory(connection, pairs.companion_key(new['id']), pairs.companion_key(mom['host']))
    assert told_['start_level'] == 2 and told_['how'] == 'They have not spoken in years'


def test_a_person_in_the_circle_is_the_one_on_the_timeline_being_lived(client, clock, mom):  # noqa: F811
    """A branched timeline keeps the same people under the same keys: the earlier one's row is not the one read."""
    close = as_they_are(client, clock, mom)
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE timelines SET status='frozen' WHERE id=?", (mom['timeline_id'],))
        connection.execute("INSERT INTO timelines (id, companion_id, status, created_at) VALUES ('later', ?, 'active', ?)",
                           (mom['host'], clock.now().isoformat()))
        connection.execute("UPDATE companions SET active_timeline_id='later' WHERE id=?", (mom['host'],))
        row = dict(one(connection, 'SELECT * FROM circle_people WHERE id=?', (mom['person_id'],)))
        row |= {'id': 'later-mom', 'timeline_id': 'later'}
        connection.execute(f"INSERT INTO circle_people ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                           tuple(row.values()))
    assert as_they_are(client, clock, mom) == close
