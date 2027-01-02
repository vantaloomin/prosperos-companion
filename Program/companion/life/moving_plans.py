"""Move a plan with the user to another day or time when they say so in chat.

"Can we do Friday instead?", "not tomorrow but Friday", "let's push it to Saturday at 8": the outing they already have
(companion/life/outings.py) moves before the reply is written, so the reply, Today and the companion's week all name
the new day. Until 1.7.4 nothing moved a booked plan: the companion said yes each time, Today kept the old day, and
the next reply went back to it (tester, 2026-12-29).

Rules only. A move needs a plan still to come, words that move it, and a day (or a time) that is not the one it has.
The day asked for is taken when the companion is free then and else the nearest free one, like a new plan; the reply
says which. "Can we make it lunch?" moves it too (companion/life/plan_meals.py). Three ways in: the user asks, the user says yes to the companion's own "Friday instead?", or the companion
confirms a day the user just named ("Friday it is."), whatever words the user had for it.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from companion.clock import parse, zone
from companion.database import encode, many, optional
from companion.life import outings, own_plans, plan_meals
from companion.memory import dates
from companion.memory.extraction import SENTENCE

FIXED = (*outings.LONG_DAYS, 'visit-work')  # A wedding or a big day keeps its day; dropping by at work is there and then.
VISITS = {'visit-in': ('visit-in', 'dinner-in'), 'visit-yours': ('visit-yours', 'dinner-yours'),
          'dinner-yours': ('dinner-yours', 'visit-yours')}
LIKE = {'dinner': ('dinner', 'dinner-in', 'dinner-yours', 'meet-family'), 'drinks': ('drinks', 'meet-friends')}

VERB = (r'(?:mov(?:e|ed|ing)|chang(?:e|ed|ing)|switch(?:ed|ing)?|shift(?:ed|ing)?|push(?:ed|ing)?|postpon(?:e|ed|ing)|'
        r'reschedul(?:e|ed|ing)|bump(?:ed|ing)?|delay(?:ed|ing)?|swap(?:ped|ping)?|(?<!i can )(?<!i could )make (?:it|that))')
MOVES = re.compile(rf'\b{VERB}\b', re.IGNORECASE)
INSTEAD = re.compile(r'\binstead\b|\brather than\b', re.IGNORECASE)
AGREED = re.compile(r"\bwe(?:'d| had|'ve| have)? (?:just |already )?(?:said|agreed|settled|decided|meant)\b"
                    r"(?: (?:it|it's|its|that|to|on|for|be|is|was|we'd|we'll|do|go|meet|make|would|should|not))*\s*$",
                    re.IGNORECASE)
SUITS = re.compile(r"^(?:\s+(?:evening|night|afternoon|morning))?(?:'s| is| would be| works| suits)(?: \w+)? better\b",
                   re.IGNORECASE)
# A day said to be the wrong one: "not tomorrow", "instead of Tuesday", "can't do Tuesday", "Tuesday doesn't work".
NOT_BEFORE = re.compile(r"(?:\bnot(?: really)? sure (?:about|of)|\bnot|\binstead of|\brather than|\bfrom|"
                        r"\b(?:can'?t|cannot|won'?t|couldn'?t) (?:\w+ ){0,3}\w+)(?: (?:on|for|this))?\s*$", re.IGNORECASE)
NOT_AFTER = re.compile(r"^(?:\s+(?:evening|night|afternoon|morning))?(?:'s| is| was)?(?: \w+)?"
                       r"(?: (?:doesn'?t|does not|won'?t|isn'?t|not) (?:\w+ )?(?:work|good|happen|great)\w*|"
                       r" (?:no good|a mess|out|bad))\b", re.IGNORECASE)
ASKS = re.compile(r"\?|\b(?:can|could|shall|should) we\b|\blet'?s\b|\b(?:how|what) about\b|\bbut\b", re.IGNORECASE)
# Someone else's or the user's own business, not the plan: "my boss moved the meeting to Friday", "I'll train Friday".
THEIRS = re.compile(r"\b(?:my(?! (?:mind|bad))|his|her|their|he|she|they|work|shift|meeting|appointment|dentist|doctor|"
                    r"exam|class|flight)\b", re.IGNORECASE)
MINE = re.compile(r"\bi(?:'m|'ll|'ve| am| will| have| had| need| went| got| might)\b", re.IGNORECASE)
WITH_THEM = re.compile(r"\b(?:we|us|our|let'?s|it|you|together)\b", re.IGNORECASE)
# Not a move: "don't move it to Friday" ("why don't we" and "can't we" ask), "if it rains ...", "did we move it?".
KEPT = re.compile(rf"(?<!why )\b(?:don'?t|do not|never|didn'?t|not|can'?t(?! we)|won'?t)(?: \w+)? {VERB}\b", re.IGNORECASE)
UNSURE = re.compile(r"(?<!what )(?<!mind )(?<!ok )(?<!okay )(?<!wondering )\bif\b|\bunless\b|^\W*(?:did|was|were|has|have)\b",
                    re.IGNORECASE)
# "Can you ask your ma if we can make it lunch?" asks for it.
ASK_IF = re.compile(r"\b((?:ask|check|see|tell)\b[^,.;?!]*?)\b(?:if|whether)\b(?= (?:we|it|i)\b)", re.IGNORECASE)
CONFIRMS = re.compile(r"^(?:\s+(?:evening|night|afternoon|morning))?,? (?:it is|it'?s then|then)\b", re.IGNORECASE)
TIME = re.compile(r"\b(?:to|until|till|it|do|say)\s+(?=\d{1,2}(?::\d{2})?(?:\s*[ap]\.?m)?\b(?!(?:st|nd|rd|th)|"
                  r"\s+(?!(?:instead|then|please|tomorrow|tonight|on|that)\b)[a-z]))", re.IGNORECASE)
AFTER_TOMORROW = r'(?:the )?day after tomorrow'
AFTER = re.compile(rf'^{AFTER_TOMORROW}$', re.IGNORECASE)
PARTS = re.compile(r'(?<=[,;:()\u2014])\s+|\s+[-\u2013\u2014]\s+')
TALKED = 6  # How many messages back what they were talking about is looked for.
RECENT = timedelta(hours=18)


@dataclass(frozen=True)
class Named:
    """A day a sentence names, where, and whether it is said to be the wrong one."""
    day: date
    start: int
    end: int
    wrong: bool


@dataclass(frozen=True)
class Move:
    """What a message asks for: the day (None keeps it), the time (None keeps it), the days named as the wrong ones,
    the sentence, and for another meal which one and the plan it is about."""
    day: date | None
    at: str | None
    old: tuple[date, ...]
    sentence: str
    meal: str | None = None
    plan: dict | None = None


def plain(text: str) -> str:
    return own_plans.QUOTED.sub(' ', own_plans.ACTIONS.sub(' ', text)).replace('’', "'")


def sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE.findall(ASK_IF.sub(r'\1', plain(text))) if part.strip()]


def days_named(sentence: str, today: date, holidays: dict) -> list[Named]:
    """Every day the sentence names, in order."""
    names = '|'.join(r'\s+'.join(map(re.escape, name.split())) for name in sorted(holidays, key=len, reverse=True))
    pattern = re.compile('|'.join(filter(None, (rf'\b{AFTER_TOMORROW}\b', names and rf'\b(?:{names})\b',
                                                outings.WEEKEND.pattern, own_plans.ORDINAL.pattern,
                                                dates.PHRASE.pattern))), re.IGNORECASE)
    result = []
    for match in pattern.finditer(sentence):
        words = match.group(0)
        day = today + timedelta(days=2) if AFTER.match(words) else outings.day_in(words, today, holidays)
        if day:
            wrong = NOT_BEFORE.search(sentence[:match.start()]) or NOT_AFTER.search(sentence[match.end():])
            result.append(Named(day, match.start(), match.end(), bool(wrong)))
    return result


def moves(sentence: str, wanted: Named, named: list[Named], planned: set[date]) -> bool:
    """Whether the sentence moves a plan to the day `wanted`."""
    before, after = sentence[:wanted.start], sentence[wanted.end:]
    part = PARTS.split(before)[-1]
    if THEIRS.search(part) or MINE.search(part) and not WITH_THEM.search(part):
        return False
    if MOVES.search(before) or INSTEAD.search(sentence) or AGREED.search(before) or SUITS.search(after):
        return True
    # "Not tomorrow but Friday", "I can't do Tuesday, Friday?": the day it has is the wrong one.
    wrong = [item for item in named if item.wrong and item.day in planned]
    return bool(wrong) and (bool(ASKS.search(sentence)) or any(
        re.search(r'\bnot\b[^,]{0,8}$', sentence[:item.start], re.IGNORECASE) for item in wrong))


def time_named(sentence: str, start: int = 0) -> str | None:
    """The time a sentence moves it to: after the new day first ("from Tuesday at 6 to Friday at 8")."""
    for text in dict.fromkeys((sentence[start:], sentence)):
        at, _said = own_plans.clock(TIME.sub('at ', text))
        if at:
            return at
    return None


def read(text: str, today: date, holidays: dict, planned: set[date]) -> Move | None:
    """The move a message asks for, given the days the plans with the user are on."""
    parts = sentences(text)
    for index, sentence in enumerate(parts):
        if KEPT.search(sentence) or UNSURE.search(sentence):
            continue
        named = days_named(sentence, today, holidays)
        old = tuple(item.day for item in named if item.wrong or item.day in planned)
        wanted = next((item for item in named if not item.wrong and item.day not in planned
                       and moves(sentence, item, named, planned)), None)
        if wanted:
            after = parts[index + 1] if index + 1 < len(parts) and len(parts[index + 1].split()) <= 5 else ''
            return Move(wanted.day, time_named(sentence, wanted.end) or time_named(after), old, sentence)
        # Only the time: "can we make it 8 instead?".
        if all(item.day in planned for item in named) and not THEIRS.search(sentence) and not MINE.search(sentence) and (
                MOVES.search(sentence) or INSTEAD.search(sentence)) and (at := time_named(sentence)):
            return Move(None, at, old, sentence)
    return None


def read_meal(text: str, today: date, holidays: dict, plans: list[dict]) -> Move | None:
    """Another meal a message asks for, with the day when it names a new one ("lunch on Saturday instead")."""
    planned = {date.fromisoformat(plan['local_date']) for plan in plans}
    for sentence in sentences(text):
        if KEPT.search(sentence) or UNSURE.search(sentence):
            continue
        named = days_named(sentence, today, holidays)
        if found := plan_meals.read(sentence, plans, [item.day for item in named]):
            day = next((item.day for item in named if not item.wrong and item.day not in planned), None)
            return Move(day, time_named(sentence), (), sentence, *found)
    return None


def coming(connection, companion: dict, now: datetime) -> list[dict]:
    """The plans with the user that can still move, soonest first."""
    timezone = companion['version']['timezone']
    since = now.astimezone(zone(timezone)).date().isoformat()
    return [outing for outing in outings.in_force(connection, companion['active_timeline_id'], since)
            if outing['activity'] not in FIXED and outings.state(outing, timezone, now) == 'planned']


def spoken_of(connection, companion: dict, text: str, plans: list[dict]) -> list[dict] | None:
    """The plans a text speaks of, by what they are or where; None when it names nothing of the kind."""
    from companion.life import hobbies, together
    text = plain(text)
    found = [plan for plan in plans if len(plan['place']['name']) >= 4 and re.search(
        rf"\b{re.escape(plan['place']['name'])}\b", text, re.IGNORECASE)]
    pastimes = {item['id'] for item in hobbies.patterns(connection, companion['active_timeline_id'])
                if item['pattern'].search(text)}
    found = found or [plan for plan in plans if plan['activity'] == 'hobby' and plan['place']['hobby']['id'] in pastimes]
    if found or pastimes:
        return found
    kind = VISITS.get(together.asked(text) or '')
    activity = None if outings.OUT.search(text) else outings.which(text, None)
    kind = kind or activity and LIKE.get(activity, (activity,))
    return [plan for plan in plans if plan['activity'] in kind] if kind else None


def days_of(connection, companion: dict, text: str, plans: list[dict]) -> set[date]:
    """The days of the plans a message is about: those it names ("move dinner to Thursday", when Thursday has drinks),
    else all of them."""
    return {date.fromisoformat(plan['local_date']) for plan in spoken_of(connection, companion, text, plans) or plans}


def the_plan(connection, companion: dict, message: dict, move: Move, plans: list[dict]) -> dict | None:
    """Which plan moves: the one named, else the one on the day said to be wrong, else the one they were talking
    about, else the next one. None when the message is about something else ("let's walk Friday instead" with only a
    dinner planned), or when that plan already is on the day asked for."""
    if move.plan:
        return move.plan
    named = spoken_of(connection, companion, move.sentence, plans)
    if named == []:
        return None
    found = named or plans
    if move.day and any(plan['local_date'] == move.day.isoformat() for plan in found):
        return None
    found = [plan for plan in found if date.fromisoformat(plan['local_date']) in move.old] or found
    if len(found) == 1:
        return found[0]
    for before in many(connection, 'SELECT text FROM messages WHERE timeline_id=? AND active=1 AND redacted_at IS NULL '
                       'AND seq<? ORDER BY seq DESC LIMIT ?', (message['timeline_id'], message['seq'], TALKED)):
        if about := spoken_of(connection, companion, before['text'], found):
            return about[0]
    return found[0]


def put(connection, companion: dict, message: dict, plan: dict, move: Move, *, firm: bool = False) -> dict | None:
    """Move `plan` as asked, to the nearest free day when that one does not work; it stays when none does. `firm`:
    only that very day, since the companion has already said it."""
    from companion.life import admin, together
    local = parse(message['created_at']).astimezone(zone(companion['version']['timezone']))
    current = date.fromisoformat(plan['local_date'])
    wanted = {'activity': plan['activity'], 'day': move.day or current, 'at': move.at or plan['at_time'],
              'firm': firm or move.day is None, 'sentence': move.sentence, 'moving': plan['id']}
    if move.day:
        wanted = outings.named_today(wanted, local)
    if move.meal:
        found = plan_meals.free(connection, companion, wanted | {'at': move.at}, move.meal, local)
    else:
        found = outings.when_free(connection, companion, wanted, local)
    if found and move.day is None and (found[0] != current or move.at and found[1] != move.at):
        found = None  # Asked for another time that day: no other time or day will do.
    if not found and firm:
        return None
    day, at = found or (current, plan['at_time'])
    asked = wanted['day'].isoformat()
    if (day, at) == (current, plan['at_time']):
        connection.execute('UPDATE outings SET moved_by=?, moved_from=NULL, asked_date=? WHERE id=?',
                           (message['id'], asked, plan['id']))
        return outings.get(connection, plan['id'])
    activity, place = plan_meals.changed(plan, at)
    until = together.planned_until(companion, day, at, activity) if activity in outings.PAST_MIDNIGHT \
        else outings.until(at, activity)
    stop = outings.onward.stop_of(plan)  # Going on somewhere after: decided again for the new day.
    connection.execute(
        'UPDATE outings SET local_date=?, at_time=?, until_time=?, asked_date=?, moved_by=?, moved_from=?, onward=NULL, '
        'longer=0, cost=?, activity=?, place=? WHERE id=?',
        (day.isoformat(), at, until, asked, message['id'], f"{plan['local_date']} {plan['at_time']}",
         round(max(plan['cost'] - (stop['cost'] if stop else 0.0), 0.0), 2), activity, encode(place), plan['id']))
    admin.make_room(connection, companion, day, at, parse(message['created_at']))
    outings.onward.plan(connection, companion, plan['id'])
    from companion.life import shared_storylines
    shared_storylines.plan_moved(connection, companion, plan['id'], day)
    return outings.get(connection, plan['id'])


def offered(connection, message: dict) -> dict | None:
    """The companion's message right before, when this one says yes to it."""
    from companion.life import coming_over
    parts = sentences(message['text'])
    if not parts or not coming_over.YES.search(parts[0]) or coming_over.NO.search(parts[0]):
        return None
    before = optional(connection, 'SELECT * FROM messages WHERE timeline_id=? AND active=1 AND redacted_at IS NULL AND '
                      'seq<? ORDER BY seq DESC LIMIT 1', (message['timeline_id'], message['seq']))
    if not before or before['role'] != 'companion' or parse(message['created_at']) - parse(
            before['created_at']) > RECENT:
        return None
    return before


def confirmed(connection, message: dict, companion: dict, plans: list[dict], holidays) -> dict | None:
    """The companion's reply says the new day itself ("Friday it is.") after the user named it."""
    asked = optional(connection, 'SELECT * FROM messages WHERE id=?', (message['reply_to'] or '',))
    if not asked:
        return None
    if move := meal_confirmed(asked, message, local_day(asked, companion), holidays, plans):
        return put(connection, companion, message, move.plan, move, firm=True)
    planned = days_of(connection, companion, asked['text'], plans)
    today = local_day(message, companion)
    said = [(sentence, item) for sentence in sentences(message['text']) if not sentence.endswith('?')
            for item in days_named(sentence, today, holidays) if not item.wrong and item.day not in planned
            and (CONFIRMS.search(sentence[item.end:]) or MOVES.search(sentence[:item.start])
                 and not KEPT.search(sentence) and not UNSURE.search(sentence) and not THEIRS.search(sentence))]
    asked_for = {item.day: sentence for sentence in sentences(asked['text'])
                 for item in days_named(sentence, local_day(asked, companion), holidays)
                 if not item.wrong and not THEIRS.search(sentence)}
    found = next((item for _sentence, item in said if item.day in asked_for), None)
    if not found:
        return None
    move = Move(found.day, None, (), asked_for[found.day])
    plan = the_plan(connection, companion, asked, move, plans)
    return put(connection, companion, message, plan, move, firm=True) if plan else None


def meal_confirmed(asked: dict, message: dict, today: date, holidays: dict, plans: list[dict]) -> Move | None:
    """The companion settles on the meal the user brought up ("lunch it is. i'll tell ma."), whatever words the user
    had for it, as long as they spoke of the family the plan is with."""
    meal = next(filter(None, (plan_meals.agreed(sentence) for sentence in sentences(message['text']))), None)
    if not meal:
        return None
    for sentence in sentences(asked['text']):
        found = plan_meals.wanted(sentence)
        if not found or found[0] != meal or own_plans.PAST.search(sentence) or KEPT.search(sentence):
            continue
        days = {item.day for item in days_named(sentence, today, holidays) if not item.wrong}
        plan = next((plan for plan in plans if plan['activity'] in plan_meals.EATING
                     and plan_meals.meal_at(plan['at_time']) != meal and plan_meals.family_named(asked['text'], plan)
                     and (not days or date.fromisoformat(plan['local_date']) in days)), None)
        if plan:
            return Move(None, None, (), sentence, meal, plan)
    return None


def local_day(message: dict, companion: dict) -> date:
    return parse(message['created_at']).astimezone(zone(companion['version']['timezone'])).date()


def asked_for(connection, companion: dict, message: dict, today: date, holidays: dict, plans: list[dict]) -> Move | None:
    return read_meal(message['text'], today, holidays, plans) or read(
        message['text'], today, holidays, days_of(connection, companion, message['text'], plans))


def note(connection, message: dict, companion: dict) -> dict | None:
    """Move the plan a message moves, before the reply is written (outings.note calls this first). Idempotent per
    message."""
    if again := optional(connection, 'SELECT id FROM outings WHERE moved_by=?', (message['id'],)):
        return outings.get(connection, again['id'])
    plans = coming(connection, companion, parse(message['created_at']))
    if not plans:
        return None
    today = local_day(message, companion)
    holidays = own_plans.holiday_dates(connection, companion['version']['definition'], today)
    if message['role'] == 'companion':
        return confirmed(connection, message, companion, plans, holidays)
    move = asked_for(connection, companion, message, today, holidays, plans)
    if not move and (before := offered(connection, message)):
        move = asked_for(connection, companion, before, local_day(before, companion), holidays, plans)
    plan = move and the_plan(connection, companion, message, move, plans)
    return put(connection, companion, message, plan, move) if plan else None


# --- What the reply is told ---------------------------------------------------------------------------------------

def moved_words(outing: dict) -> str:
    """On the plan's line from then on: the conversation and the memories before it still name the old day."""
    if not outing['moved_from']:
        return ''
    day, at = outing['moved_from'].split(' ')
    if day == outing['local_date']:
        return f' You two moved it from {at}, so that time is off.{plan_meals.moved_words(outing, at)}'
    return f' You two moved it from {outings.day_text(day)}, so that day is off.{plan_meals.moved_words(outing, at)}'


def settled_line(outing: dict, holding: dict | None = None) -> str:
    """The move settled for the turn being answered, as what the reply says."""
    now = f"{outings.day_text(outing['local_date'])} at {outing['at_time']}"
    asked = outing['asked_date'] != outing['local_date'] and outings.day_text(outing['asked_date'])
    why = f"something is already booked then ({holding['title']})" if holding else "you can't make that day"
    if not outing['moved_from']:
        reason = f'They asked to move it to {asked}, but {why}' if asked else \
            "They asked for another time that day, but you can't make it then"
        return f'- {outings.what(outing)}: {reason}. So it stays {now}. Say so in this reply, in your own words.'
    day, at = outing['moved_from'].split(' ')
    old = at if day == outing['local_date'] else outings.day_text(day)
    line = f'- You agreed to move it: {outings.what(outing)} is now {now}, not {old}.{plan_meals.moved_words(outing, at)} '
    if asked:
        return line + f'They asked for {asked}, but {why}. Say so and name the new day in this reply, in your own words.'
    return line + 'Confirm that in this reply, in your own words.'
