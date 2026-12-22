"""Firsts (companion/life/firsts.py): a first kiss in person and becoming a couple are noticed by rule and kept as
shared memories, and "Something else" can become a couple by what is said (companion/life/steps.py)."""
from datetime import timedelta

import pytest
from conftest import reconcile, send
from test_drop_by import SHIFTS
from test_steps import becomes, make, prompt, says, view
from test_story import ok, say
from test_story_cast import at_work, script
from test_together import mira

from companion import consequences
from companion.characters import current
from companion.life import firsts, steps
from companion.memory import records

KISSES = (
    '*I lean in and kiss him*',
    'She pulls you close and kisses you, slow and sure.',
    '*kisses you softly* "I have wanted to do that all night."',
    'He cups her face in his hands and kisses her.',
    'Their lips meet, and the street goes quiet.',
    'I kissed her right there in the doorway.',
    '"Come here." Sett closes the distance and kisses you.',
    'She presses her lips to yours.',
    'They are still kissing when the tram goes by.',
)
NOT_KISSES = (
    'Kiss me.',
    'Please, just kiss me already',
    '"Kiss me," she says, grinning.',
    'I want to kiss you so badly',
    'Can I kiss you?',
    'She kisses your cheek and heads inside.',
    '*kisses the back of her hand*',
    'He presses a kiss to her forehead.',
    'We kissed last night and I cannot stop thinking about it',
    'I almost kissed you back there',
    "I'd kiss you if we weren't at your work",
    'She blows you a kiss from the door.',
    'Remember when we kissed on the pier?',
    "I'm not going to kiss you in front of everyone",
    'Dana told me she kissed Luis yesterday.',
    'What would you do if I kissed you?',
    'She thinks about kissing you and looks away.',
    'How was work today?',
    'The couple at the next table kisses, and somebody whistles.',
    'I watch Dana kiss Luis goodbye at the door.',
)


def moments(client):
    return [(memory['subject'], memory['value'], memory['origin']) for memory in ok(client.get('/api/memories'))
            if memory['layer'] == 'shared_experience']


def relationship(client):
    return client.get('/api/companion').json()['companion']['version']['definition']['relationship']


def test_a_kiss_is_read_from_what_is_done_not_from_what_is_said():
    for text in KISSES:
        assert firsts.kissed(text), text
    for text in NOT_KISSES:
        assert not firsts.kissed(text, 'Mira'), text
    assert firsts.kissed('I lean across the bar and kiss Mira.', 'Mira')
    assert not firsts.kissed('I lean across the bar and kiss Mira.')


def test_a_first_kiss_while_they_are_over_is_kept_once(client, monkeypatch, provider, clock):
    mira(client, monkeypatch, relationship='other')
    says(provider)
    send(client, '*I kiss you*', 'client-firsts-1')  # Monday noon, texting: nobody is there to kiss.
    assert moments(client) == []
    clock.advance(timedelta(hours=6))
    says(provider)
    send(client, 'wanna come over now?', 'client-firsts-2')
    says(provider, 'Mira sets her glass down, leans in and kisses you.')
    send(client, 'so, the couch or the balcony?', 'client-firsts-3')
    kept = ('First kiss with Mira', 'Mira and you kissed for the first time at your place.', 'automatic')
    assert moments(client) == [kept]
    says(provider)
    send(client, '*I kiss her again*', 'client-firsts-4')
    assert moments(client) == [kept]
    # She reads it her way round.
    with client.app.state.database.connect() as connection:
        row = dict(connection.execute("SELECT * FROM memories WHERE subject='First kiss with Mira'").fetchone())
    told = records.as_told({**row, 'origin': 'automatic'}, 'Mira')
    assert told['value'] == "You and the user kissed for the first time at the user's place."


def test_the_users_own_kiss_counts_and_family_never_does(client, monkeypatch, provider, clock):
    mira(client, monkeypatch, relationship='other')
    clock.advance(timedelta(hours=6))
    says(provider)
    send(client, 'wanna come over now?', 'client-firsts-5')
    says(provider)
    send(client, '*I take her hand, pull her in and kiss her*', 'client-firsts-6')
    assert [subject for subject, _value, _origin in moments(client)] == ['First kiss with Mira']
    with client.app.state.database.connect() as connection:
        companion = current(connection)
        family = {**companion, 'version': {**companion['version'], 'definition': {
            **companion['version']['definition'], 'relationship': 'family'}}}
        assert firsts.allowed(companion) and not firsts.allowed(family)


def test_a_first_kiss_in_a_story_scene_is_kept_with_where(client, monkeypatch, provider):
    mira(client, monkeypatch, schedule=SHIFTS, relationship='other')
    reconcile(client)
    at_work(client)
    script(provider, 'The bar hums quietly.', 'Mira laughs. "Took you long enough."')
    say(client, 'I lean across the bar and kiss Mira.', 'story-0001')
    assert ('First kiss with Mira', 'Mira and you kissed for the first time at Club Charles.', 'automatic') in \
        moments(client)


def test_her_own_line_in_a_scene_can_be_the_kiss(client, monkeypatch, provider):
    mira(client, monkeypatch, schedule=SHIFTS, relationship='other')
    reconcile(client)
    at_work(client)
    script(provider, 'The bar hums quietly.', 'Mira leans over the bar and kisses you. "There."')
    say(client, 'I lean on the bar. "Mira, long night?"', 'story-0001')
    assert 'First kiss with Mira' in [subject for subject, _value, _origin in moments(client)]


@pytest.fixture
def feels_the_same(monkeypatch):
    monkeypatch.setattr(consequences, 'roll', lambda _seed, found: found[0]['option'])


def test_something_else_becomes_a_couple_when_the_user_asks(client, provider, clock, monkeypatch, feels_the_same):
    make(client, monkeypatch, relationship='other')
    says(provider)
    send(client, 'hello!', 'client-couple-1')
    assert view(client)['ladder'] is None
    clock.advance(timedelta(days=42))
    says(provider)
    send(client, 'so... will you be my boyfriend?', 'client-couple-2')
    assert relationship(client) == 'romance'
    assert 'you feel the same' in prompt(provider) and 'You are dating now' in prompt(provider)
    found, today = view(client), clock.now().date().isoformat()
    assert [(item['step'], item['on'], item['how']) for item in found['steps']] == [
        ('dating', today, 'confession'), ('exclusive', today, 'confession')]  # Asked to be a couple, not only to date.
    assert ('Became a couple with Mira', 'Mira and you became a couple.', 'automatic') in moments(client)
    assert 'Became a couple' in [version['note'] for version in client.get('/api/companion/versions').json()]


def test_the_engine_may_say_no_unless_they_have_kissed(client, provider, clock, monkeypatch):
    make(client, monkeypatch, relationship='other')
    monkeypatch.setattr(consequences, 'roll', lambda _seed, found: found[-1]['option'])
    says(provider)
    send(client, 'I have feelings for you', 'client-couple-3')
    assert relationship(client) == 'other' and steps.TOLD_OTHER in prompt(provider)
    assert moments(client) == []
    with client.app.state.database.connect(write=True) as connection:
        firsts.keep(connection, current(connection), firsts.KISS_SUBJECT, firsts.KISS_VALUE.replace('{where}', ''),
                    clock.now().isoformat())
    says(provider)
    send(client, 'are we a couple now?', 'client-couple-4')
    assert relationship(client) == 'romance' and 'you feel the same' in prompt(provider)


def test_a_yes_to_their_own_words_makes_them_a_couple(client, provider, clock, monkeypatch):
    make(client, monkeypatch, relationship='other')
    says(provider, 'I have to say it. I love you. Be my girlfriend?')
    send(client, 'what is it?', 'client-couple-5')
    assert relationship(client) == 'other'
    says(provider)
    send(client, 'yes!! of course', 'client-couple-6')
    assert relationship(client) == 'romance'
    assert 'they just said they feel the same' in prompt(provider)
    assert ('Became a couple with Mira', 'Mira and you became a couple.', 'automatic') in moments(client)


def test_asked_face_to_face_in_a_scene_they_become_a_couple(client, monkeypatch, provider, feels_the_same):
    mira(client, monkeypatch, schedule=SHIFTS, relationship='other')
    reconcile(client)
    at_work(client)
    script(provider, 'The bar goes quiet.', 'Mira sets the glass down. "Yes. Obviously yes."')
    say(client, 'I take a breath. "Mira, will you be my girlfriend?"', 'story-0001')
    assert relationship(client) == 'romance'
    assert 'you feel the same' in provider.requests[-1]['system'] + provider.requests[-1]['messages'][-1]['content']
    assert 'Became a couple with Mira' in [subject for subject, _value, _origin in moments(client)]


def test_talk_about_couples_and_a_locked_companion_change_nothing(client, provider, clock, monkeypatch, feels_the_same):
    make(client, monkeypatch, relationship='other')
    for number, text in enumerate(('Dana asked Luis to be her boyfriend', "we're not a couple, relax",
                                   'what if I said be my girlfriend?', 'yes, pizza sounds great')):
        says(provider)
        send(client, text, f'client-couple-1{number}')
    assert relationship(client) == 'other'
    assert client.put('/api/life/steps', json={'just_friends': True}).status_code == 200
    says(provider)
    send(client, 'be my girlfriend?', 'client-couple-20')
    assert relationship(client) == 'other'


def test_a_friend_who_says_yes_is_remembered_too(client, provider, clock, monkeypatch, feels_the_same):
    make(client, monkeypatch, relationship='friendship')
    says(provider)
    send(client, "I think I'm falling for you", 'client-couple-30')
    assert relationship(client) == 'romance'
    assert [subject for subject, _value, _origin in moments(client)] == ['Started dating Mira']


def test_a_romance_set_by_hand_weeks_in_is_remembered_from_that_day(client, provider, clock, monkeypatch):
    make(client, monkeypatch, relationship='other')
    says(provider)
    send(client, 'hello!', 'client-couple-40')
    clock.advance(timedelta(days=42))
    becomes(client, 'romance')
    view(client)
    assert moments(client) == [('Started dating Mira', 'Mira and you started dating.', 'automatic')]
    # Deleted by the user, it stays gone.
    [memory] = [item for item in ok(client.get('/api/memories')) if item['layer'] == 'shared_experience']
    assert client.post(f"/api/memories/{memory['id']}/delete", json={}).status_code == 200
    clock.advance(timedelta(days=1))
    view(client)
    assert moments(client) == []
    assert steps.TURNED_TOP == 'exclusive'
