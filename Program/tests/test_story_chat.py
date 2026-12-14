"""A companion in a Story scene knows the latest of their own chat with the user (companion/story_chat.py)."""
from datetime import timedelta

import pytest
from conftest import Chunk, send
from test_story import say
from test_story_secrets import lines_say, set_scene

from companion import story_chat, story_visits


@pytest.fixture
def scene(client, monkeypatch, provider):
    """Mira works her shift at Club Charles; Sam is there on his own time. Monday noon. The chat is Mira's."""
    found = set_scene(client, monkeypatch)
    provider.respond = None
    return found


def text_mira(client, provider, text, reply, client_id):
    provider.replies = [[Chunk(reply), Chunk('', 'stop')]]
    return send(client, text, client_id)


def notes(provider, name):
    return provider.respond.asked[name][-1]['notes']


def test_their_line_in_the_scene_is_told_the_latest_of_their_chat(client, scene, provider, clock):
    text_mira(client, provider, 'Can I come by the bar at noon? Just us, no friends this time.',
              'Come. Just us, I promise. I will keep the corner stool for you.', 'chat-0001')
    clock.advance(timedelta(minutes=40))
    provider.respond = lines_say()
    say(client, 'I take the corner stool. "Hi."', 'story-0001')
    told = notes(provider, 'Mira')
    assert 'Earlier today, around 12:00, you and the user were texting. It really happened, and you remember it. ' \
        'The latest of it:\n  The user: Can I come by the bar at noon? Just us, no friends this time.\n' \
        '  You: Come. Just us, I promise. I will keep the corner stool for you.' in told
    # Whether Mira knew the user was coming is in those texts: the app no longer says she did not.
    assert 'You were here first. The user has come in.\n' in told and 'did not know they were coming' not in told
    assert 'you did not know they were coming' in notes(provider, 'Sam')
    # It is theirs alone: Sam, in the same scene, and the narrator read none of it.
    assert 'corner stool for you' not in notes(provider, 'Sam') and 'were texting' not in notes(provider, 'Sam')
    narrator = next(request for request in provider.requests if 'narrator of an open-ended story' in request['system'])
    assert 'corner stool for you' not in str(narrator)


def test_only_what_is_recent_shown_and_in_the_story_is_told(client, scene, provider, clock):
    for count in range(10):
        text_mira(client, provider, f'Question {count}?', f'Answer {count}.', f'chat-{count:04d}')
    text_mira(client, provider, '((are you a bot?))', 'OOC: I am an AI.', 'chat-ooc1')
    with client.app.state.database.connect() as connection:
        from companion.characters import current
        companion = current(connection)
        latest = story_chat.latest(connection, companion, clock.now())
        assert [row['text'] for row in latest] == [text for count in range(6, 10)
                                                  for text in (f'Question {count}?', f'Answer {count}.')]
        [(identity, line)] = story_chat.own_lines(connection, companion, clock.now())
        assert identity == f"story:chat:{latest[-1]['id']}" and line.count('\n') == story_chat.LINES
        # A day on, the chat is no longer the latest of anything: a memory may still bring it up.
        assert story_chat.own_lines(connection, companion, clock.now() + story_chat.TOLD_FOR + timedelta(minutes=1)) == []


def test_a_long_text_is_cut_and_a_quiet_chat_adds_nothing(client, scene, provider, clock):
    provider.respond = lines_say()
    say(client, 'I sit down. "Hi."', 'story-0001')
    assert 'were texting' not in notes(provider, 'Mira')
    provider.respond = None
    text_mira(client, provider, 'I told her "fine" and ' + 'word ' * 200, 'Noted.', 'chat-0001')
    with client.app.state.database.connect() as connection:
        from companion.characters import current
        [(_identity, line)] = story_chat.own_lines(connection, current(connection), clock.now())
    assert all(len(row) <= story_visits.LINE_CHARS + len('  The user: ') for row in line.split('\n')[1:]) and '…' in line
    assert '  The user: I told her "fine" and word' in line  # A text is cut from its end, not kept by its quotes.
