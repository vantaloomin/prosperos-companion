"""The companion coming to the user's place because the two of them agreed on it (Dove, 2026-12-23: "we wrote it in the
chats but he is written as still in the pits").

companion/life/together.py starts a visit from the user's own ask ("come over?"). Much of the time the agreement is
somewhere else, and each of these is read here, by rules:
- The companion's own words: "I'm on my way to you", "I'll come over after my shift", "be there in twenty". Short ones
  that could mean anywhere ("on my way", "I'll be there") count only when the user has just asked them over. Talk
  of visits ("I like coming over", "maybe I'll come by", "when I come over") moves nobody.
- The user's yes to an offer: "want me to come over?" and "yes please".
- The companion's no ("but no, not tonight"): a visit the user's message booked is off again (`heed_no`).
- "After your shift", and "tonight" when they work this evening: from the end of the shift, not a no.

What the companion says holds: on their way in the middle of a shift, they left it for the user (`left_work` on the
visit's place), and their day says so while the visit lasts (`spans`, read by companion/life/pacing.py).
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from companion.clock import parse, zone
from companion.database import decode, many, optional
from companion.life import own_plans
from companion.memory.extraction import HYPOTHETICAL

RECENT = timedelta(hours=3)  # How long an invitation from the user still explains "on my way".
AHEAD = timedelta(hours=18)  # How far off the end of a shift still is "after my shift".
LEAST = timedelta(hours=1)  # They said they would come: at least this long, even close to their bedtime.
LATER = timedelta(hours=1)  # "I'll come over later" in an evening they have free.
WORKING = ('work', 'study')
GAP = timedelta(hours=3)  # Two jobs in one day closer than this are one working day: "after work" is after both.
CLASH = timedelta(hours=4)  # Closer to other plans with the user than this, "on my way" is about those.
USUAL = '19:00'

PLACE = r"(?:you\b(?! (?:guys|all|two)\b)|yours\b|your (?:place|house|home|flat|apartment|door|doorstep|gate|farm|street|road)\b)"
THERE = (rf"(?:(?:right |straight |back )?(?:over\b(?! (?:here|there|the|my|a|an)\b)(?: to {PLACE})?|(?:round|around|by)"
         rf"(?=\s*(?:$|[.,!?;:]|(?:after|at|in|on|once|when|as|later|tonight|tomorrow|now|soon|with|and|to {PLACE})\b))|"
         rf"to {PLACE}))")
IM = r"\bi(?:'?m| am)(?: (?:already|just|still|so|definitely|totally))?"
ILL = r"\bi(?:'?ll| will|'?m (?:gonna|going to)| am going to)(?: (?:just|definitely|totally|still|gladly|happily))?"
MOVING = r"(?:coming|heading|headed|walking|driving|riding|running|swinging|popping|stopping|dropping)"
MOVE = r"(?:come|head|walk|drive|ride|run|swing|pop|stop|drop|be(?: right)?)"
# Theirs to say, and plainly about the user's place.
STRONG = re.compile(rf"{IM} {MOVING} {THERE}|{ILL} {MOVE} {THERE}|"
                    rf"(?:\bon my way|\bomw|^\W*{MOVING}) (?:over\b(?! (?:here|there)\b)|to {PLACE})|"
                    rf"\bbe right over\b|{ILL} be (?:at|outside|on) your (?:door|doorstep|place|house|home|gate|street|road)\b",
                    re.IGNORECASE)
# What only an invitation just before makes about the user's place.
WEAK = re.compile(rf"\b(?:on my way|omw)\b(?! (?:home|back|out|to|from|somewhere)\b)|{IM} coming\b(?! (?:over|home|back|from|"
                  rf"down|up|to|off|out|with)\b)|^\W*coming\b\s*(?:[.,!]|now\b|$)|(?:{ILL} |^\W*)be there\b(?! (?:for|when)\b)|"
                  rf"(?:{IM} |^\W*)(?:leaving|heading out|headed out) (?:right )?now\b|{ILL} (?:meet|join|come find|come join) you\b|"
                  rf"^\W*see you there\b", re.IGNORECASE)
# "I'm here in 15", "there in ten": with a time to it, it is about where the user is, asked or not.
NEAR = re.compile(rf"(?:{IM} |{ILL} (?:be )?|^\W*(?:be )?)(?:right )?(?:here|there) in (?:about |like |maybe )?"
                  rf"(?:\d{{1,2}}|an?|half|five|ten|fifteen|twenty|thirty|forty|two)\b", re.IGNORECASE)
# Words right before it that make it talk of a visit: "when I'm coming over", "you'd think I'm coming over daily".
TALK = re.compile(r"\b(?:when|whenever|before|until|till?|while|since|time|because|like|wish|said|say|think|thinks|"
                  r"thought|thinking|dreamed|dreamt|swear|i'?d be|i'?d already be|it'?s|that'?s|is|was)(?: that)?\W*$", re.IGNORECASE)
WISH = re.compile(r"\b(?:some ?time|some ?day|one day|one of these days|next time|eventually|whenever|every|always|"
                  r"usually|often)\b", re.IGNORECASE)
THEN = re.compile(r"\bthen\W*$", re.IGNORECASE)
SPLIT = re.compile(r"[,;:()\u2026]|\s[-\u2013\u2014]+\s|\u2014|\s(?:but|so)\s", re.IGNORECASE)
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")

# When.
JUST_NOW = re.compile(r"\b(?:on my way|omw|now|already|be right over|leaving)\b", re.IGNORECASE)
MOVING_NOW = re.compile(rf"{IM} {MOVING}\b|^\W*{MOVING}\b", re.IGNORECASE)
COUNTS = {'a': 1, 'an': 1, 'five': 5, 'ten': 10, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'half an': 0.5,
          'two': 2, 'three': 3, 'a couple': 2, 'a couple of': 2}
IN = re.compile(r"\b(?:in|within|give me|gimme)\s+(?:about |around |like |maybe |just )?(?P<count>half an|a couple of|"
                r"a couple|an|a|\d{1,3}|five|ten|fifteen|twenty|thirty|forty|two|three)\b\s*(?P<unit>min\w*|hours?|hrs?)?",
                re.IGNORECASE)
LATE = re.compile(r"\b(?:tonight|this evening|later)\b", re.IGNORECASE)
# A visit in the morning: "I'll be there early, before the girls' breakfast", "at your gate before they are even up". Not
# "one in the morning", nor "early tonight".
MORNING = re.compile(r"\bearly\b(?! (?:evening|tonight|afternoon|night|on)\b)|\bfirst thing\b|\b(?:at|by) (?:dawn|sunrise|"
                     r"first light|daybreak)\b|\b(?:before|for|with|at) (?:the |your |our )?(?:\w+(?:'s|s') )?breakfast\b|"
                     r"\bbefore (?:you|(?:the |your )?\w+)(?:'re|'s| are| is)?(?: even| all| both)? (?:up|awake|wakes?|stirs?)\b|"
                     r"(?<!good )(?<!this )(?<!in the )\bmorning\b|(?<!one )(?<!two )(?<!three )(?<!four )(?<!\d )\bin the "
                     r"morning\b", re.IGNORECASE)
MORNING_HOURS = ('08:00', '11:45')  # When a morning visit can start; they come once they are up.
NIGHT_UNTIL = '05:00'  # Before this it is still the evening before, for someone who has not slept: "tomorrow" is today.
JOB = r"(?:work|shift|class|school|training|practice|closing|close|fights?|fight night|bouts?|match(?:es)?|rounds?|count|cards|evening|night)"
DONE = (r"(?:done|off|finished|free|through|out)|(?:finish|close|clock out|lock up|wrap up|get off|knock off|get out|"
        r"get away)")
# "After your shift", "once you're done", "when I get off", "as soon as we close".
AFTER = re.compile(rf"\bafter (?:(?:my|your|ur|the|this|last|tonight'?s) ){{0,2}}{JOB}\b|"
                   rf"\b(?:after|once|when|as soon as|soon as) (?:i|you|u|we|they)(?:'?re|'?m| are| am)? ?(?:all |can )?"
                   rf"(?:{DONE})\b|\bafter (?:closing|that|this)\b", re.IGNORECASE)

# The user having them over in words that settle nothing on their own.
HINT = re.compile(r"\bcome (?:here|to me|home|see me|keep me company)\b|\bbe here\b|\bget (?:\w+ ){0,3}here\b|"
                  r"\b(?:have|had|invit\w+) you (?:over|round|here|to (?:mine|my))\b|\binvit\w+ you\b|"
                  r"\b(?:waiting|wait) for you\b|\byou(?:'re| are)? coming\b|\bwish you were here\b|"
                  r"\bmy (?:door|couch|sofa|bed) (?:is|'s)\b", re.IGNORECASE)
REFUSED = re.compile(r"\b(?:don'?t|do not|no need to|can'?t|shouldn'?t|please not|not)\b(?! (?:you|u)\b)"
                     r"(?: \w+){0,3} (?:come|coming)\b|"
                     r"\b(?:not (?:now|tonight|today)|another time|bad time)\b", re.IGNORECASE)
# The companion offering ("want me to come over?", "I could come by after") and the user's yes.
OFFER = re.compile(rf"\b(?:want|like|need) me to {MOVE} {THERE}|\b(?:can|could|should|shall|may|might) i (?:just )?{MOVE} "
                   rf"{THERE}|\b(?:mind|okay|ok|alright|cool) if i {MOVE} {THERE}|\bi (?:can|could) (?:just |always )?{MOVE} "
                   rf"{THERE}|{ILL} {MOVE} {THERE}(?=.*\bif you\b)|\bif you\b.*{ILL} {MOVE} {THERE}", re.IGNORECASE)
YES = re.compile(r"^\W*(?:(?:oh|god|mm+|hell|well|aw+|haha|um|uh)\W+)*(?:yes+|yeah+|yep|yup|yea|ya|sure|ok(?:ay)?|please|"
                 r"pls|of course|absolutely|definitely|always|mhm+|do it|come|i'?d (?:love|like) (?:that|it|you)|deal|"
                 r"sounds (?:good|great|perfect|lovely)|perfect|gladly)\b", re.IGNORECASE)
NO = re.compile(r"\b(?:not|no|don'?t|can'?t|but|another|rather|maybe|busy|tired|instead)\b", re.IGNORECASE)


# The companion saying no to what the user just asked ("but no, not tonight", "i can't come over", "rain check?").
# "I'm not arguing, not tonight" is no such no: a bare "not tonight" has to open its sentence.
LEAD = r"^\W*(?:(?:but|and|so|oh+|ah+|hey|sorry|honestly|tempting|no+|nah|nope|mm+|aw+|ugh|god)\W+(?:\w+,\s+)?){0,4}"
WHEN = r"(?:tonight|now|right now|today|tomorrow|this time)"
DECLINES = re.compile(
    rf"{LEAD}not {WHEN}\b(?=\s*(?:$|[.,!;:\u2026]|[-\u2013\u2014]|though\b|but\b|\w+\W*$))|"
    rf"{LEAD}(?:another|some other) (?:night|time|day)\b|\brain ?check\b|"
    r"\bi(?:'?ll| will|'?m (?:gonna|going to)|'?d better| should|'?ma) (?:just |probably )?"
    r"(?:pass(?=\W*$|[.,!;]| tonight\b| this time\b)|stay (?:home\b|at (?:mine|my)\b|in\b(?! (?:bed|your|with)\b)))|"
    r"\bi(?:'?m| am) (?:staying (?:home\b|at (?:mine|my)\b|in\b(?! (?:bed|your|with)\b))|not (?:gonna |going to )?"
    rf"com(?:e|ing)(?= over\W*$| over {WHEN}| {WHEN}|\W*$|[.,!;]))|"
    rf"\bi (?:can'?t|cannot|won'?t|shouldn'?t|better not) (?:make it\b|come(?= over\W*$| over[.,!;]| over {WHEN}| {WHEN}|"
    rf"\W*$|[.,!;])|{WHEN}\b)", re.IGNORECASE)
ANSWERED = ('visit-yours', 'dinner-yours', 'visit-in', 'meet-up')  # What a no in the chat takes back.


@dataclass(frozen=True)
class Said:
    """What the companion said about coming: the sentence, the one before it ("tomorrow, after close. I'll be on your
    street by midnight"), the last day the message named by then, and whether it comes after something else ("then")."""
    sentence: str
    before: str = ''
    earlier: tuple[str, ...] = ()
    then: bool = False


def plain(text: str) -> str:
    return own_plans.QUOTED.sub(' ', own_plans.ACTIONS.sub(' ', text)).replace('’', "'")


# --- What was said --------------------------------------------------------------------------------------------------

def clause_of(sentence: str, start: int, end: int) -> tuple[str, bool]:
    """(the clause around a match, whether it is the sentence's last)."""
    before = [found.end() for found in SPLIT.finditer(sentence) if found.end() <= start]
    after = [found.start() for found in SPLIT.finditer(sentence) if found.start() >= end]
    return sentence[before[-1] if before else 0:after[0] if after else len(sentence)], not after


def meant(sentence: str, found: re.Match) -> bool:
    """Whether the words are something they are doing, not a question, a condition or talk of visits."""
    clause, last = clause_of(sentence, found.start(), found.end())
    if last and sentence.rstrip().endswith('?') or TALK.search(sentence[:found.start()]):
        return False
    return not (HYPOTHETICAL.search(sentence) or own_plans.MAYBE.search(sentence) or WISH.search(sentence)
                or own_plans.NEGATED.search(clause))


def coming(text: str, invited: bool, out: bool = False) -> Said | None:
    """The companion saying they are coming to the user's place, the sentence that says when best. `invited`: the user
    has just asked them over. `out`: the user is out in town (companion/life/joining.py)."""
    said, sentences = [], [part.strip() for part in SENTENCES.split(plain(text)) if part.strip()]
    for index, sentence in enumerate(sentences):
        found = STRONG.search(sentence) or (WEAK.search(sentence) if invited else None) or (
            NEAR.search(sentence) if invited or out else None)
        if found and meant(sentence, found):
            said.append(Said(sentence, sentences[index - 1] if index else '', tuple(sentences[:index]),
                             bool(THEN.search(sentence[:found.start()]))))
    return next((item for item in said if timed(item.sentence)), said[0] if said else None)


def timed(sentence: str) -> bool:
    return bool(IN.search(sentence) or AFTER.search(sentence) or own_plans.clock(sentence)[0])


def recent_from_user(connection, message: dict) -> list[dict]:
    """The user's last few messages before this one, newest first."""
    since = parse(message['created_at']) - RECENT
    rows = many(connection, "SELECT * FROM messages WHERE timeline_id=? AND role='user' AND active=1 AND redacted_at IS "
                'NULL AND seq<? ORDER BY seq DESC LIMIT 3', (message['timeline_id'], message['seq']))
    return [row for row in rows if parse(row['created_at']) >= since]


def invites(text: str) -> bool:
    from companion.life import joining, together
    text = plain(text)
    return bool(joining.asking(text)) or any(map(together.left_to_them, SENTENCES.split(text))) or together.asked(text) in together.AT_YOURS or bool(HINT.search(text)) and not own_plans.PAST.search(text)


def accepted(connection, message: dict) -> str | None:
    """The offer to come over that this message says yes to, else None."""
    text = plain(message['text']).strip()
    first = SENTENCES.split(text)[0]
    if not YES.search(first) or NO.search(first):
        return None
    before = optional(connection, "SELECT * FROM messages WHERE timeline_id=? AND active=1 AND redacted_at IS NULL AND "
                      "seq<? ORDER BY seq DESC LIMIT 1", (message['timeline_id'], message['seq']))
    if not before or before['role'] != 'companion' or parse(message['created_at']) - parse(
            before['created_at']) > RECENT:
        return None
    last = [part for part in SENTENCES.split(plain(before['text'])) if part.strip()][-2:]
    return next((part for part in reversed(last) if OFFER.search(part) and not own_plans.NEGATED.search(part)
                 and not WISH.search(part)), None)


# --- When --------------------------------------------------------------------------------------------------------------

def shift_end(connection, companion: dict, now: datetime) -> datetime | None:
    """When their working day ends: the shift (or class) they are in, else the next one starting within AHEAD, with
    another soon after it; None without one."""
    from companion.life import pacing
    end = None
    for block, starts_at, ends_at in pacing.day_blocks(connection, companion, now, now + AHEAD):
        if block['kind'] not in WORKING or any(block.get(key) for key in ('sick_day', 'holiday', 'with_user')):
            continue
        if end and starts_at - end > GAP:
            break
        end = ends_at
    return end


def at_work(connection, companion: dict, now: datetime) -> bool:
    from companion.life import pacing
    found = pacing.block_now(connection, companion, now)
    return bool(found and found[0]['kind'] in WORKING and pacing.busy_kind(found[0]))


def delay(sentence: str) -> timedelta | None:
    """'in twenty minutes', 'give me ten', 'in half an hour'."""
    found = IN.search(sentence)
    if not found:
        return None
    word, unit = found.group('count').lower(), (found.group('unit') or '').lower()
    count = float(word) if word.isdigit() else COUNTS[word]
    if not unit and (count < 5 or count > 90):
        return None  # "in a bit", "give me a kiss".
    span = timedelta(hours=count) if unit.startswith('h') else timedelta(minutes=count)
    return span if span <= timedelta(hours=12) else None


def after_work_asked(connection, companion: dict, text: str, now: datetime) -> datetime | None:
    """The user asking them over for after their shift, or for tonight when they work this evening: when it ends."""
    from companion.life import outings, routine, together
    if own_plans.clock(text)[0] or together.RIGHT_NOW.search(text):
        return None
    local = now.astimezone(zone(companion['version']['timezone']))
    if not AFTER.search(plain(text)):
        evening = max(local.strftime('%H:%M'), USUAL)
        if not LATE.search(text) or not (at_work(connection, companion, now) or outings.busy_at(
                routine.blocks(companion['version']['definition'])[0], local.date(), evening)):
            return None
        if local.strftime('%H:%M') < together.EVENING_FROM and not outings.busy_at(
                routine.blocks(companion['version']['definition'])[0], local.date(), USUAL):
            return None  # Asked in the afternoon, and they are off by then: the usual evening visit.
    return shift_end(connection, companion, now)


def evening_of(local: datetime) -> date:
    """The day their evening belongs to: just past midnight "tomorrow" is the day that has begun (Dove, 2027-01-01: "so
    here's tomorrow instead", at 00:31, booked the night after)."""
    return local.date() - timedelta(days=local.strftime('%H:%M') < NIGHT_UNTIL)


def in_the_morning(connection, companion: dict, day: date, at: str | None) -> datetime | None:
    """A visit on the morning of `day`: at the time said, else once they are up and free; None when they never are."""
    from companion.life import outings, routine
    tz = zone(companion['version']['timezone'])
    if at:  # "At 8, before the girls are up": a bare hour is read as the evening's (own_plans.clock).
        hour = int(at[:2])
        return at_clock(day, f'{hour - 12:02d}{at[2:]}' if 17 <= hour <= 23 else at, tz)
    schedule, step, last = routine.blocks(companion['version']['definition'])[0], *(
        at_clock(day, hour, tz) for hour in MORNING_HOURS)
    while step <= last:
        if not outings.busy_at(schedule, day, step.strftime('%H:%M')):
            return step
        step += timedelta(minutes=15)
    return None


def day_said(said: Said, today) -> tuple | None:
    """The day they named, in the sentence or last before it in the message."""
    for sentence in (said.sentence, *reversed(said.earlier)):
        if named := own_plans.when(sentence, today, {}):
            return named
    return None


def start_of(connection, companion: dict, said: Said, invited: bool, now: datetime) -> datetime | None:
    """When they come, from what they said, or None when it settles nothing."""
    sentence = said.sentence
    local = now.astimezone(zone(companion['version']['timezone']))
    if span := delay(sentence):
        return now + span
    at = own_plans.clock(sentence)[0]
    after = bool(AFTER.search(sentence) or not at and AFTER.search(said.before))
    evening = evening_of(local)
    named = None if JUST_NOW.search(sentence) and not after else day_said(said, evening)
    later = named and named[0] > evening
    if MORNING.search(sentence) and not after and not JUST_NOW.search(sentence):
        start = in_the_morning(connection, companion, named[0] if later else evening + timedelta(days=1), at)
        return start if start and start > local else None
    if later:
        return on_day(connection, companion, named[0], None if after else at, after)
    if after or said.then:
        end = shift_end(connection, companion, now)
        return end if end or said.then else now
    if at:
        start = at_clock(local.date(), at, local.tzinfo)
        start += timedelta(days=1) if start <= local else timedelta()
        return start if start - local <= AHEAD else None
    if JUST_NOW.search(sentence) or invited and MOVING_NOW.search(sentence):
        return now
    return no_time_said(connection, companion, bool(LATE.search(sentence)), invited, local)


def at_clock(day, at: str, tz) -> datetime:
    return datetime.combine(day, datetime.strptime(at, '%H:%M').time(), tz)


def no_time_said(connection, companion: dict, late: bool, invited: bool, local: datetime) -> datetime | None:
    """ "I'll come over", "I'll come over tonight": after the shift they are on, else now or this evening."""
    if not (late or invited):
        return None  # "I'll come over" out of nowhere names no visit yet.
    if at_work(connection, companion, local):
        return shift_end(connection, companion, local)
    if not late:
        return local
    if local + LATER > at_clock(local.date(), USUAL, local.tzinfo):
        return local + LATER
    return on_day(connection, companion, local.date(), None, False)


def on_day(connection, companion: dict, day, at: str | None, after: bool) -> datetime | None:
    """A visit on a day: at the time said, else that evening, or after work when they work then ("tomorrow, after
    close")."""
    from companion.life import outings, routine
    tz = zone(companion['version']['timezone'])
    if at:
        # "Tomorrow at midnight" is the end of that day.
        return at_clock(day + timedelta(days=1) if at == '00:00' else day, at, tz)
    if not after and not outings.busy_at(routine.blocks(companion['version']['definition'])[0], day, USUAL):
        return at_clock(day, USUAL, tz)
    # From the small hours on, so a shift that began the evening before is not that day's.
    return shift_end(connection, companion, at_clock(day, '06:00', tz))


# --- Settling it ----------------------------------------------------------------------------------------------------

def book(connection, companion: dict, message: dict, start: datetime, timestamp: str) -> dict:
    """A visit to the user's place from `start`. A shift still going then is one they left for it."""
    from companion.life import together
    local, end, left = hours(connection, companion, start)
    place = {**together.your_place(connection), **({'left_work': True} if left else {})}
    return together.insert(connection, companion, message['id'], 'visit-yours', place, local.date(),
                           local.strftime('%H:%M'), end.strftime('%H:%M'), None, timestamp)


def hours(connection, companion: dict, start: datetime) -> tuple[datetime, datetime, bool]:
    """(from when, until when, whether a shift was still going, one they left for it) for time together from `start`,
    on their clock."""
    from companion.life import together
    local = start.astimezone(zone(companion['version']['timezone'])).replace(second=0, microsecond=0)
    left = at_work(connection, companion, local)
    end = together.visit_end(companion['version']['definition'], local, together.VISIT_HOURS, left)
    return local, max(end, local + LEAST), left


def can_visit(connection, companion: dict, now: datetime) -> bool:
    from companion.life import long_distance, moving_in, together
    return not (moving_in.living(connection, companion) or long_distance.far(connection, companion)
                or together.in_person(connection, companion, now))


def clash(connection, companion: dict, start: datetime, now: datetime) -> bool:
    """Other plans with the user around then: what they said is about those, or says the same visit again."""
    from companion.life import outings
    timezone = companion['version']['timezone']
    return any(outings.state(outing, timezone, now) == 'planned'
               and abs(outings.window(outing, timezone)[0] - start) < CLASH
               for outing in outings.in_force(connection, companion['active_timeline_id'],
                                              (now - timedelta(days=1)).date().isoformat()))


def declines(text: str) -> bool:
    """Whether the companion's message says no to what the user just asked."""
    return any(DECLINES.search(sentence) and not sentence.rstrip().endswith('?') and not HYPOTHETICAL.search(sentence)
               for sentence in SENTENCES.split(plain(text)))


def asked_for(connection, message: dict) -> list[dict]:
    """The visits booked by the user's words this message answers: the one it replies to, and any sent just before."""
    marks = ','.join('?' * len(ANSWERED))
    return many(connection, f"""SELECT outings.* FROM outings JOIN messages ON messages.id=outings.message_id
        WHERE messages.timeline_id=? AND messages.role='user' AND outings.activity IN ({marks}) AND messages.seq<=(
            SELECT seq FROM messages WHERE id=?) AND messages.seq>COALESCE((SELECT MAX(before.seq) FROM messages AS before
            WHERE before.timeline_id=? AND before.role='companion' AND before.active=1 AND before.status='complete' AND
            COALESCE(before.reply_to, '')!=? AND before.seq<(SELECT seq FROM messages WHERE id=?)), 0)""",
                (message['timeline_id'], *ANSWERED, message['reply_to'], message['timeline_id'], message['reply_to'],
                 message['reply_to']))


def heed_no(connection, message: dict, timestamp: str) -> None:
    """The user's ask books the visit before the reply is written, and the reply may still be a no: the visit is off
    then, as if it was never booked. Paging back to a version written while it stood brings it back."""
    if message['role'] != 'companion' or not message['reply_to']:
        return
    no = declines(message['text'])
    for outing in asked_for(connection, message):
        declined = bool(decode(outing['place']).get('declined'))
        if no and outing['status'] == 'planned' and not outing['ended_at']:
            connection.execute("UPDATE outings SET status='cancelled', cancelled_at=?, place=json_set(place, "
                               "'$.declined', json('true')) WHERE id=?", (timestamp, outing['id']))
        elif not no and declined and message['completed_at'] and parse(message['completed_at']) < parse(
                outing['cancelled_at']):
            connection.execute("UPDATE outings SET status='planned', cancelled_at=NULL, place=json_remove(place, "
                               "'$.declined') WHERE id=?", (outing['id'],))


def note(connection, message: dict, companion: dict, timestamp: str) -> bool:
    """A finished companion message that says they are coming over: the visit is booked, now or for when they said."""
    from companion.life import joining, together, trips
    if not together.ACTIVE or message['role'] != 'companion':
        return False
    heed_no(connection, message, timestamp)
    # A reply held back while they are busy (companion/life/pacing.py) is said when it shows.
    now = parse(max(filter(None, (message['created_at'], message.get('held_until')))))
    asked = recent_from_user(connection, message)
    invited = any(invites(row['text']) for row in asked)
    said = coming(message['text'], invited, isinstance(joining.spot(connection, companion, now), dict))
    if not said or asked and REFUSED.search(plain(asked[0]['text'])):
        return False
    place = joining.place_meant(connection, companion, said.sentence, asked, now)  # Out in town, or None: their home.
    if not (joining.free_to if place else can_visit)(connection, companion, now):
        return False
    if message['reply_to'] and optional(connection, "SELECT id FROM outings WHERE message_id=? AND status!='cancelled'",
                                        (message['reply_to'],)):
        return True  # The user's own words settled it, and this confirms it.
    start = start_of(connection, companion, said, invited, now)
    if start is None or start <= now + LATER and declines(message['text']) and not (
            timed(said.sentence) or JUST_NOW.search(said.sentence)):
        return False  # "No, not tonight", and nothing in it that says they are coming after all.
    day = start.astimezone(zone(companion['version']['timezone'])).date()
    if trips.away_on(connection, companion['id'], day) or clash(connection, companion, start, now):
        return False
    if place:
        joining.book(connection, companion, message, place, start, timestamp)
    else:
        book(connection, companion, message, start, timestamp)
    return True


# --- Their day while they left work for it ------------------------------------------------------------------------

def spans(connection, companion: dict, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """When, between start and end, they were at the user's place instead of at work."""
    if not optional(connection, 'SELECT id FROM outings WHERE companion_id=? AND place LIKE \'%"left_work"%\' AND '
                    'local_date>=? LIMIT 1', (companion['id'], (start - timedelta(days=1)).date().isoformat())):
        return []
    from companion.life import outings
    timezone = companion['version']['timezone']
    found = [outings.window(outing, timezone) for outing in outings.in_force(
        connection, companion['active_timeline_id'], (start - timedelta(days=1)).date().isoformat())
        if outing['place'].get('left_work')]
    return [span for span in found if span[0] < end and span[1] > start and span[0] < span[1]]


def split(blocks: list[tuple], away: list[tuple[datetime, datetime]]) -> list[tuple]:
    """Their day's blocks with the part of a shift they spent at the user's place marked as time with the user."""
    for since, until in away:
        result = []
        for block, starts_at, ends_at in blocks:
            if block['kind'] not in WORKING or since >= ends_at or until <= starts_at:
                result.append((block, starts_at, ends_at))
                continue
            first, last = max(since, starts_at), min(until, ends_at)
            result += [(block, starts_at, first)] if starts_at < first else []
            result.append(({**block, 'with_user': True}, first, last))
            result += [(block, last, ends_at)] if last < ends_at else []
        blocks = result
    return blocks

