"""Moments when you're out (Hit List #89, v1.6): the world drops a small moment into time spent together in person.

The band starts up, a friend of theirs walks in, the kitchen runs out of the special. Until now nothing happened on a
date except what the two of them said. This adapts the Life deck (companion/life/deck.py) to in-person time: outings,
visits at either home and days away together. Never on a call or over text. On screen it is never called a card.

Rules decide everything, no model. Each message the user sends while they are together is one exchange:

- Pacing. A pressure value climbs with each exchange (faster when minutes pass between them), and a seeded roll is
  made against it, so a moment is possible early and close to certain on a long date. Never in the first few
  exchanges, at most one an hour, and never a second one before the companion has answered the first. How fast the
  pressure climbs is the Moments when you're out slider (life_settings.moments_out: 0 off, 1 now and then, 2 true to
  life, 3 eventful).
- What is dealt. The bank (world/data/out_moments.json) is sorted into place families: eating out, drinks and
  nightlife, outdoors, culture, shops and markets, active, at home, and anywhere. A moment must fit the place they are
  at right now (as the scene keeps up, companion/life/scene_now.py), its era, the hour, the season and the day's
  weather. The drama level (companion/life/world_drama.py) weighs mishaps against lucky moments, a low mood makes
  mishaps rarer, and Now and then deals gentle moments only.
- It has to be true. A weather moment is dealt only on a day whose sky it names, and a "starts to" one only on the day
  the sky turned. Someone walks in only if they could: a person from the circle who knows the companion and the
  companion them (the Life deck's casting rule), in town, grown up and free right now, or a townsperson the companion
  has met who is at that place this hour by their own rules. Nothing that could give away a secret the companion keeps.
  No sky aboard a ship.

A moment belongs to the message it followed, like an outing (companion/life/outings.py): it holds on every timeline
showing that message or a copy. It is saved with what the screen shows (`text`) and what the companion is told
(`told`), and with the odds it had, which Today lists under "Why it went this way" with Hidden values > odds on. The
mark it leaves comes from this record, never from what a reply said: a small model may ignore a moment.
"""
import json
from datetime import datetime, timedelta
from functools import cache

from companion.clock import parse, stamp, zone
from companion.database import decode, encode, identifier, many, optional
from companion.life import chance, world_drama
from companion.world import catalog, skies

# Off in tests unless a test turns it on (tests/conftest.py): a seeded moment would land in unrelated chats.
ACTIVE = True
DEFAULT_LEVEL = 2
LEVELS = range(4)
# How much each exchange adds to the pressure, by the slider. With about twelve exchanges an hour (the long dates in
# the tester's world): now and then, a moment on about one hour-long date in six and most two-hour ones; true to life,
# about seven in ten by the hour and close to certain by two; eventful, nearly always within the hour.
STEP = (0.0, 0.004, 0.025, 0.05)
FIRST = 3  # No moment in the first exchanges of a date, nor in the first after one.
HOUR = timedelta(hours=1)  # At most one moment in this long.
# An exchange after a pause counts for more: the minutes one exchange usually takes, and the most one can count for.
USUAL_GAP, MOST_GAPS = 5.0, 3.0
LEAD = timedelta(minutes=15)  # "Just got here" before the start counts (as memory/context.py OPENING_LEAD).
PAUSE = timedelta(minutes=90)  # Days away together: a pause this long starts the count again.
TONES = ('plain', 'lucky', 'mishap')
# How much a mishap and a lucky moment weigh next to a plain one, by the drama level (quiet to soap opera).
MISHAPS = (0.25, 1.0, 1.5, 2.2)
LUCKY = (1.5, 1.0, 1.0, 1.0)
LOW_MOODS = {'annoyed', 'hurt', 'angry', 'anxious', 'sad'}
LOW_MOOD = 0.5  # A mishap's weight while they feel low: the world does not pile on.
WALK_INS = (1.0, 1.0, 1.0, 2.0)  # How much someone walking in weighs, by the slider: more of them when eventful.
ANYWHERE = 'anywhere'
TRIES = 4  # Draws tried when one could give a secret away, or has nobody to walk in.
# Outings where nothing is dealt: a time other people set, a few minutes at their work.
SCRIPTED = ('wedding', 'big-day', 'meet-family', 'meet-friends', 'visit-work')
BUSY = {'work', 'study', 'sleep', 'rest'}
# The eras a moment is tagged with, from a city's era.
ERAS = {'modern': 'modern', 'other': 'modern', 'future': 'future', 'jazz-age': 'jazz-age', 'victorian': 'industrial',
        'steampunk': 'industrial', 'frontier': 'industrial', 'fantasy': 'old', 'medieval': 'old'}


@cache
def bank() -> dict:
    return json.loads((catalog.DATA / 'out_moments.json').read_text(encoding='utf-8'))


@cache
def by_id() -> dict[str, dict]:
    return {item['id']: item for item in bank()['moments']}


def level(connection) -> int:
    row = optional(connection, 'SELECT moments_out FROM life_settings WHERE id=1')
    return row['moments_out'] if row and row['moments_out'] in LEVELS else DEFAULT_LEVEL


# --- Where they are ----------------------------------------------------------------------------------------------

def family_of(activity: str | None, kind: str | None) -> str | None:
    """The place family of where they are: by what they are doing while they are at a place for it (a walk at a
    landmark is outdoors), else by the kind of place (the chat took dinner to the park)."""
    from companion.life import outings
    if kind == 'scene':
        return None  # On the bus, on the way somewhere (companion/life/scene_now.py): anywhere moments only.
    families = bank()['families']
    by_kind = next((name for name, found in families.items() if kind in found['kinds']), None)
    by_activity = next((name for name, found in families.items() if activity in found['activities']), None)
    if by_activity and (kind in outings.kinds(activity) or not by_kind):
        return by_activity
    return by_kind


def outing_scene(connection, companion: dict, now: datetime) -> dict | None:
    from companion.life import outings, together
    outing = together.together_now(connection, companion, now)
    if not outing:
        return None
    place = outing['place']
    if outing['activity'] in SCRIPTED or outing['ended_at'] or place.get('proposal') or place.get('quiet'):
        return {}
    here = outings.where_now(connection, companion, outing, now)
    return {'key': f"outing:{outing['id']}", 'outing_id': outing['id'], 'trip_id': None, 'place': here['place'],
            'since': outings.window(outing, companion['version']['timezone'])[0] - LEAD,
            'family': family_of(here['activity'], here['place'].get('kind'))}


def trip_scene(connection, companion: dict, now: datetime) -> dict | None:
    """Days away together, or a weekend visit across the distance: anywhere moments only, counted over the stretch of
    talk they are in (a pause of PAUSE starts it again)."""
    from companion.life import long_distance
    trip = long_distance.visiting(connection, companion, now)
    if not trip:
        return None
    times = [parse(row['created_at']) for row in many(
        connection, "SELECT created_at FROM messages WHERE timeline_id=? AND role='user' AND created_at>=? "
        'ORDER BY seq', (companion['active_timeline_id'], stamp(now - timedelta(hours=12))))]
    since = now
    for moment in reversed(times):
        if since - moment > PAUSE:
            break
        since = moment
    return {'key': f"trip:{trip['id']}", 'outing_id': None, 'trip_id': trip['id'], 'place': None, 'since': since,
            'family': None}


def scene_of(connection, companion: dict, now: datetime) -> dict | None:
    """Where the two of them are in person right now: {key, outing_id, trip_id, place, since, family}, or None when
    they are apart, on a call, or somewhere nothing is dealt."""
    found = outing_scene(connection, companion, now)
    if found is None:
        found = trip_scene(connection, companion, now)
    return found or None


# --- Pacing ------------------------------------------------------------------------------------------------------

def dealt(connection, timeline_id: str, key: str | None = None, removed: bool = True) -> list[dict]:
    """The moments on this timeline, oldest first: those of one scene (`key`), or all. One the user removed still
    counts for the pacing, and is left out with `removed` False."""
    rows = many(connection, 'SELECT moment.*, message.seq AS seq, message.id AS shown_id FROM outing_moments moment '
                'JOIN messages message ON '
                '(message.id=moment.message_id OR message.origin_id=moment.message_id) WHERE message.timeline_id=? '
                'AND message.redacted_at IS NULL ORDER BY message.seq', (timeline_id,))
    return [view(row) for row in rows if (key is None or row['scene_key'] == key)
            and (removed or not row['removed_at'])]


def view(row: dict) -> dict:
    return {**row, 'person': decode(row['person']) if row['person'] else None}


def exchanges(connection, timeline_id: str, since: datetime, after_seq: int = 0) -> list[dict]:
    """The user's messages of the scene, oldest first, from `since` and after message `after_seq`."""
    return many(connection, "SELECT id, seq, created_at FROM messages WHERE timeline_id=? AND role='user' AND "
                'redacted_at IS NULL AND created_at>=? AND seq>? ORDER BY seq', (timeline_id, stamp(since), after_seq))


def pressure(times: list[datetime], step: float) -> float:
    """The chance of a moment at the latest of these exchanges: nothing for the first FIRST, then `step` more with each
    one, and more again for one that came after a pause."""
    total = 0.0
    for index in range(FIRST, len(times)):
        minutes = (times[index] - times[index - 1]).total_seconds() / 60
        total += step * min(max(minutes / USUAL_GAP, 1.0), MOST_GAPS)
    return min(total, 1.0)


def answered(connection, timeline_id: str, seq: int) -> bool:
    """Whether the companion has replied since message `seq`."""
    return bool(optional(connection, "SELECT 1 FROM messages WHERE timeline_id=? AND role='companion' AND seq>? AND "
                         "status='complete' AND active=1", (timeline_id, seq)))


def chance_now(connection, companion: dict, scene: dict, now: datetime, found: int) -> float:
    """The chance that this exchange brings a moment, 0 while the limits forbid one."""
    from companion import story_moments
    timeline_id = companion['active_timeline_id']
    earlier = dealt(connection, timeline_id, scene['key'])
    last = earlier[-1] if earlier else None
    if last and (now - parse(last['created_at']) < HOUR or not answered(connection, timeline_id, last['seq'])):
        return 0.0
    told = story_moments.latest(connection, companion, scene['key'])  # One an hour, the Story's counted too.
    if told and now - told < HOUR:
        return 0.0
    rows = exchanges(connection, timeline_id, scene['since'], last['seq'] if last else 0)
    return pressure([parse(row['created_at']) for row in rows], STEP[found])


# --- What fits ---------------------------------------------------------------------------------------------------

def era_of(data: dict | None) -> str:
    return ERAS.get((data or {}).get('era') or 'modern', 'modern')


def in_era(eras: list[str], era: str) -> bool:
    """The future keeps today's moments as well as its own."""
    return 'any' in eras or era in eras or (era == 'future' and 'modern' in eras)


def facts(connection, companion: dict, scene: dict, now: datetime) -> dict:
    """What the rules need to know about right now, read once per draw."""
    from companion import moods
    from companion.life import outings
    from companion.world import generators
    definition = companion['version']['definition']
    data = outings.city_data(connection, definition)
    local = now.astimezone(zone(companion['version']['timezone']))
    conditions = generators.conditions(data, local.date(), skies.level_of(connection)) if data else None
    mood = moods.current(connection, f"companion:{companion['id']}", now)
    place = scene['place'] or {}
    return {'family': scene['family'], 'kind': place.get('kind'), 'era': era_of(data), 'hour': local.hour,
            'season': (conditions or {}).get('season'), 'sky': (conditions or {}).get('sky'),
            'turned': (conditions or {}).get('days') == 1, 'earth': conditions is not None,
            'low': bool(mood) and mood['feeling'] in LOW_MOODS, 'drama': world_drama.level(connection),
            'level': level(connection), 'data': data, 'local': local}


def in_hours(hours: list[int] | None, hour: int) -> bool:
    """`hours` is [from, to): [17, 24] is the evening, [22, 4] runs past midnight."""
    if not hours:
        return True
    start, end = hours
    return start <= hour < end if start < end else hour >= start or hour < end


def fits_place(item: dict, found: dict) -> bool:
    if item['family'] not in (found['family'], ANYWHERE):
        return False
    if item.get('public') and found['family'] == 'home':
        return False  # Strangers close by: anywhere but someone's home.
    return not item.get('kinds') or found['kind'] in item['kinds']


def fits_sky(item: dict, found: dict) -> bool:
    """A weather moment only on a day whose sky it names, a "starts to" one only on the day it turned; anything under
    an open sky never aboard a ship."""
    if (item.get('sky') or item.get('earth')) and not found['earth']:
        return False
    if item.get('sky') and found['sky'] not in item['sky']:
        return False
    return not item.get('turned') or found['turned']


def fits(item: dict, found: dict) -> bool:
    gentle = item['tone'] != 'mishap' or found['level'] > 1
    timely = in_hours(item.get('hours'), found['hour']) and (
        not item.get('seasons') or found['season'] in item['seasons'])
    return gentle and timely and fits_place(item, found) and fits_sky(item, found) and \
        in_era(item.get('eras') or ['any'], found['era'])


def weight(item: dict, found: dict) -> float:
    """How often it comes up next to the others that fit."""
    base = float(item.get('weight', 10))
    if item['tone'] == 'mishap':
        base *= MISHAPS[found['drama']] * (LOW_MOOD if found['low'] else 1.0)
    elif item['tone'] == 'lucky':
        base *= LUCKY[found['drama']]
    if item.get('cast'):
        base *= WALK_INS[found['level']]
    if item['family'] == ANYWHERE and found['family']:
        base *= bank()['anywhere_share']  # The place's own moments come first where it has a family.
    return base


def recent(connection, companion: dict, now: datetime) -> set[str]:
    """What was dealt lately, in the chat or in a plan played as a Story scene: it does not come up again."""
    from companion import story_moments
    since = stamp(now - timedelta(days=bank()['repeat_days']))
    rows = dealt(connection, companion['active_timeline_id']) + story_moments.dealt(connection, companion['id'])
    return {row['moment_id'] for row in rows if row['created_at'] >= since}


def pick(pool: list[dict], found: dict, draws: chance.Draws) -> tuple[dict, float]:
    """One of the pool by weight, and its share of it."""
    weights = [max(1, round(weight(item, found) * 10)) for item in pool]
    point = draws.die(sum(weights), 'moment', 'which')
    for item, share in zip(pool, weights):
        if point <= share:
            return item, share / sum(weights)
        point -= share
    raise AssertionError('The bank has no moment')


# --- Who walks in ------------------------------------------------------------------------------------------------

def could_come(connection, timeline_id: str, row: dict, now: datetime) -> bool:
    """In town, grown up, on speaking terms and not at work, asleep or laid up right now."""
    from companion.life import agenda, casting
    if not casting.in_town(row) or not casting.adult(row) or casting.adversary(row):
        return False
    block = agenda.current(connection, timeline_id, row['id'], now)
    return not block or block.get('kind') not in BUSY


def friend(connection, companion: dict, now: datetime, draws: chance.Draws) -> dict | None:
    """Someone from the circle who could walk in: they and the companion know each other (deck.friends)."""
    from companion.life import circle, deck
    timeline_id, definition = companion['active_timeline_id'], companion['version']['definition']
    people = [row for row in deck.friends(connection, timeline_id)
              if could_come(connection, timeline_id, dict(row), now)]
    if not people:
        return None
    row = people[draws.die(len(people), 'moment', 'friend') - 1]
    role = circle.said(row['role'] or 'friend', definition)
    first = deck.first_name(row['name'])
    # The name once and the possessive first: the screen is already the companion's (Iris, 2026-12-06).
    return {'kind': 'circle', 'id': row['id'], 'name': row['name'],
            'who': f'Their {role} {first}', 'told': f'Your {role} {first}'}


def local(connection, companion: dict, scene: dict, found: dict, now: datetime, draws: chance.Draws) -> dict | None:
    """A townsperson the companion has met who is at this place right now by their own rules."""
    from companion.life import encounters
    data, place = found['data'], scene['place'] or {}
    if not data or not place.get('id') or place['id'].startswith('~'):
        return None
    cast = encounters.town_cast(connection, companion, data)
    history = encounters.history_for(connection, companion, cast, now)
    seen = encounters.present(data, place['id'], [found['local'].replace(tzinfo=None)], history, cast)
    keys = sorted(key for key in (seen[1] if seen else {}) if key in history and not key.startswith('cast:'))
    if not keys:
        return None
    sheet = encounters.resolve(data, keys[draws.die(len(keys), 'moment', 'local') - 1], cast)
    home = encounters.home_hood(data, companion['version']['definition'])
    who = f"{sheet['name']}, {encounters.who(sheet, place, data, home)},"
    # Where and on which of their days: walking in counts as a meeting (companion/life/moment_marks.py).
    return {'kind': 'townsfolk', 'key': sheet['key'], 'name': sheet['full'] or sheet['name'], 'who': who, 'told': who,
            'place': place.get('name') or '', 'on': found['local'].date().isoformat()}


def cast_for(connection, companion: dict, scene: dict, item: dict, found: dict, now: datetime,
             draws: chance.Draws) -> dict | None:
    if item['cast'] == 'friend':
        return friend(connection, companion, now, draws)
    return local(connection, companion, scene, found, now, draws)


def worded(item: dict, person: dict | None) -> tuple[str, str]:
    """(what the screen shows, what the companion is told). Only someone walking in reads differently: "Their close
    friend Fatima" on screen is "Your close friend Fatima" to the companion."""
    if not person:
        return item['text'], item.get('told') or item['text']
    return item['text'].format(who=person['who']), (item.get('told') or item['text']).format(who=person['told'])


# --- Dealing -----------------------------------------------------------------------------------------------------

def draw(connection, companion: dict, scene: dict, found: dict, now: datetime, draws: chance.Draws) -> dict | None:
    """The moment for this exchange, or None when nothing in the bank fits or can be told."""
    from companion.life import deck
    lately = recent(connection, companion, now)
    left = [item for item in bank()['moments'] if fits(item, found) and item['id'] not in lately]
    for _ in range(TRIES):
        if not left:
            return None
        item, share = pick(left, found, draws)
        left = [other for other in left if other['id'] != item['id']]
        person = cast_for(connection, companion, scene, item, found, now, draws) if item.get('cast') else None
        if item.get('cast') and not person:
            continue
        text, told = worded(item, person)
        if not deck.kept_quiet(connection, companion, told):
            return {'item': item, 'person': person, 'text': text, 'told': told, 'share': share}
    return None


def save(connection, companion: dict, scene: dict, message: dict, found: dict, odds: tuple[float, float],
         timestamp: str) -> dict:
    item, person = found['item'], found['person']
    stored = {key: value for key, value in (person or {}).items() if key not in ('who', 'told')}
    row = {'id': identifier(), 'companion_id': companion['id'], 'message_id': message['id'],
           'scene_key': scene['key'], 'outing_id': scene['outing_id'], 'trip_id': scene['trip_id'],
           'moment_id': item['id'], 'family': item['family'], 'tone': item['tone'], 'text': found['text'],
           'told': found['told'], 'person': encode(stored) if person else None, 'chance': round(odds[0], 3),
           'odds': round(odds[0] * odds[1], 4), 'created_at': timestamp}
    connection.execute(
        f"INSERT INTO outing_moments ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()))
    return view({**row, 'removed_at': None})


def note(connection, message: dict, companion: dict, now: datetime) -> dict | None:
    """The user's message was saved: while they are together in person, the world may drop a moment in after it.
    Returns the moment, or None."""
    found = level(connection)
    if not ACTIVE or not found:
        return None
    scene = scene_of(connection, companion, now)
    likely = chance_now(connection, companion, scene, now, found) if scene else 0.0
    draws = chance.Draws(f"out-moment:{(scene or {}).get('key')}:{message['id']}")
    if not likely or draws.die(1000, 'moment', 'happens') > likely * 1000:
        return None
    drawn = draw(connection, companion, scene, facts(connection, companion, scene, now), now, draws)
    return save(connection, companion, scene, message, drawn, (likely, drawn['share']), stamp(now)) if drawn else None


# --- Reading -----------------------------------------------------------------------------------------------------

def shown(row: dict, timezone: str, odds: bool) -> dict:
    """A moment as Today lists it: what happened and when, on the same clock as the plan it belongs to (the companion's),
    with its odds when Hidden values > odds is on."""
    local = parse(row['created_at']).astimezone(zone(timezone))
    item = {'id': row['id'], 'text': row['text'], 'tone': row['tone'], 'at': row['created_at'], 'time': f'{local:%H:%M}'}
    return {**item, 'chance': row['chance'], 'odds': row['odds']} if odds else item


# --- In chat -----------------------------------------------------------------------------------------------------
# The wording that passed its A/B (2026-11-25, /mnt/project-files/companion-v16-ab/moments/report.md, arm L and H2):
# in brackets after the user's words, the last thing read; afterwards the bare line stays with the message it followed.
# Never as an italic line in the companion's own turn: they then write stage directions of their own.

NOW = ("[Just then, where the two of you are: {moment} The user saw it too, and it is nobody's doing. React to it "
       'once in your reply, in your own way, and still answer them. Nothing else happens: do not add what comes '
       'next.]')
KEPT = '[Just then, where the two of you are: {moment}]'


def shown_with(connection, timeline_id: str) -> dict[str, dict]:
    """The moments the chat shows on this timeline, by the id of the user's message each one followed."""
    return {row['shown_id']: row for row in dealt(connection, timeline_id, removed=False)}


def woven(connection, timeline_id: str, conversation: list[dict]) -> list[dict]:
    """The turns of a reply's context with each moment after the user's words it followed. The one after the message
    being answered is new and says how to take it; an earlier one is only kept, as something that happened."""
    found = shown_with(connection, timeline_id) if any(row['role'] == 'user' for row in conversation) else {}
    if not found:
        return conversation
    last = conversation[-1]['id']
    result = []
    for row in conversation:
        moment = found.get(row['id']) if row['role'] == 'user' else None
        line = (NOW if row['id'] == last else KEPT).format(moment=moment['told']) if moment else ''
        result.append({**row, 'text': f"{row['text']}\n\n{line}"} if line else row)
    return result


def decorate(connection, timeline_id: str, messages: list[dict]) -> list[dict]:
    """Message views with the moment that followed each of the user's messages (`moment`: {id, text}), for the chat's
    scene line."""
    if not any(message['role'] == 'user' for message in messages):
        return messages
    found = shown_with(connection, timeline_id)
    return [{**message, 'moment': {'id': found[message['id']]['id'], 'text': found[message['id']]['text']}}
            if message['id'] in found and message['role'] == 'user' else message for message in messages]


def remove(connection, timeline_id: str, moment_id: str, timestamp: str) -> dict | None:
    """The user takes a moment out of the chat (it was wrong for the scene). It no longer shows and is no longer told,
    on every timeline that has the message; it still counts for the pacing, so another does not follow at once."""
    row = next((item for item in dealt(connection, timeline_id) if item['id'] == moment_id), None)
    if row and not row['removed_at']:
        connection.execute('UPDATE outing_moments SET removed_at=? WHERE id=?', (timestamp, moment_id))
    return row


def restore(connection, timeline_id: str, moment_id: str) -> dict | None:
    """Undo of `remove`: the moment is back in the chat as it was, and told again."""
    row = next((item for item in dealt(connection, timeline_id) if item['id'] == moment_id), None)
    if row and row['removed_at']:
        connection.execute('UPDATE outing_moments SET removed_at=NULL WHERE id=?', (moment_id,))
    return row


def for_outing(connection, companion: dict, outing_id: str, odds: bool = False) -> list[dict]:
    """The moments of one outing, oldest first, for Today: the chat's on the companion's timeline and those of the
    plan played as a Story scene."""
    from companion.life import moment_marks
    timezone = companion['version']['timezone']
    return [shown(row, timezone, odds) for row in moment_marks.of_outing(connection, companion, outing_id)]
