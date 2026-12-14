"""How the user writes their own lines in the Story is read from their own typing (companion/story_voice.py): a user
who writes "*she tries to pick the lock*" or "Luna tries to…" has their tries rolled as one who writes "I" does."""
import pytest
from test_drafting import connect
from test_story import ok, say

from companion import story_attempts, story_voice

THIRD = {'names': ['Luna'], 'pronoun': 'she', 'third': True, 'starred': True, 'others': {'sett': 'he', 'mira': 'she'}}
FIRST = THIRD | {'third': False, 'starred': False}


@pytest.fixture(autouse=True)
def tries(monkeypatch):
    monkeypatch.setattr(story_attempts, 'ACTIVE', True)


def test_what_is_done_is_between_the_asterisks_or_outside_the_quotes():
    assert story_voice.doing('I lean in. "I\'ll try to climb it tomorrow."').strip() == 'I lean in.  …'
    # A line that keeps its doing between asterisks: the rest is talk.
    line = "*she looks at the tins, then at the door*\n\nOh I.. I'll try to come back tomorrow. *she nods slowly*"
    assert story_voice.doing(line) == 'she looks at the tins, then at the door\nshe nods slowly'
    # A stressed word is not something done, unless that is how this user writes.
    assert story_voice.doing('I *really* try to climb the wall.') == 'I *really* try to climb the wall.'
    assert story_voice.doing("*she nods* I'll try to climb it.") == "*she nods* I'll try to climb it."
    assert story_voice.doing("*she nods* I'll try to climb it.", starred=True) == 'she nods'


@pytest.mark.parametrize('line, what, kind', [
    ('Luna tries to climb the fence at the back of the yard.', 'climb the fence at the back of the yard', 'body'),
    ('*she looks at the door, then tries to pick the lock*', 'pick the lock', 'quiet'),
    ('She picks the lock on the back door.', 'picks the lock on the back door', 'quiet'),
    ('Luna quietly slips the pastry into her pocket while no one is looking.', 'slips the pastry into her pocket', 'quiet'),
    ('She talks her way past the bouncer.', 'talks her way past the bouncer', 'words'),
    ('She will try to convince the guard to let her in.', 'convince the guard to let her in', 'words'),
    ('*she is trying to climb over the wall*', 'climb over the wall', 'body'),
    ('Slowly she reaches out and tries to catch the cat.', 'catch the cat', 'body'),
    # Someone who goes by another pronoun cannot be the "she".
    ('*she walks as fast as she can to Sett and tries to slip past him*', 'slip past him', 'quiet'),
    ('Sett laughs. She tries to catch the glass before it hits the floor.', 'catch the glass before it hits the floor', 'body'),
    # As the primary tester writes it, verb and all.
    ('Luna walks to the door and try to open it quietly.', 'open it quietly', 'body'),
    # "I" is still the user, between the asterisks too.
    ('*I try to climb the fence* Wish me luck.', 'climb the fence', 'body'),
])
def test_a_try_written_in_the_third_person_is_the_users(line, what, kind):
    found = story_attempts.found_try(line, THIRD)
    assert found and found['what'] == what and found['kind'] == kind


@pytest.mark.parametrize('line', [
    # "she" could be someone else named since the user was: the dog, another woman in the scene.
    'Luna takes Chacha in her arms and she tries to bite.', 'Mira laughs. She tries to grab the menu.',
    'Minie jumps up. She tries to lick my face.', 'Luna looks at Mira, and she tries to smile.',
    'As soon as Luna disappears, Minie starts wiggling on Sett and try to escape him.',
    # Someone else by name or by another pronoun, a feeling, and what is said beside the asterisks.
    'Sett tries to pick the lock.', 'He tries to pick the lock.', '*she tries to relax*',
    "*she smiles* I'll try to climb it tomorrow.",
])
def test_what_is_unclear_or_someone_elses_is_not_rolled(line):
    assert story_attempts.found_try(line, THIRD) is None


def test_a_user_who_writes_as_i_is_read_as_before():
    # "She" is whoever they are writing about; their own name is still them.
    assert story_attempts.found_try('She tries to grab the menu.', FIRST) is None
    assert story_attempts.found_try('She picks the lock.', FIRST) is None
    assert story_attempts.found_try('Luna tries to climb the fence.', FIRST)['what'] == 'climb the fence'
    assert story_attempts.found_try('I try to climb the fence.', FIRST)['kind'] == 'body'


def test_with_no_gender_on_the_persona_page_only_the_name_is_read():
    unknown = THIRD | {'pronoun': None}
    assert story_attempts.found_try('Luna tries to climb the fence.', unknown)['what'] == 'climb the fence'
    assert story_attempts.found_try('She tries to climb the fence.', unknown) is None
    assert story_attempts.found_try('They try to climb the fence.', unknown) is None
    nobody = unknown | {'names': []}
    assert story_attempts.found_try('They try to climb the fence.', nobody) is None
    assert story_attempts.found_try('I try to climb the fence.', nobody)['kind'] == 'body'
    # "they", when that is what their Persona page says, and nobody else has been named.
    they = THIRD | {'pronoun': 'they'}
    assert story_attempts.found_try('*they try to pick the lock*', they)['what'] == 'pick the lock'
    assert story_attempts.found_try('Sett and Mira laugh. They try to grab the menu.', they) is None
    # A persona called "You" is not a name to read lines by.
    assert story_voice.names_of({'name': 'You'}) == []


def test_whose_she_is_goes_by_who_has_been_named():
    assert story_voice.clear('', THIRD) and story_voice.clear('Then, smiling, ', THIRD)
    assert story_voice.clear('Sett laughs. ', THIRD)  # "he"
    assert not story_voice.clear('Mira laughs. ', THIRD)  # "she" too
    assert not story_voice.clear('Minie jumps up. ', THIRD)  # Nobody the app knows: it could be her.
    assert story_voice.clear('Minie jumps up. Luna laughs and then ', THIRD)  # The user has been named since.
    assert story_voice.names_of({'name': 'Luna  Vale'}) == ['Luna Vale', 'Luna'] and story_voice.names_of(None) == []


def test_the_way_of_writing_is_read_from_the_users_own_lines(client, provider, monkeypatch):
    connect(client)
    monkeypatch.setattr(story_attempts, 'outcome', lambda line, chance: 'fails')
    database = client.app.state.database
    with database.connect(write=True) as connection:
        connection.execute("UPDATE persona SET name='Dana', gender='woman' WHERE id=1")
    # A first line about "she" says nothing yet of how this user writes: it could be anyone.
    told = say(client, 'She tries to pick the lock on the back door.', 'story-0001')
    assert [row['role'] for row in told['replies']] == ['narrator']
    say(client, '*she steps back and looks up at the windows*', 'story-0002')
    with database.connect() as connection:
        voice = story_voice.voice(connection, {'companions': [], 'people': []})
    assert voice['third'] and not voice['starred'] and voice['names'] == ['Dana'] and voice['pronoun'] == 'she'
    # Now it is how they write: the try is theirs, and what they say beside it is talk.
    told = say(client, "*she kneels and tries to pick the lock on the back door* I'll try to be quick.", 'story-0003')
    assert provider.requests[-1]['messages'][-1]['content'].endswith(
        story_attempts.NOTES['fails'].format(what='pick the lock on the back door', cost=''))
    assert [row['text'] for row in told['replies']][-1] == "It didn't work."
    with database.connect() as connection:
        assert story_voice.voice(connection, {'companions': [], 'people': []})['starred']
    told = say(client, "*she sighs* I'll try to climb the fence tomorrow.", 'story-0004')
    assert [row['role'] for row in told['replies']] == ['narrator']
    # Their own name is them from the first line, however they write.
    told = say(client, 'Dana tries to climb over the wall.', 'story-0005')
    assert told['replies'][-1]['text'] == "It didn't work."
    assert ok(client.get('/api/story'))['messages'][-1]['role'] == 'cast'
