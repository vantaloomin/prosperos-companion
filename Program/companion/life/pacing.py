"""Replies at the companion's pace (realism: people answer later, or briefly, when they are busy).

The companion decides, not the user: replies are never locked. Their status line may show an away message
from the same blocks ("at work till 6", companion/life/status.py) as a hint, never an online dot. With the Life
setting `paced_replies` on (the default), a reply to a message sent while they are at work or out
is, by a seeded choice, one of: written now but shown later (8 to 45 minutes at work, 5 to 25 out,
never past the end of the block), a quick holding text now ("in a meeting, give me a bit") with the
full reply later as a message of its own, or a quick short note now instead of a real conversation.
The holding text stays in the conversation. If the user writes again before a held reply shows (the
full reply after a holding text, or one written now and shown later), that reply is dropped unseen and
the answer to the new message takes its place, at the same time (or at once if they are free by now),
so it takes in everything they said meanwhile: one reply to a text and its quick correction.
Bedtime in the middle of a chat does not cut it off: they are still up for a while (`waking.still_up`). Asleep,
the reply shows when they wake, unless a second text or "wake up" wakes them (companion/life/waking.py).
A reply that shows at once also shows any earlier one still held, and a reply held while an earlier
one is waiting shows no sooner than it. What counts is the companion's precomputed
day (a holiday or a sick day is not work), else their routine. A held reply that shows while the app
is in the background is announced like a first message. One still held when the two meet in the Story shows as
sent just before (companion/story_visits.py `texts_first`).
"""
import random
from datetime import timedelta

from companion.clock import parse, stamp
from companion.database import decode, many, optional
from companion.life import routine

# Off in tests unless a test turns it on, so replies arrive at once like they used to.
ACTIVE = True
DELAYS = {'work': (8, 45), 'social': (5, 25)}
SLEEP_CAP = timedelta(hours=10)
# How they answer while busy: later, a holding text then later, or a quick note now.
WAYS = (('later', 45), ('line', 25), ('quick', 30))
LINES = {'work': ('in a meeting, give me a bit', 'at work rn, will text you properly soon', 'brb, boss is here',
                  'one sec, swamped at work', "can't talk yet, give me a few"),
         'social': ('out rn, text you in a bit', "with friends, I'll reply properly soon", 'one sec!')}
QUICK = ('You are busy right now ({label}). Reply with a quick short note, one or two lines, not a real '
         'conversation; you can pick it up properly later. Do not explain your schedule at length.')
# What the model is told when it writes the full reply after a holding text.
FOLLOW_UP = ('Earlier you were busy and only sent them a quick text: "{line}". This is the proper reply you '
             'promised; write it now that you are free.')
CATCH_UP = ('Earlier you were busy and only sent them a quick text saying you would reply properly later. This is '
            'that proper reply: answer everything they have said since.')
NOT_HELD = {'held_until': None, 'held_line': None, 'instruction': None}


def block_now(connection, companion, now) -> tuple[dict, str] | None:
    """(block, ends_at) the companion is in right now: the agenda's when it has one, else the routine's."""
    row = optional(connection, "SELECT block, ends_at FROM life_agenda WHERE timeline_id=? AND subject='companion' "
                   'AND starts_at<=? AND ends_at>? ORDER BY starts_at DESC LIMIT 1',
                   (companion['active_timeline_id'], stamp(now), stamp(now)))
    if row:
        found = decode(row['block']), parse(row['ends_at'])
    else:
        version = companion['version']
        slot, _next = routine.current_and_next(routine.blocks(version['definition'])[0], version['timezone'], now)
        if not slot:
            return None
        found = slot.block.view(), slot.ends_at
    from companion.life import coming_over  # A shift they left to go over to the user's.
    away = coming_over.spans(connection, companion, now, now + timedelta(seconds=1))
    block, _since, ends_at = coming_over.split([(found[0], now, found[1])], away)[0]
    return block, stamp(ends_at)


def asleep_since(connection, companion, now):
    """When the sleep they are in now began, None when they aren't asleep."""
    row = optional(connection, "SELECT block, starts_at FROM life_agenda WHERE timeline_id=? AND subject='companion' "
                   'AND starts_at<=? AND ends_at>? ORDER BY starts_at DESC LIMIT 1',
                   (companion['active_timeline_id'], stamp(now), stamp(now)))
    if row:
        return parse(row['starts_at']) if busy_kind(decode(row['block'])) == 'sleep' else None
    version = companion['version']
    slot, _next = routine.current_and_next(routine.blocks(version['definition'])[0], version['timezone'], now)
    return slot.starts_at if slot and busy_kind(slot.block.view()) == 'sleep' else None


def day_blocks(connection, companion, start, end) -> list[tuple[dict, object, object]]:
    """(block, starts_at, ends_at) the companion's day holds between start and end: the precomputed agenda
    (so a holiday or a sick day is not work) where it has entries, else the routine."""
    rows = many(connection, "SELECT block, starts_at, ends_at FROM life_agenda WHERE timeline_id=? AND "
                "subject='companion' AND ends_at>? AND starts_at<? ORDER BY starts_at",
                (companion['active_timeline_id'], stamp(start), stamp(end)))
    if rows:
        blocks = [(decode(row['block']), parse(row['starts_at']), parse(row['ends_at'])) for row in rows]
    else:
        version = companion['version']
        blocks = [(slot.block.view(), slot.starts_at, slot.ends_at) for slot in
                  routine.slots(routine.blocks(version['definition'])[0], version['timezone'], start, end)]
    from companion.life import coming_over  # Part of a shift they left to go over to the user's.
    return coming_over.split(blocks, coming_over.spans(connection, companion, start, end))


def busy_kind(block: dict) -> str | None:
    if block['kind'] in routine.RESTING:
        return 'sleep'
    if block.get('sick_day') or block.get('holiday') or block.get('with_user'):
        return None  # Out with the user (companion/life/outings.py), they are not busy with someone else.
    return block['kind'] if block['kind'] in DELAYS else None


def hold(connection, companion, now, seed: str, text: str = '') -> dict:
    """{held_until, held_line, instruction} for a reply being written now. `held_line` is a holding text
    sent now, `instruction` what the model is told; all None when the reply is an ordinary one shown at once.
    `text` is the user's message: asleep, a second text or "wake up" wakes them (companion/life/waking.py)."""
    life = optional(connection, 'SELECT paced_replies FROM life_settings WHERE id=1')
    from companion.life import calls
    if calls.on_call(connection, companion, now):
        return dict(NOT_HELD)  # On the phone (companion/life/calls.py), they answer as they talk.
    from companion.life import together
    if together.together_now(connection, companion, now):
        return dict(NOT_HELD)  # In person, even at their work (companion/life/drop_by.py): they answer face to face.
    from companion import story_visits
    if story_visits.going(connection, companion, now):
        return dict(NOT_HELD)  # The same with the user in the Story: no "at work rn" from someone beside them.
    from companion.life import heading_home
    if back := heading_home.held_until(connection, companion, now):
        return {**NOT_HELD, 'held_until': stamp(back)}  # Driving home after a meetup: they answer once in.
    found = block_now(connection, companion, now) if ACTIVE and life and life['paced_replies'] else None
    kind = busy_kind(found[0]) if found else None
    if kind is None:
        return dict(NOT_HELD)
    block, ends_at = found
    if kind == 'sleep':
        return hold_asleep(connection, companion, now, text, ends_at)
    rng = random.Random(f'pace:{seed}')
    way = rng.choices([name for name, _weight in WAYS], [weight for _name, weight in WAYS])[0]
    if way == 'quick':
        return {**NOT_HELD, 'instruction': QUICK.format(label=block['label'].lower() or kind)}
    until = stamp(min(parse(ends_at), now + timedelta(minutes=rng.randint(*DELAYS[kind]))))
    if way == 'line':
        lines = LINES[kind]
        if kind == 'work':
            from companion.life import position
            lines = position.lines_for(lines, position.companion_position(connection, companion))
        line = rng.choice(lines)
        return {'held_until': until, 'held_line': line, 'instruction': FOLLOW_UP.format(line=line)}
    return {**NOT_HELD, 'held_until': until}


def hold_asleep(connection, companion, now, text: str, ends_at: str) -> dict:
    """`hold` in their sleep: until they wake, unless they are still up or this wakes them (companion/life/waking.py)."""
    from companion.life import waking
    if waking.still_up(connection, companion, now):
        return dict(NOT_HELD)  # Bedtime came in the middle of their chat with the user: they answer, awake.
    dropped = waking.by_text(connection, companion, now, text, ends_at)
    if dropped is not None:  # Woken: a groggy reply now (the line is in their chat context).
        return {**NOT_HELD, 'dropped': dropped}
    return {**NOT_HELD, 'held_until': stamp(min(parse(ends_at), now + SLEEP_CAP))}


def free(held: dict) -> bool:
    """Not busy now (free, in person, on the phone, woken, or paced replies turned off): the reply shows at once."""
    return not (held['held_until'] or held['held_line'] or held['instruction'])


def take_over(connection, timeline_id, held: dict, timestamp: str, unread=()) -> tuple[dict, list[str]]:
    """The user wrote again before a held reply showed (the full reply after a holding text, or one written now and
    shown later): that reply was written without their new words, so it is dropped unseen and this one answers
    everything they said. It shows when the dropped one would have, or now when this one would show at once.
    `unread` are replies still waiting to be read while they are free, left for companion/life/reading.py to drop."""
    rows = [row for row in many(connection, "SELECT id, held_until, reply_to FROM messages WHERE timeline_id=? AND "
                                "role='companion' AND held_until>? AND superseded_at IS NULL", (timeline_id, timestamp))
            if row['id'] not in unread]
    if not rows:
        return held, []
    dropped = [row['id'] for row in rows]
    connection.execute(f"UPDATE messages SET superseded_at=?, active=0, held_until=NULL "
                       f"WHERE id IN ({', '.join('?' * len(dropped))})", (timestamp, *dropped))
    from companion.life import reading
    # After a holding text they promised a proper reply; otherwise they simply hadn't got back to them yet.
    instruction = reading.SEVERAL if all(row['reply_to'] for row in rows) else CATCH_UP
    until = None if free(held) else max(row['held_until'] for row in rows)
    return {'held_until': until, 'held_line': None, 'instruction': instruction}, dropped


def join(connection, timeline_id, held: dict, timestamp: str) -> dict:
    """Keep replies in order: one shown now shows any held before it; one held waits for those too."""
    waiting = optional(connection, 'SELECT MAX(held_until) AS until FROM messages WHERE timeline_id=? '
                       'AND held_until>?', (timeline_id, timestamp))
    latest = waiting['until'] if waiting else None
    if not latest:
        return held
    if held['held_until'] is None:
        connection.execute('UPDATE messages SET held_until=? WHERE timeline_id=? AND held_until>?',
                           (timestamp, timeline_id, timestamp))
        return held
    return {**held, 'held_until': max(held['held_until'], latest)}
