"""Where the story's own lines take the user (docs/story.md "Going somewhere"). Rules only, no model.

The story goes where the place picker says, and on from there where the lines do: "I walk over to the market", "Luna
drives home", "She runs in the direction of the shrine". The phrases are the ones an in-person meetup in the chat is
read with (companion/life/scene_now.py, world/data/scene_moves.json). What the Story adds:

- **Whose move it is** (`goes`). Only the user going somewhere moves the story. In the user's own line that is "I",
  their Persona's name, or their own pronoun when that is how they write (companion/story_voice.py), or nobody named
  at all ("*walks to the market*"); in the narrator's it is "you", or the same name and pronoun. "Her eyes move to
  the Great Pit" moves her eyes, and "Once he starts walking towards his building" is him (a tester's story jumped to
  the Pit and to her own home on those two, 1.6.3).
- **More ways to say it** (`GOING`, `TURNING_BACK`, `FOLLOWS`): words between the verb and the place ("drives straight
  home", "walks in silence back to the shrine"), "in the direction of", "and then back to her house", "enters", and
  going along with someone to a place the line names.
- **How far**: a place said by its whole name can be anywhere in the city. One said by a word of it ("the
  riverwalk") is near where they were, and the word is the thing itself or a name: "the shrine" is the Shrine of the
  River Spirit, "the spirit" is not.
- **Plans, questions and "not"** count against a move only when they are about that move, not anywhere in a long
  sentence.

Nothing is stored: the place is worked out from the lines each time, so an edit or another reply corrects it, and
`story_scene.read_from` holds what the user took back ("Stay at …", companion/story.py `stay`).
"""
import re
from functools import lru_cache

from companion.life import scene_now
from companion.life.scene_now import HOME_WORDS, NEGATED, NOUN_BEFORE, PAST, PLAN, SPEECH, TAKING

# Whose home a line names. A companion's home is a place the story can go (companion/story_homes.py); anyone else's
# is not.
HOME_OF = re.compile(rf"\b(?P<who>my|our|your|his|her|their)\s+(?:own\s+)?{HOME_WORDS}\b|\b(?P<own>mine|ours|yours)\b",
                     re.IGNORECASE)
# "Sett's place", "Mira's apartment": a home named by whose it is.
HOME_NAMED = re.compile(rf"\b(?P<name>[A-Z][\w-]+)['’]s\s+(?:own\s+)?{HOME_WORDS}\b")
FIRST_PERSON = re.compile(r"\b(?:i|i'm|i've|i'd|i'll|me|my|mine|we|us|our)\b", re.IGNORECASE)
OWN = {'she': ('her', 'hers'), 'he': ('his',), 'they': ('their', 'theirs')}
OBJECT = {'she': 'her', 'he': 'him', 'they': 'them'}

# More ways of going than the phrase bank has. VERB, a few words on the way, and where to.
VERB = (r"(?:walk|walks|walked|walking|run|runs|ran|running|drive|drives|drove|driving|ride|rides|rode|riding|go|goes|"
        r"went|going|head|heads|headed|heading|hurry|hurries|hurried|hurrying|rush|rushes|rushed|rushing|jog|jogs|"
        r"jogged|jogging|stroll|strolls|strolled|strolling|march|marches|marched|marching|stride|strides|strode|"
        r"striding|race|races|raced|racing|sprint|sprints|sprinted|sprinting|bike|bikes|biked|biking|cycle|cycles|"
        r"cycled|cycling|travel|travels|traveled|travelled|traveling|travelling|wander|wanders|wandered|wandering|"
        r"sneak|sneaks|sneaked|snuck|sneaking|return|returns|returned|returning|stomp|stomps|stomped|stomping|trudge|"
        r"trudges|trudged|trudging|dash|dashes|dashed|dashing|fly|flies|flew|flying|(?:make|makes|made|making) "
        r"(?:my|her|his|their|your|our) way|(?:set|sets|setting) (?:off|out))")
# Nobody and nothing else between the verb and the place: "walks Dana to", "drives her to", "goes, and Sett heads to".
ON_THE_WAY = (r"(?:\s+(?!(?:and|then|but|to|toward|towards|for|into|him|her|them|me|you|us|home|the|a|an)\b)"
              r"(?-i:[a-z])[\w'-]*){0,4}?")
GOING = re.compile(rf"\b{VERB}{ON_THE_WAY}\s+(?:back\s+)?(?:to|towards?|for|into|in(?:to)? the direction of)\b|"
                   r"\b(?:enter|enters|entered|entering)\b", re.IGNORECASE)
GOING_HOME = re.compile(rf"\b{VERB}{ON_THE_WAY}(?:\s+all the way)?\s+(?:back\s+)?home\b", re.IGNORECASE)
WENT = re.compile(rf"\b{VERB}\b", re.IGNORECASE)
# "…back to her car, and then back to her house": the going goes on.
TURNING_BACK = re.compile(r"\bthen\s+back\s+to\b", re.IGNORECASE)
# "She follows him, and looks around the Great Pit": going along to a place the sentence names.
FOLLOWS = re.compile(r"\b(?:follow|follows|followed|following)\s+(?:him|her|them|you|[A-Z][a-z]+)\b", re.IGNORECASE)
# Taken there: "Dana walks you home", "he sees me home".
TAKEN_HOME = re.compile(r"\b(?:walk|walks|walked|walking|take|takes|took|taking|see|sees|saw|seeing|drive|drives|"
                        r"drove|driving|carry|carries|carried|bring|brings|brought|escort|escorts|escorted|lead|"
                        r"leads|led)\s+(?P<who>you|me|us|her|him|them)\s+(?:(?:back|safely|all the way)\s+)?home\b",
                        re.IGNORECASE)
TAKEN = re.compile(r"\s(?P<who>you|him|her|them|me|us)\s", re.IGNORECASE)

# Who does it. Words that can stand between them and the verb: "she | simply starts to | walk home".
ADVERBS = (r"(?:(?:\w+ly|just|then|now|soon|also|only|still|even|all|at last|at once|and|so|both|together|alone|"
           r"start(?:s|ed)?(?: to)?|begins?(?: to)?|began(?: to)?|continues? to|decides? to|manages? to|"
           r"is|are|am|has|have)\s+)*")
TAIL = re.compile(rf"(?:^|(?<=[\s,:—–-])){ADVERBS}$", re.IGNORECASE)
# Someone else doing it: "I watch Dana | walk home", "tells her to | go home".
OTHERS_DO = re.compile(r"\b(?:watch|watches|watched|watching|see|sees|saw|seeing|let|lets|letting|tell|tells|told|"
                       r"telling|ask|asks|asked|asking|send|sends|sent|sending|help|helps|helped|hear|hears|heard|"
                       r"want|wants|wanted|wait for|waits for|waited for|waiting for)\s+(?:[\w']+\s+){1,3}$", re.IGNORECASE)
# The parts of a sentence, each of which can have its own someone.
PART = re.compile(r"\s*(?:[,:()—–]|\s-\s|\b(?:and|but|then|while|as|when|once|because|until)\b)\s*", re.IGNORECASE)
LEAD = re.compile(rf"^(?:(?:once|when|as|while|because|since|until|after|before|by the time|so)\s+)?{ADVERBS}", re.IGNORECASE)
SOMEONE = re.compile(r"^(?P<who>i|we|you|he|she|they|it|this|that|there|the two of you|you two|you both|nobody|no one|"
                     r"no-one|none|everyone|everybody|someone|somebody|anyone|anybody|who|people)\b", re.IGNORECASE)
NAMED = re.compile(r"^(?P<name>[A-Z][\w-]*)(?P<whose>['’]s?)?(?=\s|$)")
THING = re.compile(r"^(?:my|your|his|her|their|our|its|the|a|an|this|that|these|those|some|one|no|every)\s+[\w'-]+", re.IGNORECASE)
# What of someone moves without them: these stay the subject of what follows ("Her eyes widen and move to").
PART_OF = re.compile(r"^(?:(?:my|your|his|her|their|our|the)|[A-Z][\w-]*['’]s?)\s+(?:\w+\s+)?(?:eyes?|gaze|look|glance|"
                     r"stare|mind|thoughts?|attention|hands?|fingers?|ears?|voice|head|heart|face|nose|tail|smile)\b", re.IGNORECASE)
BARE = re.compile(r"^(?:walk|run|drive|ride|go|head|hurry|rush|jog|stroll|march|race|return|step|enter|get|come)\b", re.IGNORECASE)
# Going as something thought of, not done: "thinks about | going home".
THOUGHT_OF = re.compile(r"\b(?:about|of|for|from|than|like|to)\s+$", re.IGNORECASE)
PICTURED = re.compile(r"\b(?:pictur(?:e|es|ed|ing)|imagin(?:e|es|ed|ing)|as if|as though|wonder(?:s|ed|ing)?|wish(?:es|ed|ing)?|"
                      r"hop(?:e|es|ed|ing) (?:to|that)|think(?:s|ing)? (?:of|about)|thought (?:of|about)|the (?:idea|thought) of|"
                      r"recall(?:s|ed|ing)?)\b", re.IGNORECASE)
SENTENCE = re.compile(r'[.!?;\n]+')
NOBODY = {'names': (), 'pronoun': None, 'third': False, 'starred': False}  # A user nothing is known of: "I" and "you".


# Reading a line ---------------------------------------------------------------------------------------------

def told(text: str, mine: bool, starred: bool) -> str:
    """The part of a line that tells what happens: the user's own as their way of writing has it
    (companion/story_voice.py `doing`), and all of the narrator's, whose asterisks are only stress; never speech."""
    from companion import story_voice
    if mine:
        return story_voice.doing(text or '', starred).replace('…', ',').replace('*', '')
    return SPEECH.sub(' , ', (text or '').replace('*', ''))


def says_so(before: str, phrase: str, after: str) -> bool:
    """Whether a move is told as happening now: no plan, wish, condition or past before it, or right after it
    ("I walk home tomorrow"), and no "not" on the move itself."""
    after = re.split(r'[,—–]|\band\b', after)[0]
    if PICTURED.search(before) or PLAN.search(before) or PAST.search(before) or PLAN.search(f'{phrase}{after}') or PAST.search(after):
        return False
    said = PART.split(before)
    if NEGATED.search(said[-1]):
        return False
    # "She doesn't stop and walk home": "not" carries over to a bare verb.
    return not (len(said) > 1 and BARE.search(phrase) and NEGATED.search(said[-2]) and not SOMEONE.search(LEAD.sub('', said[-1])))


# Who goes ---------------------------------------------------------------------------------------------------

def is_user(word: str, mine: bool, user: dict) -> bool | None:
    """Whether a pronoun is the user: "I" and "we" in their own line, "you" in the narrator's, and the pronoun their
    Persona goes by where they write themself in the third person. Without one known, "she" in their own line is them."""
    word = word.lower()
    if word in ('i', 'we'):
        return mine
    if word.startswith('you') or word == 'the two of you':
        return not mine
    if word not in OWN:
        return False
    if not user['pronoun']:
        return mine
    return word == user['pronoun'] and (mine or user['third'])


def names_user(name: str, user: dict) -> bool:
    return name in user['names']


def subject_of(part: str, mine: bool, user: dict, known: tuple, first: bool, last: bool) -> bool | None:
    """Whether a part of the sentence has the user as who it is about; None when it is about nobody. `first`: the part
    opens the sentence, where a capital letter is no name by itself. `last`: it stands right before the verb."""
    part = LEAD.sub('', part.strip()).strip()
    if found := SOMEONE.match(part):
        return is_user(found.group('who'), mine, user)
    if PART_OF.match(part):
        return False
    found = NAMED.match(part)
    if found and (names_user(found.group('name'), user) or found.group('name') in known or not first
                  or last and found.group('name') == part):
        return names_user(found.group('name'), user) and not found.group('whose')
    if last and THING.match(part):
        return False
    return None


def goes(before: str, mine: bool, user: dict, known: tuple, after: str = '') -> bool:
    """Whether it is the user who goes, from the words of the sentence before the going. Whoever stands right before
    it does it; else the part it is in says who, else the nearest part before that has a someone ("She waves at Dana
    and walks to the market"). With nobody anywhere it is the user in their own line, and in the narrator's only when
    the sentence goes on with them ("Back at the shrine, you…")."""
    if OTHERS_DO.search(before):
        return False
    lead = TAIL.sub('', before).rstrip() if TAIL.search(before) else before.rstrip()
    if found := re.search(r"(?:^|[\s,])(?P<who>i|we|you|he|she|they|who|that|the two of you|you two|you both)$", lead, re.IGNORECASE):
        return bool(is_user(found.group('who'), mine, user))
    parts = PART.split(before)
    for index in range(len(parts) - 1, -1, -1):
        found = subject_of(parts[index], mine, user, known, index == 0, index == len(parts) - 1)
        if found is False and index and with_user(parts[index], parts[index - 1], mine, user):
            return True  # "Luna and Sett walk to the market".
        if found is not None:
            return found
    return mine or went_on(after, user)


def with_user(part: str, before: str, mine: bool, user: dict) -> bool:
    """Whether these two parts are "I and Sett": the user and someone, going together."""
    one = before.strip()
    alone = SOMEONE.fullmatch(one) and is_user(one, mine, user) or names_user(one, user)
    return bool(alone) and NAMED.fullmatch(TAIL.sub('', part.strip() + ' ').strip()) is not None


def went_on(after: str, user: dict) -> bool:
    """Whether the sentence goes on with the user after a going nobody was named for: "…, you find the lamps lit"."""
    names = '|'.join(['you', *map(re.escape, user['names']), *([user['pronoun']] if user['third'] and user['pronoun'] else [])])
    return re.search(rf",\s*(?:{names})\s", after, re.IGNORECASE) is not None


def taken_along(phrase: str, before: str, mine: bool, user: dict, known: tuple) -> bool:
    """Whether someone takes the user somewhere, or the user takes someone: "Dana leads you to", "she walks him to"."""
    found = TAKEN.search(f'{phrase} ')
    who = found.group('who').lower() if found else ''
    if who in ('me', 'us'):
        return mine
    if who == 'you':
        return not mine or goes(before, mine, user, known)
    themself = user['third'] and user['pronoun'] and who == OBJECT[user['pronoun']]
    return bool(themself) or goes(before, mine, user, known)


# Where to ---------------------------------------------------------------------------------------------------

def whose_home(words: str, sentence: str, mine: bool, user: dict) -> str | None:
    """'yours' when a home these words name is the user's own: "my place" or "our place" in their line, "her
    apartment" when they write about themself in the third person (no "I" in it), "your place" in the narrator's.
    'theirs' for anyone else's, None when they name none."""
    found = HOME_OF.search(words)
    if not found:
        return None
    who = (found.group('who') or found.group('own')).lower()
    own = OWN[user['pronoun']] if user['pronoun'] else ('his', 'her', 'their')
    if not mine:
        return 'yours' if who in ('your', 'yours') or user['third'] and who in own else 'theirs'
    if who in ('my', 'mine', 'our', 'ours') or who in (*own, 'their') and not FIRST_PERSON.search(sentence):
        return 'yours'
    return 'theirs'


def whole_name(data: dict, words: str) -> dict | None:
    """The place whose whole name is said, wherever in the city it is; the longest, when one name holds another."""
    found = [item for item in data.get('places', ()) if len(item['name']) >= 4 and
             re.search(rf"\b{re.escape(item['name'])}(?!\w)(?!['’]s\s+[a-z])", words, re.IGNORECASE)]
    return max(found, key=lambda item: len(item['name'])) if found else None


def head(item: dict) -> str:
    """The thing a place is, by its name: 'riverwalk' of Chicago Riverwalk, 'shrine' of Shrine of the River Spirit."""
    return re.split(r'\s+of\s+', item['name'])[0].split()[-1].lower()


def part_name(data: dict, words: str, start: dict) -> dict | None:
    """The place near here a word of its name says ("the riverwalk", "the shrine"): the thing it is, or a name with
    its capital letter ("the Berghoff")."""
    said = scene_now.ARTICLE.sub('', words)
    found = scene_now.known_places(data, words, start)
    return next((item for item in found if head(item) in scene_now.tokens(said)), None) or \
        (found[0] if found and said[:1].isupper() else None)


def leads_to(data: dict, words: str, sentence: str, start: dict, how: tuple[bool, dict, tuple]) -> dict | None:
    """Where the words after a going lead: {'kind': 'place', 'item'}, the user's home ('yours'), a companion's
    ('theirs', by `name` when it is named), or None: a table, the car, somewhere the map does not know."""
    mine, user, known = how
    if not scene_now.STARTS.match(words) and not re.match(r'(?:mine|yours|hers|ours)\b', words, re.IGNORECASE):
        return None
    named = HOME_NAMED.search(words)
    if named and named.group('name') in known:
        return {'kind': 'theirs', 'name': named.group('name')}
    if named and named.group('name') in user['names']:
        return {'kind': 'yours'}
    if whose := whose_home(words, sentence, mine, user):
        return {'kind': whose}
    item = whole_name(data, words) or part_name(data, words, start)
    return {'kind': 'place', 'item': item} if item else None


# The moves of a line ----------------------------------------------------------------------------------------

def phrases(sentence: str) -> list[tuple[int, int, str]]:
    """Every going in a sentence as (start, end, kind): 'to' a place its next words name, 'home' with no place
    needed, 'taking' someone along, 'following' someone. Of goings that end at the same words the longest counts."""
    bank, found = scene_now.bank(), {}
    kinds = ((bank['moves'], 'to'), (bank['arrivals'], 'to'), (GOING, 'to'), (TAKING, 'taking'), (FOLLOWS, 'following'),
             (bank['homeward'], 'home'), (GOING_HOME, 'home'), (TAKEN_HOME, 'taken home'))
    for pattern, kind in kinds:
        for match in pattern.finditer(sentence):
            old = found.get(match.end())
            if not old or match.start() < old[0]:
                found[match.end()] = (match.start(), match.end(), kind)
    for match in TURNING_BACK.finditer(sentence):
        if WENT.search(sentence[:match.start()]):
            found.setdefault(match.end(), (match.start(), match.end(), 'to'))
    return sorted(found.values())


def move_at(data: dict, sentence: str, at: tuple[int, int, str], start: dict, how: tuple[bool, dict, tuple]) -> dict | None:
    """Where one going takes the user, or None: someone else's, not told as happening, or nowhere the story can go."""
    begin, end, kind = at
    before, phrase, after = sentence[:begin], sentence[begin:end], sentence[end:]
    mine, user, known = how
    if NOUN_BEFORE.search(before) or THOUGHT_OF.search(before) and re.match(r'\w+ing\b', phrase):
        return None  # "tilts my head back to", "the walk to": a thing, not a move.
    words = scene_now.destination(after)
    to = {'kind': 'yours'} if kind in ('home', 'taken home') else \
        {'kind': 'place', 'item': whole_name(data, after)} if kind == 'following' else \
        leads_to(data, words, sentence, start, how)
    if not to or to['kind'] == 'place' and not to['item'] or not says_so(before, phrase, after):
        return None
    if kind == 'taken home':
        going = taken_home(phrase, mine, user)
    elif kind == 'taking':
        going = taken_along(phrase, before, mine, user, known)
    else:
        going = goes(before, mine, user, known, after)
    return to if going else None


def taken_home(phrase: str, mine: bool, user: dict) -> bool:
    who = TAKEN_HOME.search(phrase).group('who').lower()
    if who in ('me', 'us', 'you'):
        return (who == 'you') != mine
    return bool(user['third'] and user['pronoun'] and who == OBJECT[user['pronoun']])


@lru_cache(maxsize=2048)
def sentences(text: str, mine: bool, starred: bool) -> tuple[tuple[str, tuple], ...]:
    """A line's sentences that have a going in them, with where in each: the slow part of reading a long story, and
    the same for a line however the rest of the story goes."""
    found = ((part.strip(), tuple(phrases(part.strip()))) for part in SENTENCE.split(told(text, mine, starred)))
    return tuple((sentence, at) for sentence, at in found if at)


def follow(data: dict, place: dict, rows: list[dict], home: dict | None = None, known: tuple = (),
           theirs: dict | None = None, user: dict | None = None) -> list[tuple[dict, dict]]:
    """Every place the story's own lines have moved to since the last one was picked, as (line, place), in order.
    Each move starts from where the one before it ended, so the story can walk somewhere and back. `home` is the
    user's own home as a place, when it is in this city; `known` the first names of the people they know; `theirs`
    the companions' homes by first name, '' for the one who is with the user (companion/story_homes.py); `user` how
    they write themself (companion/story_voice.py)."""
    user, found = {**NOBODY, **(user or {})}, []
    if not scene_now.ACTIVE:
        return found
    since = max((index for index, row in enumerate(rows) if row['role'] == 'scene'), default=-1)
    for row in rows[since + 1:]:
        if row['role'] not in ('user', 'narrator') or row.get('status', 'complete') != 'complete':
            continue
        mine = row['role'] == 'user'
        before = place
        for sentence, goings in sentences(row['text'], mine, bool(user['starred'])):
            for at in goings:
                to = move_at(data, sentence, at, place, (mine, user, known))
                place = arrival(to, place, home, theirs or {}) if to else place
        if place['id'] != before['id']:
            found.append((row, place))
    return found


def place_after(data: dict, place: dict, rows: list[dict], *who, **more) -> dict:
    """The place the story's own lines have moved to since the last place was picked, or `place` (`follow`)."""
    moves = follow(data, place, rows, *who, **more)
    return moves[-1][1] if moves else place


def arrival(to: dict, place: dict, home: dict | None, theirs: dict) -> dict:
    """Where a move ends: a place the city has, the user's home, a companion's, or where they were (somewhere the
    story cannot go)."""
    if to['kind'] == 'place':
        return to['item']
    if to['kind'] == 'yours':
        return home or place
    return theirs.get(to.get('name', '')) or place


# Parting --------------------------------------------------------------------------------------------------

# A line that says they part: whoever was with the user does not come along when it walks them somewhere.
PARTING = re.compile(r"\b(?:(?i:goodbye|good-bye|bye|farewell|good ?night|alone|by (?:my|her|him|them)sel(?:f|ves)|"
                     r"on (?:my|her|his|their) own|take my leave|takes (?:her|his|their) leave|excuse myself|"
                     r"excuses (?:her|him|them)sel(?:f|ves)|part ways|parts ways|see you (?:later|tomorrow|soon|around))|"
                     r"(?i:leave|leaves|leaving) (?:(?i:her|him|them)|[A-Z][a-z]+)(?: (?:behind|there|to it))?)\b")
TOGETHER = re.compile(r"\b(?:we|us|together|both|come with|comes with|coming with|with (?:me|her|him|them|you))\b",
                      re.IGNORECASE)


def parts(text: str) -> bool:
    """Story mode: whether the user's line says they go on without whoever is with them ("I say goodnight and walk
    home"). A companion they are talking with comes along otherwise, as they stay through a lull."""
    return bool(PARTING.search(text or '')) and not TOGETHER.search(SPEECH.sub(' ', text or ''))
