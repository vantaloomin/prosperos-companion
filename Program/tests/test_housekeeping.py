"""Old circumstances lapse and lines said twice become one (companion/memory/housekeeping.py)."""
from datetime import timedelta

from test_memory import remember, system_prompt

from companion.clock import stamp
from companion.memory import housekeeping, records

HEADING = "## The user's current circumstances"


def upkeep(client):
    client.app.state.life.spread_news()


def listed(client, history=False) -> list[dict]:
    return client.get('/api/memories', params={'history': history}).json()


def current(client, subject) -> dict:
    return next(item for item in listed(client) if item['subject'] == subject)


def said(client, companion, value: str, subject='Health') -> dict:
    """As the memory rules save what a message says: a circumstance found in the user's words."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        owner = records.require_current(connection)
        return records.insert(connection, owner, {'layer': 'temporary', 'subject': subject, 'value': value},
                              now=database.now(), origin='automatic')[0]


def test_a_circumstance_lapses_two_weeks_after_it_was_said(client, companion, clock):
    said(client, companion, 'has a cold')
    clock.advance(timedelta(days=13))
    upkeep(client)
    assert current(client, 'Health')['current'] is True and 'Health: has a cold' in system_prompt(client)
    clock.advance(timedelta(days=2))
    upkeep(client)
    cold = current(client, 'Health')
    # It ended where its two weeks did, not when the upkeep got to it, and it stays in Memories as history.
    assert cold['current'] is False and cold['status'] == 'active'
    assert cold['applies_until'] == stamp(clock.now() - timedelta(days=1))
    assert HEADING not in system_prompt(client)


def test_saying_it_again_keeps_it(client, companion, clock):
    first = said(client, companion, 'has a cold')
    clock.advance(timedelta(days=10))
    again = said(client, companion, 'Has a cold')
    assert again['id'] == first['id'] and again['stated_at'] == stamp(clock.now())  # One memory, last said today.
    clock.advance(timedelta(days=10))
    upkeep(client)
    assert current(client, 'Health')['current'] is True
    clock.advance(timedelta(days=5))
    upkeep(client)
    assert current(client, 'Health')['current'] is False
    # Said once more after it lapsed, it is a new memory with two weeks of its own.
    fresh = said(client, companion, 'has a cold')
    assert fresh['id'] != first['id'] and 'Health: has a cold' in system_prompt(client)


def test_what_the_user_pinned_or_gave_an_end_stays_as_they_left_it(client, companion, clock):
    pinned = remember(client, layer='temporary', subject='Knee', value='recovering from knee surgery')
    assert client.post(f"/api/memories/{pinned['id']}/pin", json={'pinned': True}).status_code == 200
    until = stamp(clock.now() + timedelta(days=40))
    remember(client, layer='temporary', subject='Sabbatical', value='on a sabbatical', applies_until=until)
    remember(client, layer='user_fact', subject='Home city', value='Chicago')
    clock.advance(timedelta(days=30))
    upkeep(client)
    assert current(client, 'Knee')['current'] is True and current(client, 'Knee')['applies_until'] is None
    assert current(client, 'Sabbatical')['applies_until'] == until
    assert current(client, 'Home city')['current'] is True  # Only circumstances lapse.


def test_the_users_word_brings_a_lapsed_one_back(client, companion, clock):
    said(client, companion, 'on crutches', subject='Leg')
    clock.advance(timedelta(days=20))
    upkeep(client)
    lapsed = current(client, 'Leg')
    assert lapsed['current'] is False
    later = stamp(clock.now() + timedelta(days=30))
    response = client.post(f"/api/memories/{lapsed['id']}/correct",
                           json={'value': 'on crutches', 'expected_revision': lapsed['revision'],
                                 'applies_until': later})
    assert response.status_code == 200, response.text
    upkeep(client)
    assert current(client, 'Leg')['current'] is True and current(client, 'Leg')['applies_until'] == later
    assert 'Leg: on crutches' in system_prompt(client)


def test_a_line_about_the_user_said_twice_becomes_one(client, companion, clock):
    first = remember(client, layer='user_fact', subject='Cooking', value='can bake bread', source_message_ids=[])
    assert client.post(f"/api/memories/{first['id']}/pin", json={'pinned': True}).status_code == 200
    clock.advance(timedelta(days=3))
    second = remember(client, layer='user_fact', subject='Cooking', value='Can bake bread and pies in the old oven')
    remember(client, layer='user_fact', subject='Cooking', value='a very bad cook')  # Another fact: it stays.
    upkeep(client)
    kept = [item for item in listed(client) if item['subject'] == 'Cooking']
    assert sorted(item['value'] for item in kept) == ['Can bake bread and pies in the old oven', 'a very bad cook']
    # The later line stays, with the pin of the one folded into it, and the earlier one is history.
    assert next(item for item in kept if item['id'] == second['id'])['pinned'] is True
    history = {item['id']: item for item in listed(client, history=True)}
    assert history[first['id']]['status'] == 'superseded' and history[first['id']]['retracted'] is False
    prompt = system_prompt(client)
    assert 'Can bake bread and pies in the old oven' in prompt and 'Cooking: can bake bread\n' not in prompt
    upkeep(client)  # Nothing more to do: the memory revision stays where it is.
    assert [item['value'] for item in listed(client) if item['subject'] == 'Cooking'] == \
        [item['value'] for item in kept]


def test_the_same_words_about_someone_else_are_another_fact(client, companion):
    with client.app.state.database.connect(write=True) as connection:
        owner = records.require_current(connection)
        now = client.app.state.database.now()
        for name in ('Biscuit', 'Pepper'):
            connection.execute('INSERT INTO user_people (id, companion_id, name, relation, created_at, updated_at) '
                               'VALUES (?, ?, ?, ?, ?, ?)', (name, owner['id'], name, 'dog', now, now))
            records.insert(connection, owner, {'layer': 'user_fact', 'subject': 'Likes', 'subject_key': 'likes',
                                               'value': 'being on laps', 'person_id': name}, now=now)
        records.insert(connection, owner, {'layer': 'user_fact', 'subject': "Biscuit's travel behavior",
                                           'value': 'can be calm and behave on a long trip'}, now=now)
        records.insert(connection, owner, {'layer': 'user_fact', 'subject': "Pepper's travel behavior",
                                           'value': 'will be calm and behave on a long trip'}, now=now)
        assert housekeeping.merge(connection, client.app.state.database.clock.now()) == 0


def test_only_lines_that_say_the_same_are_folded():
    assert housekeeping.said_again('has a small balcony', 'Has a small balcony, and grows herbs on it')
    assert housekeeping.said_again('likes quiet evenings by the river', 'likes quiet evenings by the river a lot')
    assert housekeeping.said_again('loves baking bread on Sundays', 'loves baking bread on Sundays')
    # The later line must say all of the earlier one, or nearly the same words.
    assert not housekeeping.said_again('has a small balcony and grows herbs on it', 'has a small balcony')
    assert not housekeeping.said_again('works at the bakery on Main Street', 'works at the bakery on Oak Street')
    assert not housekeeping.said_again('apples', 'apples and pears')  # One word is too little to go by.
    assert not housekeeping.said_again('pears', 'apples')


def test_shared_moments_and_plans_never_merge_on_their_own(client, companion, clock):
    for day in (2, 6):
        remember(client, layer='shared_experience', subject='A walk by the canal',
                 value=f'Went out together for a walk by the canal on November {day}.',
                 applies_from=stamp(clock.now() - timedelta(days=day)))
    upkeep(client)
    assert len([item for item in listed(client) if item['subject'] == 'A walk by the canal']) == 2
