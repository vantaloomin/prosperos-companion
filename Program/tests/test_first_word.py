"""Who sends the first text (companion/first_word.py)."""
import pytest
from conftest import set_life
from test_cast import ok, switch
from test_import_known import met_in_story
from test_openers import check, history, interview
from test_social_circle import make

from companion import first_word, story_pursuit
from companion.characters import by_id, current
from companion.life import openers
from companion.providers.chat import Chunk


def someone_from_the_story(client, clock):
    make(client, 'Warm and curious.')
    sheet = met_in_story(client, clock)
    switch(client, sheet['key'])
    return sheet


def mine(client):
    return ok(client.get('/api/companion'))['companion']['id']


def whose(client, companion_id=None):
    return ok(client.get('/api/companion/first-word', params={'companion_id': companion_id or mine(client)}))


def pick(client, who):
    return ok(client.put('/api/companion/first-word', json={'companion_id': mine(client), 'who': who}))


def ask_one(client):
    return ok(client.post('/api/life/texts/check', params={'companion_id': mine(client)}))


@pytest.fixture
def awake(monkeypatch):
    """No sleep or quiet hours, and always something to text about."""
    monkeypatch.setattr(openers.routine, 'RESTING', ())
    monkeypatch.setattr(openers.notifications, 'in_quiet_hours', lambda *_args: False)
    monkeypatch.setattr(openers, 'FINDERS', [lambda _c, companion, _n: [openers.Trigger('t:1', 'news', 'News.', 'Stargazing?')]])


def test_someone_met_in_the_story_waits_for_the_user_to_write(client, clock, awake):
    someone_from_the_story(client, clock)
    assert whose(client) == {'who': 'you', 'chosen': False, 'no_number': True}
    assert ask_one(client) == {'state': 'your_turn', 'message': None}
    ok(client.post('/api/conversation/messages', json={'text': 'Hey, it is Alex from the park.', 'client_id': 'first-text-1'}))
    assert ask_one(client)['state'] == 'recent_conversation'
    with client.app.state.database.connect() as connection:
        assert not first_word.waits(connection, current(connection))


def test_told_to_write_first_they_say_hello_before_any_news(client, clock, awake):
    sheet = someone_from_the_story(client, clock)
    set_life(client, texts_first=False)
    assert pick(client, 'you') == {'who': 'you', 'chosen': True, 'no_number': True}
    assert pick(client, 'them') == {'who': 'them', 'chosen': True, 'no_number': False}
    sent = ask_one(client)
    assert sent['kind'] == 'hello' and sent['message']['text'] == f"Hey, it's {sheet['name']}. How's your day going?"
    assert len(history(client)) == 1
    assert ask_one(client)['state'] == 'off'  # From here the setting holds again.


def test_the_hello_is_written_by_the_model_from_how_they_met(client, connected, provider, awake):
    pick(client, 'them')
    provider.replies = [[Chunk('Hi. Long time no text.'), Chunk('', 'stop')]]
    assert ask_one(client)['message']['text'] == 'Hi. Long time no text.'
    assert 'the first text between you' in provider.requests[-1]['messages'][-1]['content']


def test_a_companion_the_user_made_writes_first_unless_told_not_to(client, companion):
    interview(client)
    assert whose(client) == {'who': 'them', 'chosen': False, 'no_number': False}
    assert pick(client, 'you')['who'] == 'you'
    assert check(client)['state'] == 'your_turn' and history(client) == []
    pick(client, 'them')
    assert check(client)['kind'] == 'hello'


def test_with_first_messages_off_the_first_text_is_the_users(client, companion):
    set_life(client, texts_first=False)
    assert whose(client) == {'who': 'you', 'chosen': False, 'no_number': False}


def test_a_yes_in_the_story_is_a_way_to_reach_them(client, clock):
    sheet = someone_from_the_story(client, clock)
    database = client.app.state.database
    with database.connect(write=True) as connection:
        story_pursuit.settle(connection, None, {'sheet': sheet, 'verdict': 'yes', 'town': '', 'line': ''}, {}, 'baltimore',
                             database.now(), clock.now().date())
        assert first_word.can_reach(connection, current(connection))


def line(connection, seq, role, text, reply_to=None):
    connection.execute('INSERT INTO story_messages (id, seq, role, text, reply_to, city_id, place_id, created_at) '
                       "VALUES (?, ?, ?, ?, ?, 'baltimore', 'park', '2026-10-04T12:00:00+00:00')",
                       (f'm{seq}', seq, role, text, reply_to))


@pytest.mark.parametrize('said, told, found', [
    ("I hand {name} my phone.", '{name} types in their number and hands it back.', True),
    ('"Here’s my number," I say.', '{name} pockets the card.', True),
    ('We swap numbers.', '{name} grins.', True),
    ('"See you around?"', '"I\'ll text you," {name} says.', True),
    ("I don't give {name} my number.", '{name} shrugs.', False),
    ('I count a number of ducks.', '{name} counts too.', False),
    ('We swap numbers.', 'The stranger grins.', False),
    ('"Bye."', 'Mira gives you their number. {name} looks away.', False)])
def test_numbers_swapped_in_the_story(client, clock, said, told, found):
    sheet = someone_from_the_story(client, clock)
    with client.app.state.database.connect(write=True) as connection:
        line(connection, 1, 'user', said.format(name=sheet['name']))
        line(connection, 2, 'narrator', told.format(name=sheet['name']), 'm1')
        assert first_word.can_reach(connection, by_id(connection, mine_in(connection))) is found


def mine_in(connection):
    return current(connection)['id']


def test_a_card_for_someone_not_met_yet_knows_the_user_as_it_says(client, clock):
    someone_from_the_story(client, clock)
    with client.app.state.database.connect(write=True) as connection:
        connection.execute('UPDATE companions SET has_number=1 WHERE slot=1')
        assert first_word.can_reach(connection, current(connection))


def test_a_friend_does_not_introduce_themself(client, companion):
    with client.app.state.database.connect() as connection:
        mira = current(connection)
        assert 'let them know who it is' in first_word.reason(connection, mira)
        mira['version']['definition']['history_together'] = 'Friends for two years.'
        assert 'no introduction' in first_word.reason(connection, mira)
