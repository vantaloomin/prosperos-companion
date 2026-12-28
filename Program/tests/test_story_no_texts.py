"""Nobody texts the person beside them: a companion in the Story's scene with the user (companion/story_visits.py)."""
from datetime import timedelta

import pytest
from conftest import reconcile, send
from test_drop_by import SHIFTS
from test_story import say
from test_story_cast import at_work, script
from test_together import mira

from companion import story_visits
from companion.characters import current
from companion.clock import parse, stamp
from companion.database import one
from companion.life import openers, pacing


@pytest.fixture
def barkeep(client, monkeypatch):
    mira(client, monkeypatch, schedule=SHIFTS)
    reconcile(client)
    monkeypatch.setattr(pacing, 'ACTIVE', True)
    monkeypatch.setattr(pacing, 'WAYS', (('later', 1),))  # At work, a reply is always written now and shown later.


def look(client, read):
    with client.app.state.database.connect() as connection:
        return read(connection, current(connection), client.app.state.database.clock.now())


def replies(client):
    return look(client, lambda connection, companion, now: [dict(row) for row in connection.execute(
        "SELECT * FROM messages WHERE timeline_id=? AND role='companion' ORDER BY seq", (companion['active_timeline_id'],))])


def first_text_held(client):
    return look(client, lambda connection, companion, now: openers.held(
        connection, companion, one(connection, 'SELECT * FROM life_settings WHERE id=1'), now))


def test_a_reply_still_waiting_when_they_meet_was_sent_just_before(client, barkeep, provider, clock):
    script(provider, 'well if it isn’t you')
    send(client, 'guess whose phone this is', 'chat-0001')
    clock.advance(timedelta(minutes=5))
    waiting = replies(client)[0]
    assert waiting['held_until'] > stamp(clock.now())
    at_work(client)  # "Mira is here.": the two are side by side from now on.
    shown = replies(client)[0]
    assert parse(shown['held_until']) == clock.now() - timedelta(minutes=1)
    assert shown['held_notified'] and shown['active'] and shown['text'] == waiting['text']


def test_in_the_scene_a_reply_is_never_held_for_their_shift(client, barkeep, provider, clock):
    at_work(client)
    # Written between coming in and the first word: still held, and out of the way once they talk.
    script(provider, 'at the bar')
    send(client, 'where are you?', 'chat-0001')
    assert replies(client)[0]['held_until'] > stamp(clock.now())
    script(provider, 'The bar hums quietly.', 'Mira grins. "Hey."')
    say(client, 'I lean on the bar. "Mira, hi."', 'story-0001')
    assert replies(client)[0]['held_until'] <= stamp(clock.now())
    script(provider, 'Mira nods. "Ten."')
    send(client, 'When are you off?', 'chat-0002')
    assert replies(client)[-1]['text'] == 'Mira nods. "Ten."' and replies(client)[-1]['held_until'] is None


def test_nobody_texts_first_from_the_moment_they_are_in_the_scene(client, barkeep, clock):
    assert first_text_held(client) != 'together'
    at_work(client)
    assert look(client, story_visits.going) is None  # Nothing said yet, and still side by side.
    assert first_text_held(client) == 'together'
    clock.advance(timedelta(hours=2, minutes=1))  # The scene went quiet: the user is long gone.
    assert first_text_held(client) != 'together'


def test_with_story_scenes_not_counting_the_chat_goes_on_as_it_was(client, barkeep, provider, clock):
    with client.app.state.database.connect(write=True) as connection:
        connection.execute('UPDATE life_settings SET story_counts=0')
    script(provider, 'later then')
    send(client, 'hey', 'chat-0001')
    at_work(client)
    assert replies(client)[0]['held_until'] > stamp(clock.now()) and first_text_held(client) != 'together'
