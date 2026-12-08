"""A companion's own home as a place the Story can be at (1.6.1, tester 2026-12-08: "it is impossible to pick someone
else's home in Story mode", so an evening at their place could not go on into staying the night).

Each companion's home in the story's city is a place (`PREFIX` + their id, the id the city map has for another
companion's home, companion/life/citymap.py): "Sett's place", in the neighbourhood their home is in, with its rooms
and description (companion/life/home.py). A home they share with the user is the user's own (companion/story.py
`HOME`), not this.

Rules decide who is there, never the model:
- They are home when their own day has them nowhere else: not at work or in class, not away on a trip, not out at a
  place their day names, and not out with the user somewhere else. A visit planned in their chat at their place
  (companion/life/outings.py `HOME`) is here.
- Asleep, they answer the door to nobody, as a surprise visit finds (companion/life/drop_by.py). With a key to their
  place (companion/life/steps.py `key` and every step after it) the user lets themself in whether they are home, out
  or asleep.
- Once the user is there with them, they stay through their night: the user is staying over, and the scene goes on
  until their day takes them out in the morning.
- Nobody else's day takes them into a companion's home: no townsfolk are there.
"""
from datetime import datetime

from companion.characters import by_id
from companion.clock import parse, stamp, zone
from companion.database import decode, many, optional
from companion.world import inside

PREFIX = '~companion:'
# What they are doing there, as the narrator is told after their name (companion/story_cast.py SPEAKS).
AT_HOME = 'at home here, on their own time'
STAYING = 'at home here; it is their night, and the user is staying over'
WOKEN = 'at home here; they were asleep in bed until the user let themself in'
# The scene's first line, for the narrator; `OWN` for the one whose home it is (wording test in project files
# companion-dove-feedback/ab).
THEIRS = "Place: {name}'s own home, in {where}. {name} lives here, and the user is {their} guest."
OWN = 'Place: Your own home, in {where}. You live here, and the user is your guest.'
# Who is here when they are not, for the narrator.
OUT = ('- Nobody is home: {name} is out. The door is locked and the user has no key, so the user is outside, at '
       'the door.')
ASLEEP = ('- Nobody answers the door: {name} is asleep inside. The user has no key, so the user is outside, at '
          'the door.')
LET_IN = '- Nobody else is here: {name} is out. The user has a key to this place and has let themself in.'
# The companion's own note on why they are there (companion/story_cast.py `chance_lines`).
OWN_DOING = {AT_HOME: 'You are at home on your own time.',
             STAYING: 'It is your night at home, and the user is staying over with you.',
             WOKEN: 'You were asleep in bed; the user has a key to your place and has just let themself in.'}


def place_id(companion_id: str) -> str:
    return f'{PREFIX}{companion_id}'


def host_id(place: str | None) -> str | None:
    """The companion whose home a place id names, or None for any other place."""
    return place[len(PREFIX):] if place and place.startswith(PREFIX) else None


def home_item(connection, companion: dict) -> dict | None:
    """Their home as it stands (companion/life/home.py), or None before their life has one."""
    row = optional(connection, "SELECT * FROM home_items WHERE timeline_id=? AND kind='home' AND until IS NULL "
                   'ORDER BY since DESC, created_at DESC LIMIT 1', (companion['active_timeline_id'],))
    return {**decode(row['details']), 'name': row['name']} if row else None


def place(connection, data: dict, companion: dict | None) -> dict | None:
    """Their home as a place in this city, or None: it is in another city, in no neighbourhood the city has, or it
    is the home they share with the user."""
    item = home_item(connection, companion) if companion else None
    if not item or item.get('shared') or item.get('city') not in (data['name'], None):
        return None
    hood = next((hood for hood in data['neighborhoods'] if hood['name'] == item.get('neighborhood')), None)
    if hood is None:
        return None
    name = companion['version']['definition']['name'].split()[0]
    return {'id': place_id(companion['id']), 'name': f"{name}'s place", 'kind': 'home', 'neighborhood': hood['id'],
            'summary': item.get('description') or '', 'host': companion['id'], 'host_name': name,
            'spots': inside.for_home(item)}


def found(connection, data: dict, wanted: str | None) -> dict | None:
    """The place a place id names, when it is a companion's home in this city."""
    companion_id = host_id(wanted)
    return place(connection, data, by_id(connection, companion_id)) if companion_id else None


def everyones(connection, data: dict) -> list[dict]:
    """Every companion's home in this city, the main character's first."""
    rows = many(connection, 'SELECT id FROM companions WHERE active_version_id IS NOT NULL '
                'ORDER BY slot IS NULL, slot, created_at, id')
    homes = (place(connection, data, by_id(connection, row['id'])) for row in rows)
    return [home for home in homes if home]


def holds_key(connection, companion: dict) -> bool:
    """Whether the user has a key to their place: the `key` step, or any step after it (companion/life/steps.py)."""
    from companion.life import steps
    ladder = steps.ladder_of(companion['version']['definition'])
    if not ladder:
        return False
    reached = {row['step'] for row in steps.reached(connection, companion['active_timeline_id'], ladder)}
    keys = [step.key for step in steps.LADDERS[ladder]]
    return 'key' in keys and bool(reached & set(keys[keys.index('key'):]))


def resting(connection, companion: dict, now: datetime) -> bool:
    from companion.life import pacing, routine
    slot = pacing.block_now(connection, companion, now)
    return bool(slot and slot[0]['kind'] in routine.RESTING)


def stayed(connection, companion: dict) -> bool:
    """Whether the user was with them in the story's scene before they went to bed (companion/story_cast.py
    `sync`): the user is staying over, not walking in on them asleep."""
    row = optional(connection, 'SELECT joined_at FROM story_cast WHERE companion_id=?', (companion['id'],))
    return row is not None and not resting(connection, companion, parse(row['joined_at']))


def elsewhere(connection, companion: dict, now: datetime) -> bool:
    """Whether their day names somewhere they are right now (an errand, the gym, a friend's)."""
    row = optional(connection, "SELECT entry FROM life_agenda WHERE timeline_id=? AND subject='companion' AND "
                   'starts_at<=? AND ends_at>? ORDER BY starts_at DESC LIMIT 1',
                   (companion['active_timeline_id'], stamp(now), stamp(now)))
    entry = decode(row['entry']) if row and row['entry'] else {}
    return isinstance(entry.get('place'), dict)


def out(connection, companion: dict, block: dict | None, now: datetime) -> bool:
    """Whether their own day has them away from home right now."""
    from companion.life import trips
    local = now.astimezone(zone(companion['version']['timezone']))
    if trips.away_on(connection, companion['id'], local.date()) or (block and block.get('trip')):
        return True
    if block and block['kind'] in ('work', 'study') and not (block.get('sick_day') or block.get('holiday')):
        return True
    return elsewhere(connection, companion, now)


def doing(connection, companion: dict, plan: dict | None, now: datetime) -> str | None:
    """What they are doing at home right now, or None: out, or asleep behind a door the user has no key to."""
    from companion.life import outings, pacing, routine
    if plan:  # A plan with the user under way is where they are: here only when it is at their place.
        from companion import story_plans
        at_theirs = plan['place'].get('id') == outings.HOME
        return story_plans.DOING.format(what=story_plans.what(plan, story_plans.TOLD)) if at_theirs else None
    slot = pacing.block_now(connection, companion, now)
    block = slot[0] if slot else None
    if out(connection, companion, block, now):
        return None
    if not block or block['kind'] not in routine.RESTING:
        return AT_HOME
    if stayed(connection, companion):
        return STAYING
    return WOKEN if holds_key(connection, companion) else None


def at_home(connection, companion: dict, data: dict | None, plan: dict | None, now: datetime) -> tuple[dict, str] | None:
    """(their home as a place, what they are doing there), in the shape story_cast.place_now gives, or None."""
    home = place(connection, data, companion) if data else None
    what = doing(connection, companion, plan, now) if home else None
    return (home, what) if what else None


def nobody_line(connection, home: dict, now: datetime) -> str:
    """Who is here, for the narrator, when the one who lives here is not in the scene."""
    companion = by_id(connection, home['host'])
    if companion and holds_key(connection, companion):
        return LET_IN.format(name=home['host_name'])
    return (ASLEEP if companion and resting(connection, companion, now) else OUT).format(name=home['host_name'])


def first_line(home: dict, where: str, own: bool, their: str = 'their') -> str:
    line = OWN.format(where=where) if own else THEIRS.format(name=home['host_name'], where=where, their=their)
    about = (home.get('summary') or '').strip().rstrip('.')  # "a studio in a rowhouse in Fells Point"
    return f'{line} It is {about}.' if about else line
