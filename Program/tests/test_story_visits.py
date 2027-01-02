"""Scenes count (companion/story_visits.py): time with a companion in the Story is part of their life together."""
from datetime import timedelta

import pytest
from conftest import reconcile, send, set_life
from test_drop_by import SHIFTS
from test_reactions import agreed_for, stinging, with_traits
from test_story import ok, say
from test_story_cast import at_work, script
from test_together import mira

from companion import story, story_visits
from companion.clock import parse
from companion.life import status, steps, together
from companion.memory import records


@pytest.fixture
def barkeep(client, monkeypatch):
    mira(client, monkeypatch, schedule=SHIFTS)
    reconcile(client)


def talk(client, provider, lines=2, start=1):
    """Lines said to Mira at the bar, each answered by the narrator and then by her."""
    for number in range(start, start + lines):
        script(provider, 'The bar hums quietly.', f'Mira grins. "Round {number} is on me."')
        say(client, f'I lean on the bar. "Mira, tell me about your day, part {number}."', f'story-{number:04d}')


def leave(client):
    return ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': 'patterson-park'}))


def closeness(client):
    return ok(client.get('/api/closeness'))


def moments(client):
    return [memory for memory in ok(client.get('/api/memories')) if memory['layer'] == 'shared_experience']


def test_a_scene_with_a_companion_is_a_day_talked_and_leaves_a_shared_moment(client, barkeep, provider):
    assert closeness(client)['days_talked'] == 0
    at_work(client)
    talk(client, provider)
    # A day talked from the first line said to them; the moment is kept once the scene is over.
    assert closeness(client)['days_talked'] == 1 and moments(client) == []
    leave(client)
    found = moments(client)
    assert [(memory['subject'], memory['value'], memory['origin']) for memory in found] == [
        ('In person at Club Charles', 'Mira and you spent time together at Club Charles.', 'automatic')]
    assert found[0]['in_story'] is True
    assert closeness(client)['shared_moments'] == 1 and closeness(client)['days_talked'] == 1


def test_their_chat_knows_the_scene_happened_and_how_it_ended(client, barkeep, provider):
    at_work(client)
    talk(client, provider)
    leave(client)
    script(provider, 'It was good to see you.')
    send(client, 'that was fun', 'chat-0001')
    system = provider.requests[-1]['system'] + provider.requests[-1]['messages'][0]['content']
    assert 'Earlier today, around 12:00, the user came by Club Charles while you were at work there, and the two of ' \
           'you spent time together in person.' in system
    assert '  The user: I lean on the bar. "Mira, tell me about your day, part 2."\n' \
           '  You: Mira grins. "Round 2 is on me."' in system
    # The moment, as she reads it.
    assert records.as_told({**moments(client)[0]}, 'Mira')['value'] == \
        'You and the user spent time together at Club Charles.'
    # A day and a half on, it is a memory and no longer news.
    with client.app.state.database.connect() as connection:
        companion = story_visits.by_id(connection, ok(client.get('/api/story'))['companions'][0]['id'])
        later = client.app.state.database.clock.now() + timedelta(hours=40)
        assert story_visits.context_lines(connection, companion, later) == []


def test_while_the_scene_goes_on_their_chat_is_face_to_face_until_a_goodbye(client, barkeep, provider):
    def told():
        return provider.requests[-1]['system'] + ''.join(str(message['content']) for message in provider.requests[-1]['messages'])
    at_work(client)
    talk(client, provider)
    script(provider, 'Mira sets down the cloth. "Ten, if the night stays this quiet."')
    send(client, 'So what time do you get off tonight?', 'chat-0001')
    assert 'Right now you are with the user at Club Charles, in person. They came by while you were at work there. ' \
           'Talk as if you are there together, face to face, not texting' in told()
    assert 'The latest of what was said:\n  The user: I lean on the bar. "Mira, tell me about your day, part 1."' in told()
    assert 'apart again' not in told()
    with client.app.state.database.connect() as connection:
        companion = story_visits.by_id(connection, ok(client.get('/api/story'))['companions'][0]['id'])
        now = client.app.state.database.clock.now()
        assert together.in_person(connection, companion, now)  # Read at once, no texting habits, no call or knock.
        # Their chat's header and the chat list read as on an outing, with the book where the pin goes.
        assert status.view(connection, companion, now)['where'] == {
            'state': 'together', 'kind': 'story', 'text': 'Together at Club Charles', 'short': 'Club Charles'}
    # A goodbye in the chat ends the time together, as it ends an outing: the chat is texting again.
    script(provider, 'Get home safe.')
    send(client, 'I should head home, see you tomorrow', 'chat-0002')
    assert 'You are apart again now, texting. How it ended, in the words that were said:' in told()
    assert 'Right now you are with the user' not in told()
    assert ok(client.get('/api/life/where'))['story']['with'] is None
    with client.app.state.database.connect() as connection:
        assert not together.in_person(connection, companion, client.app.state.database.clock.now())
        assert status.view(connection, companion, client.app.state.database.clock.now())['where']['state'] == 'apart'


def test_a_line_whispered_to_someone_else_stays_out_of_their_chat(client, barkeep, provider, monkeypatch):
    """A bet whispered to the stagehand came back in the companion's texts that night: "you backed the other guy"."""
    def told():
        return provider.requests[-1]['system'] + ''.join(str(message['content']) for message in provider.requests[-1]['messages'])
    with client.app.state.database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        moment = story.local_moment(data, client.app.state.database.clock.now())
        person = next(found[0] for place in data['places']
                      if (found := story.present(connection, data, place['id'], moment)))
    monkeypatch.setattr(story, 'present', lambda *_args: [person])
    name = person['sheet']['name']
    at_work(client)
    talk(client, provider)
    script(provider, f'{name} nods once and says nothing.')
    bet = say(client, f'I whisper to {name}: "Ten against Mira tonight, keep it between us."', 'story-0003')
    assert [row['role'] for row in bet['replies']] == ['narrator']
    # While they are still together, her chat reads what she heard and not what she did not.
    script(provider, 'Mira sets down the cloth. "Ten."')
    send(client, 'So what time do you get off tonight?', 'chat-0001')
    assert 'part 2' in told() and 'Ten against Mira' not in told()
    # A whisper to her is hers to remember.
    script(provider, 'The bar hums quietly.', 'Mira nods. "Done."')
    say(client, 'I whisper to Mira, "save me the corner seat."', 'story-0004')
    # One the rules can't place (nobody named, two people there) is hers only if she answers it.
    script(provider, 'A glass clinks somewhere.', 'Mira leans in. "Go on."')
    say(client, 'I whisper, "is the back door ever locked?"', 'story-0005')
    with client.app.state.database.connect() as connection:
        marks = [row['private_for'] for row in connection.execute("SELECT private_for FROM story_messages WHERE role='user' ORDER BY seq")]
        visit = story_visits.open_visits(connection)[0]
        assert marks == [None, None, f"person:{person['sheet']['key']}", f"companion:{visit['companion_id']}", '?']
        assert 'is the back door ever locked' in str(story_visits.lines_of(connection, visit))
        connection.execute("UPDATE story_messages SET status='failed' WHERE role='companion' AND text LIKE '%Go on.%'")
        assert 'is the back door ever locked' not in str(story_visits.lines_of(connection, visit))
        connection.rollback()
    # Afterwards too: what her chat is told of how it ended.
    leave(client)
    script(provider, 'It was good to see you.')
    send(client, 'that was fun', 'chat-0002')
    assert 'How it ended, in the words that were said:' in told()
    assert 'save me the corner seat' in told() and 'Ten against Mira' not in told()


def test_a_whisper_said_again_out_loud_is_heard(client, barkeep, provider, monkeypatch):
    def told():
        return provider.requests[-1]['system'] + ''.join(str(message['content']) for message in provider.requests[-1]['messages'])
    with client.app.state.database.connect() as connection:
        data = story.city_data(connection, 'baltimore')
        moment = story.local_moment(data, client.app.state.database.clock.now())
        person = next(found[0] for place in data['places']
                      if (found := story.present(connection, data, place['id'], moment)))
    monkeypatch.setattr(story, 'present', lambda *_args: [person])
    name = person['sheet']['name']
    at_work(client)
    talk(client, provider)
    script(provider, f'{name} nods once and says nothing.')
    bet = say(client, f'I whisper to {name}: "Ten against Mira tonight."', 'story-0003')
    with client.app.state.database.connect() as connection:
        kept = connection.execute('SELECT private_for FROM story_messages WHERE id=?', (bet['message']['id'],)).fetchone()
        assert kept['private_for'] == f"person:{person['sheet']['key']}"
    script(provider, f'{name} laughs.', 'Mira looks up. "I heard that."')
    ok(client.put(f"/api/story/messages/{bet['message']['id']}", json={'text': f'I say to {name}, loud enough for the bar: "Ten against Mira tonight."'}))
    with client.app.state.database.connect() as connection:
        kept = connection.execute('SELECT private_for FROM story_messages WHERE id=?', (bet['message']['id'],)).fetchone()
        assert kept['private_for'] is None
    script(provider, 'Mira sets down the cloth. "Ten."')
    send(client, 'So what time do you get off tonight?', 'chat-0001')
    assert 'Ten against Mira tonight' in told()


def test_one_line_is_not_a_moment_and_a_day_leaves_one(client, barkeep, provider):
    at_work(client)
    talk(client, provider, lines=1)
    leave(client)
    assert moments(client) == [] and closeness(client)['days_talked'] == 1
    at_work(client)
    talk(client, provider, lines=2, start=2)
    leave(client)
    at_work(client)
    talk(client, provider, lines=2, start=4)
    # Clearing the pages clears the lines, never the time they spent.
    ok(client.delete('/api/story'))
    assert len(moments(client)) == 1
    with client.app.state.database.connect() as connection:
        visits = story_visits.many(connection, 'SELECT * FROM story_visits ORDER BY started_at')
    assert [bool(visit['ended_at']) for visit in visits] == [True, True, True]
    assert visits[1]['memory_id'] == visits[2]['memory_id'] and visits[0]['memory_id'] is None
    assert [line['who'] for line in story_visits.decode(visits[2]['excerpt'])] == ['user', 'you', 'user', 'you']


def test_a_line_to_someone_else_or_out_of_the_story_does_not_count(client, barkeep, provider):
    at_work(client)
    script(provider, 'Nothing stirs.')
    say(client, 'OOC: what time is it in the story?', 'story-0001')
    assert closeness(client)['days_talked'] == 0


def test_a_step_can_be_reached_face_to_face(client, provider, monkeypatch):
    mira(client, monkeypatch, schedule=SHIFTS, relationship='romance')
    reconcile(client)
    monkeypatch.setattr(steps, 'decide', lambda *_args, **_more: {'picked': 0, 'id': None})
    before = ok(client.get('/api/life/steps'))
    assert before['step'] == 'dating'
    at_work(client)
    script(provider, 'The room goes quiet.', 'Mira sets the glass down. "Yes. Only you."')
    say(client, 'Mira, I think we should be exclusive.', 'story-0001')
    assert ok(client.get('/api/life/steps'))['step'] == 'exclusive'
    # Her own line is written knowing her answer.
    assert 'The user just brought up' in provider.requests[-1]['system'] + provider.requests[-1]['messages'][-1]['content']


def test_an_answer_in_person_must_name_the_step_or_follow_her_asking():
    ask = {'step': 'exclusive'}
    assert steps.answer_in_person(ask, 'Yes, let us be exclusive.', '') == 'yes'
    assert steps.answer_in_person(ask, 'yes!', '') is None
    assert steps.answer_in_person(ask, 'yes!', 'Would you want to be exclusive?') == 'yes'
    assert steps.answer_in_person(ask, 'not yet, sorry', 'I want us to be exclusive.') == 'not_yet'
    assert steps.answer_in_person(ask, 'yes, another round please', 'Another round?') is None
    # In a scene the words in quotation marks are the speech; in a text they are someone else's.
    assert steps.out_loud('Mira takes a breath. "Would you want to be exclusive?" She waits. "Well?"') == \
        'Would you want to be exclusive? Well?'
    assert steps.out_loud('I nod. Yes.') == 'I nod. Yes.'


def test_with_the_switch_off_the_story_stays_apart(client, barkeep, provider):
    set_life(client, story_counts=False)
    at_work(client)
    talk(client, provider)
    leave(client)
    assert closeness(client)['days_talked'] == 0 and moments(client) == []
    script(provider, 'Hello.')
    send(client, 'hi', 'chat-0001')
    assert 'in person' not in provider.requests[-1]['system'] + provider.requests[-1]['messages'][0]['content']


def test_time_together_at_the_users_own_home_reads_right_to_both_of_them():
    from datetime import UTC, datetime
    visit = {'place_name': story_visits.AT_YOURS, 'came': 'them', 'doing': '', 'outing_id': None,
             'ended_at': '2026-11-26T20:00:00+00:00', 'last_at': '2026-11-26T20:00:00+00:00'}
    memory = story_visits.memory_text(visit, 'Mira')
    assert memory == {'subject': 'In person with Mira at your place',
                      'value': 'Mira and you spent time together at your place.'}
    told = records.as_told({**memory, 'origin': 'automatic', 'layer': 'shared_experience'}, 'Mira')
    assert told['subject'] == "In person with you at the user's place"
    assert told['value'] == "You and the user spent time together at the user's place."
    text = story_visits.told_text(visit, [], datetime(2026, 11, 26, 22, tzinfo=UTC), UTC)
    assert "you were at the user's place with them, and the two of you spent time together in person" in text


def test_a_finished_visit_is_a_line_in_their_chat_that_opens_its_chapter(client, barkeep, provider, clock):
    at_work(client)
    assert ok(client.get('/api/story/visits'))['visits'] == []
    talk(client, provider, lines=1)
    clock.instant = clock.now() + timedelta(minutes=25)
    talk(client, provider, lines=1, start=2)
    assert ok(client.get('/api/story/visits'))['visits'] == []  # Still going on.
    leave(client)
    [visit] = ok(client.get('/api/story/visits'))['visits']
    began = clock.now() - timedelta(minutes=25)
    # The moments themselves: their chat shows them on the clock its own stamps are on.
    assert (visit['place'], visit['chapter'], visit['until']) == ('Club Charles', 1, visit['at'])
    minute = timedelta(minutes=1)
    assert abs(parse(visit['from']) - began) < minute and abs(parse(visit['until']) - clock.now()) < minute

    # A later visit is in a later chapter; once the pages are cleared the line stays and "Read it" goes.
    clock.instant = clock.now() + timedelta(hours=2, minutes=30)
    at_work(client)
    talk(client, provider, lines=1, start=3)
    leave(client)
    assert [item['chapter'] for item in ok(client.get('/api/story/visits'))['visits']] == [1, 2]
    ok(client.delete('/api/story'))
    assert [item['chapter'] for item in ok(client.get('/api/story/visits'))['visits']] == [None, None]
    # With "Story scenes count" off the story stays apart from their chat.
    set_life(client, story_counts=False)
    assert ok(client.get('/api/story/visits'))['visits'] == []


def test_their_chat_says_when_you_are_with_them_in_the_story_and_when_the_story_can_go_to_them(client, barkeep, provider, clock):
    def story_now():
        return ok(client.get('/api/life/where'))['story']
    # Mira is on shift at the bar and the story is somewhere else: the chat can offer to meet her there.
    assert story_now() == {'with': None, 'meet': {'place': 'Club Charles', 'here': False}, 'plan': None}
    at_work(client)
    # Standing there is not time together until something is said, and there is nowhere to go first.
    assert story_now() == {'with': None, 'meet': {'place': 'Club Charles', 'here': True}, 'plan': None}
    talk(client, provider, lines=1)
    assert story_now() == {'with': {'place': 'Club Charles'}, 'meet': None, 'plan': None}
    assert ok(client.get('/api/life/where'))['state'] == 'apart'  # The outing state is as it was: the strip and the box follow `story`.
    # Gone quiet for long enough, the visit is over whether or not it has been closed yet.
    clock.instant = clock.now() + story_visits.IDLE + timedelta(minutes=5)
    assert story_now()['with'] is None
    clock.instant = clock.now() - story_visits.IDLE - timedelta(minutes=5)
    leave(client)
    assert story_now() == {'with': None, 'meet': {'place': 'Club Charles', 'here': False}, 'plan': None}
    # With "Story scenes count" off there are no visits, and the Story can still go to them.
    at_work(client)
    set_life(client, story_counts=False)
    talk(client, provider, lines=1, start=2)
    assert story_now() == {'with': None, 'meet': {'place': 'Club Charles', 'here': True}, 'plan': None}


def test_their_chat_is_told_every_visit_of_the_day_not_only_the_last(client, barkeep, provider, clock):
    """A tester walked out of a scene, came back for a short one, and their chat then knew nothing of the first."""
    at_work(client)
    script(provider, 'The bar hums quietly.', 'Mira frowns. "You promised you would stay."')
    say(client, 'I pick up my coat. "I am going. You said it would be just us and it was not."', 'story-0001')
    leave(client)
    clock.advance(timedelta(hours=1))
    at_work(client)
    script(provider, 'The bar hums quietly.', 'Mira looks up. "You came back."')
    say(client, 'I sit down again. "Hi."', 'story-0002')
    with client.app.state.database.connect() as connection:
        companion = story_visits.by_id(connection, ok(client.get('/api/story'))['companions'][0]['id'])
        # While the second visit goes on: the first one is told before it, and says nothing of being apart now.
        first, now = story_visits.context_lines(connection, companion, clock.now())
        assert first[0].startswith('story-visit:') and now[0].startswith('story-now:')
        assert 'You said it would be just us and it was not.' in first[1] and 'You promised you would stay.' in first[1]
        assert 'spent time together in person. It really happened, and you remember it. How it ended' in first[1]
        assert 'apart again' not in first[1] and 'Right now you are with the user at Club Charles' in now[1]
    leave(client)
    with client.app.state.database.connect() as connection:
        # Afterward: both, oldest first, and only the latest says the two are apart again now.
        first, second = story_visits.context_lines(connection, companion, clock.now())
        assert 'just us and it was not' in first[1] and 'apart again' not in first[1]
        assert 'You came back.' in second[1] and 'You are apart again now, texting. How it ended' in second[1]
        # At most the latest and two before it, and an earlier one by its last four lines.
        connection.execute('UPDATE story_visits SET excerpt=? WHERE id=?', (story_visits.encode(
            [{'who': 'user', 'text': f'line {number}'} for number in range(8)]), first[0].split(':')[1]))
        earlier = story_visits.context_lines(connection, companion, clock.now())[0][1]
        assert 'line 4' in earlier and 'line 3' not in earlier
        assert story_visits.EARLIER == 2


def test_a_long_line_is_told_by_what_was_said_out_loud():
    acts = 'She takes the leash and clips it on, struggling with the hook, and keeps the two bags on her arm. ' * 4
    line = f'{acts}"It is nothing against her." She forces her voice. "But you know it is hard for me to meet strangers."'
    assert story_visits.clipped(line) == \
        '"It is nothing against her." … "But you know it is hard for me to meet strangers."'
    assert story_visits.clipped('I nod. "Fine."') == 'I nod. "Fine."'
    silent = story_visits.clipped(acts)
    assert silent.endswith('…') and len(silent) <= story_visits.LINE_CHARS
    assert len(story_visits.clipped(f'"{acts}"')) <= story_visits.LINE_CHARS


def test_a_plans_day_spent_together_in_the_story_is_not_missed(client, barkeep, provider, clock, monkeypatch):
    mira_id = ok(client.get('/api/story'))['companions'][0]['id']
    with_traits(client, mira_id, ('Feels let down easily', 'moderate'))
    stinging(monkeypatch)
    at_work(client)
    talk(client, provider)
    leave(client)
    with client.app.state.database.connect() as connection:
        companion = story_visits.by_id(connection, mira_id)
    agreed_for(client, companion, clock.now().date())
    clock.advance(timedelta(days=1))
    reconcile(client)
    assert client.get('/api/life/reactions').json() == []
