"""Why a message they sent first was sent, as it stands now (Another reply on a first text).

A first text is written from a reason found in saved state (companion/life/openers.py), and the reason is kept with
the message. Another version of it used to be written from that kept reason word for word, so what the user had
changed since was told again: a storyline ended in Today, a memory corrected or deleted (tester report on 1.6.2: the
chat context was rebuilt without the storyline, and the ask under it still told the beat). Now the reason is read
again from what it came from:

- still there and the same: the kept reason;
- there but changed (a corrected memory, a day's entry the user reworded, a beat told another way): written again
  from it as it reads now;
- gone (the storyline ended, the chapter taken back, the day's moment changed, the memory deleted, the plan
  settled): an ordinary check-in, with nothing of what went.

A reason with nothing of the user's to go stale (a check-in, an invitation, an occasion) is the kept one.
`standing` keeps the reason the newest versions were written from with the message, so Another reply only quotes
the versions that told what still holds (companion/another_way.py).
"""
from datetime import date

from companion.database import decode, encode, optional
from companion.life import deck, openers, storylines
from companion.memory.records import OPEN_PLANS, told

# Nothing of what they wrote about is left: a text of their own all the same.
PLAIN = f'You have a free minute. {openers.CASUAL}'
GONE = object()


def current_memory(connection, memory_id: str) -> dict | None:
    """The memory as it reads now: its latest revision, or None once it is deleted or left out."""
    row = optional(connection, 'SELECT * FROM memories WHERE id=?', (memory_id,))
    while row and row['status'] == 'superseded':
        row = optional(connection, 'SELECT * FROM memories WHERE supersedes_id=?', (row['id'],))
    return row if row and row['status'] == 'active' else None


def current_event(connection, event_id: str) -> dict | None:
    """The entry of their day as it reads now: its latest correction, or None once it is taken back."""
    row = optional(connection, 'SELECT * FROM life_events WHERE id=?', (event_id,))
    while row and row['status'] == 'superseded':
        row = optional(connection, 'SELECT * FROM life_events WHERE supersedes_id=?', (row['id'],))
    return row if row and row['status'] == 'committed' else None


def storyline(connection, companion, opener: dict, _facts: dict, now):
    """A beat of a storyline: gone with a storyline the user ended; else as the beat is told now."""
    _prefix, storyline_id, index = opener['trigger_key'].split(':')[:3]
    row = optional(connection, 'SELECT * FROM storylines WHERE id=?', (storyline_id,))
    if row and row['timeline_id'] != opener['timeline_id']:
        # A first text from before this timeline branched off names the storyline it was copied from.
        row = optional(connection, 'SELECT * FROM storylines WHERE timeline_id=? AND story=? AND started_on=?',
                       (opener['timeline_id'], row['story'], row['started_on']))
    if row is None:
        return None
    if row['status'] == 'ended':
        return GONE
    storyline_id = row['id']
    if opener['kind'] != 'storyline' or not index.isdigit():
        return None  # An invitation in a storyline the user is part of keeps its own words.
    for item in storylines.visible(connection, companion, now, you=True, with_you=False):
        if item['id'] == storyline_id and int(index) < len(item['beats']):
            beat = item['beats'][int(index)]
            return storylines.news_reason(beat['text'], beat['on'], storylines.local_today(companion, now))
    return None


def chapter(connection, _companion, opener: dict, _facts: dict, _now):
    row = optional(connection, 'SELECT undone_at FROM life_chapters WHERE id=?', (opener['trigger_key'].split(':')[1],))
    return GONE if row and row['undone_at'] else None


def moment(connection, companion, opener: dict, _facts: dict, _now):
    """The day's small moment (companion/life/deck.py): gone once the user changed that day's card."""
    _prefix, day, card_id = opener['trigger_key'].split(':', 2)
    found = deck.on_day(connection, companion, date.fromisoformat(day))
    return None if found and found['card_id'] == card_id else GONE


def plan(connection, _companion, _opener: dict, facts: dict, _now):
    """A plan of the user's to ask after: as the memory reads now, while it is still open."""
    memory = current_memory(connection, (facts.get('sources') or [''])[0])
    if memory is None or memory['layer'] != 'plan' or memory['plan_status'] not in OPEN_PLANS:
        return GONE
    return openers.plan_reason(memory)


def reminder(connection, companion, _opener: dict, facts: dict, now):
    """Their day brought to mind something the user told them: both as they read now."""
    sources = facts.get('sources') or []
    if len(sources) < 2:
        return None
    event, memory = current_event(connection, sources[0]), current_memory(connection, sources[1])
    if event is None or memory is None:
        return GONE
    return openers.reminder_reason(event, told([memory], companion)[0], companion, now)


def news(connection, companion, _opener: dict, facts: dict, _now):
    """Something in their own life that turned out: as the entry reads now."""
    source = (facts.get('sources') or [''])[0]
    event = current_event(connection, source)
    if event is None:
        return GONE
    return None if event['id'] == source else openers.settled_reason(connection, companion, event)


# By the first part of the trigger's key (companion/life/openers.py).
READERS = {'storyline': storyline, 'chapter': chapter, 'moment': moment, 'plan': plan, 'reminder': reminder,
           'news': news}


def reason(connection, companion, opener: dict, now) -> str:
    """Why they wrote, read again from the world as it is now (see the module notes)."""
    facts = decode(opener['facts'])
    reader = READERS.get(opener['trigger_key'].split(':', 1)[0])
    try:
        found = reader(connection, companion, opener, facts, now) if reader else None
    except (KeyError, ValueError):  # A key from an older version that does not read as today's: the kept reason.
        found = None
    return PLAIN if found is GONE else (found or facts['reason'])


def standing(connection, opener: dict, found: str, seq: int) -> int:
    """Keep `found` with the first text when it is not the reason its newest versions were written from, as the one
    the version at `seq` starts. Returns where the versions written from `found` begin (0: from the first)."""
    facts = decode(opener['facts'])
    kept = facts.get('now') or {'reason': facts['reason'], 'seq': 0}
    if found == kept['reason']:
        return kept['seq']
    connection.execute('UPDATE openers SET facts=? WHERE id=?',
                       (encode({**facts, 'now': {'reason': found, 'seq': seq}}), opener['id']))
    return seq
