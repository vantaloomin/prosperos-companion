"""Where their own day has them, said the same everywhere (1.7.1).

A companion who texted "christmas eve at my dad's" was found at home in the Story, because only an entry with a place
on the map counted as out (1.7.0 review). These rules read the day already written (life_agenda), never the model:

- An entry at a place is out. So is a holiday with family or friends, or a friend's gathering, unless they host it.
- An entry spent at home (cooking, a nap, a slow evening) is home.
- Otherwise a social or errand block is out, as companion/life/together.py `busy_kind` has it, unless its own name says
  it happens at home ("Call with mom", "Laundry").
"""
import re
from datetime import datetime

from companion.clock import parse, stamp, zone
from companion.database import decode, many, optional

# Activities with company somewhere else, with no place of their own on the map.
VISITS = {'tradition', 'gathering'}
HOSTED = ' hosted '
AT_HOME = {'chores', 'home-cooking', 'reading', 'nap', 'slow', 'sick-day'}
HOME_LABEL = re.compile(r'\b(?:calls?|phone|video|online|home|laundry|housework|chores|clean\w*|cook\w*|host\w*|'
                        r'gaming|stream\w*)\b', re.IGNORECASE)


def entry_now(connection, companion: dict, now: datetime) -> tuple[dict, dict, str] | None:
    """(block, entry, ends_at) of their written day right now, or None before it is written."""
    row = optional(connection, "SELECT block, entry, ends_at FROM life_agenda WHERE timeline_id=? AND "
                   "subject='companion' AND starts_at<=? AND ends_at>? ORDER BY starts_at DESC LIMIT 1",
                   (companion['active_timeline_id'], stamp(now), stamp(now)))
    return (decode(row['block']) or {}, (decode(row['entry']) if row['entry'] else None) or {}, row['ends_at']) \
        if row else None


def visiting(entry: dict) -> bool:
    """Whether an entry is spent at someone else's: the family's holiday, a friend's gathering."""
    return entry.get('activity') in VISITS and HOSTED not in (entry.get('summary') or '')


def is_out(block: dict, entry: dict) -> bool:
    if isinstance(entry.get('place'), dict) or visiting(entry):
        return True
    if entry.get('activity') in AT_HOME | VISITS or block.get('sick_day') or block.get('holiday'):
        return False
    return block.get('kind') in ('social', 'errand') and not HOME_LABEL.search(block.get('label') or '')


def visit_now(connection, companion: dict, now: datetime) -> dict | None:
    """Why they can't be met right now when they are at someone else's (companion/life/together.py `why_not`)."""
    found = entry_now(connection, companion, now)
    if not found or not visiting(found[1]):
        return None
    _block, entry, ends_at = found
    label = (entry.get('gathering') or {}).get('occasion') or \
        f"with {(entry.get('with') or {}).get('name') or 'family and friends'}"
    until = parse(ends_at).astimezone(zone(companion['version']['timezone'])).strftime('%H:%M')
    return {'why': 'out', 'label': label, 'until': until}


def as_written(connection, companion: dict, slots: list[dict]) -> list[dict]:
    """Slots of their routine with the block their written day has there, so a day off never reads as the shift it
    replaced (Today's day strip)."""
    if not slots:
        return slots
    rows = many(connection, "SELECT slot_key, block FROM life_agenda WHERE timeline_id=? AND subject='companion' AND "
                'local_date BETWEEN ? AND ?', (companion['active_timeline_id'], slots[0]['local_date'],
                                               slots[-1]['local_date']))
    blocks = {row['slot_key']: decode(row['block']) or {} for row in rows}
    return [{**slot, 'block': {**slot['block'], **{key: value for key, value in blocks.get(slot['key'], {}).items()
                                                  if key in ('label', 'kind')}}} for slot in slots]
