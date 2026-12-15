"""It doesn't always work: tries in the user's own story (docs/story.md, "When you try something").

When the user's Story line tries something that might not work (climbing the wall, talking the doorman round,
picking the lock), rules roll how it goes, by fixed dice: it works, it half works, or it does not work. The narrator
is told the outcome after the user's line and only plays it out, as it is told how an ask went
(companion/story_pursuit.py); a short line in the story then says it plainly when it did not quite work.

What counts as a try is read from plain phrases (world/data/story_attempts.json): said plainly, only things that are
a try in themselves ("I pick the lock"); with "try to" or "attempt", anything but the user's own thoughts and feelings.
A try is the user's own: "…, and try to" with no "I" of its own counts only when it carries on what the user was doing.
The user is "I", and however else they write themself: by their Persona's name, as "she", with what they do between
asterisks (companion/story_voice.py reads that from their own lines; `third` here has the same readings said so).
The chance follows Settings > Realism > Their days > When you try something (life_settings.story_odds: 0 off, the
narrator decides as before; 1 forgiving; 2 true to life; 3 hard), then the words of the line (carefully, in one go),
whether the user's Persona page says they know how, and, talking someone round, how many days they have met.

The dice are the line's own, so telling the reply again (Another reply) tells the same outcome another way, and
saying the line differently (an edit) is a new try.
"""
import json
import re
from functools import lru_cache

from companion import in_character, story_people, story_voice
from companion.database import optional
from companion.world import catalog, generators

# Off in tests that are about something else (tests/conftest.py), as every seeded roll is.
ACTIVE = True
LEVELS = range(4)
DEFAULT_LEVEL = 2
# The chance it works and the chance it half works, by level; what is left does not work.
ODDS = {1: (0.70, 0.20), 2: (0.50, 0.25), 3: (0.35, 0.25)}
LOWEST, HIGHEST = 0.05, 0.95
HARDER, EASIER = 0.15, 0.10  # Each word of the line that makes it harder or easier, up to two of each.
PRACTISED = 0.20  # The Persona page names the thing they try (a climber climbing).
WARMTH, MOST_WARMTH = 0.10, 0.30  # Talking someone round: each day met after the first.
WORDS_KIND = 'words'
OUTCOMES = ('works', 'partly', 'fails')
# What the narrator is told after the user's line ({what}: the user's own words for the try; {cost}: the kind's).
NOTES = {
    'works': '[How it goes, decided by the app: what the user tries ("{what}") works. Play it out as working, plainly, '
             'with no twist that takes it back.]',
    'partly': '[How it goes, decided by the app: what the user tries ("{what}") only half works: {cost}. Play out both '
              'halves, and do not turn it into a full success or a failure.]',
    'fails': '[How it goes, decided by the app: what the user tries ("{what}") does not work. Show what stops it, in '
             'the world\'s own terms, and what happens next. It does not come right some other way: no lucky break and '
             'nobody stepping in to fix it. Do not say how the user feels about it.]',
}
# The line the story keeps afterward, for the user. Working needs no line, unless the odds are on show.
LINES = {'works': 'It worked.', 'partly': 'It only half worked.', 'fails': "It didn't work."}
CHANCE = ' It had a {chance}% chance.'
CLAUSE_END = re.compile(r'[.!?;:\n]|,\s*(?:and|but|then|while)\b|\s+(?:and then|but|while|so that)\s+')
# The user's line says it is a try: "I try to", "I'll attempt to", "trying to"; the rest of the clause is the try.
# Who says it: "I", "I'll", "I'm going to", "I quietly".
SUBJECT = (r"\bI(?:['’]ll|['’]m\s+going\s+to|\s+will|\s+am\s+going\s+to|\s+decide\s+to|\s+want\s+to|\s+start\s+to|"
           r"\s+go\s+to)?\s+(?:\w+ly\s+){0,2}")
TRY = re.compile(rf"(?:{SUBJECT}"
                 r"(?:try|attempt)s?(?:\s+(?:my\s+best|my\s+hardest|again|once\s+more))?\s+(?:to|and)\s+|"
                 r"^\s*(?:try|trying|attempting)\s+to\s+|"
                 r"(?P<joined>(?:\band|\bthen|,)\s+(?:try|tries|trying|attempt|attempts|attempting)\s+(?:to|and)\s+)|"
                 r"\bI\s+(?:see|check)\s+if\s+I\s+can\s+|"
                 r"\bI\s+do\s+my\s+(?:best|utmost)\s+to\s+|\bI\s+make\s+an\s+attempt\s+to\s+|\bI\s+have\s+a\s+go\s+at\s+)",
                 re.IGNORECASE)

# "…, and try to", "…, trying to": a try said without an "I" of its own is the user's only when the words before it
# are about the user. Read back through the sentence, a clause at a time, for whose doing it carries on.
SENTENCE_END = re.compile(r'[.!?…\n]')
CLAUSES = re.compile(r'[,;:]|\s+(?:and|but|then|while|so)\s+', re.IGNORECASE)
LINKS = re.compile(r'^(?:(?:and|but|then|so|while|when|as|once|after|before|because|if|until|soon)\s+)+', re.IGNORECASE)
MINE = re.compile(r"^I(?:['’]\w+)?\b")
ANY_I = re.compile(r"\bI(?:['’]\w+)?\b")
# Someone or something else doing a thing: "she growls", "the dog barks", and a name with more after it ("Minie
# starts wriggling"); a name or "the dog" alone is only the end of what the user did ("I look at Sett and Mira").
ADVERB = re.compile(r'^\w+ly,?\s+(?=I\b)')
# "sweet talks", "parallel parks": the verb is the second word.
TWO_WORD_VERBS = frozenset({'sweet', 'parallel'})
THEIRS = re.compile(r"^(?:(?:he|she|they|it|we|you|some(?:one|body)|every(?:one|body)|no\s?one|nobody)\s+\S|"
                    r"(?:the|a|an|my|his|her|their|our|your|this|that|these|those)\s+\S+\s+\S)", re.IGNORECASE)
NAMED = re.compile(r"^[A-Z][\w'’-]*\s+\S")


@lru_cache(maxsize=1)
def bank() -> dict:
    return json.loads((catalog.DATA / 'story_attempts.json').read_text(encoding='utf-8'))


def phrase_pattern(phrase: str, own: dict | None = None) -> str:
    """A bank phrase as a pattern: words as written, a '*' is one to three words. With `own`, as it is written of
    someone ("picks the lock", "talks her way past"): the verb with or without its "s", "my" as "her"."""
    words = phrase.split()
    verb = 1 if own and len(words) > 1 and words[0] in TWO_WORD_VERBS else 0
    parts = []
    for index, part in enumerate(words):
        if part == '*':
            parts.append(r"(?:[\w'’-]+\s+){0,2}[\w'’-]+")
        elif own and index == verb:
            parts.append(rf'(?:{re.escape(part)}|{re.escape(third_form(part))})')
        else:
            parts.append((own or {}).get(part) or re.escape(part))
    return r'\s+'.join(parts)


def third_form(verb: str) -> str:
    """"pick" as "picks", "catch" as "catches", "try" as "tries"."""
    if re.search(r'(?:s|x|z|ch|sh|o)$', verb):
        return f'{verb}es'
    return f'{verb[:-1]}ies' if re.search(r'[^aeiou]y$', verb) else f'{verb}s'


@lru_cache(maxsize=8)
def third(names: tuple[str, ...], pronoun: str | None) -> dict:
    """The same readings for a user who writes themself by name or as "she" (companion/story_voice.py): "Luna tries
    to", "she picks the lock". {'tries': pattern, 'bold': {kind: pattern}}; group `who` is who it says."""
    their, them, themself = story_voice.OWN[pronoun or 'they']
    own = {'my': their, 'me': them, 'myself': themself, 'I': pronoun or 'they'}
    who = '|'.join([re.escape(name) for name in names] + ([pronoun] if pronoun else [])) or '(?!)'  # Or nobody.
    subject = (rf"(?<![\w'’-])(?P<who>{who})(?:\s+will|\s+is\s+going\s+to|\s+decides\s+to|\s+wants\s+to|"
               r"\s+starts\s+to|\s+goes\s+to)?\s+(?:\w+ly\s+){0,2}")
    tries = re.compile(
        rf"{subject}(?:(?:tries|attempts|try|attempt)(?:\s+(?:{their}\s+best|{their}\s+hardest|again|once\s+more))?"
        rf"\s+(?:to|and)\s+|(?:is|are)\s+(?:trying|attempting)\s+to\s+|(?:sees?|checks?)\s+if\s+{own['I']}\s+can\s+|"
        rf"(?:does|do)\s+{their}\s+(?:best|utmost)\s+to\s+|makes?\s+an\s+attempt\s+to\s+|(?:has|have)\s+a\s+go\s+at\s+)", re.IGNORECASE)
    bold = {}
    for kind, entry in bank()['kinds'].items():
        phrases = '|'.join(phrase_pattern(phrase, own) for phrase in sorted(entry['bold'], key=len, reverse=True))
        bold[kind] = re.compile(rf'{subject}(?P<what>(?:{phrases})\b)', re.IGNORECASE)
    return {'tries': tries, 'bold': bold, 'opens': re.compile(rf'^(?P<who>{who})\s+\S', re.IGNORECASE),
            'adverb': re.compile(rf'^\w+ly,?\s+(?=(?:I|{who})\b)', re.IGNORECASE)}


@lru_cache(maxsize=1)
def patterns() -> dict:
    """Per kind, its bold phrases said plainly after 'I', and every phrase at the start of a try."""
    found = {}
    for kind, entry in bank()['kinds'].items():
        bold = '|'.join(phrase_pattern(phrase) for phrase in sorted(entry['bold'], key=len, reverse=True))
        every = '|'.join(phrase_pattern(phrase) for phrase in sorted(entry['bold'] + entry['plain'], key=len, reverse=True))
        found[kind] = {'bold': re.compile(rf'{SUBJECT}(?:{bold})\b', re.IGNORECASE),
                       'start': re.compile(rf'^\s*(?:{every})\b', re.IGNORECASE)}
    return found


@lru_cache(maxsize=1)
def word_lists() -> tuple[re.Pattern, re.Pattern, re.Pattern]:
    def any_of(words: list[str]) -> re.Pattern:
        return re.compile(r'\b(?:' + '|'.join(re.escape(word) for word in sorted(words, key=len, reverse=True)) + r')\b',
                          re.IGNORECASE)
    data = bank()
    return any_of(data['harder']), any_of(data['easier']), re.compile(
        r'^\s*(?:' + '|'.join(re.escape(word) for word in data['not_tries']) + r')\b', re.IGNORECASE)


def kind_entry(kind: str | None) -> dict:
    """The bank's entry for a kind of try; a try of no kind in the bank has even odds and a cost of its own."""
    return bank()['kinds'].get(kind) or bank()['general']


def level(connection) -> int:
    row = optional(connection, 'SELECT story_odds FROM life_settings WHERE id=1')
    return row['story_odds'] if row and row['story_odds'] in LEVELS else DEFAULT_LEVEL


def spoken_out(text: str, voice: dict | None = None) -> str:
    """The line without what the user says aloud: words in quotes are talk, not the try itself, and so is what
    stands outside the asterisks in a line that keeps its doing between them (companion/story_voice.py)."""
    return story_voice.doing(text, bool(voice and voice.get('starred')))


def clause(text: str) -> str:
    """The try in the user's own words, up to the end of its clause."""
    return CLAUSE_END.split(text, maxsplit=1)[0].strip(' ,…')[:120].strip()


def kind_of(what: str) -> str | None:
    """The kind whose phrase fits the start of the try most closely ("catch her eye" is luck, "catch the glass" a
    physical feat)."""
    fits = {kind: len(match.group()) for kind, found in patterns().items() if (match := found['start'].search(what))}
    return max(fits, key=fits.get) if fits else None


def who_tries(who: str, before: str, voice: dict) -> bool:
    """Whether the one a third-person reading names is the user: their own name always, "she" for a user who writes
    themself so, when nobody else could be meant in the line up to there (`before`)."""
    if who.lower() != voice['pronoun']:
        return True
    return voice['third'] and story_voice.clear(before, voice)


def named_try(found: re.Match, voice: dict) -> bool:
    return who_tries(found.group('who'), found.string[:found.start('who')], voice)


def own_subject(words: str, before: str, voice: dict) -> str | None:
    """A clause that opens with the user's name or pronoun: 'I' when it is them, 'other' when "she" is someone
    else, None when it opens with neither."""
    found = third(tuple(voice['names']), voice['pronoun'])['opens'].match(words)
    if not found:
        return None
    return 'I' if who_tries(found.group('who'), before, voice) else 'other'


def subject(part: str, opens: bool, voice: dict | None = None, before: str = '') -> str | None:
    """Whose doing a clause is: 'I', 'other', or None when it names nobody ("turn the handle"). `opens`: it opens
    the sentence, where a capital letter says nothing. `before`: the line up to the clause."""
    words = LINKS.sub('', part.strip())
    words = (third(tuple(voice['names']), voice['pronoun'])['adverb'] if voice else ADVERB).sub('', words)
    if MINE.match(words):
        return 'I'
    own = own_subject(words, before + part[:len(part) - len(words)], voice) if voice else None
    if own:
        return own
    named = NAMED.match(words) and not (opens and words == part.strip())
    if THEIRS.match(words) or named:
        return 'other'
    return 'I' if ANY_I.search(words) else None


def mine(lead: str, voice: dict | None = None) -> bool:
    """Whether a try said without an "I" of its own carries on what the user was doing ("I stand up and try to …"),
    not what someone else was ("Minie starts wriggling and tries to escape": the primary tester's dog, 1.6.1, was
    told "It didn't work."). Nobody named at all is not the user's: when unsure, the narrator decides as before."""
    sentences = [part for part in SENTENCE_END.split(lead) if part.strip()]
    parts = [part for part in CLAUSES.split(sentences[-1]) if part.strip()] if sentences else []
    for index in range(len(parts) - 1, -1, -1):
        who = subject(parts[index], index == 0, voice, lead[:lead.rfind(parts[index])])
        if who:
            return who == 'I'
    return False


def said_match(text: str, voice: dict | None = None) -> re.Match | None:
    """The first "try to" of the line that is the user's own, in whichever way they write themself."""
    found = [(match, False) for match in TRY.finditer(text)]
    if voice:
        found += [(match, True) for match in third(tuple(voice['names']), voice['pronoun'])['tries'].finditer(text)]
    for match, named in sorted(found, key=lambda item: item[0].start()):
        if named_try(match, voice) if named else (not match.group('joined') or mine(text[:match.start()], voice)):
            return match
    return None


def said_try(text: str, voice: dict | None = None) -> dict | None:
    """"I try to …": any try but the user's own thoughts and feelings."""
    match = said_match(text, voice)
    if not match:
        return None
    what = clause(text[match.end():])
    if not what or word_lists()[2].search(what):
        return None
    return {'what': what, 'kind': kind_of(what), 'said': True}


def bold_try(text: str, voice: dict | None = None) -> dict | None:
    """"I pick the lock": a phrase that is a try in itself, said plainly."""
    for kind, found in patterns().items():
        match = found['bold'].search(text)
        if match:
            start = re.match(SUBJECT, text[match.start():], re.IGNORECASE).end() + match.start()
            return {'what': clause(text[start:]), 'kind': kind, 'said': False}
    return bold_named(text, voice) if voice else None


def bold_named(text: str, voice: dict) -> dict | None:
    """"Luna picks the lock", "she haggles with the stallholder": the same, written of the user."""
    for kind, pattern in third(tuple(voice['names']), voice['pronoun'])['bold'].items():
        match = next((found for found in pattern.finditer(text) if named_try(found, voice)), None)
        if match:
            return {'what': clause(text[match.start('what'):]), 'kind': kind, 'said': False}
    return None


def found_try(text: str, voice: dict | None = None) -> dict | None:
    """The first try in the user's line, outside what they say aloud, or None. `voice`: how this user writes
    themself (companion/story_voice.voice); without it only "I" is the user."""
    line = spoken_out(text, voice)
    return said_try(line, voice) or bold_try(line, voice)


def target(text: str, people: list[dict]) -> dict | None:
    """Who a try at talking someone round is aimed at: the person it names, or the only one there."""
    named = [person for person in people if story_people.named(person['sheet'], text)]
    if len(named) == 1:
        return named[0]
    return people[0] if len(people) == 1 and not named else None


def at_companion(text: str, companions: list[dict]) -> bool:
    """Talking a companion round is theirs to answer, in their own line (companion/story_cast.py)."""
    return any(re.search(rf'(?<![\w-]){re.escape(item["name"])}(?![\w-])', text) for item in companions if item.get('name'))


def practised(connection, what: str) -> bool:
    """The Persona page names the main word of the try ("climb" for a rock climber)."""
    persona = optional(connection, 'SELECT about FROM persona WHERE id=1')
    about = (persona or {}).get('about') or ''
    stem = next((word for word in re.findall(r"[a-z]+", what.lower()) if len(word) >= 4), '')
    return bool(stem) and re.search(rf'\b{re.escape(stem[:max(4, len(stem) - 2)])}', about, re.IGNORECASE) is not None


def odds(connection, found: dict, text: str, meetings: int) -> tuple[float, float]:
    """The chance it works and the chance it half works, for this level, this try and these words."""
    works, partly = ODDS[level(connection)]
    harder, easier, _ = word_lists()
    works += kind_entry(found['kind']).get('odds', 0.0)
    works -= HARDER * min(len(harder.findall(text)), 2)
    works += EASIER * min(len(easier.findall(text)), 2)
    if practised(connection, found['what']):
        works += PRACTISED
    if found['kind'] == WORDS_KIND:
        works += min(WARMTH * max(meetings - 1, 0), MOST_WARMTH)
    works = min(max(works, LOWEST), HIGHEST)
    return works, min(partly, 1 - works)


def outcome(line: dict, chance: tuple[float, float]) -> str:
    """The line's own dice: the same line always rolls the same, and a line said differently rolls again."""
    roll = generators.unit(line['id'], 'story-attempt', ' '.join(line['text'].split()).lower())
    works, partly = chance
    return 'works' if roll < works else 'partly' if roll < works + partly else 'fails'


def attempt(connection, view: dict, line: dict, asked: bool) -> dict | None:
    """The try in the user's latest line, rolled: {'kind', 'what', 'outcome', 'chance', 'note', 'line'}, or None when
    it tries nothing, asks someone out (story_pursuit.py answers that), is out of character, or is off."""
    text = line['text']
    if not ACTIVE or asked or line.get('hidden') or in_character.out_of_character(text) or level(connection) == 0:
        return None
    found = found_try(text, story_voice.voice(connection, view))
    if not found or (found['kind'] == WORDS_KIND and at_companion(found['what'], view['companions'])):
        return None
    person = target(found['what'], view['people']) if found['kind'] == WORDS_KIND else None
    known = person and view['known'].get(person['sheet']['key'])
    chance = odds(connection, found, text, known['meetings'] if known else 0)
    result = outcome(line, chance)
    words = {'what': found['what'], 'cost': kind_entry(found['kind'])['cost']}
    return {**found, 'outcome': result, 'chance': round(chance[0] * 100), 'note': NOTES[result].format(**words)}


def after(chat: list[dict], found: dict | None) -> list[dict]:
    """The narrator's conversation with the outcome after the user's latest line."""
    if not found or not chat or chat[-1]['role'] != 'user':
        return chat
    return [*chat[:-1], {'role': 'user', 'content': f"{chat[-1]['content']}\n\n{found['note']}"}]


def told(found: dict | None, odds_shown: bool) -> str:
    """The story's own line on how it went: only when it did not quite work, or always with the odds on show."""
    if not found or (found['outcome'] == 'works' and not odds_shown):
        return ''
    return LINES[found['outcome']] + (CHANCE.format(chance=found['chance']) if odds_shown else '')


def settle(connection, add, found: dict | None, user: dict, now: str) -> None:
    """After the narrator has told it, the line in the story. `add` is the Story's own (companion/story.py)."""
    shown = optional(connection, 'SELECT show_odds FROM workspace_settings WHERE id=1')
    text = told(found, bool(shown and shown['show_odds']))
    if text:
        add(connection, now, 'cast', text, user, reply_to=user['id'])
