"""Stored memory keeps itself tidy (Vanta, 2026-12-09), as plans that are over close on their own (memory/plans.py).

The world moves on without the user, and what they said about a passing state should too:

- **A current circumstance lapses.** "Has a cold", "head feels dizzy", "slept well" are true for a while. One saved
  with no end of its own stays listed as current for LAPSE after it was last said, then ends (`applies_until`), as
  one with an end does: it stays in Memories as "No longer current" and is no longer told to the companion. On a
  tester's six-week-old world eleven were listed as current, the oldest five weeks old, and all were still given to
  the companion as true (2026-12-09).
  Saying it again keeps it: the same words in a later message count from that message (`records.insert` moves
  when it was said on), and other words make a memory of their own. One the user pinned stays, and so
  does one they gave an end day. The user's word beats the guess: correcting a lapsed one with a later end day
  brings it back.
- **Lines about the user that say the same thing become one.** Two current facts under the same subject, about the
  same person, where the later says all the earlier did and maybe more, or the two share nearly all their words
  (`SAME`), are one fact said twice: the later one stays with the sources of both, and the earlier becomes history
  (`merged_into_id`), as an accepted merge proposal does (memory/consolidation.py). Only then: under different
  subjects the same words can be two facts (the same line about each of two pets), and a
  line's meaning cannot be told from its words alone, so anything less alike is left for the user (the proposals).
  Shared moments and plans never merge on their own: two walks at the same place are two walks.

Nothing here calls a model. `run` is called with the rest of the rule-built upkeep (companion/life/simulation.py).
"""
from datetime import timedelta

from companion.clock import stamp
from companion.database import bump_memory_revision, many
from companion.memory import vectors
from companion.memory.plans import instant
from companion.memory.retrieval import terms

LAPSE = timedelta(days=14)
# Of the words two lines have between them, the share both must have to be the same line.
SAME = 0.75
# The fewest words a line must have for a longer line that has them all to be taken as saying it again.
FEWEST = 2


def lapse(connection, now) -> int:
    """End every current circumstance last said LAPSE ago or longer. Returns how many ended."""
    rows = many(connection, "SELECT id, stated_at, applies_from FROM memories WHERE status IN ('active','excluded') "
                "AND layer='temporary' AND applies_until IS NULL AND pinned=0")
    # From when it was last said (`records.insert` moves that on when it is said again), or from when it began.
    over = [(row['id'], max(instant(row['stated_at']), instant(row['applies_from'] or row['stated_at'])) + LAPSE)
            for row in rows]
    over = [(identity, end) for identity, end in over if end <= now]
    connection.executemany('UPDATE memories SET applies_until=?, updated_at=? WHERE id=?',
                           [(stamp(end), stamp(now), identity) for identity, end in over])
    return len(over)


def said_again(earlier: str, later: str) -> bool:
    """Whether the later line says what the earlier one did: every word of it and maybe more, or nearly the same
    words."""
    old, new = set(terms(earlier)), set(terms(later))
    if not old or not new:
        return False
    return (len(old) >= FEWEST and old <= new) or len(old & new) / len(old | new) >= SAME


def same_subject(left, right) -> bool:
    """Two facts in the same place about the same thing: `records.find_duplicate`'s test, and the same person."""
    return ((left['subject_key'] == right['subject_key'] or left['subject'].casefold() == right['subject'].casefold())
            and all(left[key] == right[key] for key in ('companion_id', 'timeline_id', 'person_id', 'boundary')))


def merge(connection, now) -> int:
    """Make one of the current facts about the user that say the same thing. Returns how many were folded in."""
    rows = many(connection, "SELECT * FROM memories WHERE status='active' AND layer='user_fact' AND reality='real' "
                "AND authority IN ('stated','confirmed') AND applies_until IS NULL ORDER BY stated_at, created_at")
    gone: set[str] = set()
    for index, earlier in enumerate(rows):
        later = next((row for row in rows[index + 1:] if row['id'] not in gone and same_subject(earlier, row)
                      and said_again(earlier['value'], row['value'])), None)
        if later is not None:
            fold(connection, earlier, later, stamp(now))
            gone.add(earlier['id'])
    return len(gone)


def fold(connection, earlier, later, timestamp: str) -> None:
    """The later line stays, with the sources of both and the earlier one's pin; the earlier becomes history."""
    connection.execute('INSERT OR IGNORE INTO memory_sources (memory_id, message_id) '
                       'SELECT ?, message_id FROM memory_sources WHERE memory_id=?', (later['id'], earlier['id']))
    from companion import story_said  # Imported here: the Story reads the memory modules.
    story_said.carry(connection, earlier['id'], later['id'])
    connection.execute('UPDATE memories SET pinned=MAX(pinned, ?), sensitive=MAX(sensitive, ?), updated_at=? WHERE id=?',
                       (earlier['pinned'], earlier['sensitive'], timestamp, later['id']))
    connection.execute("UPDATE memories SET status='superseded', merged_into_id=?, updated_at=? WHERE id=?",
                       (later['id'], timestamp, earlier['id']))
    vectors.forget(connection, 'memory', [earlier['id']])


def run(connection, now) -> dict:
    """Both, in one go. The memory revision moves only when something changed."""
    done = {'lapsed': lapse(connection, now), 'merged': merge(connection, now)}
    if any(done.values()):
        bump_memory_revision(connection, stamp(now))
    return done
