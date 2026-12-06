"""The background mood (Hit List #92, Deeper moods): under the mood of the moment sits a slower one with a cause.

The mood of the moment (companion/moods.py) comes and goes in hours. This one lasts days and always has a reason the
app can name, read by rules from what their life already holds, never a model:

- a cold that has hung on (companion/life/body.py);
- a slammed week at work or of classes (companion/life/work.py);
- late nights or hard days catching up with them (the body's tired, hungover and worn out days);
- money tight with payday still days off (companion/life/money.py);
- a run of grey days (the day's weather on their agenda, companion/world/skies.py);
- or a good stretch: payday just came, a sunny spell, an easy week.

The first that holds is the one they carry, low ones before good ones, so there is one background mood at a time.
Nothing is stored: it is worked out from the last days each time, so a fork or a day set back agrees with itself.

Only with Their moods on true to life or deeply felt (Settings > Realism > In chat); on deeply felt it sets in a day
sooner. Hidden values > Show how they're feeling shows it on Today with its cause, and their own chat gets it as a
line under the mood of the moment (moods.chat_lines, with how it leans from `LEANS`): a true reason to give when the
user asks how they are, not a promise that it colors every reply. It is a hidden value like the mood itself: the app
decides it and nothing asks the user.
"""
from datetime import date, timedelta

from companion import moods as feelings
from companion.database import many
from companion.life import money, storylines, work

ACTIVE = True
DAYS = 8  # How far back a run of weather is counted.
GREY = {'rain', 'storm', 'overcast', 'fog'}
WET = {'rain', 'storm'}
RUN_DOWN = {'tired', 'hungover', 'worn out'}
LATE = {'tired', 'hungover'}
# A sunny spell lifts only in weather to be out in (°F).
MILD = (55, 88)
# How many grey days running weigh on someone, and clear ones lift, as (true to life, deeply felt): after a week or
# so it is just the weather, and a city that is always grey or always sunny has its people used to it.
GREY_RUN = ((4, 7), (3, 8))
CLEAR_RUN = ((3, 6), (2, 7))
PAY_CYCLE = 14  # A good stretch after payday only for pay that comes every two weeks: weekly pay is no event.
# (how they have been, 'low' or 'good') by cause.
KINDS = {'cold': ('drained', 'low'), 'slammed': ('worn down', 'low'), 'run_down': ('run down', 'low'),
         'money': ('low and tight on money', 'low'), 'grey': ('a bit flat', 'low'),
         'payday': ('in a good stretch', 'good'), 'sunny': ('in a good stretch', 'good'),
         'slow': ('in a good stretch', 'good')}
# How each leans, for their chat (moods.chat_lines): the first, second and last passed the 1.6 wording test.
LEANS = {'worn down': 'a little less energy and patience than usual',
         'low and tight on money': 'a little flatter and more careful than usual',
         'drained': 'a little less energy than usual', 'run down': 'a little slower and less patient than usual',
         'a bit flat': 'a little flatter and quieter than usual',
         'in a good stretch': 'a little more ease and patience than usual'}
COUNT = ('no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight')


def current(connection, companion: dict, now) -> dict | None:
    """Their background mood right now: {key, label, tone, cause, lean, strength}, or None for none."""
    chosen = feelings.level(connection)
    if not ACTIVE or not feelings.lingers(chosen) or not companion.get('active_timeline_id'):
        return None
    today = storylines.local_today(companion, now)
    days, deep = recent(connection, companion['active_timeline_id'], today), chosen >= feelings.DEEPLY_FELT
    for key, rule in RULES:
        if cause := rule(connection, companion, today, days, deep):
            label, tone = KINDS[key]
            return {'key': key, 'label': label, 'tone': tone, 'cause': cause, 'lean': LEANS[label],
                    'strength': 2 if deep else 1}
    return None


def recent(connection, timeline_id: str, today: date) -> list[dict]:
    """Their last DAYS days, today first: {'body': how they were physically, 'sky', 'rain', 'high'}, as their
    agenda recorded each day."""
    first = today - timedelta(days=DAYS - 1)
    rows = many(connection, "SELECT local_date, json_extract(block, '$.body.state') AS body, "
                "json_extract(block, '$.weather.sky') AS sky, json_extract(block, '$.weather.rain') AS rain, "
                "json_extract(block, '$.weather.high_f') AS high FROM life_agenda WHERE timeline_id=? AND "
                "subject='companion' AND local_date>=? AND local_date<=? ORDER BY starts_at",
                (timeline_id, first.isoformat(), today.isoformat()))
    found = {}
    for row in rows:
        day = found.setdefault(row['local_date'], {'body': None, 'sky': None, 'rain': False, 'high': None})
        for name in ('body', 'sky', 'high'):
            day[name] = day[name] if day[name] is not None else row[name]
        day['rain'] = day['rain'] or bool(row['rain'])
    empty = {'body': None, 'sky': None, 'rain': False, 'high': None}
    return [found.get((today - timedelta(days=offset)).isoformat(), empty) for offset in range(DAYS)]


def run(days: list[dict], holds) -> int:
    """How many days running, ending today, `holds` is true."""
    count = 0
    for day in days:
        if not holds(day):
            break
        count += 1
    return count


def cold(connection, companion, today, days, deep) -> str | None:
    """Sick today and yesterday; on deeply felt, the day after it lifts as well."""
    if days[0]['body'] == 'sick' and days[1]['body'] == 'sick':
        return 'a cold that has hung on'
    if deep and days[0]['body'] != 'sick' and days[1]['body'] == 'sick' and days[2]['body'] == 'sick':
        return 'still getting over a cold'
    return None


def slammed(connection, companion, today, days, deep) -> str | None:
    """A slammed week, from its Wednesday on (Tuesday on deeply felt)."""
    if week(connection, companion, today, deep) != 'slammed':
        return None
    return 'a slammed week of classes' if studying(connection, companion) else 'a slammed week at work'


def week(connection, companion, today: date, deep: bool) -> str | None:
    """How this week is going at work ('slammed', 'normal', 'slow') once it is far enough in to tell on them: from
    its Wednesday, or its Tuesday on deeply felt. None before that and for someone without a job."""
    if today.weekday() < (1 if deep else 2) or not work.works(companion['version']['definition']):
        return None
    return work.week_of(connection, companion, today)


def studying(connection, companion) -> bool:
    found = work.state(connection, companion['active_timeline_id'])
    return bool(found) and found['kind'] == work.STUDY


def run_down(connection, companion, today, days, deep) -> str | None:
    """Two tired, hungover or worn out days in the last three (four on deeply felt)."""
    states = [day['body'] for day in days[:4 if deep else 3] if day['body'] in RUN_DOWN]
    if len(states) < 2:
        return None
    return 'late nights catching up' if any(state in LATE for state in states) else 'a run of hard days'


def tight(connection, companion, day: date) -> dict | None:
    """The budget on a day when money is tight, else None."""
    definition = companion['version']['definition']
    home = money.household(connection, companion['active_timeline_id'], definition, day)
    view = money.snapshot(definition, day.isoformat(), home)
    return view if view['available'] and view['tight'] else None


def short(connection, companion, today, days, deep) -> str | None:
    """Money tight for a few days in one pay period, with payday still days off."""
    view = tight(connection, companion, today)
    if not view:
        return None
    left = (date.fromisoformat(view['payday']['next']) - today).days
    earlier = today - timedelta(days=1 if deep else 2)
    if left < (2 if deep else 3) or earlier.isoformat() < view['payday']['last'] or not tight(connection, companion, earlier):
        return None
    if view.get('between_jobs'):
        return 'between jobs, and money is tight'
    return f'money is tight, and payday is {COUNT[left] if left < len(COUNT) else left} days off'


def grey(connection, companion, today, days, deep) -> str | None:
    """A run of grey days, long enough to weigh and not so long it is just the weather."""
    fewest, most = GREY_RUN[deep]
    count = run(days, lambda day: day['sky'] in GREY or (day['sky'] is None and day['rain']))
    if not fewest <= count <= most:
        return None
    wet = all(day['sky'] in WET or day['rain'] for day in days[:count])
    return f"{COUNT[count]} days of {'rain' if wet else 'grey skies'} in a row"


def payday(connection, companion, today, days, deep) -> str | None:
    """The day pay came and the day after (two days after on deeply felt), with money to spend and no surprise bill."""
    definition = companion['version']['definition']
    home = money.household(connection, companion['active_timeline_id'], definition, today)
    view = money.snapshot(definition, today.isoformat(), home)
    if not view['available'] or view['payday']['cycle_days'] < PAY_CYCLE or view.get('between_jobs'):
        return None
    since = (today - date.fromisoformat(view['payday']['last'])).days
    return 'payday just came' if since <= (2 if deep else 1) and view['flush'] and not view['surprise'] else None


def sunny(connection, companion, today, days, deep) -> str | None:
    """A run of clear days in weather to be out in."""
    fewest, most = CLEAR_RUN[deep]
    count = run(days, lambda day: day['sky'] == 'clear')
    high = days[0]['high']
    if not fewest <= count <= most or high is None or not MILD[0] <= high <= MILD[1]:
        return None
    return f'a sunny spell, {COUNT[count]} clear days in a row'


def slow(connection, companion, today, days, deep) -> str | None:
    """An easy week, from its Wednesday on (Tuesday on deeply felt)."""
    if week(connection, companion, today, deep) != 'slow':
        return None
    return 'a light week of classes' if studying(connection, companion) else 'an easy week at work'


# Low ones first: a cold or a slammed week is what they carry even when the sun is out.
RULES = (('cold', cold), ('slammed', slammed), ('run_down', run_down), ('money', short), ('grey', grey),
         ('payday', payday), ('sunny', sunny), ('slow', slow))


def view(connection, companion: dict, now) -> dict | None:
    """For Today, with Hidden values > Show how they're feeling: how they have been underneath, and why."""
    found = current(connection, companion, now)
    return found and {'key': found['key'], 'label': found['label'], 'tone': found['tone'], 'reason': found['cause']}
