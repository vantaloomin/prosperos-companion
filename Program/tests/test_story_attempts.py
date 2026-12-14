"""It doesn't always work: what the user tries in their own story goes as fixed dice say, and the narrator is told
how (companion/story_attempts.py)."""
import pytest
from conftest import Chunk, show
from test_drafting import connect
from test_story import ok, say
from test_story_pursuit import PROFILE, someone

from companion import story_attempts


@pytest.fixture(autouse=True)
def tries(monkeypatch):
    monkeypatch.setattr(story_attempts, 'ACTIVE', True)


def forced(monkeypatch, result):
    monkeypatch.setattr(story_attempts, 'outcome', lambda line, chance: result)


def last(provider) -> str:
    return provider.requests[-1]['messages'][-1]['content']


def lines(client):
    return [(row['role'], row['text']) for row in ok(client.get('/api/story'))['messages']]


@pytest.mark.parametrize('line, what, kind', [
    ('I try to climb the fence at the back of the yard.', 'climb the fence at the back of the yard', 'body'),
    ("I'll try to convince Dana to let me in.", 'convince Dana to let me in', 'words'),
    ('I pick the lock on the back door.', 'pick the lock on the back door', 'quiet'),
    ('I quietly slip the pastry into my pocket while no one is looking.', 'slip the pastry into my pocket', 'quiet'),
    ('I haggle with the stallholder over the scarf.', 'haggle with the stallholder over the scarf', 'words'),
    ('I try to fix the wobbly table with a folded napkin, then sit back.', 'fix the wobbly table with a folded napkin', 'hands'),
    ('I bet ten dollars on the grey horse.', 'bet ten dollars on the grey horse', 'luck'),
    ('I wave, trying to catch her eye.', 'catch her eye', 'luck'),
    ('I try to catch the glass before it hits the floor.', 'catch the glass before it hits the floor', 'body'),
    ('I stand up and try to get the whole room to join me in a toast.', 'get the whole room to join me in a toast', None),
    ("I'm going to talk my way past the bouncer.", 'talk my way past the bouncer', 'words'),
    # A try with no "I" of its own carries on what the user was doing.
    ('I walk to the door, turn the handle and try to open it quietly.', 'open it quietly', 'body'),
    ('"Stop it," I say, and try to pull my hand away.', 'pull my hand away', 'body'),
    ('I walk to the door. Then try to open it.', 'open it', 'body'),
    ('I look at Sett and Mira, then try to slip out the back.', 'slip out the back', 'quiet'),
    ('While Sett is cooking, I sneak behind him and try to steal a bite.', 'steal a bite', 'quiet'),
    ('Sett laughs. I grab the rope and try to climb it.', 'climb it', None),
])
def test_a_try_is_read_from_plain_words(line, what, kind):
    found = story_attempts.found_try(line)
    assert found and found['what'] == what and found['kind'] == kind


@pytest.mark.parametrize('line', [
    'I climb the stairs.', 'I sit down and order a coffee.', 'I try the soup.', 'I try to relax and enjoy the music.',
    'Trying to look casual, I wander over.', 'I plant a kiss on her cheek.', 'I pocket my phone.',
    'She turns and tries to leave.', 'I lean in. "Come on, I\'ll try to climb it tomorrow."', 'I look around.',
])
def test_everyday_doings_thoughts_and_words_said_aloud_are_not_tries(line):
    assert story_attempts.found_try(line) is None


@pytest.mark.parametrize('line', [
    # The primary tester's line (1.6.1), told "It didn't work. It had a 15% chance." for her dog's wriggling.
    'Luna takes Chacha in her arms. As soon as Luna disappears, Minie starts wiggling on Sett and try to escape him.',
    'I pick up Chacha, she growls and try to bite the vet.', 'You look at me and try to smile.',
    'Minie jumps up, trying to lick my face.', 'I sit down. The dog runs off and try to hide under the table.',
    'I sit down, Minie jumps up and try to lick me.', 'My dog wriggles and try to escape.',
    'The girls will be staring and trying to change my mind.', 'Walk to the door and try to open it.',
])
def test_what_someone_else_tries_is_not_the_users_try(line):
    assert story_attempts.found_try(line) is None


def test_the_chance_follows_the_level_the_words_what_they_know_and_who_they_know(client):
    database = client.app.state.database
    found = {'kind': 'body', 'what': 'climb the wall'}
    with database.connect(write=True) as connection:
        assert story_attempts.level(connection) == 2
        assert story_attempts.odds(connection, found, 'I try to climb the wall.', 0) == (0.50, 0.25)
        connection.execute('UPDATE life_settings SET story_odds=3')
        assert story_attempts.odds(connection, found, 'I try to climb the wall.', 0) == (0.35, 0.25)
        connection.execute('UPDATE life_settings SET story_odds=1')
        assert story_attempts.odds(connection, found, 'I try to climb the wall.', 0) == (0.70, 0.20)
        connection.execute('UPDATE life_settings SET story_odds=2')
        # Harder and easier words, two of each at most.
        harder = story_attempts.odds(connection, found, 'I try to climb the high, slippery, icy wall.', 0)[0]
        assert harder == pytest.approx(0.50 - 2 * story_attempts.HARDER)
        assert story_attempts.odds(connection, found, 'I carefully try to climb the wall.', 0)[0] == pytest.approx(0.60)
        # Luck is a little less likely, and never below or above the floor and ceiling.
        assert story_attempts.odds(connection, {'kind': 'luck', 'what': 'bet'}, 'I bet.', 0)[0] == pytest.approx(0.40)
        lowest = story_attempts.odds(connection, {'kind': 'luck', 'what': 'x'}, 'huge heavy high', 0)
        assert lowest[0] >= story_attempts.LOWEST and sum(lowest) <= 1
        # Their Persona page says they know how.
        connection.execute("UPDATE persona SET about='A keen rock climber who teaches on weekends.'")
        assert story_attempts.odds(connection, found, 'I try to climb the wall.', 0)[0] == pytest.approx(0.70)
        # Talking someone round goes better with someone they have met on more days.
        words = {'kind': 'words', 'what': 'convince Dana'}
        assert story_attempts.odds(connection, words, 'x', 3)[0] == pytest.approx(0.70)
        assert story_attempts.odds(connection, words, 'x', 9)[0] == pytest.approx(0.50 + story_attempts.MOST_WARMTH)


def test_the_same_line_always_rolls_the_same():
    line = {'id': 'line-1', 'text': 'I try to climb the wall.'}
    results = {story_attempts.outcome(line, (0.5, 0.25)) for _ in range(5)}
    assert len(results) == 1
    spread = {story_attempts.outcome({'id': f'line-{n}', 'text': 'I try to climb the wall.'}, (0.5, 0.25)) for n in range(60)}
    assert spread == set(story_attempts.OUTCOMES)


def test_the_narrator_is_told_how_it_went_and_the_story_says_so(client, provider, monkeypatch):
    connect(client)
    forced(monkeypatch, 'fails')
    provider.replies = [[Chunk('The lock holds.'), Chunk('', 'stop')]]
    told = say(client, 'I pick the lock on the back door.', 'story-0001')
    assert last(provider).endswith(story_attempts.NOTES['fails'].format(what='pick the lock on the back door', cost=''))
    assert [row['role'] for row in told['replies']] == ['narrator', 'cast']
    assert told['replies'][1]['text'] == "It didn't work."
    # The narrator's own rules say a note settles it.
    assert 'When a note says how something the user tries goes' in provider.requests[-1]['system']

    # Another reply tells the same outcome again, and the line about it is not written twice.
    provider.replies = [[Chunk('The pins will not give.'), Chunk('', 'stop')]]
    ok(client.post('/api/story/retry'))
    assert 'does not work' in last(provider)
    # How the earlier telling began comes after it, the last bracket the narrator reads (companion/another_way.py).
    assert last(provider).rindex('[How it goes') < last(provider).rindex('[')
    assert lines(client)[-2:] == [('narrator', 'The pins will not give.'), ('cast', "It didn't work.")]

    # Working needs no line of its own; half working does.
    forced(monkeypatch, 'works')
    provider.replies = [[Chunk('Up and over.'), Chunk('', 'stop')]]
    told = say(client, 'I try to climb over the wall.', 'story-0002')
    assert 'works. Play it out as working' in last(provider)
    assert [row['role'] for row in told['replies']] == ['narrator']
    forced(monkeypatch, 'partly')
    provider.replies = [[Chunk('You land badly.'), Chunk('', 'stop')]]
    told = say(client, 'I try to jump across the gap.', 'story-0003')
    assert 'only half works: it takes longer than it should, hurts a little, or makes a scene' in last(provider)
    assert told['replies'][-1]['text'] == 'It only half worked.'


def test_with_the_odds_on_show_every_try_says_its_chance(client, provider, monkeypatch):
    connect(client)
    show(client, show_odds=True)
    forced(monkeypatch, 'works')
    provider.replies = [[Chunk('Up and over.'), Chunk('', 'stop')]]
    told = say(client, 'I carefully try to climb over the wall.', 'story-0001')
    assert told['replies'][-1]['text'] == 'It worked. It had a 60% chance.'


def test_off_out_of_character_and_asking_someone_out_roll_nothing(client, clock, provider, monkeypatch):
    connect(client)
    forced(monkeypatch, 'fails')
    ok(client.put('/api/life/settings', json={'story_odds': 0}))
    provider.replies = [[Chunk('Up and over.'), Chunk('', 'stop')]]
    told = say(client, 'I try to climb over the wall.', 'story-0001')
    assert 'How it goes' not in last(provider) and [row['role'] for row in told['replies']] == ['narrator']
    ok(client.put('/api/life/settings', json={'story_odds': 2}))
    provider.replies = [[Chunk('Sure.'), Chunk('', 'stop')]]
    say(client, 'OOC: could I try to climb over the wall?', 'story-0002')
    assert 'How it goes' not in last(provider)
    # Asking someone out is answered by their own rules (companion/story_pursuit.py), not by these dice.
    ok(client.put('/api/dating/profile', json=PROFILE))
    sheet = someone(client, clock, 'taken')
    provider.replies = [[Chunk('A kind shake of the head.'), Chunk('', 'stop')]]
    say(client, f"I try to convince {sheet['name']} to go out with me sometime.", 'story-0003')
    assert 'does not say yes' in last(provider) and 'How it goes' not in last(provider)
