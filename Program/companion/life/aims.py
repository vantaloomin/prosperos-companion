"""What they're working toward (Hit List #91): one long aim per companion, picked by rule, that moves in stages.

Each companion has at most one aim at a time, in one of six kinds (`KINDS`): making sous chef, a place of their own,
getting properly good at the cello. It comes, in this order, from a sentence on their card that says what they want
(`written`, read by rule), from a big turn or a savings goal of their own already under way (`underway`), else from
the bank (world/data/aims.json, 100 or more of each kind) by a seeded pick among the aims that fit their job,
career, pastimes, age, money, era and city (`fits`): the kind first, leaning by who they are, then an aim of that
kind, likelier the closer it is to their own life (`seeded`). It is never about the user or the relationship with
them. No model decides anything.

An aim stands at one of five stages (`STAGES`) and a stage moves only when something that serves it really happens:
a project at work that goes well, a raise, a promotion (work.py); a milestone in the pastime it is about, and for an
aim about keeping at it each month they keep it up (hobbies.py); a quarter more of the money put by (money.py); the
life chapter it leads to beginning or reaching a stage (chapters.py, big_turns.py). Each of those is a step in `aim_log`; enough steps move a stage, and some are
worth a whole stage or finish it outright (`done`). Reaching a stage leaves them proud for a night or two
(`Walk.proud`, companion/moods.py). Meanwhile the aim tilts the odds of what serves it: which life
chapter comes next (`chapter_facts`, read by chapter:next in consequences.json, so "Why it went this way" names it),
a promotion at the yearly review (`promotion_chance`), one more session a week of its pastime (`extra_sessions`) and
a share of their fun money put by instead (`saving`).

Settings > Realism > Their life > What they're working toward (life_settings.aims_realism): 0 off, nobody is working
toward anything; 1 light, steady progress, no setbacks, never given up; 2 true to life, a bad turn (a rough project,
a pay freeze, a pastime let slide) now and then holds it in place for a few weeks; 3 dramatic, a setback can cost a
stage, and an aim nothing has moved for months may be given up for something else. A life chapter can end one (a career change
drops "a promotion at work"): it is let go, and after a quiet spell (`QUIET_DAYS`) a new one is picked, as it is a
few months after one is achieved. A companion from before this gets one with a head start by their age and how long
the world has run.

Their life is walked one day at a time up to today (`advance`, from agenda.extend after work, pastimes and chapters
have moved) and written once, so the past stays put.
"""
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache

from companion import consequences, moods
from companion.clock import stamp
from companion.database import decode, encode, identifier, many, optional
from companion.life import big_turns, hobbies, home, money, outings, position, pronouns, shifts, storylines, work
from companion.world import catalog, generators, perception, ships

ACTIVE = True
DEFAULT_LEVEL = 2
KINDS = {'work': 'Work', 'craft': 'Craft and pastimes', 'money': 'Money and home', 'learning': 'Learning',
         'body': 'Body and health', 'people': 'People and place'}
STAGES = ('just beginning', 'gaining ground', 'halfway there', 'nearly there', 'achieved')
LAST = len(STAGES) - 1
# The tilts, by the slider's level: a promotion at the review (more again when nearly there), sessions a week added
# to the pastime, and the share of their fun money put by instead.
PROMOTION_TIMES = (1.0, 2.0, 2.0, 2.5)
NEARLY_TIMES = 1.5
MOST_PROMOTION = 0.9
EXTRA_SESSIONS = (0, 1, 1, 1)
SAVING_SHIFT = (0.0, 0.2, 0.2, 0.3)
# Steps a month each source brings, about: how many it takes to move a stage follows from how long the aim takes.
RATE = {'work': 0.45, 'pastime': 0.6, 'steady': 1.0}
MOST_STEPS = 8
STEADY_SESSIONS = 6  # Sessions in thirty days that make a steady month, a step for an aim about keeping at it.
SAVING_GAP = 28  # Days between two quarters of the money, so a raise does not move it twice in a week.
# A bad turn sets it back this often; held this many days, and on Dramatic this often it costs a stage instead.
SETBACK = (0.0, 0.0, 0.5, 0.85)
HOLD_DAYS = {2: (21, 56), 3: (35, 84)}
COSTS_STAGE = 0.4
GIVE_UP = 0.2  # A month's chance on Dramatic, once nothing has moved it for this long.
STUCK_DAYS = 120
QUIET_DAYS = (60, 150)
QUIET_AFTER_GIVING_UP = (30, 75)
RETRY_DAYS = 30  # When nothing in the bank fits them, look again in a month.
CATCH_UP_DAYS = 400
HEAD_START = 0.8  # The furthest along a first aim can already be, as a share of the way.
WAITING_DAYS = 120  # An aim waiting this long on the life chapter it takes makes that chapter likelier again.
# What a need keeps asking of them after the pick: when a life chapter takes it away, the aim is let go.
STANDING = ('job', 'employer', 'owner', 'business', 'employment', 'careers', 'sectors', 'renting')
REVIEW = 'work:review'
# Reaching a stage leaves them proud for a night or two (companion/moods.py), when it happened today or the day
# before and nothing heavier is on them.
PROUD_DAYS = 1
# A stage the player set by hand (companion/life/aim_changes.py) is on the log with this in its details; `REAL` in
# a query over aim_log (with the table's alias and a dot, or nothing) keeps to what really happened.
BY_USER = {'by': 'user'}
REAL = "json_extract({}details, '$.by') IS NULL"
# What moved an aim before the player put it in other words keeps the words it had then (`words` in its details):
# it is still part of their year, and is no longer said of the aim as it reads now.
AS_WORDED = "json_extract({}details, '$.words') IS NULL"
HEAVIER = ('annoyed', 'hurt', 'angry', 'anxious', 'sad')


@cache
def bank() -> dict[str, list[dict]]:
    found = json.loads((catalog.DATA / 'aims.json').read_text(encoding='utf-8'))['aims']
    return {kind: [{**entry, 'kind': kind} for entry in entries] for kind, entries in found.items()}


def entries() -> list[dict]:
    return [entry for kind in KINDS for entry in bank().get(kind, ())]


def level(connection) -> int:
    row = optional(connection, 'SELECT aims_realism FROM life_settings WHERE id=1')
    return row['aims_realism'] if row and row['aims_realism'] is not None else DEFAULT_LEVEL


# --- Who they are ---

@dataclass
class Who:
    """What the pick and the fit rules read about a companion on a day."""
    definition: dict
    era: str
    ship: bool
    age: int | None
    job: bool  # A job in their week that is not study.
    employer: bool
    owner: bool
    business: bool  # A business the app started (business.py).
    employment: str
    career: dict | None
    tier: int | None
    saving: float  # What they put by a day; 0 where money does not apply.
    fun: float  # Their fun money a day, which an aim that takes money puts a share of by instead.
    own_goal: str  # A savings goal the user wrote (MoneySetup.saving_for), which keeps the goal's slot.
    renting: bool | None
    turns_on: bool  # Life chapters begin at all (Life's big turns is not Off).
    running: set[str]  # The kinds of big turn on their way (a course, a business still finding its feet).
    pastimes: list[dict]
    pet: bool  # A pet at home.
    traits: set[str]
    ran: int  # Days the world has run.

    @property
    def name(self) -> str:
        return big_turns.first(self.definition)


def who_of(connection, companion: dict, day: date) -> Who:
    definition, timeline_id = companion['version']['definition'], companion['active_timeline_id']
    city = outings.city_data(connection, definition)
    career = work.career_of(definition, city)
    job = work.works(definition) and work.kind_of(career) != work.STUDY
    held = position.held(definition, city)
    employment = shifts.employment(definition, career) if job else ''
    budget = budget_of(connection, timeline_id, definition, day)
    age = big_turns.life_age_of(connection, companion, day)
    return Who(
        definition=definition, era=hobbies.era_of(city), ship=ships.enclosed(city), age=age, job=job,
        employer=job and held != 'owner' and employment != 'freelance', owner=held == 'owner',
        business=bool(definition.get('business')), employment=employment, career=career,
        tier=budget.tier if budget else None,
        saving=budget.saving * budget.per_cycle / budget.cycle_days if budget else 0.0,
        fun=budget.fun * budget.per_cycle / budget.cycle_days if budget else 0.0,
        own_goal=(definition.get('money') or {}).get('saving_for') or '',
        renting=budget.tenure == 'rent' and not big_turns.owns(connection, timeline_id, day) if budget else None,
        turns_on=big_turns.level(connection) > 0,
        running={row['kind'] for row in big_turns.running(connection, timeline_id)},
        pastimes=[row for row in hobbies.as_of(connection, timeline_id, day) if row['status'] != 'dropped'],
        pet=any(item['kind'] == 'pet' for item in home.items_on(connection, timeline_id, day)),
        traits=traits_of(companion, definition, budget, age), ran=ran_days(connection, timeline_id, day))


def budget_of(connection, timeline_id: str, definition: dict, day: date):
    """Their budget with their home's rent and their pay now, before any aim moves money to savings."""
    found = money.profile(definition)
    if not found:
        return None
    home = money.household(connection, timeline_id, definition, day)
    return money.with_home(found, home['costs'], home.get('pay')) if home else found


def traits_of(companion: dict, definition: dict, budget, age: int | None) -> set[str]:
    """What leans the seeded pick: their description's words, their leanings, their sliders, their money and age."""
    found = {group for group in consequences.WORDS if consequences.sheet_has(definition, group)}
    found |= hobbies.natures(definition)
    sliders = perception.sliders_of(definition, companion['id'])
    found |= {name for name, key in (('curious', 'curiosity'), ('social', 'social'), ('orderly', 'order'))
              if sliders.get(key) == 2}
    if budget:
        found.add(budget.style)
    if age is not None:
        found.add('young' if age < 30 else 'older' if age >= 60 else 'midlife')
    return found


def ran_days(connection, timeline_id: str, day: date) -> int:
    from companion.life import ages
    row = optional(connection, 'SELECT COALESCE(activated_at, created_at) AS since FROM timelines WHERE id=?',
                   (timeline_id,))
    began = [date.fromisoformat(row['since'][:10])] if row else []
    if town := ages.town_began(connection):
        began.append(town)
    return max((day - min(began)).days, 0) if began else 0


# --- What fits them ---

NEEDS = {
    'job': lambda want, who: who.job == want,
    'employer': lambda want, who: who.employer == want,
    'owner': lambda want, who: who.owner == want,
    'business': lambda want, who: who.business == want,
    'employment': lambda want, who: who.employment in want,
    'careers': lambda want, who: bool(who.career) and who.career['id'] in want,
    'sectors': lambda want, who: bool(who.career) and (who.career.get('sector') or '').lower() in want,
    'ages': lambda want, who: who.age is not None and want[0] <= who.age <= want[1],
    'tiers': lambda want, who: who.tier in want,
    'renting': lambda want, who: who.renting is not None and who.renting == want,
    'ship': lambda want, who: who.ship == want,
    'running': lambda want, who: set(want) <= who.running,
    'pet': lambda want, who: who.pet == want,
    'pastimes': lambda want, who: any(row['hobby'] in want for row in who.pastimes),
    'pastime_kinds': lambda want, who: any(row['kind'] in want for row in who.pastimes),
}


def needs_met(needs: dict, who: Who, keys=None) -> bool:
    return all(NEEDS[key](want, who) for key, want in needs.items() if keys is None or key in keys)


def pastime_for(entry: dict, who: Who) -> dict | None:
    """The pastime of theirs the aim would be about: one it names, or of a kind it names, as far along as it asks
    (nobody who has just picked up a bow is after the prize at the butts) and no further."""
    for row in who.pastimes:
        named = row['hobby'] in entry.get('hobbies', ()) or row['kind'] in entry.get('hobby_kinds', ())
        if named and entry.get('min_level', 0) <= hobbies.level_of(row['skill']) <= entry.get('max_level', 4):
            return row
    return None


def can(source: str, entry: dict, who: Who) -> bool:
    """Whether this source can move the aim for them: a job, a pastime that fits, money put by with no goal of their
    own in its place, or life chapters that begin at all."""
    if source == 'work':
        return who.job
    if source == 'pastime':
        return pastime_for(entry, who) is not None
    if source == 'savings':
        return who.saving > 0 and not who.own_goal
    return who.turns_on


def usable(entry: dict, who: Who) -> list[str]:
    return [source for source in entry['by'] if can(source, entry, who)]


def fits(entry: dict, who: Who) -> bool:
    """Nobody retired chasing a promotion: the era, who it can be true for, its main source and whatever finishes
    it all have to be there."""
    sources = usable(entry, who)
    finishers = {found.split(':')[0] for found in entry.get('done', ())}
    return hobbies.in_era(entry['eras'], who.era) and needs_met(entry.get('needs') or {}, who) and \
        entry['by'][0] in sources and finishers <= set(sources)


# --- A sentence on their card that says what they want ---

CARD_FIELDS = ('identity', 'background', 'personality', 'routine')
WANT = re.compile(
    r"\b(?:(?P<toward>working towards?|dreams? of|dreaming of)|(?P<saving>saving (?:up )?for)|"
    r"(?P<noun>(?:training|studying) for)|"
    r"(?P<verb>(?:saving (?:up )?|training |studying )to|determined to|hop(?:es?|ing) to|"
    r"(?:goal|dream) (?:is|was|has always been) to|"
    r"(?:wants?|plans?|aims?|intends?|means?|trying|longs?|would love) to"
    r"(?= (?:open|start|become|make|buy|own|write|finish|run|earn|get|learn|master|build|save|publish|win|qualify|"
    r"move|study|travel|see|play|sell|pay|go back|record|compete|take over|turn)\b)))"
    r"\s+(?P<what>[^.;:!?\n(]{4,90})", re.IGNORECASE)
# Never about the user or the relationship (Next steps covers that), nor about love, family, harm or getting away.
NOT_AIMS = re.compile(
    r"\b(?:you|your|yours|user|love|loved|marry|married|marriage|relationship|girlfriend|boyfriend|partner in life|"
    r"husband|wife|dat(?:e|ing)|kiss\w*|sex\w*|bab(?:y|ies)|child(?:ren)?|kids?|pregnan\w*|famil(?:y|ies)|die|dying|"
    r"death|kill\w*|revenge|forget|escape|hide|alone|happy|happiness|peace|sleep|him|her again|them again)\b|\{\{",
    re.IGNORECASE)
NEGATED = re.compile(r"\b(?:not|never|no longer|used to|once|gave up|given up|stopped|isn't|doesn't|don't|didn't)"
                     r"(?:\s+\w+){0,3}\s*$", re.IGNORECASE)
CLAUSE_END = re.compile(r",| but | because | so that | though | although | while | when | before | after | until | - "
                        r"| – | — | and (?:is|has|was|she|he|they|spends|works)\b", re.IGNORECASE)
TRAILING = re.compile(r"\s+(?:some ?day|one day|eventually|soon|in time|at last|if (?:she|he|they) can)$", re.IGNORECASE)
THEIRS = {'her': 'their', 'his': 'their', 'my': 'their', 'its': 'their', 'herself': 'themselves',
          'himself': 'themselves', 'myself': 'themselves', 'she': 'they', 'he': 'they', 'i': 'they'}
DOUBLED = {'run', 'get', 'win', 'begin', 'plan', 'set', 'swim', 'sit', 'quit', 'put', 'stop'}
OPENS = r"(?:open|start|run|own)\w* (?:\w+ ){0,3}?(?:shop|bakery|business|restaurant|studio|practice|caf[eé]|bar|firm|" \
        r"company|garage|salon|clinic|gallery|store|inn|tavern|forge|stall|workshop|kitchen)\b"
BUYS = r"(?:buy|own)\w* (?:\w+ ){0,3}?(?:house|home|flat|apartment|cottage|place)\b|\b(?:deposit|down payment)\b"
# What a written aim is, by its words, first match that fits them: (kind, words, sources, serves, done, needs).
WRITTEN = (
    ('work', OPENS, ('savings', 'turn'), ('business',), ('turn:business:open',), {'employer': True}),
    ('money', BUYS, ('savings', 'turn'), ('buy_place',), ('turn:buy_place:moved',), {'renting': True, 'ship': False}),
    ('learning', r"\b(?:degree|diploma|qualif\w+|certificat\w+|doctorate|phd|back to school|night school)\b",
     ('turn',), ('school',), ('turn:school:graduated',), {}),
    ('work', r"\b(?:promot\w+|partner|head \w+|chief|manager|foreman|captain|sous chef|supervisor|director|"
             r"lead \w+|tenure)\b", ('work',), (), ('work:promotion',), {'employer': True}),
    ('work', r"\b(?:promot\w+|partner|head \w+|chief|manager|career|clients?|rank|business|shop|restaurant|firm|"
             r"practice|studio)\b", ('work',), (), (), {'job': True}),
    ('money', r"\b(?:money|debts?|loans?|mortgage|afford|sav\w+|buy\w*|pay\w* off|nest egg)\b", ('savings',), (), (), {}),
    ('learning', r"\b(?:learn\w*|stud\w+|master\w*|fluent|language|exams?|licen[cs]e|apprenticeship)\b",
     ('pastime', 'work'), (), (), {}),
    ('body', r"\b(?:marathon|race|triathlon|fit\w*|strong\w*|belt|tournament|championship|compet\w+|summit|climb\w*)\b",
     ('pastime',), (), (), {}),
    ('craft', r"\b(?:novel|book|album|record|exhibit\w*|show|band|paint\w*|writ\w*|publish\w*|perform\w*|stage|songs?|"
              r"film|portfolio|collection|play\w*)\b", ('pastime', 'work'), (), (), {}),
    ('people', r"\b(?:travel\w*|trip|world|abroad|voyage|journey)\b", ('savings',), (), (), {}),
)
ANY_SOURCE = ('savings', 'work', 'pastime')
PASTIME_KINDS = {'body': ('sport', 'dance', 'outdoors'), 'craft': ('music', 'crafts', 'art', 'stage', 'words'),
                 'learning': ('words', 'music', 'crafts', 'art')}
MONTHS = (18, 42)


def gerund(phrase: str) -> str:
    """'open her own bakery' as 'opening her own bakery'."""
    verb, _space, rest = phrase.partition(' ')
    low = verb.lower()
    if low.endswith('ie'):
        low = low[:-2] + 'ying'
    elif low.endswith('e') and not low.endswith('ee') and low != 'be':
        low = low[:-1] + 'ing'
    else:
        low = low + (low[-1] if low in DOUBLED else '') + 'ing'
    return f'{low} {rest}'.strip()


def wanted(definition: dict) -> list[tuple[str, str]]:
    """(what they want, the savings label when the card says they are saving for it) for each sentence on the card
    that says so, in the card's order, in words that read after "working toward"."""
    text = '\n'.join(definition.get(key) or '' for key in CARD_FIELDS)
    result = []
    for found in WANT.finditer(text):
        what = TRAILING.sub('', CLAUSE_END.split(found.group('what'))[0].strip())
        if len(what) < 4 or NOT_AIMS.search(what) or NEGATED.search(text[max(0, found.start() - 40):found.start()]):
            continue
        what = re.sub(r"\b(?:her|his|my|its|herself|himself|myself|she|he|I)\b",
                      lambda word: THEIRS[word.group(0).lower()], what)
        if found.group('verb'):
            what = gerund(what)
        result.append((f'the money for {what}', what) if found.group('saving') else (what, ''))
    return result


def written(who: Who, used: set[str]) -> dict | None:
    """The first thing their card says they want that something in their life can move."""
    for text, label in wanted(who.definition):
        if text.casefold() in used:
            continue
        kinds = []
        for kind, words, sources, serves, done, needs in WRITTEN:
            if not re.search(words, text, re.IGNORECASE):
                continue
            kinds.append(kind)
            entry = written_entry(who, text, kind, sources, serves, done, needs, label)
            if fits(entry, who):
                return entry
        # Nothing in their life fits the usual way there: it keeps its kind and moves by whatever can move it.
        entry = written_entry(who, text, (kinds or ['people'])[0], ANY_SOURCE, (), (), {}, label)
        entry['by'] = usable(entry, who)
        if entry['by']:
            return entry
    return None


def written_entry(who: Who, text: str, kind: str, sources, serves, done, needs: dict, label: str) -> dict:
    named = hobbies.match(text, who.era)
    return {'id': 'own', 'kind': kind, 'text': text, 'source': 'written', 'by': list(sources), 'serves': list(serves),
            'done': list(done), 'needs': dict(needs), 'eras': ['any'], 'months': list(MONTHS),
            'saving_for': label or {'business': 'the money to open a place', 'buy_place': 'a deposit on a place'}.get(
                serves[0] if serves else '', text if text.startswith('the money for ') else f'the money for {text}'),
            'hobbies': [named['id']] if named else [], 'hobby_kinds': list(PASTIME_KINDS.get(kind, ()))}


# --- Something already under way ---

def underway(connection, timeline_id: str, who: Who, day: date, used: set[str]) -> dict | None:
    """A big turn on its way (a course, a new career, buying a place, a business), else a savings goal of their own."""
    for row in big_turns.running(connection, timeline_id):
        entry = turn_entry(row, decode(row['details']))
        if entry and entry['text'].casefold() not in used:
            return entry
    if who.own_goal and who.saving > 0 and f'the money for {who.own_goal}'.casefold() not in used:
        return {'id': 'underway', 'kind': 'money', 'text': f'the money for {who.own_goal}', 'source': 'underway',
                'by': ['savings'], 'serves': [], 'done': [], 'needs': {}, 'months': list(MONTHS), 'own_goal': True,
                'since': money.goal_since(who.definition.get('money') or {}, day).isoformat()}
    return None


def turn_entry(row: dict, details: dict) -> dict | None:
    stage, kind = details.get('stage'), row['kind']
    found = {
        'school': ('learning', f"finishing {details.get('course')}", 'turn:school:graduated'),
        'career_change': ('work', f"a new start as {big_turns.article(details.get('job') or 'something else')}",
                          'turn:career_change:switched'),
        'buy_place': ('money', 'the keys to a place of their own', 'turn:buy_place:moved'),
    }.get(kind)
    if kind == 'business' and stage in ('planning', 'open'):
        business = details.get('business') or {}
        found = ('work', f"opening {business.get('business', 'a place of their own')}", 'turn:business:open') \
            if stage == 'planning' else ('work', 'getting the business properly on its feet',
                                         'turn:business:established')
    if not found:
        return None
    return {'id': 'underway', 'kind': found[0], 'text': found[1], 'source': 'underway', 'by': ['turn'], 'serves': [],
            'done': [found[2]], 'needs': {}, 'months': list(MONTHS), 'since': row['started_on'],
            'stage': min(len(history(row)), LAST - 1)}


# --- The seeded pick ---

LEAN = {
    'work': (('driven', 1.8), ('unfocused', 0.5), ('orderly', 1.2), ('older', 0.7)),
    'craft': (('creative', 1.5), ('curious', 1.2)),
    'money': (('careful', 1.6), ('spender', 0.6), ('homebody', 1.3)),
    'learning': (('curious', 1.5), ('young', 1.3), ('driven', 1.2)),
    'body': (('active', 1.6), ('older', 0.7)),
    'people': (('restless', 1.4), ('social', 1.3)),
}
# How much likelier an aim is for naming something of theirs (`weight`), and how many aims of a kind have to fit
# them before the kind counts in full.
CLOSE = (('careers', 3.0), ('sectors', 2.0), ('pastimes', 2.0), ('pastime_kinds', 1.5), ('ship', 2.0), ('owner', 1.5),
         ('employment', 1.5))
FULL_CHOICE = 5


def lean(kind: str, who: Who) -> float:
    found = 1.0
    for trait, times in LEAN[kind]:
        if trait in who.traits:
            found *= times
    return found


def weight(entry: dict, who: Who) -> float:
    """Within a kind, the closer an aim is to their own life the likelier it is: one that names their career or
    their line of work, one about a pastime of theirs by name (more so one from their own written interests), one
    for their city's era or for life aboard."""
    found, needs = float(entry.get('weight', 1)), entry.get('needs') or {}
    for key, times in CLOSE:
        if key in needs:
            found *= times
    if 'any' not in entry['eras']:
        found *= 1.5
    row = pastime_for(entry, who) if entry['by'][0] == 'pastime' else None
    if row and row['hobby'] in entry.get('hobbies', ()):
        found *= 2.0
    return found * (1.3 if row and row['source'] == 'interest' else 1.0)


def seeded(who: Who, seed: str, day: date, used: set[str]) -> dict | None:
    """The kind first, leaning by who they are, so a kind with more entries in the bank is no likelier; a kind with
    only an aim or two that fit them is less likely. Then an aim of that kind."""
    options = [entry for entry in entries() if entry['id'] not in used and entry['text'].casefold() not in used
               and fits(entry, who)]
    counts = {kind: sum(entry['kind'] == kind for entry in options) for kind in KINDS}
    kinds = [kind for kind in KINDS if counts[kind]]
    on = day.isoformat()
    kind = generators.pick(seed, f'kind:{on}', kinds,
                           [lean(kind, who) * min(counts[kind], FULL_CHOICE) / FULL_CHOICE for kind in kinds])
    found = [entry for entry in options if entry['kind'] == kind]
    chosen = generators.pick(seed, f'pick:{on}', found, [weight(entry, who) for entry in found])
    return {**chosen, 'source': 'seeded'} if chosen else None


# --- State ---

COLUMNS = ('id', 'timeline_id', 'aim', 'kind', 'text', 'source', 'status', 'stage', 'steps', 'per_stage', 'since',
           'picked_on', 'stage_on', 'ended_on', 'hold_until', 'details', 'created_at', 'updated_at')
STATE = ('status', 'stage', 'steps', 'stage_on', 'ended_on', 'hold_until')


def read(row: dict | None) -> dict | None:
    return {**row, 'details': decode(row['details'])} if row else None


def current(connection, timeline_id: str, day: date | None = None) -> dict | None:
    """The aim they are working toward (as of a day, when given); None when they have none or the slider is Off."""
    if not ACTIVE or not level(connection):
        return None
    found = read(optional(connection, "SELECT * FROM aims WHERE timeline_id=? AND status='active' ORDER BY picked_on "
                          'DESC, created_at DESC LIMIT 1', (timeline_id,)))
    return found if found and (day is None or found['picked_on'] <= day.isoformat()) else None


def save(connection, aim: dict, now) -> None:
    connection.execute(f"UPDATE aims SET {', '.join(f'{key}=?' for key in STATE)}, details=?, updated_at=? WHERE id=?",
                       (*(aim[key] for key in STATE), encode(aim['details']), stamp(now), aim['id']))


def log(connection, aim: dict, day: date, kind: str, text: str, now, details: dict | None = None) -> None:
    connection.execute('INSERT INTO aim_log (id, timeline_id, aim_id, local_date, kind, text, stage, details, created_at) '
                       'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (identifier(), aim['timeline_id'], aim['id'], day.isoformat(), kind, text, aim['stage'],
                        encode(details or {}), stamp(now)))


def used_before(connection, timeline_id: str) -> set[str]:
    """Bank ids and texts of the aims they already had, so the next one is something else."""
    rows = many(connection, 'SELECT aim, text FROM aims WHERE timeline_id=?', (timeline_id,))
    return {row['aim'] for row in rows} | {row['text'].casefold() for row in rows}


def on_hold(aim: dict, day: date) -> bool:
    return bool(aim['hold_until']) and aim['hold_until'] > day.isoformat()


# --- Walking their life ---

@dataclass(frozen=True)
class Event:
    """Something that really happened on a day: a step toward the aim, worth a whole stage, the thing that finishes
    it (`done`), a bad turn, or what ends it."""
    ref: str
    way: str  # step, stage, done, bad or end
    text: str  # What they did, with no subject: "wrapped up the spring menu, and it went well".


class Walk:
    """What a walk reads once: the companion, the slider, the cursor and their chapters."""

    def __init__(self, connection, companion: dict, now, chosen: int, world=None):
        self.connection, self.companion, self.now, self.level = connection, companion, now, chosen
        self.timeline_id = companion['active_timeline_id']
        self.definition = companion['version']['definition']
        if chosen:  # Their pastimes, seeded the first time anything reads them, are part of who the pick reads.
            if world is None:
                from companion.world.source import CatalogWorld
                world = CatalogWorld()
            hobbies.ensure(connection, self.timeline_id, self.definition, world, now, companion['version']['timezone'])
        self.seed = f'aims:{self.timeline_id}'
        self.state = optional(connection, 'SELECT * FROM aim_days WHERE timeline_id=?', (self.timeline_id,))
        self.quiet_until = self.state['quiet_until'] if self.state else None
        self.aim = current(connection, self.timeline_id)
        self.check_day = 1 + int(generators.unit(self.seed, 'check-day') * 28)
        self.save_day = int(generators.unit(self.seed, 'save-day') * 7)
        self.first_day: date | None = None
        self.today = storylines.local_today(companion, now)
        self.chapters = [(row, history(row)) for row in many(
            connection, 'SELECT * FROM life_chapters WHERE timeline_id=? AND undone_at IS NULL ORDER BY started_on, '
            'created_at', (self.timeline_id,))]

    def who(self, day: date) -> Who:
        return who_of(self.connection, self.companion, day)

    def chapters_on(self, day: date) -> list[tuple[dict, int, tuple]]:
        """(chapter, index, (day, stage, title, how)) for each chapter that began or reached a stage on this day."""
        on = day.isoformat()
        return [(row, index, entry) for row, found in self.chapters for index, entry in enumerate(found)
                if entry[0] == on]

    def proud(self, text: str, day: date) -> None:
        """A stage reached or the aim achieved: proud of what they did, in their mood (Their moods)."""
        key = f"companion:{self.companion['id']}"
        held = moods.stored(self.connection, key, self.now)
        if (self.today - day).days > PROUD_DAYS or held and held['feeling'] in HEAVIER:
            return
        moods.save(self.connection, key, 'proud', 2, None, f'{big_turns.first(self.definition)} {text}', self.now,
                   since=True)

    def quiet(self, day: date, span: tuple[int, int]) -> None:
        low, high = span
        days = low + int((high - low + 1) * generators.unit(self.seed, 'quiet', day.isoformat()))
        self.quiet_until = (day + timedelta(days=days)).isoformat()


def history(row: dict) -> list[tuple[str, str | None, str, str | None]]:
    """(day, stage, title, how it went) for each stage a chapter reached, oldest first (big_turns.save_stage keeps
    the row as it stood before each one); a chapter that happens in a day is its own one entry, with no stage."""
    details = decode(row.get('details') or '{}')
    found = [(snapshot['details'].get('stage_on') or row['started_on'], snapshot['details'].get('stage'),
              snapshot['title'], snapshot['details'].get('how')) for snapshot in details.get('before', ())]
    return [*found, (details.get('stage_on') or row['started_on'], details.get('stage'), row['title'],
                     details.get('how'))]


def advance(connection, companion: dict, world, now) -> dict | None:
    """Walk the days since last time: pick an aim when they have none and its quiet spell is over, and move the one
    they have by what happened each day. Off, only the cursor moves, so turning it on starts from that day."""
    if not ACTIVE:
        return None
    today = storylines.local_today(companion, now)
    timeline_id = companion['active_timeline_id']
    done = optional(connection, 'SELECT through FROM aim_days WHERE timeline_id=?', (timeline_id,))
    if done and done['through'] >= today.isoformat():  # Already walked today: nothing to read or write.
        return current(connection, timeline_id)
    walk = Walk(connection, companion, now, level(connection), world)
    if walk.level:
        through = date.fromisoformat(walk.state['through']) if walk.state else today - timedelta(days=1)
        day = walk.first_day = max(through + timedelta(days=1), today - timedelta(days=CATCH_UP_DAYS))
        while day <= today:
            walk_day(walk, day)
            day += timedelta(days=1)
    connection.execute('INSERT INTO aim_days (timeline_id, through, quiet_until, updated_at) VALUES (?, ?, ?, ?) '
                       'ON CONFLICT(timeline_id) DO UPDATE SET through=excluded.through, '
                       'quiet_until=excluded.quiet_until, updated_at=excluded.updated_at',
                       (walk.timeline_id, today.isoformat(), walk.quiet_until, stamp(now)))
    return walk.aim


def turned_on(connection) -> None:
    """The slider came on from Off: today is walked again, so nobody waits until tomorrow for an aim."""
    connection.execute("UPDATE aim_days SET through=date(through, '-1 day')")


def walk_day(walk: Walk, day: date) -> None:
    aim = walk.aim
    if aim is None:
        if not walk.quiet_until or walk.quiet_until <= day.isoformat():
            pick(walk, day)
        return
    before = json.dumps(aim, sort_keys=True)
    for event in events_on(walk, aim, day):
        if aim['status'] == 'active':
            apply(walk, aim, event, day)
    if aim['status'] == 'active' and (because := outgrown(walk, aim, day)):
        finish(walk, aim, day, 'ended', f"let go of {aim['text']}", QUIET_DAYS, because)
    if aim['status'] == 'active' and day.day == walk.check_day:
        monthly(walk, aim, day)
    if json.dumps(aim, sort_keys=True) != before:
        save(walk.connection, aim, walk.now)
    if aim['status'] != 'active':
        walk.aim = None


# --- The pick ---

def pick(walk: Walk, day: date) -> None:
    """Their card's own words, then what is already under way, then the bank; with nothing that fits, look again in
    a month."""
    connection, who = walk.connection, walk.who(day)
    used = used_before(connection, walk.timeline_id)
    entry = written(who, used) or underway(connection, walk.timeline_id, who, day, used) or \
        seeded(who, walk.seed, day, used)
    if not entry:
        walk.quiet(day, (RETRY_DAYS, RETRY_DAYS))
        return
    walk.quiet_until = None
    walk.aim = begin(walk, who, entry, day, first=not used)


def begin(walk: Walk, who: Who, entry: dict, day: date, first: bool) -> dict:
    """The aim as a row. Their first one has a head start by their age and how long the world has run; one already
    under way stands where it stands; a later one starts from the beginning."""
    aim = drafted(walk, who, entry, day, first)
    walk.connection.execute(f"INSERT INTO aims ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                            tuple(encode(aim[key]) if key == 'details' else aim[key] for key in COLUMNS))
    log(walk.connection, aim, day, 'picked', f"set their mind on {aim['text']}", walk.now,
        {'source': aim['source'], 'head_start': bool(aim['stage'])})
    return aim


def drafted(walk: Walk, who: Who, entry: dict, day: date, first: bool) -> dict:
    """What an aim's row would be from this day: what moves it, how long it takes, how far along it starts."""
    seed = f"{walk.seed}:{entry['id']}:{day.isoformat()}"
    low, high = entry['months']
    months = low + (high - low) * generators.unit(seed, 'months')
    sources = usable(entry, who) or list(entry['by'])
    share = head_start(seed, who) if first and entry['source'] != 'underway' and sources[0] != 'turn' else 0.0
    since = date.fromisoformat(entry['since']) if entry.get('since') else \
        day - timedelta(days=int(share * months * 30.4) + (14 if first else 0))
    row = pastime_for(entry, who) if 'pastime' in sources else None
    details = {'by': sources, 'serves': list(entry.get('serves', ())), 'done': list(entry.get('done', ())),
               'needs': entry.get('needs') or {}, 'months': round(months, 1), 'steady': bool(entry.get('steady')),
               'moved_on': day.isoformat(),
               'hobby': {'id': row['hobby'], 'name': row['name']} if row else None,
               'finish': (entry.get('finish') or '').replace('{hobby}', row['name'] if row else 'it'),
               'saving': saving_plan(who, entry, months, since, walk.level) if 'savings' in sources else None}
    stage = entry.get('stage', min(int(share * LAST), LAST - 1))
    if details['saving']:
        stage = min(saved_quarter(walk, details['saving'], day), LAST - 1)
        details['saving'].update(quarter=stage, best=stage)
    aim = {'id': identifier(), 'timeline_id': walk.timeline_id, 'aim': entry['id'], 'kind': entry['kind'],
           'text': entry['text'].replace('{hobby}', row['name'] if row else 'it'), 'source': entry['source'],
           'status': 'active', 'stage': stage, 'steps': 0,
           'per_stage': per_stage('steady' if sources[0] == 'pastime' and entry.get('steady') else sources[0], months),
           'since': min(since, day).isoformat(), 'picked_on': day.isoformat(), 'stage_on': day.isoformat(),
           'ended_on': None, 'hold_until': None, 'details': details, 'created_at': stamp(walk.now),
           'updated_at': stamp(walk.now)}
    return aim


def head_start(seed: str, who: Who) -> float:
    """How far along a first aim already is (0 to `HEAD_START` of the way): further for a world that has run a
    while and for someone past thirty."""
    most = 0.3 + 0.4 * min(who.ran, 730) / 730 + (0.1 if who.age is not None and who.age >= 30 else 0.0)
    return min(generators.unit(seed, 'head-start') * most, HEAD_START)


def per_stage(source: str, months: float) -> int:
    """Steps that move a stage: one for money put by or a life chapter, else from how often its source brings one."""
    if source not in RATE:
        return 1
    return max(1, min(round(months * RATE[source] / LAST), MOST_STEPS))


def saving_plan(who: Who, entry: dict, months: float, since: date, chosen: int) -> dict:
    """What the money goal becomes while this is the aim: its label, an amount their saving reaches in about the
    aim's span (with the share of fun money the aim moves across), and since when. A goal of their own stays as the
    user wrote it (`own`)."""
    if entry.get('own_goal'):
        return {'own': True, 'quarter': 0}
    daily = who.saving + who.fun * SAVING_SHIFT[chosen]
    return {'label': entry.get('saving_for') or f"the money for {entry['text']}",
            'amount': round(daily * months * 30.4 * 0.9, 2), 'since': since.isoformat(), 'quarter': 0}


def saved_quarter(walk: Walk, plan: dict, day: date) -> int:
    """How many quarters of the money are put by on this day (0 to 4), as the budget counts it."""
    home = money.household(walk.connection, walk.timeline_id, walk.definition, day)
    if home and not plan.get('own'):
        home = {**home, 'aim': {'shift': SAVING_SHIFT[walk.level], **plan}}
    view = money.snapshot(walk.definition, day.isoformat(), home)
    if not view.get('available') or view['goal']['custom'] != bool(plan.get('own')):
        return plan.get('quarter', 0)
    return min(int(view['goal']['share'] * LAST + 1e-6), LAST)


# --- What happened on a day ---

WORK_WAYS = {'promotion': 'stage', 'raise': 'step', 'good-year': 'stage', 'freeze': 'bad', 'flat-year': 'bad',
             'laid-off': 'bad', 'quit': 'bad'}
WORK_TEXT = {'promotion': 'was promoted at work', 'raise': 'got the yearly raise',
             'good-year': 'had a good year at the place', 'freeze': 'got no raise this year',
             'flat-year': 'had a flat year at the place', 'laid-off': 'was laid off', 'quit': 'quit their job'}
QUARTERS = ('', 'put by a quarter of {label}', 'put by half of {label}', 'put by three quarters of {label}',
            'put by all of {label}')
BUSINESS_HOW = {'grows': ('step', 'had a growing quarter at the business'),
                'steady': ('step', 'kept the business ticking along another quarter'),
                'stalls': ('bad', 'had a slow quarter at the business')}


def events_on(walk: Walk, aim: dict, day: date) -> list[Event]:
    sources = aim['details']['by']
    found = []
    if 'work' in sources:
        found += work_events(walk, aim, day)
    if 'pastime' in sources:
        found += pastime_events(walk, aim, day)
    if 'turn' in sources:
        found += turn_events(walk, aim, day)
    if 'savings' in sources and day.weekday() == walk.save_day:
        found += saving_events(walk, aim, day)
    return found


def work_events(walk: Walk, aim: dict, day: date) -> list[Event]:
    """The day's work events; on the first day walked, also ones written since last time for a day already walked
    (a promotion a storyline gave, work.storyline_promotions)."""
    rows = many(walk.connection, 'SELECT * FROM work_events WHERE timeline_id=? AND local_date=? ORDER BY created_at',
                (walk.timeline_id, day.isoformat()))
    if day == walk.first_day and walk.state:
        rows = [*many(walk.connection, 'SELECT * FROM work_events WHERE timeline_id=? AND local_date<? AND '
                      'local_date>=? AND created_at>? ORDER BY local_date, created_at',
                      (walk.timeline_id, day.isoformat(), aim['picked_on'], walk.state['updated_at'])), *rows]
    return [event for row in rows if (event := work_event(row, aim, walk.level))]


def work_event(row: dict, aim: dict, chosen: int) -> Event | None:
    kind, ref = row['kind'], f"work:{row['key']}"
    if kind == 'project':
        title, _, how = row['text'].partition('; ')
        if how == work.OUTCOME_WORDS['well']:
            return Event(ref, 'step', f'{title}, and it went well')
        if how == work.OUTCOME_WORDS['rough']:
            return Event(ref, 'bad', f'{title}, and it was a rough one')
        # A project that only went fine is progress on Light, where everything steady counts.
        return Event(ref, 'step', f'{title}, and it went fine') if chosen == 1 else None
    if kind not in WORK_WAYS:
        return None
    return Event(ref, 'done' if f'work:{kind}' in aim['details']['done'] else WORK_WAYS[kind], WORK_TEXT[kind])


def pastime_row(walk: Walk, aim: dict) -> dict | None:
    named = aim['details'].get('hobby') or {}
    return optional(walk.connection, 'SELECT * FROM hobbies WHERE timeline_id=? AND hobby=? AND name=? ORDER BY '
                    "status='dropped', position LIMIT 1", (walk.timeline_id, named.get('id'), named.get('name')))


def pastime_events(walk: Walk, aim: dict, day: date) -> list[Event]:
    """Milestones in the pastime it is about, letting it slide and giving it up; for an aim about keeping at it
    (`steady`), a month of keeping it up too."""
    row, on = pastime_row(walk, aim), day.isoformat()
    if not row:
        return [Event(f'hobby:gone:{on}', 'end', f"no longer keeps up {(aim['details'].get('hobby') or {}).get('name')}")]
    ways = {'milestone': 'step', 'stalled': 'bad', 'dropped': 'end'}
    found = [Event(f"hobby:{row['id']}:{item['kind']}:{on}", ways[item['kind']], item['text'])
             for item in many(walk.connection, "SELECT kind, text FROM hobby_log WHERE hobby_id=? AND local_date=? AND "
                              "kind IN ('milestone', 'stalled', 'dropped') ORDER BY created_at", (row['id'], on))]
    if aim['details'].get('steady') and day.day == walk.check_day:
        since = (day - timedelta(days=30)).isoformat()
        sessions = walk.connection.execute(
            "SELECT COUNT(*) AS n FROM hobby_log WHERE hobby_id=? AND kind='session' AND local_date>? AND "
            'local_date<=?', (row['id'], since, on)).fetchone()['n']
        if sessions >= STEADY_SESSIONS:
            found.append(Event(f"hobby:{row['id']}:steady:{on}", 'step', f"kept up {row['name']} all month"))
    return found


def turn_kinds(aim: dict) -> set[str]:
    """The life chapters that move it: the ones it leads to, and the one that finishes it."""
    done = {found.split(':')[1] for found in aim['details']['done'] if found.startswith('turn:')}
    return set(aim['details']['serves']) | done


def turn_events(walk: Walk, aim: dict, day: date) -> list[Event]:
    kinds = turn_kinds(aim)
    return [event for row, index, entry in walk.chapters_on(day) if row['kind'] in kinds
            and (event := turn_event(aim, row, index, entry, walk.companion))]


def turn_event(aim: dict, row: dict, index: int, entry: tuple, companion: dict) -> Event | None:
    """A chapter beginning or reaching a stage: the stage that finishes the aim, a business's quarter (a step, or a
    slow one), one that folded (the aim ends), else worth a whole stage."""
    _day, stage, title, how = entry
    ref, kind = f"turn:{row['id']}:{index}", row['kind']
    text = told(title, big_turns.first(companion['version']['definition']))
    if stage in ('folded', 'back'):
        return Event(ref, 'end', text) if stage == 'folded' else None
    if (f'turn:{kind}:{stage}' if stage else f'turn:{kind}') in aim['details']['done']:
        return Event(ref, 'done', 'saw the business through its first two years' if stage == 'established' else text)
    if kind == 'business' and how in BUSINESS_HOW:
        return Event(ref, *BUSINESS_HOW[how])
    return Event(ref, 'stage', text)


def told(title: str, name: str) -> str:
    """A chapter's title ("Kim went back to school for night classes in bookkeeping") as what they did, with no
    subject and in the past."""
    text = title.removeprefix(f'{name} ') if title.startswith(f'{name} ') else title[:1].lower() + title[1:]
    for before, after in (('and you are buying a place together', 'started buying a place with you'),
                          ('is starting ', 'set about starting '), ('is ', 'started ')):
        if text.startswith(before):
            return after + text[len(before):]
    return text


def saving_events(walk: Walk, aim: dict, day: date) -> list[Event]:
    """Once a week: another quarter of the money put by is worth a stage (the first time it is reached), all of it
    finishes an aim that needs nothing else, and money that had to come back out is a bad turn."""
    plan = aim['details']['saving']
    seen, now = plan.get('quarter', 0), saved_quarter(walk, plan, day)
    if now == seen or now > seen and (day - date.fromisoformat(plan.get('moved_on') or aim['picked_on'])).days < SAVING_GAP:
        return []
    label = aim['text'] if plan.get('own') else plan.get('label') or aim['text']
    label = label if label.startswith('the money') else f'the money for {label}'
    ref = f'savings:{day.isoformat()}'
    if now < seen:
        plan['quarter'] = now
        return [Event(ref, 'bad', f'had to dip into {label}')]
    plan['quarter'], plan['moved_on'] = seen + 1, day.isoformat()
    if plan['quarter'] <= plan.get('best', 0):  # Back to where they were before money had to come out.
        return []
    plan['best'] = plan['quarter']
    text = QUARTERS[plan['quarter']].format(label=label)
    return [Event(ref, 'done' if plan['quarter'] == LAST and not aim['details']['done'] else 'stage', text)]


# --- What it does to the aim ---

def apply(walk: Walk, aim: dict, event: Event, day: date) -> None:
    if event.way == 'end':
        finish(walk, aim, day, 'ended', f"let go of {aim['text']}", QUIET_DAYS, event.text)
    elif event.way == 'bad':
        setback(walk, aim, event, day)
    elif event.way == 'done':
        achieve(walk, aim, event, day)
    elif event.way == 'stage':
        move(walk, aim, event, day)
    elif not on_hold(aim, day):
        aim['steps'] += 1
        aim['details']['moved_on'] = day.isoformat()
        if aim['steps'] >= aim['per_stage']:
            move(walk, aim, event, day)
        else:
            log(walk.connection, aim, day, 'step', event.text, walk.now, {'ref': event.ref})


def move(walk: Walk, aim: dict, event: Event, day: date) -> None:
    """Up a stage. An aim that something has to finish (a promotion, keys day) waits at nearly there for it."""
    aim['details']['moved_on'] = day.isoformat()
    if aim['details']['done'] and aim['stage'] >= LAST - 1:
        aim['steps'] = min(aim['steps'], aim['per_stage'])
        log(walk.connection, aim, day, 'step', event.text, walk.now, {'ref': event.ref})
        return
    aim.update(stage=aim['stage'] + 1, steps=0, stage_on=day.isoformat(), hold_until=None)
    if aim['stage'] >= LAST:
        # An aim that is one thing done ("a full marathon") is finished by doing it.
        achieve(walk, aim, Event(event.ref, 'done', aim['details'].get('finish') or event.text), day)
    else:
        log(walk.connection, aim, day, 'stage', event.text, walk.now, {'ref': event.ref})
        walk.proud(event.text, day)


def achieve(walk: Walk, aim: dict, event: Event, day: date) -> None:
    aim.update(stage=LAST, steps=0, status='achieved', stage_on=day.isoformat(), ended_on=day.isoformat(),
               hold_until=None)
    log(walk.connection, aim, day, 'achieved', event.text, walk.now, {'ref': event.ref})
    walk.proud(event.text, day)
    walk.quiet(day, QUIET_DAYS)


def setback(walk: Walk, aim: dict, event: Event, day: date) -> None:
    """A bad turn: nothing on Light; on True to life now and then it holds the aim in place for a few weeks; on
    Dramatic more often, and it can cost a stage instead."""
    chosen = walk.level
    if on_hold(aim, day) or generators.unit(walk.seed, 'setback', event.ref) >= SETBACK[chosen]:
        return
    if chosen >= 3 and aim['stage'] > 0 and generators.unit(walk.seed, 'cost', event.ref) < COSTS_STAGE:
        aim.update(stage=aim['stage'] - 1, steps=0, stage_on=day.isoformat())
        log(walk.connection, aim, day, 'setback', event.text, walk.now, {'ref': event.ref, 'lost_stage': True})
        return
    low, high = HOLD_DAYS[chosen]
    days = low + int((high - low + 1) * generators.unit(walk.seed, 'hold', event.ref))
    aim['hold_until'] = (day + timedelta(days=days)).isoformat()
    log(walk.connection, aim, day, 'setback', event.text, walk.now, {'ref': event.ref, 'hold_until': aim['hold_until']})


def finish(walk: Walk, aim: dict, day: date, status: str, text: str, span: tuple[int, int], because: str = '') -> None:
    aim.update(status=status, ended_on=day.isoformat(), hold_until=None)
    log(walk.connection, aim, day, status, text, walk.now, {'because': because} if because else {})
    walk.quiet(day, span)


def outgrown(walk: Walk, aim: dict, day: date) -> str:
    """The life chapter that took the aim away, as what they did ('' while it still fits): it no longer has what it
    needs (retired, the business closed, no longer renting), or they changed careers out from under an aim at work.
    A chapter the aim itself leads to never ends it."""
    kinds = turn_kinds(aim)
    found = [(row, entry) for row, _index, entry in walk.chapters_on(day) if row['kind'] not in kinds]
    if not found:
        return ''
    who, details = walk.who(day), aim['details']
    lost = not needs_met(details.get('needs') or {}, who, STANDING) or details['by'][0] == 'work' and not who.job
    changed = aim['kind'] == 'work' and details['by'][0] == 'work' and \
        any(row['kind'] == 'career_change' for row, _entry in found)
    return told(found[-1][1][2], who.name) if lost or changed else ''


def monthly(walk: Walk, aim: dict, day: date) -> None:
    """On Dramatic, an aim the app picked that nothing has moved in months may be given up for something else.
    Their card's own words and what the user set are never given up on their own."""
    if walk.level < 3 or aim['source'] in ('written', 'user'):
        return
    stuck = (day - date.fromisoformat(aim['details'].get('moved_on') or aim['stage_on'])).days >= STUCK_DAYS
    if stuck and generators.unit(walk.seed, 'give-up', day.isoformat()) < GIVE_UP:
        finish(walk, aim, day, 'given_up', f"gave up on {aim['text']}", QUIET_AFTER_GIVING_UP)


# --- The tilts ---

def chapter_facts(connection, timeline_id: str, day: date) -> dict:
    """What chapter:next reads (consequences.json): `aim_<kind>` for each life chapter the aim leads to, 1 when it
    only helps, 2 when the chapter is the step it takes (it finishes the aim, or is its main source), 3 when the aim
    is waiting on that step: nearly there with only the chapter left, or nothing else has moved it for
    `WAITING_DAYS`. Nothing while it is held."""
    aim = current(connection, timeline_id, day)
    if not aim or on_hold(aim, day):
        return {}
    details = aim['details']
    needed = {found.split(':')[1] for found in details['done'] if found.startswith('turn:')}
    main = details['by'][0] == 'turn'
    idle = (day - date.fromisoformat(details.get('moved_on') or aim['stage_on'])).days >= WAITING_DAYS
    waiting = aim['stage'] >= LAST - 1 or main and idle
    return {f'aim_{kind}': 3 if waiting and (main or kind in needed) else 2 if main or kind in needed else 1
            for kind in details['serves']}


def name(connection, timeline_id: str, day: date, definition: dict) -> str:
    """The aim in words for the engine's reasons ("{name} is working toward {aim}"); '' with none."""
    aim = current(connection, timeline_id, day)
    return theirs(aim['text'], definition) if aim else ''


def theirs(text: str, definition: dict) -> str:
    """An aim's words with "their" said with the companion's own pronouns when those are known ("a place of her
    own"), for a line that names them."""
    return pronouns.said(f' {text} ', ((' their ', ' {their} '),), definition).strip()


def promotion_chance(connection, companion: dict, day: date, chance: float, roll: float, now) -> float:
    """The review's chance of a promotion with their aim counted: an aim at work they move by their work makes it
    likelier, more again when they are nearly there. The odds and why are kept the way the engine's outcomes are."""
    aim = current(connection, companion['active_timeline_id'], day)
    details = aim['details'] if aim else {}
    if not aim or aim['kind'] != 'work' or 'work' not in details['by'] or on_hold(aim, day) or not chance:
        return chance
    nearly = aim['stage'] >= LAST - 1
    tilted = min(chance * PROMOTION_TIMES[level(connection)] * (NEARLY_TIMES if nearly else 1.0), MOST_PROMOTION)
    definition = companion['version']['definition']
    who = big_turns.first(definition)
    reasons = [f"{who} is working toward {theirs(aim['text'], definition)}", *([f'{who} is nearly there'] if nearly else [])]
    options = [{'option': 0, 'odds': round(tilted, 3), 'reasons': reasons, 'moves': ['more'] * len(reasons),
                'label': f'{who} is promoted'},
               {'option': 1, 'odds': round(1 - tilted, 3), 'reasons': [], 'moves': [], 'label': 'No promotion this year'}]
    consequences.record(connection, timeline_id=companion['active_timeline_id'], choice=REVIEW,
                        subject=f"aim:review:{companion['active_timeline_id']}:{day.year}",
                        label=f"Whether {who} is promoted at this year's review", options=options,
                        picked=0 if roll < tilted else 1, day=day.isoformat(), timestamp=stamp(now), names={'name': who})
    return tilted


def extra_sessions(connection, timeline_id: str, row: dict, monday: date) -> int:
    """Sessions a week added to a pastime while it is what their aim is about (read by hobbies.Life.week_days). By
    the week's Monday, so the days already walked stay as they were."""
    if not ACTIVE or not (chosen := level(connection)):
        return 0
    on = monday.isoformat()
    found = optional(connection, "SELECT id FROM aims WHERE timeline_id=? AND picked_on<=? AND (ended_on IS NULL OR "
                     "ended_on>?) AND json_extract(details, '$.hobby.id')=? AND json_extract(details, '$.hobby.name')=? "
                     'LIMIT 1', (timeline_id, on, on, row['hobby'], row['name']))
    return EXTRA_SESSIONS[chosen] if found else 0


def saving(connection, timeline_id: str, day: date) -> dict | None:
    """What an aim that takes money does to the budget (money.household): `shift`, the share of their fun money put
    by instead, and the goal it gives the savings (label, amount, since), unless the goal is the user's own."""
    aim = current(connection, timeline_id, day)
    plan = aim['details'].get('saving') if aim else None
    if not plan:
        return None
    shift = {'shift': SAVING_SHIFT[level(connection)]}
    return shift if plan.get('own') else {**shift, **{key: plan[key] for key in ('label', 'amount', 'since')}}


# --- Screens ---

def view(connection, timeline_id: str, day: date) -> dict:
    """What they are working toward as the screens read it, with what moved it lately and the aims before it."""
    aim = current(connection, timeline_id, day)
    past = [read(row) for row in many(connection, "SELECT * FROM aims WHERE timeline_id=? AND status!='active' AND "
                                      'ended_on<=? ORDER BY ended_on DESC LIMIT 5', (timeline_id, day.isoformat()))]
    return {'level': level(connection) if ACTIVE else 0, 'aim': aim_view(connection, aim, day) if aim else None,
            'stages': list(STAGES),
            'past': [{'id': row['id'], 'kind': row['kind'], 'text': row['text'], 'status': row['status'],
                      'since': row['since'], 'ended_on': row['ended_on']} for row in past]}


def aim_view(connection, aim: dict, day: date) -> dict:
    steps = many(connection, 'SELECT local_date, kind, text, stage, details FROM aim_log WHERE aim_id=? AND '
                 f"kind!='picked' AND {AS_WORDED.format('')} AND local_date<=? ORDER BY local_date DESC, "
                 'created_at DESC LIMIT 5',
                 (aim['id'], day.isoformat()))
    return {'id': aim['id'], 'kind': aim['kind'], 'kind_label': KINDS[aim['kind']], 'text': aim['text'],
            'source': aim['source'], 'stage': aim['stage'], 'stage_text': STAGES[aim['stage']], 'since': aim['since'],
            'stage_on': aim['stage_on'], 'on_hold': on_hold(aim, day),
            # False when nothing in their life moves it and it stands where the player sets it (aim_changes.INERT).
            'moves': bool(aim['details']['by'] != ['turn'] or aim['details']['serves'] or aim['details']['done']),
            # by_you: the player set this stage by hand (aim_changes.set_stage), nothing in their life did.
            'lately': [{'on': row['local_date'], 'kind': row['kind'], 'text': row['text'], 'stage': row['stage'],
                        'by_you': decode(row['details']).get('by') == 'user'} for row in steps]}


# --- Timelines ---

def copy(connection, parent_id: str, new_id: str, cutoff: str) -> None:
    """A fork keeps their aims and what happened up to the cutoff: each aim stands where its last entry by then left
    it, one that ended later is theirs again, and the days after are walked afresh."""
    state = optional(connection, 'SELECT * FROM aim_days WHERE timeline_id=?', (parent_id,))
    if not state:
        return
    day = cutoff[:10]
    for row in many(connection, 'SELECT * FROM aims WHERE timeline_id=? AND picked_on<=?', (parent_id, day)):
        logged = many(connection, 'SELECT * FROM aim_log WHERE aim_id=? AND local_date<=? ORDER BY local_date, '
                        'created_at', (row['id'], day))
        aim = as_of(row, logged, day)
        aim.update(id=identifier(), timeline_id=new_id)
        connection.execute(f"INSERT INTO aims ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                           tuple(aim[key] for key in COLUMNS))
        for entry in logged:
            connection.execute('INSERT INTO aim_log (id, timeline_id, aim_id, local_date, kind, text, stage, details, '
                               'created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                               (identifier(), new_id, aim['id'], entry['local_date'], entry['kind'], entry['text'],
                                entry['stage'], entry['details'], entry['created_at']))
    quiet = state['quiet_until'] if state['quiet_until'] and state['through'] <= day else None
    connection.execute('INSERT INTO aim_days (timeline_id, through, quiet_until, updated_at) VALUES (?, ?, ?, ?)',
                       (new_id, min(state['through'], day), quiet, cutoff))


def as_of(row: dict, log_rows: list[dict], day: str) -> dict:
    """An aim's row as it stood at the end of a day, from its log up to then."""
    if not row['ended_on'] or row['ended_on'] <= day:
        return dict(row)
    last = log_rows[-1] if log_rows else None
    moved = [entry for entry in log_rows if entry['kind'] != 'step']
    steps = sum(entry['kind'] == 'step' for entry in log_rows[log_rows.index(moved[-1]) + 1:]) if moved else 0
    held = decode(moved[-1]['details']).get('hold_until') if moved and moved[-1]['kind'] == 'setback' else None
    return {**row, 'status': 'active', 'ended_on': None, 'stage': last['stage'] if last else row['stage'],
            'steps': min(steps, row['per_stage']), 'stage_on': moved[-1]['local_date'] if moved else row['picked_on'],
            'hold_until': held if held and held > day else None}
