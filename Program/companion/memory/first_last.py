"""The first time, the last time: a question about when something first or last happened is answered by date.

Memory search looks for shared words and ignores order, so "when did we first go to the noodle place?" used to bring
back some mention of noodles, not the first. When the user asks about a first or last time, this module reads by rule,
with no model, which of the two they mean and what it is about (`asked`), and finds it by date (`lines`):

- Real events before talk: outings, visits, trips and Story scenes the two of them had (by the day they happened), then
  a saved memory that says it is the first itself ("First date with Mira"), then what came up in chat.
- The talk under way does not count, and neither do earlier questions of the same kind or the replies to them.
- "Talk" and "meet" are about the two of them: the first or last thing said, and the first or last time in person.
- Nothing is added when the question does not say what it is about, or when a word it turns on never came up.

Each line opens with a short label, so a companion knows it is the first and not one of many. The pool is the one recall
already uses (memory/context.py `offer_recalled`), so deleted, excluded and other-timeline items never reach it.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from companion.clock import parse, zone
from companion.database import many
from companion.memory.earlier import TALK_GAP, cut
from companion.memory.retrieval import terms

FIRST, LAST = 'first', 'last'
MOST_EVENTS = 2  # Of MOST lines; talk fills the rest.
MOST = 3
CUT = 240

# "Last night" and "the last few days" are times, "my first name" and "the last piece" are not about a time at all.
NOT_A_TIME = (r"(?!(?:night|evening|morning|afternoon|week|weekend|month|year|spring|summer|fall|autumn|winter|"
              r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|few|couple|one|two|three|bit|piece|bite|drop|names?|minute|"
              r"second|place|floor|of|all)s?\b|things?\b(?! (?:that |i |you |we )))")
WHICH = r"(?P<which>first|last|latest|most recent)"
OWNER = r"(?:our|my|your|the|his|her|their|[\w-]+'s)"
WHEN = r"(?:when|where|how|what|who|which)"
# "The first time we went to the pits", "last time you cooked".
TIME = re.compile(rf"\b{WHICH}(?: ever)? time\b(?: that\b| when\b)?(?P<about>[^,;:?!.\n]*)", re.IGNORECASE)
# "When did we last eat sushi", "what film did we first watch", "remember when we first talked".
VERB = re.compile(rf"\b{WHEN}\b(?:(?P<what>[^,;:?!.\n]*?)\b(?:did|have|has|had)\b(?P<who>[^,;:?!.\n]*?)|"
                  rf" (?:we|you|i|he|she|they)(?: two)? )\b{WHICH}\s+"
                  rf"{NOT_A_TIME}(?P<about>[^,;:?!.\n]+)", re.IGNORECASE)
# "What was our first date like", "remember our first kiss".
NOUN = re.compile(rf"\b(?:{WHEN}\b[^,;:?!.\n]*?(?:\b(?:was|were|did)|'s)\b|remember|recall|forg[eo]t)\b[^,;:?!.\n]*?"
                  rf"\b{OWNER} (?:very )?{WHICH}\s+{NOT_A_TIME}(?P<about>[^,;:?!.\n]+)", re.IGNORECASE)
# "How long has it been since we went swimming".
SINCE = re.compile(r"\bhow long\b[^,;:?!.\n]*\bsince\b(?P<about>[^,;:?!.\n]+)", re.IGNORECASE)
# What makes "the first time ..." a question about it, not a remark.
CUE = re.compile(rf"\?|\b(?:{WHEN}|remember|recall|forgot|forget|tell me|remind me)\b", re.IGNORECASE)
# Talk of what is coming ("our first stop tomorrow"), or of right now ("is this your first time here").
NOT_PAST = re.compile(r"\b(?:will|won't|gonna|going to|tomorrow|tonight|next|upcoming|should|shall|"
                      r"(?:is|are) (?:this|it|that|you|we)|for the (?:first|last) time)\b|\b\w+'ll\b", re.IGNORECASE)
# Where what it is about ends: "the first time you came to mine and didn't tell me".
ENDS = re.compile(r"\b(?:and|but|because|cause|so|before|after)\b.*", re.IGNORECASE)
CONTRACTION = re.compile(r"(?:n't|'(?:ve|re|ll|d|m))$")
SENTENCE = re.compile(r'(?<=[.!?…])\s+|\n+')

# Whose place it is, as one word: "mine" and "my place" from the user are "your place" from the companion.
HERS, THEIRS = 'usersplace', 'companionsplace'
HOME = r'(?:place|home|house|flat|apartment)'
MINE = re.compile(rf"\bmy (?:own )?{HOME}\b|\b(?:to|at|over) mine\b", re.IGNORECASE)
YOURS = re.compile(rf"\byour (?:own )?{HOME}\b|\b(?:to|at|over) yours\b", re.IGNORECASE)
USERS = re.compile(rf"\bthe user's (?:own )?{HOME}\b", re.IGNORECASE)

IRREGULAR = {'went': 'go', 'gone': 'go', 'came': 'come', 'ate': 'eat', 'eaten': 'eat', 'met': 'meet', 'saw': 'see',
             'seen': 'see', 'spoke': 'speak', 'spoken': 'speak', 'said': 'say', 'told': 'tell', 'did': 'do', 'done': 'do',
             'made': 'make', 'took': 'take', 'taken': 'take', 'gave': 'give', 'given': 'give', 'got': 'get',
             'gotten': 'get', 'swam': 'swim', 'swum': 'swim', 'sang': 'sing', 'sung': 'sing', 'drank': 'drink',
             'drunk': 'drink', 'slept': 'sleep', 'fought': 'fight', 'bought': 'buy', 'wore': 'wear', 'worn': 'wear',
             'wrote': 'write', 'written': 'write', 'held': 'hold', 'drove': 'drive', 'driven': 'drive', 'ran': 'run',
             'won': 'win', 'lost': 'lose', 'broke': 'break', 'broken': 'break', 'felt': 'feel', 'thought': 'think',
             'knew': 'know', 'known': 'know', 'brought': 'bring', 'left': 'leave', 'kept': 'keep', 'heard': 'hear',
             'sent': 'send', 'called': 'call', 'cried': 'cry', 'rode': 'ride', 'danced': 'dance'}
# Words that do not say what the question is about.
WEAK = frozenset('''go come do have get be see say tell make take give know think want like feel use try let put keep start
    begin happen remember recall forget ever even just really actually again together time thing something anything someone
    way place spot day long ago since up out over down off back here there both also very much more other each own all any some not
    no yes ok okay please last first latest did does was were had has can could would am i'm you're we're it's that's
    how why us mention mentioned ourselves yourself myself too still already now then honestly exactly like'''.split())
TALK = frozenset(('talk', 'text', 'messag', 'speak', 'chat', 'writ', 'convers'))
MEET = frozenset(('meet', 'met'))
IN_PERSON = frozenset(('person', 'hang'))
# "When did you first tell me about it" is about what was said, not about when it was done.
TOLD = re.compile(r"\b(?:tell|told|say|said|mention(?:ed)?|bring up|brought up|hear|heard|talk(?:ed)? about)\b", re.IGNORECASE)
EACH_OTHER = re.compile(r"\b(?:see|saw|seen) (?:each other|you|me)\b|\b(?:hang|hung) out\b|\bin person\b", re.IGNORECASE)


@dataclass(frozen=True)
class Asked:
    """What a question about a first or last time asks for: `which`, and the words it is about. `kind` is 'talk',
    'meet' or 'in person' when it is about the two of them, 'told' when it is about something said."""
    which: str
    about: frozenset
    kind: str = ''
    said: tuple = ()  # (stem, the word as asked)


@dataclass
class Found:
    """What there is to look through: `events` is the days each memory of something they did happened on."""
    memories: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    stories: list = field(default_factory=list)
    events: dict = field(default_factory=dict)


def stem(word: str) -> str:
    word = word.removesuffix("'s").removesuffix("'")
    word = IRREGULAR.get(word, word)
    if len(word) > 4 and word.endswith('ies'):
        return word[:-3] + 'y'
    for ending in ('ing', 'ed'):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[:-len(ending)]
            word = word[:-1] if len(word) > 3 and word[-1] == word[-2] and word[-1] not in 'ls' else word
            break
    else:
        if word.endswith('es') and word[:-2].endswith(('s', 'x', 'ch', 'sh')):
            word = word[:-2]
        elif word.endswith('s') and len(word) > 3 and not word.endswith(('ss', 'us', 'is')):
            word = word[:-1]
    return word[:-1] if len(word) > 3 and word.endswith('e') else word


WEAK_STEMS = frozenset(stem(word) for word in WEAK) | WEAK


def placed(text: str, role: str) -> str:
    """The text with "my place" and "your place" named for whose it is. `role` is who says it; a memory ('memory') is
    told to the companion, so "your place" there is the companion's."""
    text = (text or '').replace('’', "'")
    mine, yours = (HERS, THEIRS) if role == 'user' else (THEIRS, HERS)
    if role == 'memory':
        mine, yours = HERS, THEIRS
        text = USERS.sub(HERS, text)
    return YOURS.sub(f' {yours} ', MINE.sub(f' {mine} ', text))


def stems(text: str, role: str) -> set[str]:
    return {stem(word) for word in terms(placed(text, role))}


def subject(which: str, about: str) -> Asked | None:
    said = {stem(word): word for word in terms(placed(ENDS.sub('', about), 'user')) if not CONTRACTION.search(word)}
    strong = frozenset(word for word in said if word not in WEAK_STEMS | IN_PERSON)
    if not strong - MEET and (strong or EACH_OTHER.search(about)):
        return Asked(which, frozenset(), 'meet' if strong and not EACH_OTHER.search(about) else 'in person')
    if strong and not strong - TALK:
        return Asked(which, frozenset(), 'talk')
    strong -= TALK
    return Asked(which, strong, 'told' if TOLD.search(about) else '', tuple(sorted(said.items()))) if strong else None


def asked(query: str, loose: bool = False) -> Asked | None:
    """The first or last time a message asks about, or None. `loose` takes the words a companion asks to look up
    ("first time at the pits", memory/look_back.py) without needing a question around them."""
    for sentence in SENTENCE.split((query or '').replace('’', "'")):
        if NOT_PAST.search(sentence) or not (loose or CUE.search(sentence)):
            continue
        if found := read(sentence):
            return found
    return None


def read(sentence: str) -> Asked | None:
    if match := SINCE.search(sentence):
        return subject(LAST, match['about'])
    for pattern in (TIME, VERB, NOUN):
        if match := pattern.search(sentence):
            parts = match.groupdict()
            which = FIRST if match['which'].lower() == FIRST else LAST
            return subject(which, ' '.join(parts.get(name) or '' for name in ('what', 'who', 'about')))
    return None


def before_this_talk(messages: list[dict], now) -> list[dict]:
    """The messages said before the talk under way: back from `now`, a gap longer than TALK_GAP ends it."""
    later = now
    for index in range(len(messages) - 1, -1, -1):
        said = parse(messages[index]['created_at'])
        if later - said > TALK_GAP:
            return messages[:index + 1]
        later = said
    return []


def about_it(messages: list[dict]) -> list[dict]:
    """The messages without earlier questions about a first or last time and the replies to them."""
    questions = {message['id'] for message in messages if message['role'] == 'user' and asked(message['text'])}
    return [message for message in messages
            if message['id'] not in questions and message.get('reply_to') not in questions]


def event_days(connection, memories: list[dict]) -> dict[str, list[str]]:
    """The days each memory of time together happened on, by memory id. A memory edited or merged since keeps its
    event's days, and one can stand for several visits to the same place (companion/story_visits.py)."""
    days = {}
    for query in ('SELECT memory_id, local_date AS day FROM outings WHERE memory_id IS NOT NULL',
                  'SELECT memory_id, start_date AS day FROM trips WHERE memory_id IS NOT NULL',
                  'SELECT memory_id, local_date AS day FROM story_visits WHERE memory_id IS NOT NULL'):
        for row in many(connection, query):
            days.setdefault(row['memory_id'], []).append(row['day'])
    later = {}
    for row in many(connection, 'SELECT id, supersedes_id, merged_into_id FROM memories '
                    'WHERE supersedes_id IS NOT NULL OR merged_into_id IS NOT NULL'):
        if row['supersedes_id']:
            later.setdefault(row['supersedes_id'], row['id'])
        if row['merged_into_id']:
            later[row['id']] = row['merged_into_id']
    kept, found = {memory['id'] for memory in memories}, {}
    for identity, when in days.items():
        seen = set()
        while identity not in kept and identity in later and identity not in seen:
            seen.add(identity)
            identity = later[identity]
        if identity in kept:
            found[identity] = sorted([*found.get(identity, []), *when])
    return found


def local_day(at: str, timezone: str) -> str:
    return at if len(at) <= 10 else parse(at).astimezone(zone(timezone)).date().isoformat()


def turns_on(about: frozenset, texts: list[set]) -> frozenset:
    """The words an item has to say: all of them, or the rarest when no item says them all. None when one of them
    never came up: then there is nothing to tell about it."""
    if any(about <= words for words in texts):
        return about
    count = Counter(word for words in texts for word in words & about)
    if any(not count[word] for word in about):
        return frozenset()
    return frozenset([min(sorted(about), key=lambda word: count[word])])


def pick(items: list[tuple], which: str, limit: int) -> list[tuple]:
    """The earliest or latest `limit` of (when, ...), the one asked for first."""
    return sorted(items, key=lambda item: item[0], reverse=which == LAST)[:limit]


def lines(question: Asked, found: Found, now, timezone: str) -> list[tuple[str, str]]:
    """(id, line) of what answers the question, best first, at most MOST."""
    messages = before_this_talk(found.messages, now)
    if question.kind not in ('', 'told'):
        return together(question, found, messages, timezone)
    messages = about_it(messages)
    memory_words = {memory['id']: stems(f"{memory['subject']}: {memory['value']}", 'memory')
                    for memory in found.memories}
    message_words = {message['id']: stems(message['text'], message['role']) for message in messages}
    story_words = {story['id']: stems(story['text'], 'memory') for story in found.stories}
    needed = turns_on(question.about, [*memory_words.values(), *message_words.values(), *story_words.values()])
    if not needed:
        return []
    this = 'this' if needed == question.about else f'“{dict(question.said)[min(needed)]}”'
    named, result = ([], []) if question.kind == 'told' else in_life(question, found, needed, story_words, this, timezone)
    if named and not result:
        return named  # "First date with Mira" says it; the first mention of any date would only cloud it.
    result = [*named, *result]
    said = [(message['created_at'], message, around(message['text'], message['role'], needed))
            for message in messages if needed <= message_words[message['id']]]
    return result + [mention(question, index, f'{this} came up in chat', item, timezone) for index, item
                     in enumerate(pick(said, question.which, max(1, MOST - len(result))))]


def in_life(question: Asked, found: Found, needed: frozenset, story_words: dict, this: str,
            timezone: str) -> tuple[list, list]:
    """The lines of a memory that calls it the first, and of what happened, by day."""
    events = [event for event in happened(question, found, timezone) if needed <= event[2]]
    events += [(story['day'], (story['id'], story['text']), story_words[story['id']]) for story in found.stories
               if needed <= story_words[story['id']]]
    result = [(item[0], labelled(question, index, f'{this} happened', day, item[1])) for index, (day, item, _words)
              in enumerate(pick(events, question.which, MOST_EVENTS))]
    return own_words(question, found, needed, {identity for identity, _text in result}, timezone), result


def together(question: Asked, found: Found, messages: list[dict], timezone: str) -> list[tuple[str, str]]:
    """The first or last time the two of them met in person, or the first or last thing said between them. How they
    first met can be either, so both are told."""
    result = []
    if question.kind != 'talk':
        result = [(item[0], labelled(question, index, 'you two were together in person', day, item[1]))
                  for index, (day, item, _words) in enumerate(pick(
                      [event for event in happened(question, found, timezone) if event[0] and event[1][0] in found.events],
                      question.which, MOST_EVENTS))]
    if question.kind == 'talk' or (question.kind == 'meet' and question.which == FIRST):
        said = pick([(message['created_at'], message, message['text']) for message in messages], question.which, 1)
        result += [mention(question, 0, 'you two talked', item, timezone) for item in said]
    return result


def happened(question: Asked, found: Found, timezone: str) -> list[tuple]:
    """(day, (id, text), words) of what the two of them did, by the day it happened, and of what the user dated
    themselves. Those keep whole passages of a scene, so only their subject says what they are about."""
    events = []
    for memory in found.memories:
        days, text = found.events.get(memory['id']), f"{memory['subject']}: {memory['value']}"
        if not days and memory['layer'] == 'shared_experience' and memory['applies_from']:
            days, text = [local_day(memory['applies_from'], timezone)], memory['subject']
        if days:
            day = days[0] if question.which == FIRST else days[-1]
            events.append((day, (memory['id'], told_on(memory, day, days, memory['id'] in found.events)),
                           stems(text, 'memory')))
    return events


def told_on(memory: dict, day: str, days: list[str], event: bool) -> str:
    """An event's memory as told for `day`. One that stands for several days names only one of them, so for another
    its subject is told: "A walk together at the old wall", not "... on Friday, November 6"."""
    if not event:
        return f"{memory['subject']}: {memory['value']}"
    on = date.fromisoformat(day)
    return memory['value'] if len(set(days)) == 1 or f'{on:%B} {on.day}' in memory['value'] else memory['subject']


def calls_it_first(text: str, needed: frozenset) -> bool:
    """Whether a text calls it the first itself: "our first date", "kissed for the first time"."""
    for sentence in SENTENCE.split(text.replace('’', "'")):
        words = [stem(word) for word in terms(sentence)]
        if any(word == FIRST and (words[index + 1:index + 2] == ['tim'] and needed <= set(words)
                                  or needed <= set(words[index + 1:index + 1 + len(needed)]))
               for index, word in enumerate(words)):
            return True
    return False


def own_words(question: Asked, found: Found, needed: frozenset, skip: set[str], timezone: str) -> list[tuple[str, str]]:
    """The earliest saved memory that calls it the first itself ("First date with Mira"). "Last" in one is mostly
    "last night"."""
    if question.which == LAST:
        return []
    named = [(memory['stated_at'], memory) for memory in found.memories
             if memory['layer'] == 'shared_experience' and memory['id'] not in skip
             and calls_it_first(f"{memory['subject']}. {memory['value']}", needed)]
    return [(memory['id'], f"- Shared experience: {memory['subject']}: {cut(memory['value'], CUT)} "
                           f"(noted {weekday(local_day(at, timezone))})") for at, memory in pick(named, question.which, 1)]


def weekday(day: str) -> str:
    return f'{date.fromisoformat(day):%A} {day}'


def opening(question: Asked, index: int, what: str) -> str:
    """The label of a line: the one asked for, or one that came after the first or before the last."""
    if index:
        return 'Then again' if question.which == FIRST else 'The time before that'
    return f'The {question.which} time {what}'


def labelled(question: Asked, index: int, what: str, day: str, text: str) -> str:
    known = '' if index else ', as far as you know'
    return f"- {opening(question, index, what)}{known} ({weekday(day)}): {cut(' '.join(text.split()), CUT)}"


def mention(question: Asked, index: int, what: str, item: tuple, timezone: str) -> tuple[str, str]:
    at, message, text = item
    when = parse(at).astimezone(zone(timezone)).strftime('%A %Y-%m-%d %H:%M')
    who = 'the user' if message['role'] == 'user' else 'you'
    before = ' before this talk' if question.which == LAST and not index else ''
    return message['id'], f"- {opening(question, index, what)}{before} ({when}, {who} said): " \
                          f"{cut(' '.join(text.split()), CUT)}"


def around(text: str, role: str, needed: frozenset) -> str:
    """The message from the first sentence that says one of the words."""
    parts = SENTENCE.split(text)
    start = next((index for index, part in enumerate(parts) if needed & stems(part, role)), 0)
    return ' '.join(parts[start:])
