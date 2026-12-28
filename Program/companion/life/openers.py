"""The companion texts first (realism: real people start conversations too).

Fixed triggers decide when the companion opens a conversation, from saved state only: a plan the
user mentioned whose day has passed, news from the companion's own committed life, an event that
touches something the user told them, a follow-up the companion promised ("tell me how the search
is going later") once they have a free moment, an ordinary check-in at a break in their day (lunch,
after work or class, a free evening; rolled with seeded dice, so not every day), a message at a time the user is
usually around (learned from when they start conversations, see usual_hours.py: a lunch question when they often
write at lunch), or, only for a
character given an absence trait, a long silence. The facts come from that state; a model only
phrases the message in the character's voice, and a trigger that needs phrasing waits when no model
is connected.

Every companion does this, in focus or not, so a day with the app left running comes back to messages
from several of them. It is on by default and the user can turn it off. It never texts while the workspace
is paused, during quiet hours, while the companion is asleep, soon after the last message, more often than
the daily cap, twice in a row without an answer, or once all companions together have used the shared
allowance for messages while the user is away (companion/away.py). Each trigger fires once per timeline. The message is saved as
an ordinary companion message with no `reply_to`, so the next reply sees it in the transcript.
Messages from an old chat brought in (companion/imports/chats.py) are history: never the last message, a promise
to follow up or a reason to wait, and a plan only an old chat mentioned is never followed up.
"""
import random
import re
from dataclasses import dataclass
from datetime import time, timedelta

from companion import (
    away,
    first_word,
    in_character,
    notifications,
    observer,
    prompt_library,
    self_facts,
    story_visits,
    texting,
)
from companion import news as word
from companion.characters import by_id, current, main_id
from companion.clock import parse, stamp, zone
from companion.database import decode, encode, identifier, many, one, optional, settings
from companion.errors import DomainError
from companion.life import (
    aim_words,
    big_days,
    breakups,
    calls,
    chapters,
    composer,
    deck,
    dreams,
    encounters,
    expecting,
    flirty_texts,
    hobbies,
    kitchen,
    long_distance,
    loss,
    love_life,
    media,
    moving_in,
    occasions,
    own_family,
    own_plans,
    pacing,
    recommendations,
    rough_patches,
    routine,
    shared_storylines,
    steps,
    storylines,
    their_people,
    together,
    trips,
    upkeep,
    usual_hours,
    wedding,
)
from companion.life.mood import ABSENCE_HOURS, last_presence
from companion.memory import context, own_words, pairs
from companion.memory.records import OPEN_PLANS, eligible, from_old_chats, told
from companion.memory.retrieval import terms
from companion.providers.chat import INCOMPLETE
from companion.providers.scheduling import BackgroundInterrupted, Work
from companion.text_models import CHAT, config_for, key_for
from companion.traits import NAMES, absence_traits, strongest
from companion.voice import notes as voice_notes

OPENER = Work(15, 'companion message', True)
FOLLOW_UP_WITHIN = timedelta(days=3)
FOLLOW_UP_AFTER = timedelta(hours=1)
NEWS_WITHIN = timedelta(hours=24)
# A memory that a "reminded of" text used is left alone this long.
REMINDER_REST = timedelta(days=7)
SILENCE = timedelta(hours=ABSENCE_HOURS * 2)
MAX_LENGTH = 600
# A first text the model wrote but that could not be used, with no template to fall back on, waits this long before
# the model is asked for it again: the open app checks every minute or so.
RETRY_AFTER = timedelta(hours=1)
# A first message whose opening words match one of the last REPEAT_WINDOW companion messages is a copy.
REPEAT_WINDOW = 300
REPEAT_OPENING = 80
# Words too common to say an event "reminded" the companion of something the user said.
COMMON = {'with', 'went', 'time', 'that', 'this', 'from', 'some', 'they', 'have', 'into', 'about', 'their',
          'over', 'just', 'like', 'good', 'long', 'more', 'most', 'work', 'home', 'evening', 'morning',
          'afternoon', 'friend', 'friends', 'spent', 'took', 'through', 'usual', 'around', 'while', 'went',
          'little', 'really', 'today', 'there', 'after', 'before', 'again', 'first', 'last', 'next', 'make'}
FINISHED = {'loved it': 'Okay, I finished {title}. You were so right, I loved it.',
            'liked it': 'Finished {title}! Really liked it, thank you for that.',
            'thought it was fine': 'Finally finished {title}. It was... fine? I see why people like it.',
            'was not really into it': "So I finished {title}. Honestly? Not really my thing. Sorry!"}
VOICE = {'mild': "Hey you. It's been a little while.", 'moderate': "You've been quiet. Everything okay?",
         'strong': 'So... are you ignoring me now?'}
# Check-ins at breaks in the companion's day (off in tests unless a test turns them on).
CHECK_INS = True
BUSY = {'work', 'study'}
LUNCH = (time(12, 0), time(13, 30))
EVENING = (time(19, 0), time(21, 30))
AFTER = timedelta(minutes=90)
PROMISE_WITHIN = timedelta(hours=18)
# How likely each break is to bring a check-in on a given day.
CHANCE = {'lunch': 0.5, 'midday': 0.5, 'after': 0.7, 'evening': 0.35}
MOMENTS = {'lunch': 'your lunch break', 'midday': 'lunchtime on a day with no work or classes',
           'after': 'just after {done}', 'evening': 'a free evening'}
CHECK_IN = {'lunch': ("Lunch break, finally. How's your day going?", 'Escaped my desk for lunch. How are you doing today?'),
            'midday': ("Slow day over here. How's yours going?", 'Hey! How is your day going?'),
            'after': ("Finally done with {done} for today. How's your day been?", 'Okay, out of {done}. How was your day?'),
            'evening': ("Hey you. How's your evening going?", 'Hi :) how was your day?')}
DONE = {'work': 'work', 'study': 'class'}
# What a check-in asks for, whatever the moment.
CASUAL = ('Send a casual check-in, the way you would text someone you are close to: ask how their day is going, or pick '
          'up something from your last conversation. You may mention where you are in your day; do not invent events, '
          'places or people.')
# Reaching out when the user is usually around (usual_hours.py): a seeded roll per day and stretch, at a
# seeded minute in its first half hour. Picked by where the stretch starts in the user's day.
USUAL_CHANCE = 0.5
USUAL = [  # (from, until, moment, what to ask, templates)
    (time(5, 0), time(11, 0), 'their morning', 'ask what their day looks like',
     ("Morning! What's on for you today?", 'Hey, good morning. Big day ahead?')),
    (time(11, 0), time(14, 30), 'around their lunchtime', 'ask what they are doing for lunch or whether they have '
     'lunch plans', ('Hey! Any lunch plans today?', 'Lunchtime question: what are you eating today?')),
    (time(14, 30), time(17, 0), 'their afternoon', "ask how their afternoon is going",
     ("How's your afternoon going?", 'Afternoon slump yet? How are you doing?')),
    (time(17, 0), time(19, 0), 'the end of their day', 'ask how their day went',
     ("Hey you. How'd your day go?", 'Day done yet? How was it?')),
    (time(19, 0), time(23, 59, 59), 'their evening', 'ask what they are up to tonight',
     ('What are you up to tonight?', "Hey :) how's your evening?")),
]
LATE = ('late at night for them', 'ask how they are doing', ('Hey, you still up?', "Can't sleep either?"))
LATER = re.compile(r"\b(?:later|tonight|after work|after class|this evening|when i'?m (?:free|off|home|done|out)"
                   r'|on my (?:lunch|break))\b', re.IGNORECASE)
ASK = re.compile(r"\b(?:hear|tell me|fill me in|catch me up|ask you|check (?:in|on|back)|update me|know how|talk about)\b",
                 re.IGNORECASE)
TOPIC = re.compile(r"\bhow ((?:the|your) [a-z][a-z' -]{1,40}?|[a-z][a-z' -]{1,40}?) (?:is|are|was|went|goes|'s) going\b",
                   re.IGNORECASE)
REMINDED = ('From your own day: {summary} It brought to mind {what} {when} ({subject}: {value}). That is from then, '
            'not from today: do not tell it as if it happened today, or where you were today. Tell them, briefly.')
INSTRUCTION = (
    'The user has not written. Write one short message to them yourself, as a text that starts a new exchange '
    '(one to three sentences, no greeting formula unless it fits your voice). Why you are writing: {reason} '
    'Stay within these facts: do not add events, places or people, and never claim to know what the user did. '
    'Reply with the message text only.'
)


@dataclass(frozen=True)
class Trigger:
    key: str
    kind: str
    reason: str
    template: str | None = None
    sources: tuple = ()


def plan_follow_ups(connection, companion, now) -> list[Trigger]:
    """A plan the user mentioned whose time has passed, without a known outcome."""
    result, history = [], from_old_chats(connection, companion['active_timeline_id'])
    for memory in eligible(connection, companion, companion['active_timeline_id'], stamp(now)):
        if memory['layer'] != 'plan' or memory['plan_status'] not in OPEN_PLANS or memory['id'] in history:
            continue
        end = memory['applies_until'] or memory['applies_from']
        if not end or not now - FOLLOW_UP_WITHIN <= parse(end) <= now - FOLLOW_UP_AFTER:
            continue
        result.append(Trigger(
            f"plan:{memory['id']}", 'follow_up', plan_reason(memory),
            f"Hey! How did the {memory['subject'][0].lower() + memory['subject'][1:]} go?", (memory['id'],)))
    return result


def plan_reason(memory: dict) -> str:
    return (f"The user told you about a plan ({memory['subject']}: {memory['value']}) and its time has passed. "
            'You do not know how it went. Ask about it warmly.')


def recent_events(connection, timeline_id, now, where) -> list[dict]:
    return many(connection, "SELECT * FROM life_events WHERE timeline_id=? AND status='committed' AND decided_at>? "
                f'AND ends_at<=? AND {where} ORDER BY decided_at DESC LIMIT 10',
                (timeline_id, stamp(now - NEWS_WITHIN), stamp(now)))


def news(connection, companion, now) -> list[Trigger]:
    """An open question in the companion's life that just settled."""
    timeline_id = companion['active_timeline_id']
    rows = recent_events(connection, timeline_id, now, "kind='thread' AND json_extract(details, '$.state')='settled'")
    return [Trigger(f"news:{row['id']}", 'news', settled_reason(connection, companion, row), None, (row['id'],))
            for row in rows]


def settled_reason(connection, companion, row: dict) -> str:
    """Why they text about a question in their life that settled (`row`), with how it began when that is on record."""
    definition = companion['version']['definition']
    began = optional(connection, "SELECT summary FROM life_events WHERE timeline_id=? AND status='committed' AND "
                     'idempotency_key=?', (row['timeline_id'], decode(row['details']).get('thread_key')))
    return news_reason(composer.said(began['summary'], definition) if began else None,
                       composer.said(row['summary'], definition))


def news_reason(opening: str | None, ending: str) -> str:
    """How it began and how it turned out, and whose it is: the user may never have heard how it began, and a chat
    about someone else's houseplant read as the same plant ("A report, since we discussed experiments...")."""
    began = f'It began a few days ago: {opening} ' if opening else ''
    return (f'Something in your own life just turned out. {began}Now: {ending} This is your own news, not about '
            'anything or anyone the user has told you about, even if the chat touched something like it. The user may '
            'not have heard how it began, so say what it was. Tell the user, the way you would text a friend.')


def words(text: str) -> set[str]:
    return {word for word in terms(text) if len(word) >= 4 and word not in COMMON}


def reminders(connection, companion, now) -> list[Trigger]:
    """Something the companion did today that touches what the user told them about themselves, or a time the two
    of them had. A memory that was in one of these texts rests for a week."""
    timeline_id = companion['active_timeline_id']
    rested = reminded(connection, timeline_id, now)
    # Their own names are in nearly every summary and many memories: they say nothing about what a day touched.
    own = {word for name in [companion['version']['definition'].get('name', ''),
                             *own_words.user_names(connection, timeline_id)] for word in words(name or '')}
    facts = [(memory, words(memory['subject']) - own, words(f"{memory['subject']} {memory['value']}") - own)
             for memory in told(eligible(connection, companion, timeline_id, stamp(now)), companion)
             if memory['layer'] in {'user_fact', 'shared_experience'} and not memory['boundary']
             and memory['id'] not in rested]
    result = []
    for row in recent_events(connection, timeline_id, now, "kind='ordinary'"):
        match = touched(words(row['summary']) - own, facts)
        if match:
            result.append(Trigger(f"reminder:{row['id']}", 'reminder', reminder_reason(row, match, companion, now),
                                  None, (row['id'], match['id'])))
    return result


def reminder_reason(row: dict, memory: dict, companion: dict, now) -> str:
    """Their day, the memory it touched and when that memory is from. The line used to open "Earlier you" before a
    summary that names them ("Earlier you Mira went to..."), and gave the memory with no day: "You had a first date
    last night", saved three weeks before, was told as last night's (real-model run of 1.5.2; A/B 2026-11-27)."""
    timezone = zone(companion['version']['timezone'])
    then = parse(memory.get('applies_from') or memory.get('stated_at') or memory['created_at']).astimezone(timezone)
    when = upkeep.days_ago(then.date(), now.astimezone(timezone).date())
    what = 'a time the two of you had' if memory['layer'] == 'shared_experience' else 'something the user told you'
    return REMINDED.format(summary=composer.said(row['summary'], companion['version']['definition']), what=what,
                           when=when if when in ('today', 'yesterday') else f'on {when}', subject=memory['subject'],
                           value=memory['value'])


def touched(found: set[str], facts: list[tuple]) -> dict | None:
    """The memory a day event touches: they share two telling words, or the word the memory is named for ("yoga" for
    a memory called Yoga). One shared word anywhere joined every event on the tester's world to some memory, lost
    keys to "couldn't afford a job" through "couldn't" (real-model run of 1.5.2). The most words in common wins."""
    best, most = None, 0
    for memory, subject, everything in facts:
        shared = found & everything
        if (len(shared) >= 2 or shared & subject) and len(shared) > most:
            best, most = memory, len(shared)
    return best


def reminded(connection, timeline_id: str, now) -> set[str]:
    """The memories a "reminded of" text used in the last week: the same one twice in two days read as a tic."""
    rows = many(connection, "SELECT facts FROM openers WHERE timeline_id=? AND kind='reminder' AND created_at>?",
                (timeline_id, stamp(now - REMINDER_REST)))
    return {source for row in rows for source in decode(row['facts']).get('sources', [])[1:]}


def silence(connection, companion, now) -> list[Trigger]:
    """Only a character with an absence trait reaches out about a long silence (C6, M4)."""
    traits = absence_traits(companion['version']['definition'])
    since = last_presence(connection, companion['active_timeline_id'])
    if not traits or since is None or now - parse(since) < SILENCE:
        return []
    intensity = NAMES[strongest(traits)]
    return [Trigger(f'silence:{since}', 'silence',
                    f'The user has not written for {round((now - parse(since)).total_seconds() / 86400)} days. Because '
                    f"of your {' and '.join(trait['name'] for trait in traits)} ({intensity}), you reach out, in "
                    'proportion and in character. You do not know why they were away and must not guess or accuse.',
                    VOICE[intensity])]


def finished(connection, companion, now) -> list[Trigger]:
    """Something the user recommended, finished in the companion's committed account."""
    rows = recommendations.finished_recently(connection, companion['active_timeline_id'], stamp(now - NEWS_WITHIN))
    result = []
    for row in rows:
        item = decode(row['details'])['recommendation']
        template = FINISHED.get(item['verdict'], FINISHED['liked it']).format(title=item['title'])
        result.append(Trigger(f"finished:{item['id']}", 'recommendation',
                              f"You just finished {item['title']}, which the user recommended to you. Your verdict: "
                              f"{item['verdict']}. Tell them, honestly and briefly. You know nothing about it beyond its "
                              'name: do not describe plot, people or details.', template, (row['id'],)))
    return result


def storyline_news(connection, companion, now) -> list[Trigger]:
    """A beat in a storyline that happened today or yesterday (companion/life/storylines.py)."""
    today = storylines.local_today(companion, now)
    return [Trigger(key, 'storyline', storylines.news_reason(beat['text'], beat['on'], today), beat['share'])
            for key, beat in storylines.fresh_beats(connection, companion, now)]


def chapter_news(connection, companion, now) -> list[Trigger]:
    """A new chapter of their life that began today or yesterday (companion/life/chapters.py)."""
    # A big turn's later stages (companion/life/big_turns.py) are news of their own.
    return [Trigger(f"chapter:{row['id']}{chapters.stage_key(row)}", 'storyline', 'Something big just changed in '
                    f"your life: {row['told']} Tell the user, the way you would text a friend.", row['share'])
            for row in chapters.fresh(connection, companion, now)]


def little_news(connection, companion, now) -> list[Trigger]:
    """Today's small moment from the Life deck (companion/life/deck.py), when its card has something to share."""
    return [Trigger(item['key'], 'storyline', f"Something small happened today: {item['told']} Tell the user, the way "
                    'you would text a friend, briefly. Do not add to what happened.', item['share'])
            for item in deck.fresh(connection, companion, now)]


def dream_news(connection, companion, now) -> list[Trigger]:
    """Last night's dream, as a morning text (companion/life/dreams.py)."""
    return [Trigger(item['key'], 'storyline', f"{item['told']} It is the morning after. Tell the user about it in a "
                    'short text, the way you would tell a friend about a weird dream. Do not add to it.', item['share'])
            for item in dreams.fresh(connection, companion, now)]


def crossed_paths(connection, companion, now) -> list[Trigger]:
    """Another companion met around town for the first time today or yesterday (companion/life/encounters.py):
    the user knows them both, so it's news worth a text."""
    result = []
    for met in encounters.crossed_paths(connection, companion, now, NEWS_WITHIN):
        other = by_id(connection, met['companion_id'])
        if other is None:
            continue
        name = other['version']['name'].strip()
        first = name.split()[0]
        result.append(Trigger(
            f"crossed:{met['key']}", 'news',
            f"Earlier you ran into {name} at {met['place']} and got talking for the first time. You know the user "
            f"knows {first} well. Tell the user about it, the way you would text a friend; you know only what you "
            'saw and talked about there, nothing about how the user knows them.',
            f"You'll never guess who I ran into at {met['place']}. {first}! We ended up talking for ages.",
            (met['key'],)))
    return result


def heard_news(connection, companion, now) -> list[Trigger]:
    """News about another companion the user knows, heard by word of mouth today or yesterday (companion/news.py):
    a friend texts the user about it, sometimes before the companion it happened to has said a word. Only what
    they were told, never anything from the user's chats."""
    key = pairs.companion_key(companion['id'])
    since = (storylines.local_today(companion, now) - timedelta(days=1)).isoformat()
    result = []
    for item in word.heard(connection, key, since):
        other = by_id(connection, pairs.companion_id(item['about']) or '')
        if other is None or item['via'] != 'word':
            continue
        first = other['version']['name'].split()[0]
        teller = word.who(connection, item['told_by'], key)
        result.append(Trigger(
            f"heard:{item['id']}", 'news',
            f"{teller} told you some news about {other['version']['name']}, who you know the user knows well: "
            f"{item['text']}. Tell the user, the way you would text a friend. You know only what {teller} told you, "
            f"and you do not know whether the user has heard yet, so don't say how they might have.",
            f"Did you hear about {first}?? {item['text']}!", (item['id'],)))
    return result


def occasion(connection, companion, now) -> list[Trigger]:
    """The user's birthday, the companion's own, or a milestone in how long they have talked: on the day.
    A circle member's birthday, and the day someone died, stay in the chat context only."""
    return [Trigger(item['key'], 'occasion', f"{item['text'][2:]} Write to the user about it, warmly and in your own "
                    'voice.', item['template']) for item in occasions.occasions(connection, companion, now)
            if item['days'] == 0 and item['kind'] not in ('circle_birthday', 'death_anniversary')]


def busy(block: dict | None) -> bool:
    return bool(block) and not block.get('holiday') and not block.get('sick_day') and block['kind'] in BUSY


def free_moment(connection, companion, now) -> tuple[str, str, object] | None:
    """(moment, what they just finished, when it began) when the companion has a natural minute to text:
    lunch, just after work or class, or a free evening. None while they are busy or asleep."""
    found = pacing.block_now(connection, companion, now)
    block = found[0] if found else None
    if block and block['kind'] in routine.RESTING:
        return None
    local = now.astimezone(zone(companion['version']['timezone']))
    if LUNCH[0] <= local.time() < LUNCH[1]:
        # A lunch break is a work or school day's; on a day off it is just midday ("stuck in the breakroom" on a
        # day off was a long run's slip).
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        working = any(busy(item) for item, _starts_at, _ends_at in
                      pacing.day_blocks(connection, companion, midnight, midnight + timedelta(days=1)))
        return 'lunch' if working else 'midday', '', local.replace(hour=LUNCH[0].hour, minute=LUNCH[0].minute,
                                                                    second=0, microsecond=0)
    if busy(block) or (block and block['kind'] == 'social'):
        return None
    ended = [(item, ends_at) for item, _starts_at, ends_at in pacing.day_blocks(connection, companion, now - AFTER, now)
             if busy(item) and now - AFTER < ends_at <= now]
    if ended:
        item, ends_at = ended[-1]
        return 'after', DONE[item['kind']], ends_at
    if EVENING[0] <= local.time() < EVENING[1]:
        return 'evening', '', local.replace(hour=EVENING[0].hour, minute=EVENING[0].minute, second=0, microsecond=0)
    return None


def promises(connection, companion, now) -> list[Trigger]:
    """The companion said they would hear about something later ("tell me how the search is going later"):
    they ask once they have a free moment, if the conversation stopped there."""
    if not CHECK_INS or not (moment := free_moment(connection, companion, now)):
        return []
    rows = many(connection, "SELECT id, role, text, created_at FROM messages WHERE timeline_id=? AND status='complete' "
                'AND active=1 AND import_id IS NULL ORDER BY seq DESC LIMIT 4', (companion['active_timeline_id'],))
    for row in rows:
        if row['role'] != 'companion' or now - parse(row['created_at']) > PROMISE_WITHIN:
            continue
        for sentence in re.split(r'(?<=[.!?])\s+|\n+', row['text']):
            if not (LATER.search(sentence) and ASK.search(sentence)):
                continue
            sentence = sentence.strip()
            topic = TOPIC.search(sentence)
            template = (f"Okay, free for a minute. How's {topic.group(1).lower()} going?" if topic
                        else "Okay, free for a minute. How's everything going?")
            return [Trigger(f"promise:{row['id']}", 'follow_up',
                            f'Earlier you told the user: "{sentence}" Now you have a free moment '
                            f"({MOMENTS[moment[0]].format(done=moment[1])}). Follow up on exactly that and ask about "
                            'it in your own words. You do not know how it is going.', template, (row['id'],))]
    return []


def check_in(connection, companion, now) -> list[Trigger]:
    """An ordinary check-in at a break in the companion's day, on seeded days and at a seeded minute."""
    if not CHECK_INS or not (found := free_moment(connection, companion, now)):
        return []
    moment, done, began = found
    local_date = began.astimezone(zone(companion['version']['timezone'])).date().isoformat()
    key = f'checkin:{local_date}:{moment}'
    rng = random.Random(f"{companion['id']}:{key}")
    if rng.random() >= CHANCE[moment] or now < began + timedelta(minutes=rng.randint(5, 50)):
        return []
    last = optional(connection, "SELECT created_at FROM messages WHERE timeline_id=? AND status='complete' "
                    'AND import_id IS NULL ORDER BY seq DESC LIMIT 1', (companion['active_timeline_id'],))
    since = (f"You last talked {round((now - parse(last['created_at'])).total_seconds() / 3600)} hours ago."
             if last else 'You have not talked yet.')
    return [Trigger(key, 'check_in',
                    f"It is {MOMENTS[moment].format(done=done)} for you and you have a free minute. {since} {CASUAL}",
                    rng.choice(CHECK_IN[moment]).format(done=done))]


def at_liberty(connection, companion, now) -> bool:
    """The companion could pick up their phone: on a break (free_moment), or simply not asleep, working,
    studying or out with people. Their own day decides, not the user's."""
    if free_moment(connection, companion, now):
        return True
    found = pacing.block_now(connection, companion, now)
    block = found[0] if found else None
    return not (block and (block['kind'] in routine.RESTING or block['kind'] == 'social' or busy(block)))


def usual_time(connection, companion, now) -> list[Trigger]:
    """The user is usually around about now (they keep starting conversations at this time of day), so the
    companion sometimes reaches out first, when they are free themselves: a lunch question at the user's
    usual lunchtime. On seeded days, at a seeded minute."""
    if not CHECK_INS or not (found := usual_hours.around_now(connection, now)):
        return []
    stretch, began = found
    key = f'usual:{began.date().isoformat()}:{stretch.start.strftime("%H:%M")}'
    rng = random.Random(f"{companion['id']}:{key}")
    if rng.random() >= USUAL_CHANCE or now < began + timedelta(minutes=rng.randint(0, 25)):
        return []
    if not at_liberty(connection, companion, now):
        return []
    moment, ask, templates = next(((moment, ask, templates) for start, until, moment, ask, templates in USUAL
                                   if start <= stretch.start < until), LATE)
    return [Trigger(key, 'usual_time',
                    f"It is {moment} ({began.strftime('%H:%M')} where they are), a time when the user often writes "
                    f'to you, and you have a free minute. Reach out first and {ask}, the way someone who knows their '
                    'rhythm would. Do not say you noticed or keep track of when they are around, never claim to '
                    'know what they are doing, and do not invent events, places or people.',
                    rng.choice(templates))]


# In priority order; later features add their own.
# What may go out while the user hasn't answered the last text: a birthday, and a trip's postcard (its afternoon
# passes otherwise).
PAST_WAITING = {'occasion', 'postcard'}
# A dinner invite comes up about one fortnight in two and waits a day or two at most, so it goes ahead of the daily
# dream and Life deck news, which otherwise took every day's text first and the invite never went out.
# A knock at the door (companion/life/together.py) happens at its minute or not at all, so it comes early; so does a
# call (companion/life/calls.py), and the text after a missed one. A next step they planned to bring up
# (companion/life/steps.py) waits for its day, so it goes ahead of the everyday news too, and so does an invitation to
# meet their people (companion/life/their_people.py), the evening they plan to propose (companion/life/wedding.py),
# and asking the user along to a big day in their circle (companion/life/big_days.py), after the news of a death
# (companion/life/loss.py) so that a funeral is never how the user first hears of it, and after the news of a baby on
# the way or a child coming home (companion/life/expecting.py), so a baby shower is never how they hear of that.
# A stage reached in what they are working toward (companion/life/aim_words.py) comes a few times a year and is news
# for a day, so it goes ahead of the invitations and the daily news, and ahead of a pastime's own milestone news, which
# it shares a key with when that milestone is what moved it.
FINDERS = [occasion, breakups.news_due, rough_patches.apology_due, trips.postcard_due, together.knock_due, calls.ring_due, calls.missed_due, moving_in.share_due, steps.ask_due, their_people.meet_due, wedding.propose_due, loss.news_due, expecting.news_due, big_days.invite_due, own_family.ask_due, love_life.spotted_due, love_life.came_out_due, shared_storylines.beats_due, plan_follow_ups, promises, finished, chapter_news, love_life.news_due, storyline_news, news, aim_words.news_due, crossed_paths, heard_news, reminders, silence,
           kitchen.invite_due, together.suggest_due, long_distance.news_due, media.recommend_due, hobbies.invite_due, hobbies.news_due, dream_news, little_news, flirty_texts.due, usual_time, check_in]


# While a rough patch of the user's making is open (companion/life/rough_patches.py) they hold back: no check-ins,
# invitations, knocks, calls or next steps of their own.
COOLED = {check_in, usual_time, together.suggest_due, together.knock_due, calls.ring_due, kitchen.invite_due,
          hobbies.invite_due, media.recommend_due, steps.ask_due, their_people.meet_due, wedding.propose_due,
          big_days.invite_due, own_family.ask_due, flirty_texts.due}


# While apart (companion/life/breakups.py) texting drops off: on a break only what the break itself brings; exes still
# say happy birthday, and may reach out about trying again.
APART = {'break': {breakups.news_due}, 'ended': {breakups.news_due, occasion}}
# The one occasion an ex still writes about: the user's birthday (not the day they first talked, a step's anniversary,
# their own birthday or a family holiday).
EX_OCCASION = 'occasion:user_birthday:'


# While they grieve (companion/life/loss.py) they make fewer plans: no plans of their own while it is raw, about half the
# days while it is heavy.
PLANS = {together.suggest_due, together.knock_due, kitchen.invite_due, hobbies.invite_due, media.recommend_due,
         usual_time, flirty_texts.due}


def apart_allows(held_back: str | None, trigger: Trigger) -> bool:
    return held_back != 'ended' or trigger.kind != 'occasion' or trigger.key.startswith(EX_OCCASION)


def candidates(connection, companion, now) -> list[Trigger]:
    timeline_id = companion['active_timeline_id']
    if first_word.asked(connection, companion):  # Told to write first: a hello, before any news or invitation.
        return [Trigger(f'{first_word.KIND}:{timeline_id}', first_word.KIND, first_word.reason(connection, companion),
                        first_word.template(companion))]
    fired = {row['trigger_key'] for row in many(connection, 'SELECT trigger_key FROM openers WHERE timeline_id=?',
                                                 (timeline_id,))}
    cool = rough_patches.cool(connection, companion, now)
    held_back = breakups.holds(connection, companion)
    allowed = APART.get(held_back)
    cool = cool or held_back == 'cool'
    grieving = loss.holds_back(connection, companion, now)
    return [trigger for finder in FINDERS if not (cool and finder in COOLED) and (allowed is None or finder in allowed)
            and not (grieving and finder in PLANS)
            for trigger in finder(connection, companion, now) if trigger.key not in fired
            and apart_allows(held_back, trigger)]


def sitting_out(connection, workspace) -> str | None:
    """Paused, or the user is just watching (companion/observer.py): either way their persona sits out."""
    if workspace['paused_at'] is not None:
        return 'paused'
    return 'watching' if observer.watching(connection) else None


def held(connection, companion, life, now, occasion: bool = False) -> str | None:
    """Why the companion should not text right now, or None. An unanswered first message holds back the next
    one, except on an occasion: a friend still says happy birthday when the last text went unanswered."""
    workspace, timeline_id = settings(connection), companion['active_timeline_id']
    if off := first_word.held(connection, companion, life) or sitting_out(connection, workspace):
        return off
    quiet = notifications.notification_settings(connection)
    if notifications.in_quiet_hours(now.astimezone(notifications.zone(workspace['user_timezone'])),
                                    quiet['quiet_start'], quiet['quiet_end']):
        return 'quiet_hours'
    version = companion['version']
    schedule, _default = routine.blocks(version['definition'])
    slot, _next = routine.current_and_next(schedule, version['timezone'], now)
    if slot and slot.block.kind in routine.RESTING:
        return 'asleep'
    if together.in_person(connection, companion, now) or story_visits.beside(connection, companion, now):
        return 'together'  # In person with the user (companion/life/together.py): nobody texts the person beside them.
    if calls.blocked(connection, companion, now):
        return 'call'  # On the phone with the user, or ringing them (companion/life/calls.py).
    last = optional(connection, "SELECT role, created_at, id FROM messages WHERE timeline_id=? AND status='complete' "
                    'AND import_id IS NULL ORDER BY seq DESC LIMIT 1', (timeline_id,))
    if last and now - parse(last['created_at']) < timedelta(hours=life['texts_gap_hours']):
        return 'recent_conversation'
    if not occasion and last and last['role'] == 'companion' and optional(
            connection, 'SELECT id FROM openers WHERE message_id=?', (last['id'],)):
        return 'waiting_for_answer'
    sent = one(connection, 'SELECT COUNT(*) AS n FROM openers WHERE timeline_id=? AND created_at>?',
               (timeline_id, stamp(now - timedelta(days=1))))['n']
    if sent >= life['texts_daily']:
        return 'daily_cap'
    return None if away.allowed(connection, now) else 'away_cap'


def turns(connection) -> list[str]:
    """Whose turn it is to be considered: the main companion, then whoever texted first least recently,
    so a long list of companions shares the allowance instead of the first few using it up."""
    rows = many(connection, 'SELECT c.id FROM companions c ORDER BY c.id=? DESC, (SELECT MAX(o.created_at) '
                'FROM openers o JOIN timelines t ON t.id=o.timeline_id WHERE t.companion_id=c.id) IS NOT NULL, '
                '(SELECT MAX(o.created_at) FROM openers o JOIN timelines t ON t.id=o.timeline_id '
                'WHERE t.companion_id=c.id), c.created_at', (main_id(connection),))
    return [row['id'] for row in rows]


class Openers:
    """Decides and writes the companion's first messages for one process."""

    def __init__(self, database, vault, provider, scheduler):
        self.database = database
        self.vault = vault
        self.provider = provider
        self.scheduler = scheduler
        # Voice notes (companion/voice/notes.py), set by the app; without it every first text is a text.
        self.voice = None
        # When the model last wrote an unusable first text, by (companion id, trigger key).
        self.unusable: dict[tuple[str, str], object] = {}

    async def check(self, only: str | None = None) -> dict:
        """At most one first message per check, from whichever companion has a reason and is free to send it.
        The state reported when nobody texts is the focus companion's. `only`: just this companion, right after the
        user told them to write first (companion/first_word.py)."""
        now = self.database.clock.now()
        if only:
            return await self.check_one(only, now)
        with self.database.connect() as connection:
            order = turns(connection)
        if not order:
            return {'state': 'no_companion', 'message': None}
        first = None
        for companion_id in order:
            result = await self.check_one(companion_id, now)
            if result['state'] in {'sent', 'interrupted'}:
                return result
            first = first or result
        return first

    async def check_one(self, companion_id: str, now) -> dict:
        with self.database.connect() as connection:
            companion = by_id(connection, companion_id)
            if companion is None:
                return {'state': 'no_companion', 'message': None}
            life = one(connection, 'SELECT * FROM life_settings WHERE id=1')
            reason = held(connection, companion, life, now)
            occasions_only = reason == 'waiting_for_answer' and not held(connection, companion, life, now, True)
            if reason and not occasions_only:
                return {'state': reason, 'message': None}
            config = config_for(connection, CHAT)
            found = [trigger for trigger in candidates(connection, companion, now)
                     if not occasions_only or trigger.kind in PAST_WAITING]
            if not found and reason:
                return {'state': reason, 'message': None}
        for trigger in found:
            if trigger.kind == 'call':
                rung = self.ring(companion, trigger, now)
                if rung:
                    return rung
                continue
            if trigger.template is None and (config is None or self.resting(companion_id, trigger, now)):
                continue
            try:
                sent = await self.send(companion, trigger, config, now)
            except BackgroundInterrupted:
                return {'state': 'interrupted', 'message': None}
            if sent:
                return sent
        return {'state': 'nothing', 'message': None}

    async def send(self, companion, trigger, config, now) -> dict | None:
        """Write the message and save it; now and then it goes as a voice note (companion/voice/notes.py)."""
        engine = self.voice.plan(companion, trigger.key, now) if self.voice else None
        text, wording = await self.write(companion['id'], trigger, config, now, voice=engine is not None)
        if not text:
            self.unusable[companion['id'], trigger.key] = now
            return None
        note = await self.voice.record(companion, engine, text) if engine else None
        return self.save(companion, trigger, text, wording, now, note)

    def ring(self, companion, trigger, now) -> dict | None:
        """They call the user (companion/life/calls.py): no text is written; the chat strip shows the ring."""
        with self.database.connect(write=True) as connection:
            latest = by_id(connection, companion['id'])
            if latest is None or held(connection, latest, one(connection, 'SELECT * FROM life_settings WHERE id=1'),
                                      now):
                return None
            found = calls.ring(connection, latest, trigger, now)
            focus = current(connection)
        if found is None:
            return None
        return {'state': 'sent', 'kind': 'call', 'message': None, 'companion_id': latest['id'],
                'focus': bool(focus and focus['id'] == latest['id'])}

    def resting(self, companion_id, trigger, now) -> bool:
        tried = self.unusable.get((companion_id, trigger.key))
        return tried is not None and now - tried < RETRY_AFTER

    async def write(self, companion_id, trigger, config, now, voice=False) -> tuple[str | None, str]:
        with self.database.connect() as connection:
            companion = by_id(connection, companion_id)
        fallback = voiced(trigger.template, companion['version']['definition'])
        if config is None:
            return fallback, 'template'
        with self.database.connect() as connection:
            packet = context.build(connection, companion, now, config['context_tokens'] - config['max_output_tokens'])
            ask = prompt_library.text(connection, 'first-texts', reason=trigger.reason)
            if voice:
                ask += ' ' + prompt_library.text(connection, 'voice-notes')
        messages = asking(packet['messages'], ask)
        text = []
        try:
            async with self.scheduler.reserve(config, OPENER) as lease:
                async for chunk in self.provider.stream(config, key_for(self.vault, config), packet['system'],
                                                        messages):
                    if lease.stop.is_set():
                        raise BackgroundInterrupted()
                    text.append(chunk.text)
                    if chunk.finish_reason in INCOMPLETE:
                        return fallback, 'template'
        except BackgroundInterrupted:
            raise
        except DomainError:
            return fallback, 'template'
        written = texting.unquoted(''.join(text))
        if in_character.applies('', companion['version']['definition']):
            written = in_character.clean(written)
        with self.database.connect() as connection:
            fresh = bool(written) and len(written) <= MAX_LENGTH and not repeats(
                connection, companion['active_timeline_id'], written)
        return (written, 'model') if fresh else (fallback, 'template')

    def save(self, companion, trigger, text, wording, now, note=None) -> dict:
        """Save the message (with its voice note, if it has one); a note for a message not sent is thrown away."""
        result = self.store(companion, trigger, text, wording, now, note)
        if result['state'] != 'sent' and self.voice:
            self.voice.discard(note)
        return result

    def store(self, companion, trigger, text, wording, now, note) -> dict:
        from companion.conversation import message_view, next_seq
        timestamp = stamp(now)
        with self.database.connect(write=True) as connection:
            latest = by_id(connection, companion['id'])
            if latest is None:
                return {'state': 'superseded', 'message': None}
            timeline_id = latest['active_timeline_id']
            # The world moved on while the message was written: the user wrote, or the timeline or
            # character changed. Try again on the next check.
            if (timeline_id != companion['active_timeline_id'] or latest['active_version_id'] != companion[
                    'active_version_id'] or held(connection, latest, one(
                    connection, 'SELECT * FROM life_settings WHERE id=1'), now, trigger.kind in PAST_WAITING)
                    or optional(connection, 'SELECT id FROM openers WHERE timeline_id=? AND trigger_key=?',
                                (timeline_id, trigger.key))):
                return {'state': 'superseded', 'message': None}
            message_id = identifier()
            connection.execute(
                'INSERT INTO messages (id, timeline_id, seq, role, text, reply_to, status, active, '
                'character_version_id, memory_revision, created_at, completed_at) '
                "VALUES (?, ?, ?, 'companion', ?, NULL, 'complete', 1, ?, ?, ?, ?)",
                (message_id, timeline_id, next_seq(connection, timeline_id), text, latest['active_version_id'],
                 settings(connection)['memory_revision'], timestamp, timestamp))
            connection.execute('INSERT INTO openers (id, timeline_id, trigger_key, kind, facts, message_id, wording, '
                               'created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                               (identifier(), timeline_id, trigger.key, trigger.kind,
                                encode({'reason': trigger.reason, 'sources': list(trigger.sources)}), message_id,
                                wording, timestamp))
            if note:
                self.voice.attach(connection, message_id, note, timestamp)
            notifications.enqueue_message(connection, message_id, timestamp)
            away.record(connection, 'companion', timeline_id, message_id, timestamp)
            row = one(connection, 'SELECT * FROM messages WHERE id=?', (message_id,))
            self_facts.note(connection, row, timestamp)
            own_plans.note(connection, row, latest, timestamp)
            settle(connection, latest, row, trigger, timestamp)
            focus = current(connection)
            [view] = voice_notes.decorate(connection, [message_view(row)])
        return {'state': 'sent', 'kind': trigger.kind, 'message': view, 'companion_id': latest['id'],
                'focus': bool(focus and focus['id'] == latest['id'])}


def settle(connection, companion, row, trigger, timestamp):
    """What a first text sets going once it is sent: an invitation booked, an ask opened, a proposal evening."""
    if trigger.kind == 'dinner_invite':
        kitchen.settle_invite(connection, companion, row, trigger, timestamp)
    if trigger.kind == 'hobby_invite':
        hobbies.settle_invite(connection, companion, row, trigger, timestamp)
    for module in (together, steps, their_people, wedding, big_days, breakups, moving_in, own_family,
                   shared_storylines):
        if trigger.kind in module.SETTLES:
            module.settle(connection, companion, row, trigger, timestamp)


def asking(messages: list[dict], ask: str) -> list[dict]:
    """The chat with the reason to text first added as a note in brackets after its last message."""
    messages, ask = list(messages), '(' + ask + ')'
    if messages and messages[-1]['role'] == 'user':
        messages[-1] = {'role': 'user', 'content': messages[-1]['content'] + '\n\n' + ask}
    else:
        messages.append({'role': 'user', 'content': ask})
    return messages


def plain(text: str) -> str:
    return ' '.join(re.sub(r"[^\w\s]", ' ', text.casefold()).split())


def repeats(connection, timeline_id, text: str) -> bool:
    """A model can copy one of its own earlier messages word for word when the context recalls it (a check-in
    from weeks ago about news that is no longer new); such a message is not sent again."""
    words = plain(text)
    opening = words[:REPEAT_OPENING]
    for row in many(connection, "SELECT text FROM messages WHERE timeline_id=? AND role='companion' "
                    "AND status='complete' ORDER BY seq DESC LIMIT ?", (timeline_id, REPEAT_WINDOW)):
        earlier = plain(row['text'])
        if earlier == words or (len(opening) == REPEAT_OPENING and earlier[:REPEAT_OPENING] == opening):
            return True
    return False


def voiced(template: str | None, definition: dict) -> str | None:
    """A fixed message in the character's typing style: all lowercase sentences for a voice that avoids
    capitals ("finally done with work for today"). The model phrases most messages; this covers the rest."""
    if not template or not texting.LOWERCASE.search(definition.get('voice') or ''):
        return template
    text = re.sub(r"(^|[.!?]\s+)([A-Z])(?=[a-z' ])", lambda match: match.group(1) + match.group(2).lower(), template)
    return re.sub(r"\bI(?=\b|')", 'i', text)


def opener_for(connection, message_id) -> dict | None:
    return optional(connection, 'SELECT kind, wording, created_at FROM openers WHERE message_id=?', (message_id,))
