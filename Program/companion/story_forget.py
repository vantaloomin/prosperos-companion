"""Choosing who to forget from the Story (docs/story.md, "Who you keep").

Everyone the user meets in the story is kept (companion/story_people.py), and starting a chapter or clearing the pages
never changes that: they are the world's, not the page's. The user can still choose to forget someone: when a chapter
ends, when the pages are cleared, or from the list of people. Nothing asks them to, and with no choice made everyone
stays.

Forgetting is the user's side only, as meeting is. Their row goes (their name, the meetings and the sentences kept
about them) and with it a yes they gave in the story, so they are a stranger the next time they are in a scene. They
still live in town with the same life. A match from the dating app is the app's own and stays. A companion is never
forgotten here, and what a companion remembers of time spent with someone stays: that is theirs.

What was forgotten is kept whole (`story_forgotten`) so the choice can be taken back until the story goes on: while
the story's latest line is the one it was then. Meeting them again starts them anew.
"""
from datetime import datetime

from companion.clock import parse
from companion.database import decode, encode, many, one, optional
from companion.errors import require

PEOPLE = ('city_id', 'name', 'first_met_at', 'last_met_at', 'last_day', 'meetings', 'notes')
SWIPES = ('person_key', 'city_id', 'town', 'liked', 'matched', 'created_at', 'source', 'first_details')


def latest(connection) -> str:
    """The story's latest line that is not a reply ('' with no pages): the story has gone on once it changes. A
    reply told again keeps it, so the choice can still be taken back."""
    row = optional(connection, 'SELECT id FROM story_messages WHERE reply_to IS NULL ORDER BY seq DESC LIMIT 1')
    return row['id'] if row else ''


def undoable(connection) -> list[dict]:
    """The people just forgotten, while that can still be taken back: [{key, name}], by name."""
    return many(connection, 'SELECT key, name FROM story_forgotten WHERE after_id=? ORDER BY name, key',
                (latest(connection),))


def forget(connection, keys: list[str], now: str) -> None:
    """The user forgets these people. Someone not met changes nothing; a companion cannot be forgotten here."""
    at = latest(connection)
    # An earlier choice the story has gone on from can no longer be taken back.
    connection.execute('DELETE FROM story_forgotten WHERE after_id<>?', (at,))
    for key in dict.fromkeys(keys):
        person = optional(connection, 'SELECT * FROM story_people WHERE key=?', (key,))
        if person is None:
            continue
        companion = optional(connection, 'SELECT 1 FROM companions WHERE townsfolk_key=?', (key,))
        require(companion is None, f"{person['name']} is a companion now, and stays.", 409)
        # The yes they gave in the story goes with them (companion/story_pursuit.py); the dating app's own stays.
        swipe = optional(connection, "SELECT * FROM dating_swipes WHERE person_key=? AND source='story'", (key,))
        connection.execute(
            'INSERT OR REPLACE INTO story_forgotten (key, name, after_id, person, swipe, forgotten_at) '
            'VALUES (?, ?, ?, ?, ?, ?)', (key, person['name'], at, encode(person), swipe and encode(swipe), now))
        connection.execute('DELETE FROM story_people WHERE key=?', (key,))
        connection.execute("DELETE FROM dating_swipes WHERE person_key=? AND source='story'", (key,))


def undo(connection) -> None:
    """Take the latest choice back, while the story has not gone on: they are met again as they were."""
    for row in many(connection, 'SELECT * FROM story_forgotten WHERE after_id=?', (latest(connection),)):
        person, swipe = decode(row['person']), decode(row['swipe'])
        connection.execute(f"INSERT OR REPLACE INTO story_people (key, {', '.join(PEOPLE)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (row['key'], *(person[field] for field in PEOPLE)))
        if swipe:
            connection.execute(f"INSERT OR IGNORE INTO dating_swipes ({', '.join(SWIPES)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                               tuple(swipe.get(field, 0) for field in SWIPES))
        connection.execute('DELETE FROM story_forgotten WHERE key=?', (row['key'],))


def met_again(connection, key: str) -> None:
    """Someone forgotten is met again (companion/story_people.py): they start anew, and are no longer forgotten."""
    connection.execute('DELETE FROM story_forgotten WHERE key=?', (key,))


def still_met(connection, before: dict) -> dict:
    """A reply told again puts the people it changed back as they were before it (companion/story_again.py): not
    someone the user has forgotten since."""
    gone = {row['key'] for row in many(connection, 'SELECT key FROM story_forgotten')}
    return {key: row for key, row in before.items() if key not in gone}


def chapters(connection, starts: list[int]) -> list[datetime]:
    """When each chapter on the pages began, in order (`starts` from companion/story_chapters.py `marks`)."""
    opening = one(connection, 'SELECT MIN(seq) AS seq FROM story_messages')['seq']
    if opening is None:
        return []
    seqs = [opening, *starts]
    rows = many(connection, f"SELECT created_at FROM story_messages WHERE seq IN ({','.join('?' * len(seqs))}) "
                'ORDER BY seq', seqs)
    return [parse(row['created_at']) for row in rows]


def chapter(began: list[datetime], last_met_at: str) -> int | None:
    """The chapter someone was last met in, from 1, or None when that was before the pages there are now."""
    return sum(1 for moment in began if moment <= parse(last_met_at)) or None
