"""What was said in the Story is remembered (companion/story_recall.py), and read for facts (memory/story_suggest.py)."""
import asyncio
import json
from datetime import timedelta

import pytest
from conftest import reconcile, send
from test_cast import chatty, switch  # noqa: F401 - `chatty` is a fixture
from test_drop_by import SHIFTS
from test_story import busy_place, ok, say
from test_story_cast import at_work, script
from test_story_visits import leave
from test_together import mira

from companion import story_people, story_recall, story_visits
from companion.characters import current
from companion.memory import story_suggest


@pytest.fixture
def barkeep(client, monkeypatch):
    mira(client, monkeypatch, schedule=SHIFTS)
    reconcile(client)


def tell(client, provider, text, reply, number):
    script(provider, 'The bar hums quietly.', reply)
    say(client, text, f'recall-{number:04d}')


def walnut(client, provider):
    """An evening at the bar with a story in it, and enough after it that it is not how the evening ended."""
    at_work(client)
    tell(client, provider, '"Any embarrassing stories, Mira?"', 'Mira winces. "I fell out of a walnut tree at twelve."', 0)
    for number in range(1, 6):
        tell(client, provider, f'"Another round, number {number}."', f'"Coming up, {number}."', number)
    leave(client)


def remembered(client, **options):
    with client.app.state.database.connect() as connection:
        return story_recall.passages(connection, current(connection), **options)


def asked(client, provider, text, number=1):
    script(provider, 'Ha.')
    send(client, text, f'ask-{number:04d}')
    return provider.requests[-1]['prompt']


def test_a_scene_from_days_ago_comes_back_when_the_chat_touches_it(client, clock, barkeep, provider):
    walnut(client, provider)
    clock.advance(timedelta(days=5))
    told = asked(client, provider, 'remember falling out of that walnut tree?')
    assert '- In person at Club Charles (' in told
    assert 'The user: "Any embarrassing stories, Mira?" You: Mira winces. "I fell out of a walnut tree at twelve."' in told
    # The narrator's telling is not theirs to have heard, and nothing comes back that the talk does not touch.
    assert 'The bar hums' not in told
    assert 'walnut' not in asked(client, provider, 'what a rainy morning', 2).split('## Possibly relevant memories')[-1]


def test_what_their_notes_already_hold_is_not_told_twice(client, barkeep, provider):
    at_work(client)
    tell(client, provider, '"Any walnut tree stories, Mira?"', 'Mira winces. "I fell out of one."', 1)
    leave(client)
    assert asked(client, provider, 'that walnut tree!').count('Any walnut tree stories') == 1


def test_scenes_not_counting_keeps_the_story_apart(client, clock, barkeep, provider):
    walnut(client, provider)
    assert client.put('/api/life/settings', json={'story_counts': False}).status_code == 200
    assert remembered(client) == []


def test_clearing_the_pages_clears_the_writing_and_not_what_they_remember(client, barkeep, provider):
    walnut(client, provider)
    before = remembered(client)
    assert len(before) == 6
    ok(client.delete('/api/story'))
    assert [(item['id'], item['line']) for item in remembered(client)] == [(item['id'], item['line']) for item in before]


def test_a_later_scene_knows_the_one_before(client, clock, barkeep, provider):
    walnut(client, provider)
    clock.advance(timedelta(hours=1))
    at_work(client)
    tell(client, provider, '"Hi again. Tell me the walnut tree one, Mira."', '"Again?"', 9)
    told = provider.requests[-1]['prompt']
    assert 'spent time together in person' in told
    assert '"Another round, number 5."' in told  # How it ended, in the words said.
    assert 'I fell out of a walnut tree at twelve.' in told  # And what it was asked about, from earlier on.
    assert 'You are apart again now, texting.' not in told
    # The line being answered is in front of them, not a memory.
    assert all('Hi again' not in item['said'] for item in remembered(client, in_scene=True))


def test_a_branch_remembers_the_scenes_before_it(client, barkeep, provider):
    walnut(client, provider)
    script(provider, 'Morning.')
    send(client, 'morning', 'before-branch')
    ok(client.delete('/api/story'))
    message = ok(client.get('/api/conversation'))['messages'][-1]
    response = client.post('/api/timelines', json={'message_id': message['id']})
    assert response.status_code in (200, 201), response.text
    assert any('walnut' in item['said'] + item['line'] for item in remembered(client))


@pytest.fixture
def town(connected, chatty):  # noqa: F811
    """A companion, a text model, and a town where people are met."""


def meet(client, clock, provider):
    """Someone met at a place in town, in three exchanges of which the middle one does not name them. Their key."""
    place, people = busy_place(client, clock)
    sheet = people[0]['sheet']
    ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place['id']}))
    for number, (said, reply) in enumerate((
            (f'"Hi {sheet["name"]}, I keep bees."', f'"Bees!" {sheet["name"]} says. "I was stung once, on a ferry."'),
            ('"On a ferry?"', '"Right on the nose," comes the answer.'),
            ('"Poor thing."', f'{sheet["name"]} laughs. "I lived."'))):
        script(provider, reply)
        say(client, said, f'meet-{number:04d}')
    return sheet['key']


def test_someone_met_in_the_story_becomes_a_companion_who_remembers_it(client, clock, town, provider):
    key = meet(client, clock, provider)
    ok(client.delete('/api/story'))  # What was said outlives the pages.
    switch(client, key)
    found = remembered(client)
    assert [item['said'] for item in found][1:] == ['"On a ferry?"', '"Poor thing."']
    # A first text that touches none of it still finds them knowing how the two met.
    told = asked(client, provider, 'hey you')
    assert 'when the user met you' in told and 'I was stung once, on a ferry.' in told and 'I keep bees' in told


def test_someone_started_over_with_remembers_from_the_day_they_met_again(client, clock, town, provider):
    key = meet(client, clock, provider)
    with client.app.state.database.connect(write=True) as connection:
        later = clock.now() + timedelta(days=2)
        connection.execute('UPDATE story_people SET first_met_at=?, last_met_at=? WHERE key=?',
                           (later.isoformat(), later.isoformat(), key))
        assert story_recall.met_passages(connection, story_people.known(connection)[key]) == []


def test_talk_about_someone_is_not_theirs_to_remember():
    dana = {'full': 'Dana Cole', 'name': 'Dana'}
    assert story_recall.spoken_of(dana, 'Dana leans in. "Go on," Dana says.')
    assert not story_recall.spoken_of(dana, '"Dana is late again," Theo mutters.')


# Read for facts -------------------------------------------------------------------------------------------------

def test_only_what_is_said_out_loud_is_read():
    assert story_suggest.speech('*she sighs* I grew up in Lyon. *she sips*') == 'I grew up in Lyon.'
    assert story_suggest.speech('I lean in. "I grew up in Lyon."') == 'I grew up in Lyon.'


@pytest.fixture
def reader(client, provider, barkeep):
    """Runs the memory model once over what waits, with the facts it answers. Returns the batch it was sent."""
    for body in ({'automatic_memory': True}, {'model_memory_suggestions': True}):
        assert client.put('/api/settings', json=body).status_code == 200
    state = client.app.state

    def read(*facts):
        provider.requests.clear()
        script(provider, json.dumps(list(facts)))
        count = asyncio.run(story_suggest.suggest(state.database, provider, state.conversation.scheduler, lambda config: ''))
        return json.loads(provider.requests[-1]['messages'][-1]['content']) if count else None
    return read


FACT = {'message': 1, 'layer': 'user_fact', 'subject': 'Fear', 'value': 'terrified of deep water since the lake'}


def told_fact(client, clock, provider):
    at_work(client)
    tell(client, provider, 'I shiver. "Honestly, terrified of deep water, ever since the lake."', '"Noted."', 1)
    clock.advance(timedelta(minutes=5))


def test_a_fact_the_rules_miss_in_a_scene_is_kept_with_the_line_it_came_from(client, clock, provider, reader):
    told_fact(client, clock, provider)
    sent = reader(FACT)
    assert sent == [{'message': 1, 'to': 'Mira', 'text': 'Honestly, terrified of deep water, ever since the lake.'}]
    memory = next(item for item in ok(client.get('/api/memories')) if item['subject'] == 'Fear')
    assert memory['origin'] == 'automatic' and 'deep water' in memory['story_line']
    assert reader(FACT) is None  # Once each.


def test_an_answer_the_line_does_not_say_is_dropped(client, clock, provider, reader):
    told_fact(client, clock, provider)
    reader({**FACT, 'value': 'owns three racing yachts in Monaco'})
    assert not [item for item in ok(client.get('/api/memories')) if item['subject'] == 'Fear']


def test_turning_memory_off_stops_what_was_waiting(client, clock, provider, reader):
    told_fact(client, clock, provider)
    assert client.put('/api/settings', json={'automatic_memory': False}).status_code == 200
    assert reader(FACT) is None


def test_leaving_the_memory_out_leaves_the_exchange_out(client, clock, provider, reader):
    told_fact(client, clock, provider)
    reader(FACT)
    leave(client)
    assert len(remembered(client)) == 1
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE memories SET status='excluded' WHERE subject='Fear'")
    assert remembered(client) == []


def test_visits_are_told_in_the_companions_own_terms(client, barkeep):
    visit = {'place_id': 'x', 'companion_id': 'c', 'place_name': story_visits.AT_YOURS}
    assert story_recall.place_told(visit) == "the user's place"
