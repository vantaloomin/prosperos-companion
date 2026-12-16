"""A text they start because of something they are into (the adult side of life, companion/world/intimacy.py).

What someone is into goes in their own prompt as private lines, and a model treats those as tastes for a moment
that is already there. One of them is a habit of its own, "Flirty texts" (flirty texts during the day about what
comes later), and a list entry never made anyone send one: in a wording test on a long-running world (2026-12-16,
604 replies) a companion with it ticked flirted in the texts they started no more than one without, whatever the
line said, and 13 times of 16 once the reason for the text asked for it. So this one is decided by rules, like a
check-in or an invitation (companion/life/openers.py):

- the adult side is on, and it is one of the things they are into (rolled, or picked on their Character page);
- the two are a couple (exclusive or further along, companion/life/steps.py) and not apart;
- they are seeing each other later today: a plan with the user is on for today and still an hour or more off;
- the reply would carry their private lines at all (companion/memory/sides.py: never beside a child's name);
- on a seeded half of such days, from a seeded minute of the day on, at a moment they could pick up their phone.

It is one more reason to text first, so everything that holds a first text back holds this one too: quiet hours,
the gap since the last message, the daily allowance, a rough patch, grief. Only the reason differs; the words are
the model's, and with no model connected nothing is sent.
"""
import random
from datetime import datetime, timedelta

from companion.clock import zone
from companion.database import many
from companion.life import outings, steps
from companion.memory import sides
from companion.world import intimacy

HABIT = 'flirty-texts'
CHANCE = 0.5
FROM_HOUR = 10  # Not before mid-morning where they live.
AHEAD = timedelta(hours=1)  # The plan is still at least this far off.
EVENING = '17:00'
RECENT = 12  # The latest messages read for whether the private lines apply.
# Plans that are someone else's day, not an evening of the two of them.
NOT_A_DATE = {'wedding', 'big-day', *outings.MEETUPS}
REASON = ('You are seeing the user {when}, and you have a free minute. You like sending them a flirty text during the '
          'day about what comes later: send one now, light and in your own voice. Do not invent events, places or '
          'people.')


def into_it(connection, companion: dict) -> bool:
    if not intimacy.turned_on(connection):
        return False
    found = intimacy.for_companion(connection, companion['id'], companion['version']['definition'])
    return bool(found and HABIT in (found.get('interests') or []))


def plan_today(connection, companion: dict, now: datetime) -> dict | None:
    """The first plan with the user that is on for later today, at least AHEAD away."""
    timezone = companion['version']['timezone']
    today = now.astimezone(zone(timezone)).date().isoformat()
    for outing in outings.in_force(connection, companion['active_timeline_id'], today):
        if outing['local_date'] != today or outing['activity'] in NOT_A_DATE or outing.get('ended_at'):
            continue
        if outings.window(outing, timezone)[0] - now >= AHEAD:
            return outing
    return None


def private_lines(connection, companion: dict) -> bool:
    """Whether a reply written now would carry their private lines (never a family reply, never beside a child)."""
    recent = many(connection, "SELECT text FROM messages WHERE timeline_id=? AND status='complete' AND active=1 "
                  'ORDER BY seq DESC LIMIT ?', (companion['active_timeline_id'], RECENT))
    if sides.children(connection, companion):
        return False
    return sides.adult_lines(connection, companion, recent, None, None, False)


def free_now(connection, companion: dict, now: datetime) -> bool:
    """From mid-morning on, whenever they could pick up their phone (a break, or not asleep, at work or out)."""
    from companion.life.openers import at_liberty
    local = now.astimezone(zone(companion['version']['timezone']))
    return local.hour >= FROM_HOUR and at_liberty(connection, companion, now)


def minute(companion: dict, outing: dict, key: str) -> datetime | None:
    """From when on it may go out on the day of this plan: a seeded minute between mid-morning and the last moment,
    AHEAD before the plan. None on the seeded days it does not."""
    timezone = companion['version']['timezone']
    rng = random.Random(f"{companion['id']}:{key}")
    start = outings.window(outing, timezone)[0]
    first = start.astimezone(zone(timezone)).replace(hour=FROM_HOUR, minute=0, second=0, microsecond=0)
    at = first + max(start - AHEAD - first, timedelta()) * rng.random() * 0.8
    return at if rng.random() < CHANCE else None


def due(connection, companion: dict, now: datetime) -> list:
    """The first-text trigger, or nothing (see the module notes)."""
    from companion.life.openers import Trigger
    if not into_it(connection, companion) or not free_now(connection, companion, now):
        return []
    if steps.apart(connection, companion) or not steps.exclusive(connection, companion, now):
        return []
    outing = plan_today(connection, companion, now)
    if outing is None or not private_lines(connection, companion):
        return []
    key = f"flirty-text:{outing['local_date']}"
    at = minute(companion, outing, key)
    if at is None or now < at:
        return []
    when = 'tonight' if outing['at_time'] >= EVENING else 'later today'
    return [Trigger(key, 'check_in', REASON.format(when=when), None, (outing['id'],))]
