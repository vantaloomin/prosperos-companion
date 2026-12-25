"""Asking the companion to come and join the user out in town, now or when they are done with work (Dove, 2026-12-23:
"I can invite to my place 'now' but I can't invite Sett to join me 'now/when you're finished work' somewhere else").

companion/life/together.py reads visits to a home and companion/life/outings.py plans for a day. This is the third
case: the user is already out somewhere and wants them there. Rules only:

- Where the user is (`spot`): where their Story is while its last line is fresh, in the companion's city, or the place
  they name ("I'm at Lupa, come join me").
- "Come here", "join me", "meet me at the shrine when you finish work" book a meet-up there (`meet-up`, an outing like
  any other): from now, from the end of their shift, or at the time said. Busy, asleep or away, the reply says why not.
- The companion's own words count too ("ok, I'm here in 15"), read by companion/life/coming_over.py, which asks here
  where they mean (`place_meant`).

While it is under way they are in the Story's scene there (companion/story_plans.py), speak for themself and remember
it. The story's time runs ahead of the clock: with the user writing on at that place, someone minutes away walks in on
the next line (`arrive`) rather than being told by the narrator until the clock catches up.
"""
import re
from datetime import datetime, timedelta

from companion.clock import parse, zone
from companion.database import encode, many, optional

ACTIVITY = 'meet-up'
FRESH = timedelta(hours=3)  # How long after the story's last line the user is still where it is.
SOON = timedelta(minutes=45)  # This close to a meet-up, the companion is there on the story's next line.
YOURS = 'yours'

HERE = r"(?:(?:over |down |up |out |on over )?here\b(?! (?:often|a lot)\b)|(?:out |over |and |to )?(?:join|meet|find|see) me\b)"
GO = r"(?:come|get|drop by|swing by|stop by|pop by|pass by|head|walk|run|drive|hurry)"
# "Come here", "come join me", "can you be here", "meet me at the shrine", "wanna come?".
JOIN = re.compile(rf"\b(?:{GO} {HERE}|get (?:\w+ ){{0,3}}here\b|(?<!ll )(?<!will )be here\b|join (?:me|us)\b(?! for\b)|meet (?:up with )?me\b|"
                  r"keep me company\b|come (?:to|by|down to|over to|out to) (?:the|this|where i)\b|"
                  r"(?:wanna|want to|could you|can you|care to) come\b(?=\s*(?:$|[?.!,]|(?:when|after|once|now|too|with|tonight|later)\b)))",
                  re.IGNORECASE)
AT = re.compile(r"\b(?:i'?m|i am|we'?re|me) (?:\w+ ){0,3}(?:at|in|by|near|outside)\b|\b(?:meet|join|find|see) me (?:\w+ )?(?:at|in|by|near|outside)\b|"
                r"\b(?:come|get|drop by|swing by|stop by|pop by|pass by|head|walk|over|down|out) (?:to |at )?(?:the |this )?", re.IGNORECASE)
MY_HOME = re.compile(r"\b(?:my (?:place|home|house|flat|apartment|door|couch|sofa|bed|street)|(?:to|at) mine|i'?m (?:at )?home|"
                     r"come home)\b", re.IGNORECASE)
THEIR_WORDS_HOME = re.compile(r"\byour (?:place|house|home|flat|apartment|door|doorstep|gate|farm|street|road|couch|bed)\b|"
                              r"\byours\b|\bcoming home\b", re.IGNORECASE)
HABIT = re.compile(r"\b(?:often|always|usually|ever|every|sometimes|used to|would have)\b", re.IGNORECASE)


# --- Where the user is ----------------------------------------------------------------------------------------------

def spot(connection, companion: dict, now: datetime) -> dict | str | None:
    """Where the user is right now, by their Story: a place in the companion's city (the city's own data for it),
    `YOURS` at home, or None: nothing has happened in the Story for a while, or it is somewhere nobody can be asked to."""
    from companion import story
    from companion.life import outings
    latest = optional(connection, "SELECT created_at FROM story_messages WHERE status='complete' ORDER BY seq DESC LIMIT 1")
    if not latest or not timedelta(0) <= now - parse(latest['created_at']) <= FRESH:
        return None
    city_id, place = story.place_now(connection)
    if place['id'] == story.HOME:
        return YOURS
    data = outings.city_data(connection, companion['version']['definition'])
    if not data or data['id'] != city_id:
        return None
    return next((item for item in data['places'] if item['id'] == place['id']), None)


def named(connection, companion: dict, sentence: str) -> dict | None:
    """The place in their city the user says they are at, or asks them to come to."""
    from companion.life import outings
    if not AT.search(sentence):
        return None
    return outings.named_place(sentence, outings.city_data(connection, companion['version']['definition']))


# --- What was said --------------------------------------------------------------------------------------------------

def asking(text: str) -> str | None:
    """The sentence of a user message that asks them to come to where the user is, else None."""
    from companion.life import coming_over, own_plans, together
    for sentence in coming_over.SENTENCES.split(together.PLEADING.sub('can you', coming_over.plain(text))):
        found = JOIN.search(sentence)
        if found and not (own_plans.PAST.search(sentence) or own_plans.NEGATED.search(sentence) or HABIT.search(sentence)
                          or MY_HOME.search(sentence) or not together.asks_them(sentence, found.start())):
            return sentence
    return None


def place_asked(connection, companion: dict, text: str, now: datetime) -> dict | None:
    """The place in town a user message asks them to come to, or None: it asks nothing, or it is about a home."""
    from companion.life import coming_over
    if asking(text) is None or MY_HOME.search(coming_over.plain(text)):
        return None
    if place := named(connection, companion, coming_over.plain(text)):
        return place
    here = spot(connection, companion, now)
    return here if isinstance(here, dict) else None


def place_meant(connection, companion: dict, sentence: str, asked: list[dict], now: datetime) -> dict | None:
    """Where in town the companion's "on my way" goes: where the user's last invitation asked them to, or with none,
    where the user is. None is the user's home."""
    from companion.life import coming_over
    if THEIR_WORDS_HOME.search(sentence):
        return None
    for row in asked:  # Newest first.
        if place := place_asked(connection, companion, row['text'], parse(row['created_at'])):
            return place
        if coming_over.invites(row['text']):
            return None
    here = spot(connection, companion, now)
    return here if isinstance(here, dict) else None


# --- Settling it ------------------------------------------------------------------------------------------------

def free_to(connection, companion: dict, now: datetime) -> bool:
    """Whether they can be asked along at all: in the user's city, and not with them already."""
    from companion.life import long_distance, together
    return not (long_distance.far(connection, companion) or together.in_person(connection, companion, now))


def note(connection, message: dict, companion: dict, timestamp: str) -> bool:
    """A user message that asks them to come to where the user is: settled before the reply is written. False when it
    is not one, or names a day or a time of its own, which is a plan (companion/life/outings.py)."""
    from companion.life import coming_over, outings, rough_patches, together
    now = parse(message['created_at'])
    text = message['text']
    if not together.ACTIVE or message['role'] != 'user' or not asking(text) or not free_to(connection, companion, now):
        return False
    place = place_asked(connection, companion, text, now)
    local = now.astimezone(zone(companion['version']['timezone']))
    if place is None or outings.day_in(text, local.date(), {}) not in (None, local.date()) or \
            together.SOMEDAY.search(text) and not coming_over.AFTER.search(text):
        return False
    after = coming_over.after_work_asked(connection, companion, text, now)
    start = after or start_asked(text, local)
    if start is None:
        return False
    if optional(connection, 'SELECT id FROM together_asks WHERE message_id=?', (message['id'],)) or \
            rough_patches.turned_down(connection, companion, message, 'out', now):
        return True
    reason = too_late(companion, after) if after else together.why_not(connection, companion, start)
    if reason:
        return together.record(connection, companion, message, 'join', {**reason, 'place': place['name']}, timestamp)
    book(connection, companion, message, place, start, timestamp)
    return True


def start_asked(text: str, local: datetime) -> datetime | None:
    """Now, in a while ("in twenty minutes") or at a time today; None for this evening with no time, which is a plan."""
    from companion.life import coming_over, own_plans, together
    if span := coming_over.delay(text):
        return local + span
    at = own_plans.clock(text)[0]
    if at:
        start = coming_over.at_clock(local.date(), at, local.tzinfo)
        return start if start > local else None
    if together.EVENING.search(text) and not together.RIGHT_NOW.search(text) and \
            local.strftime('%H:%M') < together.EVENING_FROM:
        return None
    return local


def too_late(companion: dict, start: datetime) -> dict | None:
    from companion.life import together
    local = start.astimezone(zone(companion['version']['timezone']))
    end = together.visit_end(companion['version']['definition'], local, together.VISIT_HOURS)
    return {'why': 'late'} if together.too_short(local, end) else None


def book(connection, companion: dict, message: dict, place: dict, start: datetime, timestamp: str) -> dict:
    """The meet-up, from `start`. A shift still going then is one they left for it (companion/life/coming_over.py)."""
    from companion.life import coming_over, outings, together
    data = outings.city_data(connection, companion['version']['definition'])
    local, end, left = coming_over.hours(connection, companion, start)
    view = {**outings.place_view(place, data), **({'left_work': True} if left else {})}
    outing = together.insert(connection, companion, message['id'], ACTIVITY, view, local.date(), outings.hhmm(local),
                             outings.hhmm(end), None, timestamp)
    connection.execute('UPDATE outings SET named=1 WHERE id=?', (outing['id'],))
    return outings.get(connection, outing['id'])


# --- In the Story -------------------------------------------------------------------------------------------------

def arrive(connection, city_id: str, place_id: str, now: datetime) -> None:
    """The user writes on in the Story at the place someone is on their way to: they are there now."""
    from companion.characters import by_id
    from companion.life import coming_over, outings
    since = (now - timedelta(days=1)).date().isoformat()
    for row in many(connection, "SELECT DISTINCT companion_id FROM outings WHERE activity=? AND status='planned' AND "
                    'local_date>=?', (ACTIVITY, since)):
        companion = by_id(connection, row['companion_id'])
        for outing in outings.in_force(connection, companion['active_timeline_id'], since) if companion else ():
            start = outings.window(outing, companion['version']['timezone'])[0]
            if outing['activity'] != ACTIVITY or outing['place']['id'] != place_id or \
                    outing['place'].get('city_id') != city_id or not now < start <= now + SOON:
                continue
            local, _end, left = coming_over.hours(connection, companion, now)
            place = {**outing['place'], **({'left_work': True} if left else {})}
            connection.execute('UPDATE outings SET early_from=COALESCE(early_from, at_time), local_date=?, at_time=?, '
                               'place=? WHERE id=?', (local.date().isoformat(), outings.hhmm(local), encode(place),
                                                      outing['id']))


def invite(connection, companion: dict, now: datetime) -> dict | None:
    """What an invitation to where the user's Story is would be, for the map and the Story: {place, home, working},
    or None: they are together or there already, asleep, live too far away, or nobody can be asked there. Working, it asks
    for after their shift."""
    from companion import story, story_cast
    from companion.life import coming_over, outings, waking
    if waking.sound_asleep(connection, companion, now):
        return None
    city_id, place = story.place_now(connection)
    home = place['id'] == story.HOME
    data = outings.city_data(connection, companion['version']['definition'])
    in_town = bool(data) and data['id'] == city_id and any(item['id'] == place['id'] for item in data['places'])
    if not (coming_over.can_visit(connection, companion, now) if home else in_town and free_to(connection, companion, now)):
        return None
    theirs = story_cast.placed_now(connection, companion, data, now)[0]
    if theirs and theirs[0]['id'] == place['id']:
        return None
    return {'place': place['name'], 'home': home, 'working': coming_over.at_work(connection, companion, now)}
