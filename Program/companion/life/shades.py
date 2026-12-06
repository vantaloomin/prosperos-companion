"""The quieter shades of a day (Hit List #92, Deeper moods): lonely, proud, nervous, content and wistful.

Five feelings beside the eight a companion already had (companion/moods.py), each with a cause read from what the app
keeps on record, by rules, never a model. They are moods of their own day (`moods.day_moods`): mild, there when
nothing stronger is going on, and gone when the cause is.

- nervous, before something: an exam, the yearly review at work, the user meeting their people. A little the day
  before, more on the day.
- proud, after something went well: a milestone in a pastime. A promotion leaves them proud for a night or two
  (companion/life/lingering.py), and anything else that should (reaching a stage of what they are working toward)
  saves the mood itself with `moods.save(..., 'proud', ...)`.
- wistful, on an anniversary: the day someone in their circle died, the day they started their job, a round
  birthday of their own.
- lonely, after a quiet stretch: days with nobody but the people at work, no friend seen and no time out with the
  user. It reads their own days, never how long the user has been away.
- content, in the evening of a day that went to plan, with something of their own in it and nothing wrong. It shows
  in Hidden values and is never sent to the chat: it reads the same as no mood at all (the 1.6 wording test).

Only with Their moods on true to life or deeply felt (Settings > Realism > In chat); light stays as before 1.6.
"""
from datetime import date, timedelta

from companion import moods as feelings
from companion.clock import zone
from companion.database import decode, many, optional
from companion.life import body, loss, occasions, position, storylines, work

ACTIVE = True
# Days with nobody but work in them before it tells: (true to life, deeply felt).
QUIET_DAYS = (5, 4)
EVENING = 18
# What makes a day their own, for content.
OWN_TIME = ('leisure', 'social')
UNWELL = {'sick', *body.LOW}


def moods(connection, companion: dict, now, chosen: int) -> list[dict]:
    """The shades today's record gives, in the order they win a tie: (feeling, intensity, reason) as mood rows."""
    if not ACTIVE or not feelings.lingers(chosen) or not companion.get('active_timeline_id'):
        return []
    today, name = storylines.local_today(companion, now), feelings.first_of(companion)
    deep = chosen >= feelings.DEEPLY_FELT
    found = [*nervous(connection, companion, today, name), *proud(connection, companion, today),
             *wistful(connection, companion, today, name), *lonely(connection, companion, today, deep),
             *content(connection, companion, now, today)]
    key = f"companion:{companion['id']}"
    return [{'holder': key, 'feeling': feeling, 'intensity': intensity, 'target': None, 'reason': reason,
             'furious_replies': 0, 'since': None} for feeling, intensity, reason in found]


def when(day: str, today: date) -> tuple[int, str]:
    """(how strong, 'today' or 'tomorrow') for something on `day`."""
    return (2, 'today') if day == today.isoformat() else (1, 'tomorrow')


# Nervous -----------------------------------------------------------------------------------------------------

def nervous(connection, companion: dict, today: date, name: str) -> list[tuple]:
    days = (today.isoformat(), (today + timedelta(days=1)).isoformat())
    return [*exams(connection, companion, days, today, name), *review(connection, companion, days, today, name),
            *meeting(connection, companion, days, today, name)]


def exams(connection, companion: dict, days: tuple, today: date, name: str) -> list[tuple]:
    """An exam still to sit, today or tomorrow (companion/life/big_turns.py)."""
    row = optional(connection, "SELECT title, local_date FROM life_admin WHERE timeline_id=? AND kind='exam' AND "
                   "status='planned' AND local_date IN (?, ?) ORDER BY local_date LIMIT 1",
                   (companion['active_timeline_id'], *days))
    if row is None:
        return []
    strength, day = when(row['local_date'], today)
    title = row['title'].lower()
    return [('nervous', strength, f"{name} has {'an' if title[:1] in 'aeiou' else 'a'} {title} {day}")]


def review(connection, companion: dict, days: tuple, today: date, name: str) -> list[tuple]:
    """The yearly review at work, today (until it is on record) or tomorrow. Whoever runs the place sits none."""
    found = work.state(connection, companion['active_timeline_id'])
    if not found or found['status'] != 'working' or not work.works(companion['version']['definition']):
        return []
    day = next((day for day in days if day[5:] == found['review_on']), None)
    if day is None or (date.fromisoformat(day) - date.fromisoformat(found['started_on'])).days <= 300:
        return []
    if position.companion_position(connection, companion) == 'owner' or optional(
            connection, 'SELECT 1 FROM work_events WHERE timeline_id=? AND key=?',
            (companion['active_timeline_id'], f'review:{day[:4]}')):
        return []
    strength, said = when(day, today)
    return [('nervous', strength, f'{name} has the yearly review at work {said}')]


def meeting(connection, companion: dict, days: tuple, today: date, name: str) -> list[tuple]:
    """The user meets their family or friends for the first time, today or tomorrow (companion/life/their_people.py)."""
    row = optional(connection, "SELECT m.kind, o.local_date FROM people_meetups m JOIN outings o ON o.id=m.outing_id "
                   "WHERE m.timeline_id=? AND m.why='step' AND m.status='booked' AND o.status='planned' AND "
                   'o.local_date IN (?, ?) ORDER BY o.local_date LIMIT 1', (companion['active_timeline_id'], *days))
    if row is None:
        return []
    strength, day = when(row['local_date'], today)
    return [('nervous', strength, f"the user meets {name}'s {row['kind']} {day}")]


# Proud -------------------------------------------------------------------------------------------------------

def proud(connection, companion: dict, today: date) -> list[tuple]:
    """A milestone in a pastime today (companion/life/hobbies.py)."""
    row = optional(connection, "SELECT text FROM hobby_log WHERE timeline_id=? AND kind='milestone' AND local_date=? "
                   "AND text!='' ORDER BY created_at DESC LIMIT 1", (companion['active_timeline_id'], today.isoformat()))
    return [('proud', 1, row['text'].rstrip('.'))] if row else []


# Wistful -----------------------------------------------------------------------------------------------------

def years(count: int) -> str:
    return 'a year' if count == 1 else f'{count} years'


def wistful(connection, companion: dict, today: date, name: str) -> list[tuple]:
    found = [('wistful', 2, f"{item['span']} today since {name}'s {item['role']} {item['name']} died")
             for item in loss.anniversaries(connection, companion, today)]
    job = work.state(connection, companion['active_timeline_id'])
    if job and job['status'] == 'working' and work.works(companion['version']['definition']):
        started = date.fromisoformat(job['started_on'])
        if today.year > started.year and occasions.on(today, started.strftime('%m-%d')):
            found.append(('wistful', 1, f'{years(today.year - started.year)} today in this job'))
    birthday = occasions.own_birthday(companion)
    if birthday and occasions.on(today, birthday):
        turns = occasions.own_occasion(connection, companion, today, 0).get('turns')
        if turns:
            found.append(('wistful', 1, f'turning {turns} today'))
    return found


# Lonely ------------------------------------------------------------------------------------------------------

def lonely(connection, companion: dict, today: date, deep: bool) -> list[tuple]:
    """A run of days, ending today, each on record and none with a friend in it or time out with the user."""
    span = QUIET_DAYS[deep]
    first = (today - timedelta(days=span - 1)).isoformat()
    rows = many(connection, "SELECT local_date, json_extract(block, '$.kind') AS kind, "
                "json_extract(entry, '$.with.name') AS friend FROM life_agenda WHERE timeline_id=? AND "
                "subject='companion' AND status='happened' AND local_date>=? AND local_date<=?",
                (companion['active_timeline_id'], first, today.isoformat()))
    days = {row['local_date'] for row in rows}
    if len(days) < span or any(row['friend'] or row['kind'] == 'social' for row in rows):
        return []
    if optional(connection, "SELECT 1 FROM outings WHERE companion_id=? AND status='done' AND local_date>=?",
                (companion['id'], first)):
        return []
    return [('lonely', 1, 'a quiet stretch, with no time with friends in days')]


# Content -----------------------------------------------------------------------------------------------------

def content(connection, companion: dict, now, today: date) -> list[tuple]:
    """This evening, after a day that went to plan with time of their own in it and nothing wrong with them."""
    if now.astimezone(zone(companion['version']['timezone'])).hour < EVENING:
        return []
    rows = many(connection, "SELECT block FROM life_agenda WHERE timeline_id=? AND subject='companion' AND "
                "local_date=? AND status='happened'", (companion['active_timeline_id'], today.isoformat()))
    blocks = [decode(row['block']) for row in rows]
    if not any(block.get('kind') in OWN_TIME for block in blocks):
        return []
    if any(block.get('shift') or (block.get('body') or {}).get('state') in UNWELL for block in blocks):
        return []
    return [('content', 1, 'an easy day that went to plan')]
