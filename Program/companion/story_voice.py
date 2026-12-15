"""How the user writes their own lines in the Story, read from their own typing (1.6.2). Rules only, no model.

The app's rules about the user's line were written for one way of writing: "I pick the lock", with what is said in
quotes. People write their own character other ways, and a rule that reads only "I" misses them (the primary tester,
1.6.1, writes "*she looks at the tins*" and "Luna takes Chacha in her arms": nothing she tried was ever rolled, and
what she said aloud, left bare beside the asterisks, could have been). Two things are read here:

- **Where the doing is** (`doing`): when a line keeps what is done between asterisks, only that is the doing and the
  rest is talk; otherwise the whole line is, less what is in quotes. A user who writes that way as a habit has even
  "*she nods*" read so.
- **Who the user is in it** (`voice`): always "I"; their Persona's name whenever it is the one doing something
  ("Luna tries to…"); and "she", "he" or "they", by the gender their Persona page gives, for a user whose own recent
  lines are written in the third person, when nobody else who could be meant has been named since the user last was
  (`clear`). When that is in doubt it is not the user: a rule that stays out is quiet, one that is wrong is not.

Used by companion/story_attempts.py ("When you try something").
"""
import re

from companion.database import many, optional

QUOTED = re.compile(r'"[^"]*"|“[^”]*”|«[^»]*»')
ASTERISKS = re.compile(r'\*([^*]+)\*')
ACTION_WORDS = 3  # "*she looks around*" is something done; "*really*" is only stress.
RECENT = 30  # The user's own latest lines their way of writing is read from,
STEADY = 2   # and how many of them it takes to call it theirs.
PRONOUNS = {'woman': 'she', 'man': 'he', 'nonbinary': 'they'}  # Not known: no pronoun is read as the user.
OWN = {'she': ('her', 'her', 'herself'), 'he': ('his', 'him', 'himself'), 'they': ('their', 'them', 'themsel(?:f|ves)')}
SENTENCE_END = re.compile(r'[.!?…\n]')
WORD = re.compile(r"[A-Za-z][\w’'-]*")
I_DOES = re.compile(r"(?<![\w'’])I(?:['’]\w+)?\s+\w")
# How a sentence may open without its first word being anybody's name.
OPENERS = frozenset(
    'a about above across after again all almost already also although an and another around as at back because '
    'before behind below beside between both but by carefully down each even every finally first for from here how '
    'if in inside instead into its just later maybe meanwhile next no not nothing now of oh ok okay on once one only '
    'or out outside over perhaps since so some soon still that the then there these this those though through to '
    'today together tonight too under until up well what when where while with without yes yet '
    'he her his i it my our she their they we you your'.split())


def spans(text: str) -> list[str]:
    return [found.group(1) for found in ASTERISKS.finditer(text)]


def acted(text: str) -> bool:
    """Whether the line keeps something done between asterisks, not only a stressed word."""
    return any(len(span.split()) >= ACTION_WORDS for span in spans(text))


def doing(text: str, starred: bool = False) -> str:
    """The part of the user's line that is what they do: what is between asterisks when the line is written that
    way (or has any, for a user who writes that way: `starred`), else all of it, and never what is said in quotes."""
    found = spans(text)
    if found and (starred or acted(text)):
        text = '\n'.join(found)
    return QUOTED.sub(' … ', text)


def names_of(persona: dict | None) -> list[str]:
    """The user's name as they may write it: in full, and its first word."""
    full = ' '.join(((persona or {}).get('name') or '').split())
    found = dict.fromkeys(name for name in (full, full.split()[0] if full else '') if len(name) > 1)
    return [name for name in found if name.lower() not in OPENERS]  # A persona called "You" is not a name to read.


def subject(names: list[str], pronoun: str | None) -> re.Pattern | None:
    """Someone doing something, by one of these names or this pronoun: "Luna takes", "she looks"."""
    words = [re.escape(name) for name in names] + ([pronoun] if pronoun else [])
    return re.compile(rf"(?<![\w'’-])(?:{'|'.join(words)})\s+\w", re.IGNORECASE) if words else None


def recent(connection) -> list[str]:
    """The user's own latest lines in the Story, the one being answered among them."""
    return [row['text'] for row in many(
        connection, "SELECT text FROM story_messages WHERE role='user' AND status='complete' ORDER BY seq DESC LIMIT ?",
        (RECENT,))]


def third_person(lines: list[str], names: list[str], pronoun: str | None, starred: bool) -> bool:
    """Whether the user writes their own character as "she" / "Luna", going by their latest lines: more of them
    than are written as "I", and more than a stray one."""
    theirs = subject(names, pronoun)
    if not theirs:
        return False
    first = third = 0
    for line in lines:
        done = doing(line, starred)
        if I_DOES.search(done):
            first += 1
        elif theirs.search(done):
            third += 1
    return third >= STEADY and third > first


def others(view: dict) -> dict:
    """Who else is in the scene, by first name in small letters, with the pronoun each goes by ('' when unknown)."""
    known = {}
    for item in view.get('companions', ()):
        known[item['name'].split()[0].lower()] = (item.get('pronouns') or '').split('/')[0]
    for person in view.get('people', ()):
        sheet = person['sheet']
        for name in filter(None, (sheet.get('name'), (sheet.get('full') or '').split()[0] if sheet.get('full') else '')):
            known[name.lower()] = (sheet.get('pronouns') or '').split('/')[0]
    return known


def voice(connection, view: dict) -> dict:
    """How this user writes themself: {'names', 'pronoun', 'third', 'starred', 'others'}."""
    persona = optional(connection, 'SELECT name, gender FROM persona WHERE id=1')
    names = names_of(persona)
    pronoun = PRONOUNS.get((persona or {}).get('gender') or '')
    lines = recent(connection)
    starred = sum(acted(line) for line in lines) >= STEADY
    return {'names': names, 'pronoun': pronoun, 'third': third_person(lines, names, pronoun, starred),
            'starred': starred, 'others': others(view)}


def could_be(word: str, opens: bool, voice: dict) -> bool:
    """Whether this word names someone else the user's pronoun could mean. A capital letter is a name unless it
    opens a sentence with an everyday word; someone known to go by another pronoun cannot be meant."""
    bare = re.sub(r"['’]s$", '', word).lower()
    if bare in {name.lower() for name in voice['names']} or bare == 'i' or not word[0].isupper():
        return False
    if bare in voice['others']:  # "they" can be any two people; "she" cannot be someone who goes by "he".
        return voice['pronoun'] == 'they' or voice['others'][bare] in ('', voice['pronoun'])
    return not (opens and (bare in OPENERS or bare.endswith(('ly', 'ing'))))


def since_named(before: str, voice: dict) -> str:
    """The words since the user was last called by name."""
    ends = [found.end() for name in voice['names']
            for found in re.finditer(rf"(?<![\w'’-]){re.escape(name)}(?![\w-])", before)]
    return before[max(ends):] if ends else before


def clear(before: str, voice: dict) -> bool:
    """Whether "she" after these words can only be the user: nobody else who could be "she" has been named since
    the user last was ("Luna takes Chacha in her arms and she stops growling": that is the dog)."""
    for sentence in SENTENCE_END.split(since_named(before, voice)):
        words = WORD.findall(sentence)
        if any(could_be(word, index == 0, voice) for index, word in enumerate(words)):
            return False
    return True
