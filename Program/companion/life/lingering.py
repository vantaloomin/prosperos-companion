"""Big things linger (Hit List #92, Deeper moods): the mood a big event leaves carries over a night or two.

An everyday mood clears overnight (companion/moods.py). Something big does not: losing a job, a promotion, a breakup,
a split with someone they were seeing, a hard turn in a dramatic storyline. Each is read from what the app already
keeps on record, by rules, never a model: the day it happened and how strong it starts. It holds that day, then
drops a step each morning (`moods.eased`; on deeply felt the first morning leaves it as it was), so it is gone after
a night or two. Grief and losing a pet keep their own, longer rules (companion/life/loss.py, pets.py).

Only with Their moods on true to life or deeply felt (Settings > Realism > In chat). The moods a secret coming out
leaves linger too, kept on the mood itself (`moods.found_out`).
"""
from datetime import date, timedelta

from companion import moods as feelings
from companion.clock import parse, zone
from companion.database import many
from companion.life import storylines

# The strongest start is 3 and deeply felt holds it a morning longer, so nothing reaches back further than this.
NIGHTS = 3
# Work life (companion/life/work.py `work_events`): how each leaves them, as (feeling, how strong it starts).
WORK = {'laid-off': ('sad', 3), 'promotion': ('happy', 2)}
# A beat of a dramatic or soap opera storyline that went well or badly (companion/life/storylines.py LEVELS).
BIG_STORIES = ('dramatic', 'soap opera')
STORY = {'bad': ('sad', 2), 'good': ('happy', 1)}
STORY_SPAN = 120  # Days back a storyline may have begun and still have had a beat this week.
SECRET_STORIES = ('secret_couple', 'family_secret')  # As today's own mood leaves them out (moods.day_moods).
BREAKUP = {'romance': ('sad', 3, 'the breakup'), 'friendship': ('sad', 2, 'the falling-out')}
SPLIT = ('sad', 2)


def moods(connection, companion: dict, now, chosen: int) -> list[dict]:
    """The moods big events of the last few days still leave, each a step lighter per morning since."""
    if not feelings.lingers(chosen) or not companion.get('active_timeline_id'):
        return []
    today = storylines.local_today(companion, now)
    key, found = f"companion:{companion['id']}", []
    for on, (feeling, start), reason in events(connection, companion, now, today):
        intensity = start - feelings.eased((today - on).days, chosen)
        if intensity > 0:
            found.append({'holder': key, 'feeling': feeling, 'intensity': intensity, 'target': None, 'reason': reason,
                          'furious_replies': 0, 'since': on.isoformat()})
    return found


def events(connection, companion: dict, now, today: date) -> list[tuple[date, tuple[str, int], str]]:
    """(day, (feeling, how strong it starts), reason) for each big thing since `NIGHTS` days ago."""
    first, since = today - timedelta(days=NIGHTS), feelings.first_of(companion)
    found = [*work(connection, companion, first, today, since), *stories(connection, companion, now, first, today),
             *breakups(connection, companion, first, today), *splits(connection, companion, first, today, since)]
    return [item for item in found if first <= item[0] <= today]


def work(connection, companion: dict, first: date, today: date, name: str) -> list:
    """Laid off, or promoted."""
    rows = many(connection, 'SELECT kind, local_date, text FROM work_events WHERE timeline_id=? AND local_date>=? '
                'AND local_date<=?', (companion['active_timeline_id'], first.isoformat(), today.isoformat()))
    return [(date.fromisoformat(row['local_date']), WORK[row['kind']], f"{name} was {row['text']}")
            for row in rows if row['kind'] in WORK]


def stories(connection, companion: dict, now, first: date, today: date) -> list:
    """A beat that went well or badly in a dramatic storyline, from yesterday back: today's is their mood of the
    day already (moods.day_moods)."""
    found, began = [], (today - timedelta(days=STORY_SPAN)).isoformat()
    for item in storylines.visible(connection, companion, now, include_ended=True, with_you=False, started_from=began):
        if item['level'] not in BIG_STORIES or item['story'] in SECRET_STORIES:
            continue
        for beat in item['beats']:
            if beat['tone'] in STORY and first.isoformat() <= beat['on'] < today.isoformat():
                found.append((date.fromisoformat(beat['on']), STORY[beat['tone']], beat['text'].rstrip('.')))
    return found


def breakups(connection, companion: dict, first: date, today: date) -> list:
    """The two of them broke up, or fell out for good (companion/life/breakups.py), and have not got back together."""
    timezone = zone(companion['version']['timezone'])
    rows = many(connection, 'SELECT ladder, ended_at FROM breakups WHERE timeline_id=? AND companion_id=? AND '
                'ended_at IS NOT NULL AND (together_at IS NULL OR together_at<ended_at)',
                (companion['active_timeline_id'], companion['id']))
    found = []
    for row in rows:
        feeling, start, reason = BREAKUP.get(row['ladder'], BREAKUP['friendship'])
        found.append((parse(row['ended_at']).astimezone(timezone).date(), (feeling, start), reason))
    return found


def splits(connection, companion: dict, first: date, today: date, name: str) -> list:
    """They and someone they were seeing split up (companion/life/love_life.py). One kept secret is left out, as
    its reason would show on Today."""
    rows = many(connection, "SELECT name, ended_on FROM love_partners WHERE timeline_id=? AND companion_id=? AND "
                "ended_how='split' AND secret=0 AND ended_on>=? AND ended_on<=?",
                (companion['active_timeline_id'], companion['id'], first.isoformat(), today.isoformat()))
    return [(date.fromisoformat(row['ended_on']), SPLIT, f"{name} and {(row['name'].split() or [row['name']])[0]} "
             'split up') for row in rows]
