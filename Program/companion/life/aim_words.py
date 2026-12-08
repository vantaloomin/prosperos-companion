"""What they are working toward, in chat (the engine is companion/life/aims.py): the one line the companion reads
about their aim, and the first text when a stage is reached.

The wording passed an A/B on 2026-11-25 (600 replies): with the aim in a section of its own before "People in your
life" they brought it up on a direct question in 119 of 120 replies and in none of 240 about something else, and none
of 480 claimed a step that was not listed. A first text that says what happened today read as news; one that only
named the stage read as a status report in 34 of 40."""
import re
from datetime import date, timedelta

from companion.clock import zone
from companion.database import decode, many, optional
from companion.life import aims, hobbies
from companion.world.generators import pick

# How far along they are, as the line and the first text say it ("you are about halfway there").
STAGE_WORDS = ('just beginning', 'gaining ground', 'about halfway there', 'nearly there')
# Where a stage just reached puts them ("That puts you nearly there").
REACHED_WORDS = ('', 'properly under way', 'about halfway there', 'nearly there')
KEPT_DAYS = 30  # An aim they achieved stays in the chat this long, so they can still talk about having done it.
FRESH_DAYS = 1  # A stage from today or yesterday is news.
HOURS = (9, 22)
RECENT_DAYS = 14
NO_YEAR_MONTHS = 6
# The user in a step the engine keeps ("started buying a place with you"), once the line itself says "you" to them.
USER = ((r'\byours?\b', "the user's"), (r'\byou\b', 'the user'))
MINE = {'their': 'my', 'theirs': 'mine', 'they': 'I', 'them': 'me', 'themselves': 'myself', 'themself': 'myself',
        "they're": "I'm", "they've": "I've", "they'd": "I'd", "they'll": "I'll"}


def to_them(text: str) -> str:
    """A step or an aim as the engine keeps it ("was promoted at work", "a place of their own") said to them."""
    for pattern, word in USER:
        text = re.sub(pattern, word, text, flags=re.IGNORECASE)
    return re.sub(r'^was\b', 'were', hobbies.yours(text))


def as_mine(text: str) -> str:
    """The same in their own words, for a text nobody phrases ("put by half of the money for a place of my own")."""
    return re.sub(rf"\b(?:{'|'.join(MINE)})\b", lambda found: MINE[found.group(0).lower()], text, flags=re.IGNORECASE)


def month(day: date, today: date, this: str = 'earlier this month') -> str:
    months = (today.year - day.year) * 12 + today.month - day.month
    if months <= 1:
        return this if months <= 0 else 'last month'
    return f'in {day:%B}' if day.year == today.year or months < NO_YEAR_MONTHS else f'in {day:%B} {day.year}'


def when(day: date, today: date) -> str:
    """"today", "3 days ago", "last month", "in October": a bare date is misread as yesterday."""
    gap = (today - day).days
    if gap <= 1:
        return 'today' if gap <= 0 else 'yesterday'
    return f'{gap} days ago' if gap < RECENT_DAYS else month(day, today)


def shown(connection, timeline_id: str, today: date) -> dict | None:
    """The aim the chat knows of: the one they are working toward, else one they achieved in the last month."""
    if not aims.ACTIVE or not aims.level(connection):
        return None
    if found := aims.current(connection, timeline_id, today):
        return found
    return aims.read(optional(
        connection, "SELECT * FROM aims WHERE timeline_id=? AND status='achieved' AND ended_on<=? AND ended_on>=? "
        'ORDER BY ended_on DESC LIMIT 1', (timeline_id, today.isoformat(), (today - timedelta(days=KEPT_DAYS)).isoformat())))


def latest(connection, aim: dict, today: date) -> dict | None:
    """What last moved it: a step, a stage, a setback, or what finished it."""
    return optional(connection, "SELECT * FROM aim_log WHERE aim_id=? AND kind IN ('step', 'stage', 'setback', "
                    f"'achieved') AND {aims.REAL.format('')} AND {aims.AS_WORDED.format('')} AND local_date<=? "
                    'ORDER BY local_date DESC, created_at DESC LIMIT 1', (aim['id'], today.isoformat()))


def line(aim: dict, last: dict | None, today: date) -> str:
    said = to_them(aim['text'])
    since = month(date.fromisoformat(aim['since']), today, 'this month')
    opening = f'- {said[:1].upper()}{said[1:]}. You set your mind on it {since}'
    on = when(date.fromisoformat(last['local_date']), today) if last else ''
    did = f"you {to_them(last['text'])}" if last else ''
    if aim['status'] == 'achieved':
        return f'{opening} and you got there: {on} {did}.' if last else f'{opening} and you got there.'
    stage = STAGE_WORDS[aim['stage']]
    if not last:
        return f'{opening} and you are {stage}. You are not there yet.'
    if last['kind'] == 'setback':
        return f'{opening} and you are {stage}. It was set back {on}: {did}. You are not there yet.'
    return f'{opening} and you are {stage}: {on} {did}. You are not there yet.'


def context_lines(connection, timeline_id: str, now, timezone: str) -> list[tuple[str, str]]:
    """(identity, line) for the chat's "aim" section: the aim, since when, how far along, and what last moved it."""
    today = now.astimezone(zone(timezone or 'UTC')).date()
    aim = shown(connection, timeline_id, today)
    if not aim:
        return []
    last = latest(connection, aim, today)
    text = line(aim, last, today)
    return [(f"aim:{aim['id']}:{aim['stage']}:{last['id'] if last else ''}", text)]


def news_key(connection, row: dict) -> str:
    """One key with the pastime's own news (hobbies.news_due) when a milestone is what moved it, so that milestone
    is told once."""
    kind, _, rest = (decode(row['details']).get('ref') or '').partition(':')
    hobby_id, _, how = rest.partition(':')
    if kind == 'hobby' and how.startswith('milestone:'):
        found = optional(connection, "SELECT id FROM hobby_log WHERE hobby_id=? AND kind='milestone' AND local_date=? "
                         'ORDER BY created_at LIMIT 1', (hobby_id, row['local_date']))
        if found:
            return f"hobby-news:{found['id']}"
    return f"aim:{row['id']}"


def reason(row: dict, day: str) -> str:
    aim, did = to_them(row['aim']), to_them(row['text'])
    if row['kind'] == 'achieved':
        return (f'You got there {day}: what you have been working toward ({aim}) is done. What did it: you {did}. '
                'Tell the user what happened in your own words, the way you would tell someone close. Do not add to '
                'what happened.')
    return (f'Something moved {day} in what you are working toward ({aim}): you {did}. That puts you '
            f"{REACHED_WORDS[row['stage']]}, not there yet. Tell the user what happened in your own words, the way "
            'you would tell someone close, without summing up how far along you are.')


def template(row: dict, day: str) -> str:
    """The text when no model phrases it."""
    did = f'{day.capitalize()} I {as_mine(row["text"])}.'
    return f'I did it. {did}' if row['kind'] == 'achieved' else f"{did} One step closer to {as_mine(row['aim'])}."


def news_due(connection, companion: dict, now) -> list:
    """A stage reached today or yesterday, or the aim achieved, opens a conversation: they tell the user what
    happened. A life chapter that moved it is news of its own (openers.chapter_news) and is not told twice."""
    from companion.life.openers import Trigger
    local = now.astimezone(zone(companion['version']['timezone']))
    if not aims.ACTIVE or not aims.level(connection) or not HOURS[0] <= local.hour < HOURS[1]:
        return []
    today = local.date()
    row = optional(connection, 'SELECT l.*, a.text AS aim FROM aim_log l JOIN aims a ON a.id=l.aim_id WHERE '
                   f"l.timeline_id=? AND l.kind IN ('stage', 'achieved') AND {aims.REAL.format('l.')} AND "
                   f"{aims.AS_WORDED.format('l.')} AND l.local_date>=? AND l.local_date<=? AND "
                   "a.status IN ('active', 'achieved') AND a.stage=l.stage ORDER BY l.local_date DESC, l.created_at "
                   'DESC LIMIT 1', (companion['active_timeline_id'], (today - timedelta(days=FRESH_DAYS)).isoformat(),
                                    today.isoformat()))
    if not row or (decode(row['details']).get('ref') or '').startswith('turn:'):
        return []
    day = when(date.fromisoformat(row['local_date']), today)
    return [Trigger(news_key(connection, row), 'aim_news', reason(row, day), template(row, day))]


# --- The Feed and Our year so far ---

# Their own post on the day they get there, said around what did it ("I was made charge nurse").
GOT_THERE = ('I did it. I {did}.', 'It finally happened: I {did}.', 'Still taking it in. I {did}.',
             'A long time coming, and today I {did}.', 'I {did}. I have wanted to say that for a long time.',
             '{short} today. Going to be smiling about it all week.')
POST_HOURS = (17, 22)
# A stage reached, as Our year so far tells it of them ("Nell got halfway to a place of their own").
YEAR_WORDS = {1: '{name} made a real start on {aim}', 2: '{name} got halfway to {aim}',
              3: '{name} got within reach of {aim}'}
YEAR_KINDS = ('stage', 'achieved', 'ended', 'given_up')


def moved(connection, timeline_id: str, kinds: tuple, low: str, high: str) -> list[dict]:
    """What their own life did to their aims between two days, each with the aim as it was worded then: never a
    change the player made by hand."""
    return many(connection, "SELECT l.*, COALESCE(json_extract(l.details, '$.words'), a.text) AS aim FROM aim_log l "
                'JOIN aims a ON a.id=l.aim_id WHERE '
                f"l.timeline_id=? AND l.kind IN ({', '.join('?' * len(kinds))}) AND {aims.REAL.format('l.')} AND "
                'l.local_date>=? AND l.local_date<=? ORDER BY l.local_date, l.created_at',
                (timeline_id, *kinds, low, high))


def feed_posts(connection, companion: dict, days: list[date], timezone: str) -> list[dict]:
    """Their post on the day they achieved what they were working toward."""
    from companion.life import social
    if not days or not aims.ACTIVE or not aims.level(connection):
        return []
    rows = moved(connection, companion['active_timeline_id'], ('achieved',), days[0].isoformat(), days[-1].isoformat())
    posts = []
    for row in rows:
        seed = f"aim:{row['id']}"
        did = as_mine(row['text'])
        # Said short, the way a post is: "Got promoted at work today."
        short = re.sub(r'^was\b', 'got', did)
        text = pick(seed, 'line', list(GOT_THERE)).format(did=did, short=short[:1].upper() + short[1:])
        occurs_at = social.at(date.fromisoformat(row['local_date']), timezone, seed, *POST_HOURS)
        posts.append(social.own('status', seed, occurs_at, {'text': text, 'tone': 'good', 'cheer': True}))
    return posts


def year_text(row: dict, name: str) -> str:
    """By name once, then "their": companions are they in the app's own words."""
    if row['kind'] == 'stage':
        return YEAR_WORDS[row['stage']].format(name=name, aim=row['aim'])
    return f"{name} got there: {row['aim']}" if row['kind'] == 'achieved' else f"{name} {row['text']}"


def year_items(connection, companion: dict, low: str, high: str, name: str) -> list[dict]:
    """Our year so far: each stage they reached, the day they got there, and an aim they let go of."""
    if not aims.ACTIVE:
        return []
    return [{'date': row['local_date'], 'text': year_text(row, name)}
            for row in moved(connection, companion['active_timeline_id'], YEAR_KINDS, low, high)
            if row['kind'] != 'stage' or row['stage'] in YEAR_WORDS]
