"""What a companion keeps when the user starts over with them (companion/start_over.py).

Starting over clears what happened: the chats, memories, feed, pictures, plans and everything between the two of you.
Who the companion is and what they have stay as they were, although most of it hangs off the timeline and was rolled
by the app: their home and belongings, pets, wardrobe, hair and tidiness, how they eat, what they read, their pastimes,
their job and shifts, the life chapters behind them, and their family, friends and own partner. A tester started over
with someone they had only just added and got other belongings, another week and a pet (2026-12-26).

The rows are moved to the fresh timeline as they are, ids and seeds included, so nothing is rolled again and nobody
gets another birthday. What the two of you did together is taken out first: a home you shared goes back to the one they
had before it, and a child of yours, a secret partner and a baby still on the way go with the history they belong to.
"""
import re

from companion.database import decode, encode, many, optional

# Tables on the timeline kept whole.
LIFE = (
    'home_state', 'home_items', 'home_log', 'wardrobe_state', 'wardrobe_items', 'wardrobe_log', 'grooming_state',
    'grooming_log', 'upkeep_state', 'upkeep_days', 'kitchen_state', 'media_state', 'media_items', 'hobby_state', 'hobbies',
    'hobby_log', 'aim_days', 'aims', 'aim_log', 'work_life', 'work_events', 'work_weeks', 'chapter_days', 'life_chapters',
    'circle_people', 'family_trees', 'family_traditions', 'companion_kids',
)
# Tables kept in part, with the rows that stay (`:old` is the timeline they are on); the rest is history.
PART = {
    'circle_children': "title!='ours' AND status!='expected'",
    'love_partners': 'secret=0',
    'relationship_steps': "other IN (SELECT 'love:' || id FROM love_partners WHERE timeline_id=:old AND secret=0)",
    'losses': 'happened=1',
}
# Tables on the companion rather than the timeline that stay: the user's own settings for them, and who else knows
# their people.
THEIRS = ('their_looks', 'step_settings', 'known_people', 'circle_shares', 'family_wishes')
# What a table keeps of the rows that would go: their own birth date.
SPARED = {'birth_dates': "NOT (kind='companion' AND person_key=:companion)"}
# Chapters that change where they live.
MOVES = ('move_in', 'move_out', 'move', 'buy_place')
ID = re.compile(r'\b[0-9a-f]{32}\b')


def touched() -> set[str]:
    """Every table some rows of which stay."""
    return {*LIFE, *PART, *THEIRS, *SPARED, 'pet_state', 'pet_log', 'consequences'}


def carry_over(connection, old: str, new: str, now) -> None:
    """Moves what stays from the timeline being left to the fresh one."""
    never_shared(connection, old, now)
    strangers_again(connection, old)
    # A "wants children" the user set is part of who they are (Vanta 2026-10-19); how a child would come starts again.
    whose = '(SELECT companion_id FROM timelines WHERE id=?)'
    connection.execute(f'UPDATE family_wishes SET route=NULL WHERE companion_id={whose}', (old,))  # noqa: S608
    connection.execute(f'DELETE FROM family_wishes WHERE wants IS NULL AND companion_id={whose}', (old,))  # noqa: S608
    keep_outcomes(connection, old, new)
    for table, where in PART.items():
        connection.execute(f'UPDATE {table} SET timeline_id=:new WHERE timeline_id=:old AND {where}',  # noqa: S608
                           {'old': old, 'new': new})
    for table in LIFE:
        connection.execute(f'UPDATE {table} SET timeline_id=? WHERE timeline_id=?', (new, old))  # noqa: S608
    # The shifts and vacation days ahead are worked out as they are read, so they keep the rolls they came from.
    connection.execute('UPDATE timelines SET rolls_as=(SELECT COALESCE(rolls_as, id) FROM timelines WHERE id=?) '
                       'WHERE id=?', (old, new))
    # Their own kids and a partner's are marked with the timeline (companion/life/kids.py MARK).
    connection.execute('UPDATE circle_children SET storyline_id=REPLACE(storyline_id, ?, ?) WHERE timeline_id=?',
                       (old, new, new))


def never_shared(connection, timeline_id: str, now) -> None:
    """A home shared with the user goes back to the one they had before, with the moves made since taken back too."""
    from companion.life import chapters
    first = optional(connection, "SELECT MIN(started_on) AS day FROM life_chapters WHERE timeline_id=? AND "
                     "kind='move_in' AND undone_at IS NULL", (timeline_id,))['day']
    if first:
        marks = ', '.join('?' * len(MOVES))
        for row in many(connection, f'SELECT * FROM life_chapters WHERE timeline_id=? AND kind IN ({marks}) AND '  # noqa: S608
                        'started_on>=? AND undone_at IS NULL ORDER BY started_on DESC, created_at DESC',
                        (timeline_id, *MOVES, first)):
            undo = decode(row['undo'])
            if undo.get('added') or undo.get('ended'):  # A place still being bought is not a move yet.
                chapters.reverse(connection, undo, now)
                connection.execute('DELETE FROM life_chapters WHERE id=?', (row['id'],))
    for row in many(connection, "SELECT id, details FROM home_items WHERE timeline_id=? AND kind='home'", (timeline_id,)):
        details = decode(row['details'])
        if details.pop('shared', False):  # The user had moved into theirs.
            connection.execute('UPDATE home_items SET details=? WHERE id=?', (encode(details), row['id']))


def strangers_again(connection, timeline_id: str) -> None:
    """Nobody in their circle knows the user or anything the user kept secret any more."""
    for row in many(connection, 'SELECT id, seed, details FROM circle_people WHERE timeline_id=?', (timeline_id,)):
        details = decode(row['details'])
        if details.pop('knows_you', None):
            connection.execute('UPDATE circle_people SET details=? WHERE id=?', (encode(details), row['id']))
        connection.execute("DELETE FROM knowledge_holders WHERE holder=? AND via!='origin'", (row['seed'],))


def keep_outcomes(connection, old: str, new: str) -> None:
    """How the choices behind what stays turned out, so "Why it went this way" still opens on them."""
    texts = [f"{row['consequence_id']} {row['undo']} {row['details']}" for row in many(
        connection, 'SELECT consequence_id, undo, details FROM life_chapters WHERE timeline_id=?', (old,))]
    texts += [f"{row['consequence_id']} {row['pattern_consequence_id']}" for row in many(
        connection, 'SELECT consequence_id, pattern_consequence_id FROM companion_kids WHERE timeline_id=?', (old,))]
    texts += [str(row['consequence_id']) for row in many(
        connection, "SELECT consequence_id FROM losses WHERE timeline_id=? AND happened=1", (old,))]
    # A partner's rolls are found by who the partner is, so the ones made are not made again.
    texts += [row['id'] for row in many(
        connection, "SELECT c.id FROM consequences c JOIN love_partners p ON c.subject LIKE 'love:' || p.id || ':%' "
        'WHERE p.timeline_id=? AND p.secret=0', (old,))]
    for found in set(ID.findall(' '.join(texts))):
        connection.execute('UPDATE consequences SET timeline_id=?, subject=REPLACE(subject, ?, ?) WHERE id=? AND '
                           'timeline_id=?', (new, old, new, found, old))
