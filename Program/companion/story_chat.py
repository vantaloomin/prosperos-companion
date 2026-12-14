"""What a companion in a Story scene knows of their own chat with the user (1.6.2).

A companion's line in the Story read none of their 1:1 chat: only a memory could bring any of it up. A dinner for
two settled by text an hour before was news to them at their own door, and after a falling-out talked through by
text they opened the scene as if nothing had been said (the primary tester, 1.6.1). Their own notes for a scene
now carry the latest of that chat in the words that were said, the way their chat is told the latest of a visit
(companion/story_visits.py). Rules only. The lines are theirs alone: the narrator and anyone else in the scene
never read them.
"""
from datetime import datetime, timedelta

from companion import in_character
from companion.clock import parse, stamp, zone
from companion.database import many

# How far back their chat is still "the latest", and how much of it they are told.
TOLD_FOR = timedelta(hours=24)
LINES = 8
SAID = '{when}, you and the user were texting. It really happened, and you remember it. The latest of it:'


def latest(connection, companion: dict, now: datetime) -> list[dict]:
    """The last lines of their chat with the user that are shown and may be remembered, oldest first."""
    from companion.memory.records import blocked_messages
    rows = many(connection, "SELECT id, role, text, reply_to, created_at FROM messages WHERE timeline_id=? AND "
                "active=1 AND status='complete' AND redacted_at IS NULL AND created_at>=? AND created_at<=? AND "
                '(held_until IS NULL OR held_until<=?) ORDER BY seq DESC LIMIT ?',
                (companion['active_timeline_id'], stamp(now - TOLD_FOR), stamp(now), stamp(now), LINES * 3))
    blocked = blocked_messages(connection, companion['id']) if rows else set()
    kept = [row for row in rows if row['id'] not in blocked and row['reply_to'] not in blocked
            and row['text'].strip() and not in_character.out_of_character(row['text'])]
    return kept[:LINES][::-1]


def own_lines(connection, companion: dict, now: datetime) -> list[tuple[str, str]]:
    """(identity, line) for their own notes in a scene: the latest of their chat, or nothing when it has been quiet."""
    from companion.story_visits import clipped, when_text
    rows = latest(connection, companion, now)
    if not rows:
        return []
    when = when_text(parse(rows[-1]['created_at']), now, zone(companion['version']['timezone']))
    said = '\n'.join(f"  {'The user' if row['role'] == 'user' else 'You'}: {clipped(row['text'], spoken=False)}" for row in rows)
    return [(f"story:chat:{rows[-1]['id']}", f'{SAID.format(when=when)}\n{said}')]
