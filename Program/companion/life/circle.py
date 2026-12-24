"""The companion's social circle (PRD T8).

A few supporting people, assembled once per timeline from the world data and a seed, without a
model. In a known city they come from the world data's circle generator: a name from the city's
name groups, how they know the companion, an age, a home, a job with its weekly routine and a few
regular haunts; relatives may live out of town and have no routine here. Elsewhere a simpler
version picks a first name, a role and a career's routine. Their days advance through the same precomputed agenda as the companion's
(companion/life/agenda.py). They are fictional supporting characters: never the user, never a
real person, and never a source of facts about the user. The user can rename or remove them.

How many people depends on who the companion is: a social butterfly (outgoing, extroverted, life of
the party) gets a bigger circle with friends old and new, coworkers and both parents; a shy homebody
a smaller one. The Life setting `circle_size` overrides it, and grow() adds people to a circle that
was assembled smaller. Who knows whom inside the circle (family, coworkers, old friends) is derived
from roles and a seed by ties(), so storylines between them stay consistent.

Parents and siblings carry the companion's family name. A difference needs a marriage to explain it: a
sibling the circle records as married may go by a married name, and a companion who has married (or names
a maiden name with "née") has relatives with their birth name, or a name of their own when none is given.
Cousins may or may not share it.
"""
import re
from datetime import date, timedelta

from companion.clock import stamp, zone
from companion.database import decode, encode, identifier, many, one, optional
from companion.errors import require
from companion.life import ages, elders, job_words, named
from companion.world import catalog, decades, generators, lifespans, naming

CIRCLE_SIZE = 5
SIZES = {'quiet': 4, 'usual': CIRCLE_SIZE, 'social': 10}
ROLES = ('close friend', 'old friend from school', 'coworker', 'sibling', 'neighbor', 'cousin', 'roommate from years ago')
# The roles a sociable companion's circle fills in without city data (generators.SOCIAL with it).
SOCIAL_ROLES = ('close friend', 'longtime friend', 'coworker', 'sibling', 'parent', 'new friend', 'coworker',
                'friend', 'parent', 'new friend', 'cousin', 'friend')
SOCIAL_WORDS = re.compile(r"\b(?:social butterfly|outgoing|extroverted|extrovert|extraverted|extravert|gregarious|"
                          r"sociable|life of the party|people person|party (?:girl|guy|animal)|knows everyone|bubbly|"
                          r"social life|loves (?:people|parties|meeting people))\b", re.IGNORECASE)
QUIET_WORDS = re.compile(r"\b(?:introverted|introvert|shy|loner|reserved|homebody|recluse|reclusive|solitary|"
                         r"keeps to (?:herself|himself|themselves|themself)|private person|antisocial|anti-social)\b",
                         re.IGNORECASE)
NEGATED = re.compile(r"\b(?:not|never|isn't|aren't|wasn't|hardly|far from|anything but)\s+(?:\w+\s+)?$", re.IGNORECASE)
FAMILY = {'parent', 'mom', 'dad', 'sibling', 'sister', 'brother', 'cousin', 'partner', 'wife', 'husband', 'girlfriend',
          'boyfriend', 'fiancée', 'fiancé', 'son', 'daughter', 'aunt', 'uncle', 'grandmother', 'grandfather',
          'grandparent', 'stepmom', 'stepdad', 'stepparent', 'half sister', 'half brother', 'half sibling', 'stepsister',
          'stepbrother', 'stepsibling', 'stepmum', 'stepmother', 'stepfather'}
GRANDPARENTS = {'grandparent', 'grandmother', 'grandfather', 'grandma', 'grandpa'}
# Family by blood or marriage, and an ex: never friends with the rest of the circle by chance (tie), only when the
# user says so. Someone the companion is seeing may be.
KIN = (FAMILY | GRANDPARENTS | {'ex'}) - {'partner', 'wife', 'husband', 'girlfriend', 'boyfriend', 'fiancée', 'fiancé'}
# A companion younger than this has a grandparent in their circle (v0.15: so People can pass away finds someone old),
# aged by companion/life/elders.py. They come on top of the circle's size.
GRANDCHILD_UNDER = 40
ELDERS = True
# Parents in the circle who parted: a quarter today, this share in an older city, where it reads "separated".
OLDER_PARTED = 0.04
PARTED = {'divorced': 'Divorced from', 'separated': 'Separated from', 'partners': 'Partners with'}
COUPLED = ('married', *PARTED)
# The year two women or two men could marry, by the city's country, for a modern city's world in a past year
# (decades.py): before it, a couple the family plan has married are partners (Vanta, 2026-10-29). A country not
# listed is taken as the US; None is not yet.
SAME_SEX_MARRIAGE = {'us': 2015, 'usa': 2015, 'united states': 2015, 'united kingdom': 2014, 'uk': 2014,
                     'england': 2014, 'japan': None, 'south korea': None, 'korea': None}
SAME_SEX_DEFAULT = 2015
# One-sided ties: one of them knows of the other, who doesn't know them back. Kept as each side sees it.
MIRROR = {'knows of': 'known by', 'known by': 'knows of'}
# Whether someone and the companion know each other (`knowing`): both, only they know the companion ('they'), or only
# the companion knows of them ('companion'). Someone they have never met is one-sided; a fan's words say which way.
NEVER_MET = re.compile(r"\b(?:never (?:actually |really |even )?met|(?:hasn't|haven't|hadn't)(?: yet)? met|"
                       r"(?:has|have|had) (?:never|not)(?: yet)? met|not met|from afar|doesn't know (?:she|he|they) "
                       r"exists?)\b", re.IGNORECASE)
ADMIRER = re.compile(r"\b(?:fan|fangirl|fanboy|admirer|admires|groupie|follower|stalker|obsessed|obsessive|crush)s?\b",
                     re.IGNORECASE)
KNOWING = ('both', 'they', 'companion')
# Relatives who share the companion's family name unless a marriage explains otherwise.
IMMEDIATE = {'parent', 'mom', 'dad', 'sibling', 'sister', 'brother'}
SUFFIXES = {'jr', 'jr.', 'sr', 'sr.', 'ii', 'iii', 'iv'}
BIRTH_NAME = re.compile(r"\b(?:n[ée]e|maiden name(?: is| was|:)?|born with the (?:last|family) name)\s+"
                        r"([A-Z][A-Za-z'’-]+)")
MARRIED = re.compile(r"\b(?:(?:is|was|got|been|happily|recently|newly|now|i'm|she's|he's|they're)\s+"
                     r"(?:married|divorced|widowed)|(?:a )?(?:widow|widower|divorcee)|"
                     r"(?:my|her|his|their)\s+(?:late |ex-?)?(?:husband|wife|spouse))\b", re.IGNORECASE)
# How likely a sibling of this age is married, and how likely a married sibling took their spouse's name.
MARRIED_BY_AGE = ((25, 0.0), (30, 0.3), (200, 0.55))
TAKES_NAME = {'she/her': 0.8, 'he/him': 0.03}
OLD_FRIENDS = {'close friend', 'longtime friend', 'old friend from school', 'old classmate'}
# The first slot is always a close friend; the rest vary by seed.
NAMES = (
    'Ada', 'Amara', 'Andre', 'Bea', 'Caleb', 'Camila', 'Dario', 'Dev', 'Elena', 'Eli', 'Farah', 'Felix', 'Gabe',
    'Grace', 'Hana', 'Hugo', 'Imani', 'Iris', 'Jae', 'Jonah', 'June', 'Kai', 'Keisha', 'Leo', 'Lina', 'Luis',
    'Maya', 'Milo', 'Nadia', 'Nico', 'Noor', 'Omar', 'Owen', 'Priya', 'Quinn', 'Rafael', 'Rosa', 'Sam', 'Sana',
    'Theo', 'Tess', 'Uma', 'Victor', 'Wen', 'Yusuf', 'Zara', 'Zoe', 'Marcus', 'Ines', 'Tomas',
)


def city_data(definition: dict, world) -> dict | None:
    """The world data for the companion's home city or location, if the world knows it."""
    find = getattr(world, 'find', None)
    for text in (definition.get('home_city'), definition.get('location')):
        if text and find and (data := find(text)):
            return data
    return None


def sociability(definition: dict) -> str:
    """'social', 'quiet' or 'usual', from words in their identity, personality, interests and themes."""
    text = ' '.join([definition.get('identity') or '', definition.get('personality') or '',
                     *(definition.get('interests') or ()), *(definition.get('life_themes') or ())])

    def count(pattern):
        return sum(1 for match in pattern.finditer(text)
                   if not NEGATED.search(text[max(0, match.start() - 30):match.start()]))
    social, quiet = count(SOCIAL_WORDS), count(QUIET_WORDS)
    return 'social' if social > quiet else 'quiet' if quiet > social else 'usual'


def target_size(definition: dict, setting: int = 0) -> int:
    """How many people their circle has: the Life setting when set, else by how sociable they are."""
    return setting or SIZES[sociability(definition)]


def setting(connection) -> int:
    row = optional(connection, 'SELECT circle_size FROM life_settings WHERE id=1')
    return row['circle_size'] if row else 0


def assemble(seed: str, ordinal: int, definition: dict, data: dict | None, taken: set[str],
             role: str | None = None) -> dict:
    """One person, the same for the same seed, ordinal, city data and names already taken."""
    names = [name for name in NAMES if name not in taken]
    name = generators.pick(seed, 'name', names) if names else f'Friend {ordinal + 1}'
    role = role or (ROLES[0] if ordinal == 0 else generators.pick(seed, 'role', list(ROLES[1:])))
    if data:
        # Weighted towards the city's own industries, like its townsfolk.
        career = generators.town_career(data, seed)
        career_id = career['id']
        job = generators.job(data, career_id, seed=seed)
        details = {'career': career['name'], 'employer': job['employer']['name'],
                   'neighborhood': job['neighborhood']['name'], 'city': data['name'],
                   'refs': job['refs'], 'sources': job['sources'], 'data_version': job['data_version']}
        schedule = job['schedule']
    else:
        offered = {key: career for key, career in catalog.everyday(catalog.careers()).items() if 'modern' in career['eras']}
        career_id = generators.pick(seed, 'career', sorted(offered))
        career = offered[career_id]
        details = {'career': career['name'], 'employer': '', 'neighborhood': '', 'city': '', 'refs': [],
                   'sources': [], 'data_version': ''}
        schedule = generators.schedule(career, seed)
    return {'name': name, 'role': role, 'career': career_id, 'details': details, 'schedule': schedule}


def from_city(data: dict, definition: dict, timeline_id: str, size: int = CIRCLE_SIZE, seed: str | None = None,
              taken: set[str] | None = None, sheet: bool = True, tree: dict | None = None) -> list[dict]:
    """The circle from the world data's generator, closest first, living near the companion when
    their location names a neighborhood. A circle bigger than the usual one fills in sociably. With `sheet`, the
    people the character sheet names take their places (with_named). With a family plan (`tree`,
    companion/life/family_tree.py) the family comes from it and the other places go to friends (from_plan)."""
    home = home_of(data, definition)
    social = size > CIRCLE_SIZE
    order = generators.SOCIAL if social else generators.CIRCLE
    works = social and bool(work_blocks(definition))
    family, base = family_name(definition), seed or f'circle:{timeline_id}'
    group = family_group(data, family)
    folk = lifespans.sheet_kind(definition, data)  # Their relatives are their kind (companion/world/lifespans.py).
    life, peer = centre_ages(data, definition, timeline_id)
    sheet_people = named.in_circle(definition) if sheet else []
    taken = set(taken or ()) | {definition['name'], *definition['name'].split()[:1]} | \
        {person['name'].split()[0] for person in named.people(definition)}  # Their children's names too.
    if tree:
        if not family:  # As the generator would pick it, so friends never carry it.
            chosen = generators.name(data, seed=f'{base}:family', group=group)
            family, group = naming.base_family(chosen['culture'], chosen['family']), group or chosen['group']
        ctx = {'data': data, 'base': base, 'life': life or tree['age'], 'home': home, 'group': group, 'folk': folk,
               'family': family}
        result = from_plan(tree, ctx, definition, timeline_id, taken, (size, order, works, peer))
    else:
        made = generators.circle(data, seed=base, size=min(size, len(order)), home=home, order=order,
                                 coworkers=works, family=family, group=group, folk=folk, age=life, peer_age=peer)
        result = [city_person(member, data, definition, family, timeline_id, taken) for member in made['people']]

    def make(index, person):
        made = city_named(data, definition, timeline_id, person, f'{base}:named:{index}')
        return made | {'details': made['details'] | {'sheet': person['name']}}
    return elders.fitted(with_named(result, sheet_people, make), definition, data, life, base)


# Friends a circle keeps beside a big family, however small its size.
FEWEST_FRIENDS = 2


def from_plan(tree: dict, ctx: dict, definition: dict, timeline_id: str, taken: set[str], shape: tuple) -> list[dict]:
    """The family plan's people after the closest friend and before everyone else, and friends for the rest of the
    circle's size (never fewer than FEWEST_FRIENDS). `shape` is (size, order, coworkers, peer age)."""
    from companion.life import family_circle
    size, order, works, peer = shape
    data, family = ctx['data'], ctx['family']
    kin = family_circle.people(tree, ctx, lambda member, role: city_person(
        member, data, definition, family, timeline_id, taken, role))
    friends = tuple(role for role in order if role not in ('parent', 'sibling'))
    wanted = max(FEWEST_FRIENDS, size - family_circle.in_touch(kin))
    made = generators.circle(data, seed=ctx['base'], size=min(wanted, len(friends)), home=ctx['home'], order=friends,
                             coworkers=works, family=family, group=ctx['group'], folk=ctx['folk'], age=ctx['life'],
                             peer_age=peer)
    others = [city_person(member, data, definition, family, timeline_id, taken) for member in made['people']]
    return others[:1] + kin + others[1:]


def home_of(data: dict, definition: dict) -> str | None:
    """The neighborhood id their location names, when it is one of the city's."""
    match = catalog.resolve(definition.get('location') or '')
    return match['neighborhood'] if match and match['neighborhood'] in {hood['id'] for hood in data['neighborhoods']} \
        else None


def city_named(data: dict, definition: dict, timeline_id: str, person: dict, seed: str) -> dict:
    """Someone named in words (the sheet's, or the user's on the circle list) as a circle member from the city: their
    name, relation, job and age as given, and the rest a seeded resident's."""
    role = person['generator_role']
    related = role in ('parent', 'sibling', 'cousin', 'aunt-or-uncle')
    family = family_name(definition)
    group, home = family_group(data, family), home_of(data, definition)
    folk = lifespans.sheet_kind(definition, data)
    known = notable_named(data, person['name'])  # Kirk is the 35-year-old captain the ship's crew list gives.
    if known and not person.get('job'):
        person = {**person, 'job': known.get('role') or '', 'sure': True}
    career, shown = sheet_career(person, catalog.everyday(catalog.careers_for(data)))
    workplace = place_named(data, person.get('employer') or '') if career else None
    life, peer = centre_ages(data, definition, timeline_id)  # A friend of 21 is no 44.
    kind = (known.get('kind') or lifespans.HUMAN) if known else folk if related else None
    age = grown_age(person) or (known or {}).get('age')
    member = generators.resident(data, seed=seed, role=role, local=person['local'],
                                 near=home if role in ('neighbor', 'parent', 'sibling') else None,
                                 family=family if related else None, group=group if related else None,
                                 folk=kind, pronouns=person['pronouns'] or (known or {}).get('pronouns'),
                                 career=career['id'] if career and person['local'] else None, employer=workplace,
                                 age=lifespans.life_age(age, lifespans.lifespan_of(kind, data)),
                                 around_age=life if related else peer)
    if age:
        member['age'] = age  # In years, as given: the human-terms age above only picks their job.
    # The sheet's own word, else they/them; someone added by hand without one gets the resident's.
    pronouns = person['pronouns'] or (member['name']['pronouns'] if person.get('by_hand') else 'they/them')
    given = person['name'].split()[0]
    full = person['name'] if ' ' in person['name'] else given
    member['name'] = {**member['name'], 'given': given, 'full': full, 'pronouns': pronouns}
    made = city_person(member, data, definition, family, timeline_id, set(), named_role(person))
    return with_job(made, shown, career, '' if workplace and person['local'] else person.get('employer') or '', seed)


def plain_named(definition: dict, person: dict, seed: str, ordinal: int) -> dict:
    """Someone named in words as a circle member in a place the app has no data for."""
    made = assemble(seed, ordinal, definition, None, set(), named_role(person))
    full = person['name'] if ' ' in person['name'] else ''
    pronouns = person['pronouns'] or (generators.pick(seed, 'pronouns', ['she/her', 'he/him'])
                                      if person.get('by_hand') else 'they/them')
    made |= {'name': person['name'].split()[0],
             'details': made['details'] | {'pronouns': pronouns, 'local': person['local']}
             | ({'full_name': full} if full else {})}
    career, shown = sheet_career(person, catalog.everyday(catalog.careers()))
    if career:
        made |= {'career': career['id'], 'schedule': generators.schedule(career, seed)}
    if not person['local']:
        made |= {'career': '', 'schedule': [], 'details': made['details'] | {'career': '', 'employer': ''}}
    if grown_age(person):
        made['details'] = made['details'] | {'age': person['age']}
    return with_job(made, shown, career, person.get('employer') or '', seed)


def centre_ages(data: dict, definition: dict, timeline_id: str) -> tuple[int | None, int | None]:
    """(relatives', everyone else's) age to place the circle around: the companion's age in human terms for their own
    kind (companion/world/lifespans.py), and in years for friends and crewmates while a human could be that old, so
    a Vulcan of 38 has friends of about 38 and an elf of 300 has friends their age in human terms."""
    real = ages.written_age(timeline_id, definition)
    if real is None:
        return None, None
    life = lifespans.life_age(real, lifespans.lifespan_of(lifespans.sheet_kind(definition, data), data))
    return life, real if real <= lifespans.HUMAN_LIFESPAN else life


def notable_named(data: dict, words: str) -> dict | None:
    """The city's notable (its crew list, its well-known people) the user's or the sheet's words name: "James T. Kirk",
    "Jim Kirk" or "Kirk", when only one notable fits."""
    said = re.findall(r"[\w']+", words.casefold())
    if not said:
        return None
    found = []
    for notable in data.get('notables') or ():
        names = re.findall(r"[\w']+", notable['name'].casefold())
        firsts = {names[0], (notable.get('given') or '').casefold()} if names else set()
        if names and said[-1] == names[-1] and (len(said) == 1 or said[0] in firsts):
            found.append(notable)
    return found[0] if len(found) == 1 else None


def grown_age(person: dict) -> int | None:
    """The age the words give a grown-up; a son or daughter's stays with the kids (companion/life/kids.py)."""
    return person.get('age') if person['kind'] != 'child' else None


def sheet_career(person: dict, offered: dict[str, dict]) -> tuple[dict | None, str | None]:
    """(career, how their job shows) for a job the sheet gives someone (companion/life/named.py `job_of`): the
    matched career for its hours, and the sheet's own words. A job said only in passing ("Tunde, a quiet man")
    counts only when it names a career; (None, None) for none."""
    words = person.get('job') or ''
    if not words:
        return None, None
    if gone := job_words.no_job(words):
        return None, gone[0]
    career = job_words.career_match(words, offered)
    return career, job_words.label(words) if career or person.get('sure') else None


def place_named(data: dict, name: str) -> str | None:
    """The id of a workplace in the city by its name ("Mercy Medical Center"), for someone's job there."""
    wanted = job_words.plain(name)
    if not wanted:
        return None
    for group in ('employers', 'colleges', 'places'):
        for item in data.get(group, ()):
            if job_words.plain(item['name']) in (wanted, job_words.plain(f'the {wanted}')) and 'neighborhood' in item:
                return item['id']
    return None


OFFICE_HOURS = {'id': '', 'schedule': 'office', 'themes': []}


def with_job(person: dict, shown: str | None, career: dict | None, employer: str, seed: str) -> dict:
    """The person with a job in someone's own words (`shown`; None keeps theirs): the words show as their job, and
    their week keeps the matched career's hours (`career`, already in their schedule), else office hours for words
    the app doesn't know, a retired week for no job, or nothing out of town. `employer` names where they work in
    words the city has no record for."""
    if shown is None and not employer:
        return person
    details, schedule, career_id = dict(person['details']), person['schedule'], person['career']
    if shown is not None:
        details.pop('works_with_companion', None)
        details['career'], career_id = shown, career['id'] if career else ''
        if not career:
            details['employer'] = ''
            working = bool(shown) and not job_words.no_job(shown)
            schedule = [] if not details.get('local', True) else \
                generators.schedule(OFFICE_HOURS | {'name': shown}, seed, employer) if working else \
                generators.RETIRED_SCHEDULE
        elif shown:  # "Right now: ER nurse", in their words.
            schedule = [block | {'label': shown} if block['kind'] == 'work' else block for block in schedule]
    if employer:
        details['employer'] = employer
    return {**person, 'career': career_id, 'details': details, 'schedule': schedule}


def city_person(member: dict, data: dict, definition: dict, family: str | None, timeline_id: str, taken: set[str],
                role: str | None = None) -> dict:
    """One generated city resident as a circle member; `role` is the sheet's own word for a named person."""
    job = member['job'] or {}
    # No job: retired when they are old enough, else just no job named (a city with no work for their age).
    span = lifespans.lifespan_of(member.get('folk') or lifespans.HUMAN, data)
    retired = member['local'] and (lifespans.life_age(member['age'], span) or 0) >= generators.RETIRED_AT
    details = {'career': (job.get('career') or {}).get('name', 'Retired' if retired else ''),
               'employer': (job.get('employer') or {}).get('name', ''),
               'neighborhood': member['home']['neighborhood']['name'] if member['home'] else '',
               'city': data['name'] if member['local'] else '', 'full_name': member['name']['full'],
               'pronouns': member['name']['pronouns'], 'age': member['age'], 'local': member['local'],
               'closeness': member['closeness'], 'haunts': [spot['name'] for spot in member['haunts']],
               'refs': member.get('refs', []), 'sources': member.get('sources', []),
               'data_version': data['data_version']}
    if member.get('folk'):
        details['folk'] = member['folk']  # Not human (companion/world/lifespans.py).
    # Relatives carry the family name, unless the sheet gives a named one their full name.
    if family and member['role'] in ('parent', 'sibling') and (role is None or ' ' not in member['name']['full']):
        details['full_name'] = f"{member['name']['given']} {family_form(family, member['name']['pronouns'])}"
        if member['role'] == 'sibling' and role is None:
            # Married or not by their age in human terms (companion/world/lifespans.py).
            life = lifespans.life_age(member['age'], lifespans.lifespan_of(member.get('folk'), data))
            details |= married_sibling(data, timeline_id, member['name'], life, family)
    # Two people with the same first name go by their full names, so events stay unambiguous.
    shown = member['name']['given'] if member['name']['given'] not in taken else details['full_name']
    taken.add(shown)
    made_person = {'name': shown, 'role': role or relation(member['role'], member['name']['pronouns']),
                   'career': (job.get('career') or {}).get('id', ''), 'details': details,
                   'schedule': member['schedule'] or []}
    return colleague(made_person, definition) if member['role'] == 'coworker' else made_person


def named_role(person: dict) -> str:
    """How the circle lists someone the sheet names: mom or brother by their pronouns, else the sheet's word."""
    if person['kind'] in ('parent', 'sibling'):
        return relation(person['kind'], person['pronouns'])
    return person['role']


def with_named(built: list[dict], sheet_people: list[dict], make) -> list[dict]:
    """The circle with the people the sheet names (companion/life/named.py), each in place of a seeded person in
    the same role (mom for mom first) or added after them when nobody has it: the sheet's brother Tunde, never a
    seeded brother Darrell beside him. `make(index, person)` builds the named person's entry."""
    result, kept = list(built), set()
    for index, person in enumerate(sheet_people):
        entry = make(index, person)
        slots = named.SLOTS.get(person['kind'], ())
        open_slots = [at for at, row in enumerate(result) if at not in kept and row['role'] in slots]
        slot = next((at for at in open_slots if result[at]['role'] == entry['role']), open_slots[0] if open_slots else None)
        if slot is None:
            result.append(entry)
            kept.add(len(result) - 1)
        else:
            # In the family plan's place, so ties and the family line follow (companion/life/family_circle.py).
            planned = result[slot]['details'].get('kin')
            result[slot] = entry | ({'details': entry['details'] | {'kin': planned}} if planned else {})
            kept.add(slot)
    return result


def family_name(definition: dict) -> str | None:
    """The family name the companion's parents and siblings carry (in its listed form: Kowalski for Anna
    Kowalska): their own last name (from the sheet when their name is one word), or the birth name they give with
    "née"; None for a one-word name or a companion who has married without naming one."""
    text = ' '.join(definition.get(key) or '' for key in ('identity', 'background'))
    if match := BIRTH_NAME.search(text):
        return family_form(match.group(1), 'he/him')
    words = [word for word in (definition.get('name') or '').split() if word.casefold() not in SUFFIXES]
    # A one-word name the sheet spells out in full: "Dana Okafor is 34 and...".
    if len(words) == 1 and (full := re.search(rf"\b{re.escape(words[0])} ((?!(?:Is|Was|Has|And)\b)[A-Z][a-z'’-]+)\b",
                                               text)):
        words.append(full.group(1))
    if len(words) < 2 or MARRIED.search(text):
        return None
    return family_form(words[-1], 'he/him')


def family_group(data: dict, family: str | None) -> str | None:
    """A name group of the city whose family names (or linked cultures') include this one, for fitting given names."""
    if not family:
        return None
    groups, mix = catalog.name_groups(data)
    for key in sorted(mix, key=lambda item: -mix[item]):
        group = groups[key]
        if family in group.get('family', ()) or any(
                naming.base_family(culture, family) in naming.culture_surnames(culture)
                for culture in naming.links(group, data)):
            return key
    return None


def family_form(family: str, pronouns: str) -> str:
    """The family name as this relative carries it (Kowalski for a brother, Kowalska for a sister)."""
    for culture in naming.FEMININE_ENDINGS:
        base = naming.base_family(culture, family)
        if base in naming.culture_surnames(culture):
            return naming.gendered(culture, base, 'she' if pronouns == 'she/her' else 'he')
    return family


def married_sibling(data: dict | None, timeline_id: str, name: dict, age: int, family: str) -> dict:
    """Whether a sibling is married, and the married name they go by when they took their spouse's.
    Seeded by the timeline, given name and age, so a circle rebuilt or corrected gets the same answer."""
    key = f"married:{timeline_id}:{name['given']}:{age}"
    chance = next((share for limit, share in MARRIED_BY_AGE if (age or 0) < limit), MARRIED_BY_AGE[-1][1])
    if generators.unit(key, 'married') >= chance:
        return {}
    details = {'married': True}
    if data and generators.unit(key, 'takes-name') < TAKES_NAME.get(name['pronouns'], 0.3):
        for attempt in range(5):
            spouse = generators.name(data, seed=f'{key}:spouse:{attempt}')['family']
            if spouse not in (family, name['given']):
                details |= {'birth_family': family_form(family, name['pronouns']),
                            'full_name': f"{name['given']} {family_form(spouse, name['pronouns'])}"}
                break
    return details


def relation(role: str, pronouns: str) -> str:
    """How the companion would say it: "mom" and "brother" rather than "parent" and "sibling"."""
    words = {'parent': ('mom', 'dad'), 'sibling': ('sister', 'brother'),
             'grandparent': ('grandmother', 'grandfather')}.get(role)
    if words and pronouns in ('she/her', 'he/him'):
        return words[pronouns != 'she/her']
    return role.replace('-', ' ')


def work_blocks(definition: dict) -> list[dict]:
    from companion.life import routine
    return [block.view() for block in routine.blocks(definition)[0] if block.kind == 'work']


def colleague(person: dict, definition: dict) -> dict:
    """A coworker works where the companion works, on the same hours; their own nights and free time
    stay theirs where they do not clash with work."""
    work = work_blocks(definition)
    if not work:
        return person
    own = [block for block in person['schedule'] if block['kind'] != 'work'
           and (block['kind'] == 'sleep' or not any(clashes(block, item) for item in work))]
    details = {**person['details'], 'career': f"Works with {definition['name']}", 'employer': '',
               'works_with_companion': True}
    return {**person, 'career': '', 'details': details, 'schedule': [*work, *own]}


def clashes(one_block: dict, other: dict) -> bool:
    days = set(one_block.get('days', range(7))) & set(other.get('days', range(7)))
    if not days or one_block['start'] >= one_block['end'] or other['start'] >= other['end']:
        return bool(days)
    return one_block['start'] < other['end'] and other['start'] < one_block['end']


def birthday(person_id: str) -> str:
    """A person's birthday as "MM-DD", seeded by their id (never 29 February)."""
    return (date(2001, 1, 1) + timedelta(days=int(generators.unit(person_id, 'birthday') * 365))).strftime('%m-%d')


def view(row: dict, data: dict | None = None) -> dict:
    """One person for the page; `data`: the companion's city, whose own kinds and lifespans their kind reads."""
    details = decode(row['details'])
    return {'id': row['id'], 'key': row['seed'], 'name': row['name'], 'role': row['role'], 'status': row['status'],
            'revision': row['revision'], **details, 'birthday': birthday(row['id']),
            'schedule': decode(row['schedule']), 'kind': ages.person_kind(details, data)}


def build(definition: dict, world, timeline_id: str, size: int, seed: str | None = None, taken=(),
          sheet: bool = True, tree: dict | None = None) -> list[dict]:
    """`size` people, closest first, from the city's generator when the world knows their city, with the people
    the sheet names in their places (`sheet`; False for people added to a circle later). `tree` is a new circle's
    family plan (companion/life/family_tree.py), used where the world knows their city."""
    base = seed or f'circle:{timeline_id}'
    data = city_data(definition, world)
    if data:
        return from_city(data, definition, timeline_id, size, base, set(taken), sheet, tree)
    names, roles, built = set(taken) | {definition['name']}, SOCIAL_ROLES if size > CIRCLE_SIZE else None, []
    for ordinal in range(min(size, len(SOCIAL_ROLES))):
        person = assemble(f'{base}:{ordinal}', ordinal, definition, None, names, roles[ordinal] if roles else None)
        built.append(colleague(person, definition) if roles and person['role'] == 'coworker' else person)
        names.add(person['name'])

    def make(index, person):
        made = plain_named(definition, person, f'{base}:named:{index}', len(built) + index)
        return made | {'details': made['details'] | {'sheet': person['name']}}
    return with_named(built, named.in_circle(definition) if sheet else [], make)


def insert(connection, timeline_id, built: list[dict], first: int, now):
    """The people as rows; someone of a family plan who died before now or is out of touch goes in removed."""
    for ordinal, person in enumerate(built, start=first):
        connection.execute(
            'INSERT OR IGNORE INTO circle_people (id, timeline_id, ordinal, seed, name, role, career, details, schedule, '
            'status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (identifier(), timeline_id, ordinal, f'circle:{timeline_id}:{ordinal}', person['name'], person['role'],
             person['career'], encode(person['details']), encode(person['schedule']), person.get('status', 'active'),
             stamp(now), stamp(now)))


def ensure(connection, companion: dict, world, now) -> list[dict]:
    """The active timeline's circle, assembling it the first time it is needed."""
    timeline_id = companion['active_timeline_id']
    rows = people(connection, timeline_id, include_removed=True)
    if rows:
        changed = match_family(connection, companion, world, rows, now)
        changed = elders.mend(connection, companion, world, rows, now) or changed
        changed = add_named(connection, companion, world, rows, now) or changed
        # A circle assembled smaller than it should now be (a bigger size in Settings, a more sociable
        # companion) fills itself. People the user removed still count, so nobody is replaced behind their back.
        if (missing := target_size(companion['version']['definition'], setting(connection)) - len(sized(rows))) > 0:
            fill(connection, companion, world, rows, now, missing)
            changed = True
        changed = add_grandparent(connection, companion, world, now) or changed
        if changed:
            rows = people(connection, timeline_id, include_removed=True)
        return [row for row in rows if row['status'] == 'active']
    definition = companion['version']['definition']
    from companion.life import family_tree  # Their own family first (Vanta, 2026-10-27).
    tree = family_tree.start(connection, companion, city_data(definition, world), now)
    insert(connection, timeline_id, build(definition, world, timeline_id, target_size(definition, setting(connection)),
                                          tree=tree), 0, now)
    add_grandparent(connection, companion, world, now)
    from companion.life import kids  # A companion new to the user: their kids, maybe seeded, and the other parent.
    kids.settle(connection, companion, world, now, fresh=True)
    return people(connection, timeline_id)


def sized(rows: list[dict]) -> list[dict]:
    """The rows the circle's size counts: all but the grandparent added on top of it."""
    return [row for row in rows if not (decode(row['details']) or {}).get('elder')]


def add_grandparent(connection, companion: dict, world, now) -> bool:
    """A grandparent for a companion under GRANDCHILD_UNDER whose circle has none (counting anyone removed or late),
    added after everyone else. Their date and their days start now: nothing is written for them before they joined
    (circle created in an existing world on the next reconcile). True when one was added."""
    timeline_id, definition = companion['active_timeline_id'], companion['version']['definition']
    rows = people(connection, timeline_id, include_removed=True)
    today = now.astimezone(zone(companion['version']['timezone'])).date()
    age = ages.companion_life_age(connection, companion['id'], definition, today)  # In human terms.
    if not ELDERS or age is None or age >= GRANDCHILD_UNDER or any(role_kind(row['role']) in GRANDPARENTS for row in rows):
        return False
    parents = elders.parent_ages(elders.opened(rows), city_data(definition, world))
    elder = grandparent(definition, world, timeline_id, age, {row['name'] for row in rows}, parents)
    ordinal = max((row['ordinal'] for row in rows), default=-1) + 1
    insert(connection, timeline_id, [elder], ordinal, now)
    added = one(connection, 'SELECT id FROM circle_people WHERE timeline_id=? AND ordinal=?', (timeline_id, ordinal))
    connection.execute('INSERT OR IGNORE INTO agenda_cursors (timeline_id, subject, through) VALUES (?, ?, ?)',
                       (timeline_id, added['id'], stamp(now)))
    return True


def elder_resident(data: dict, seed: str, age: int, local: bool, family: str | None, firsts: set[str],
                   folk: str | None) -> dict:
    """A resident for the grandparent whose first name nobody in the circle has (a sibling and a grandmother both
    "Ayo Solano" read as one person), after a few tries."""
    for attempt in range(8):
        member = generators.resident(data, seed=seed if not attempt else f'{seed}:{attempt}', role='parent', age=age,
                                     local=local, family=family, group=family_group(data, family), folk=folk)
        if member['name']['given'].split()[0] not in firsts:  # "Maria Teresa" shares "Maria"
            break
    return member


def grandparent(definition: dict, world, timeline_id: str, age: int, taken: set[str], parents=()) -> dict:
    """The seeded grandparent: retired, local or out of town, on the family's side about half the time."""
    seed = f'circle:{timeline_id}:grandparent'
    elder_age = elders.draw(seed, age, list(parents))
    local = generators.unit(seed, 'local') < 0.5
    data = city_data(definition, world)
    folk = lifespans.sheet_kind(definition, data)  # Ages here are in human terms; their real one follows their kind.
    if data:
        family = family_name(definition) if generators.unit(seed, 'family-side') < 0.5 else None
        member = elder_resident(data, seed, elder_age, local, family, {name.split()[0] for name in taken}, folk)
        made = city_person(member, data, definition, None, timeline_id, set(taken) | {definition['name']},
                           relation('grandparent', member['name']['pronouns']))
        return made | {'details': made['details'] | {'career': 'Retired', 'elder': True}}
    pronouns = generators.pick(seed, 'pronouns', ['she/her', 'he/him'])
    made = assemble(seed, 0, definition, None, set(taken) | {definition['name']}, relation('grandparent', pronouns))
    details = made['details'] | {'career': 'Retired', 'pronouns': pronouns, 'local': local, 'elder': True,
                                 'age': lifespans.real_age(elder_age, lifespans.lifespan_of(folk, data))}
    details |= {'folk': folk} if folk != lifespans.HUMAN else {}
    return made | {'career': '', 'details': details,
                   'schedule': generators.RETIRED_SCHEDULE if local else []}


def add_named(connection, companion: dict, world, rows: list[dict], now) -> bool:
    """People the sheet names whom a circle assembled earlier lacks (the sheet was edited, or the circle is from
    before sheets were read), added after everyone else. Nobody already there is renamed: a mom or dad the circle
    already has keeps their place, and someone the user renamed or removed counts as there. True when anyone was
    added."""
    definition, timeline_id = companion['version']['definition'], companion['active_timeline_id']
    there = {row['name'].split()[0] for row in rows} | {decode(row['details']).get('sheet') for row in rows}
    parents = {row['role'] for row in rows if row['status'] == 'active' and role_kind(row['role']) == 'parent'}
    missing = {person['name'] for person in named.in_circle(definition) if person['name'].split()[0] not in there
               and person['name'] not in there and not (person['kind'] == 'parent' and parents & {named_role(person),
                                                                                                    'parent'})}
    if not missing:
        return False
    built = build(definition, world, timeline_id, 1, f'circle:{timeline_id}:sheet', {row['name'] for row in rows})
    added = [person for person in built if person['details'].get('sheet') in missing]
    insert(connection, timeline_id, added, max(row['ordinal'] for row in rows) + 1, now)
    return bool(added)


def match_family(connection, companion: dict, world, rows: list[dict], now) -> bool:
    """Give parents and siblings assembled before relatives shared the companion's family name that name
    (or a recorded married one). People the user renamed keep their name. True when anyone changed."""
    definition = companion['version']['definition']
    family = family_name(definition)
    relatives = [row for row in rows if role_kind(row['role']) in ('parent', 'sibling')]
    if not family or not relatives:
        return False
    data, changed = None, False
    for row in relatives:
        details = decode(row['details'])
        full = details.get('full_name')
        if 'name' in details.get('edited', ()):
            continue  # The user named them; their name stays as they wrote it.
        if not full or not (full == row['name'] or full.startswith(f"{row['name']} ")):
            continue
        given = row['name'] if full != row['name'] else full.split()[0]
        pronouns = details.get('pronouns', '')
        wanted = {'full_name': f'{given} {family_form(family, pronouns)}'}
        if role_kind(row['role']) == 'sibling':
            data = data or city_data(definition, world)
            wanted |= married_sibling(data, row['timeline_id'], {'given': given, 'pronouns': pronouns},
                                      lifespans.life_age(details.get('age') or 0, lifespans.lifespan_of(details.get('folk'), data)),
                                      family)
        current = {key: details[key] for key in ('full_name', 'married', 'birth_family') if key in details}
        if current == wanted:
            continue
        kept = {key: value for key, value in details.items() if key not in ('married', 'birth_family')}
        name = wanted['full_name'] if full == row['name'] else row['name']
        connection.execute('UPDATE circle_people SET name=?, details=?, updated_at=? WHERE id=?',
                           (name, encode(kept | wanted), stamp(now), row['id']))
        changed = True
    return changed


def role_kind(role: str) -> str:
    return {'mom': 'parent', 'dad': 'parent', 'mother': 'parent', 'father': 'parent', 'sister': 'sibling',
            'brother': 'sibling', 'old classmate': 'old friend from school', 'ex-wife': 'ex',
            'ex-husband': 'ex'}.get(role, role)


# In the old eras (London 1895, Camelot) people say mother and father, not mom and dad.
# In an older era (A/B 2026-10-19 for the sweetheart: a tie, no new failures).
OLD_WORDS = {'mom': 'mother', 'dad': 'father', 'boyfriend': 'sweetheart', 'girlfriend': 'sweetheart'}
# In a British city of today (London), mum (wording.british).
BRITISH_WORDS = {'mom': 'mum', 'stepmom': 'stepmum'}
VOICES = {'older': OLD_WORDS, 'british': BRITISH_WORDS}


def voice(city: dict | None) -> str:
    """How people in this city name their family: 'older' (mother, in 1895), 'british' (mum, in London today) or ''
    (mom). None is a place the app doesn't know, which speaks as today."""
    from companion.world import townsfolk, wording
    if city and not townsfolk.modern(city):
        return 'older'
    return 'british' if wording.british(city) else ''


def said(role: str, definition: dict) -> str:
    """The role as the companion says it in their era: 'mom', 'mother' in 1895, 'mum' in London today."""
    from companion.world import perception
    return era_word(role, voice(perception.home_data(definition)))


def era_word(role: str, older: bool | str) -> str:
    """The role in the city's words (`voice`, or True for an older era as older_era reads it): 'mother' for 'mom'
    in 1895, 'mum' in London today, else as it is. What the screens show, like the companion's own lines (said)."""
    return VOICES.get('older' if older is True else older or '', {}).get(role, role)


def room(connection, companion: dict) -> dict:
    """How many people the circle has and could have, for the "add people" offer. Someone who passed away still
    holds their place: a death is not a removal (companion/life/loss.py), and nor is stepping aside for someone
    shared in from another circle (companion/life/shared_people.py), who holds it now."""
    definition = companion['version']['definition']
    rows = sized(people(connection, companion['active_timeline_id'], include_removed=True))
    active = len([row for row in rows if holds_place(row, rows)])
    return {'people': active, 'target': target_size(definition, setting(connection)),
            'sociability': sociability(definition)}


def holds_place(row: dict, rows: list[dict]) -> bool:
    """Someone who counts toward the circle's size: anyone active, someone late or out of touch, someone who stepped
    aside for a person shared in from another circle (who is not one of `rows`, this circle's own)."""
    details = decode(row['details']) or {}
    aside = details.get('stepped_aside')
    return row['status'] == 'active' or bool(details.get('late') or details.get('estranged')) or bool(aside and aside not in {
        other['seed'] for other in rows})


def grow(connection, companion: dict, world, now) -> list[dict]:
    """Add people to a circle smaller than it should be, filling the roles a sociable circle has and this
    one lacks (coworkers, old and new friends, family) before anyone else. Nobody already there changes. A bigger
    size in Settings is filled by `ensure` itself, which counts as growing."""
    before = len(people(connection, companion['active_timeline_id'], include_removed=True))
    ensure(connection, companion, world, now)
    rows = people(connection, companion['active_timeline_id'], include_removed=True)
    active = [row for row in sized(rows) if holds_place(row, rows)]
    missing = target_size(companion['version']['definition'], setting(connection)) - len(active)
    require(missing > 0 or len(rows) > before, 'Their circle already has everyone it should. Raise the circle size in '
            'Settings to add more people.', 409)
    if missing > 0:
        fill(connection, companion, world, rows, now, missing)
    return people(connection, companion['active_timeline_id'])


def fill(connection, companion: dict, world, rows: list[dict], now, count: int):
    """Add `count` people to the circle, the roles it lacks first."""
    timeline_id, definition = companion['active_timeline_id'], companion['version']['definition']
    active = [row for row in rows if row['status'] == 'active']
    want = target_size(definition, setting(connection))
    taken = {row['name'] for row in rows}
    candidates = build(definition, world, timeline_id, len(SOCIAL_ROLES), f'circle:{timeline_id}:more:{len(rows)}', taken,
                       sheet=False)
    if any('kin' in (decode(row['details']) or {}) for row in rows):  # Their family is the plan's, never one more mom.
        candidates = [person for person in candidates if role_kind(person['role']) not in ('parent', 'sibling')]
    have = {}
    for row in active:
        have[role_kind(row['role'])] = have.get(role_kind(row['role']), 0) + 1
    need = {}
    for role in SOCIAL_ROLES[:want]:
        need[role] = need.get(role, 0) + 1
    chosen = []
    for person in candidates:
        kind = role_kind(person['role'])
        if need.get(kind, 0) > have.get(kind, 0):
            chosen.append(person)
            have[kind] = have.get(kind, 0) + 1
    chosen += [person for person in candidates if person not in chosen]
    insert(connection, timeline_id, chosen[:count], max(row['ordinal'] for row in rows) + 1, now)


def people(connection, timeline_id, include_removed=False) -> list[dict]:
    status = '' if include_removed else "AND status='active' "
    return many(connection, f'SELECT * FROM circle_people WHERE timeline_id=? {status}ORDER BY ordinal', (timeline_id,))


def person(connection, person_id) -> dict:
    row = optional(connection, 'SELECT * FROM circle_people WHERE id=?', (person_id,))
    require(row is not None, 'That person is not in the circle.', 404)
    return row


def rename(connection, person_id, name: str, now) -> dict:
    row = person(connection, person_id)
    require(row['status'] == 'active', 'Restore this person before renaming them.', 409)
    connection.execute('UPDATE circle_people SET name=?, revision=revision+1, updated_at=? WHERE id=?',
                       (name.strip(), stamp(now), person_id))
    return one(connection, 'SELECT * FROM circle_people WHERE id=?', (person_id,))


def set_kind(connection, person_id, kind: str, lifespan: int | None, now, data: dict | None = None) -> dict:
    """The user's pick of someone's kind and How long they live ('' and None: the app's again; 0: they don't age).
    Their real age stays; the rules read their life age from it (companion/world/lifespans.py). `data`: the
    companion's city, which may have kinds of its own."""
    row = person(connection, person_id)
    require(not kind or kind in lifespans.kinds(data), 'Pick one of the kinds listed.', 422)
    details = {key: value for key, value in decode(row['details']).items() if key not in ('own_kind', 'lifespan')}
    details |= ({'own_kind': kind} if kind else {}) | ({'lifespan': lifespan} if lifespan is not None else {})
    connection.execute('UPDATE circle_people SET details=?, revision=revision+1, updated_at=? WHERE id=?',
                       (encode(details), stamp(now), person_id))
    return one(connection, 'SELECT * FROM circle_people WHERE id=?', (person_id,))


def set_status(connection, person_id, status: str, now) -> dict:
    """A removed person stops appearing in new entries; what already happened stays."""
    person(connection, person_id)
    connection.execute('UPDATE circle_people SET status=?, revision=revision+1, updated_at=? WHERE id=?',
                       (status, stamp(now), person_id))
    return one(connection, 'SELECT * FROM circle_people WHERE id=?', (person_id,))


def details_of(row: dict) -> dict:
    return (decode(row['details']) if isinstance(row.get('details'), str) else row.get('details')) or {}


def own_tie(first: dict, second: dict) -> str | None:
    """How the user says two of them know each other (set_tie), as the first sees it ('knows of' the second, or
    'known by' them), '' for not at all; None where they haven't said."""
    for one_side, other, turn in ((first, second, False), (second, first, True)):
        told = details_of(one_side).get('own_ties', {})
        if other.get('seed') in told:
            return MIRROR.get(told[other['seed']], told[other['seed']]) if turn else told[other['seed']]
    return None


def app_tie(first: dict, second: dict) -> str | None:
    """How a life event left two of them (`details.ties`, companion/life/circle_love.py tie_between), '' for not
    speaking; None where no event has said."""
    for one_side, other in ((first, second), (second, first)):
        found = details_of(one_side).get('ties') or {}
        if other.get('seed') in found:
            return found[other['seed']]
    return None


def tie(first: dict, second: dict, older: bool = False, city: dict | None = None) -> str | None:
    """tie_of, with a same-sex couple the app made married partners instead before they could marry (could_marry)."""
    how = tie_of(first, second, older)
    if how != 'married' or could_marry(city) or own_tie(first, second) is not None:  # What the user set stays.
        return how
    words = {details_of(row).get('pronouns') for row in (first, second)}
    return 'partners' if len(words) == 1 and words <= {'she/her', 'he/him'} else how


def could_marry(city: dict | None) -> bool:
    """Whether two women or two men could marry in the city's year: always in the present or another era."""
    year = decades.year_of(city) if city else None
    if not year:
        return True
    first = SAME_SEX_MARRIAGE.get(str(city.get('country') or '').casefold(), SAME_SEX_DEFAULT)
    return first is not None and year >= first


def tie_of(first: dict, second: dict, older: bool = False) -> str | None:
    """How two circle members know each other, as the first sees it, the same every time for the same two people. In
    an older city (before 1950) parents who parted are separated, and far fewer did (breakups.separated). What the user
    set comes first. Friends by chance are never family: the companion's mom doesn't pal around with their rival."""
    told = own_tie(first, second)
    if told is not None:
        return told or None
    happened = app_tie(first, second)  # A life event's word (companion/life/happenings.py) comes next.
    if happened is not None:
        return happened or None
    kinds = {role_kind(first['role']), role_kind(second['role'])}
    pair = ':'.join(sorted((first['id'], second['id'])))
    if planned := planned_tie(first, second):  # Their family plan says (companion/life/family_circle.py).
        return 'separated' if older and planned == 'divorced' else planned
    if kinds == {'parent'}:
        parted = generators.unit(pair, 'divorced') < (OLDER_PARTED if older else 0.25)
        return ('separated' if older else 'divorced') if parted else 'married'
    if kinds <= FAMILY:
        return 'family'
    if kinds == {'coworker'} or kinds == {'coworker', 'former coworker'}:  # Leaving the job (happenings.left_job).
        return 'coworkers'
    if kinds <= OLD_FRIENDS:
        return 'old friends'
    if kinds & OLD_FRIENDS and kinds & FAMILY:
        return 'known for years'
    if kinds & KIN:
        return None
    chance = 0.15 if 'new friend' in kinds else 0.3
    return 'friends' if generators.unit(pair, 'friends') < chance else None


def planned_tie(first: dict, second: dict) -> str | None:
    """How two people of a family plan stand: married or parted ('divorced'), as the plan has it."""
    kin = [details_of(row).get('kin') for row in (first, second)]
    if not (kin[0] and kin[1]):
        return None
    return kin[0]['ties'].get(kin[1]['id']) or kin[1]['ties'].get(kin[0]['id'])


def ties(rows: list[dict], older: bool = False, city: dict | None = None) -> dict[str, list[dict]]:
    """Who each active member knows inside the circle: {person id: [{id, name, how}]}. `city` is the companion's,
    for its year (tie)."""
    result = {row['id']: [] for row in rows}
    for index, first in enumerate(rows):
        for second in rows[index + 1:]:
            if how := tie(first, second, older, city):
                result[first['id']].append({'id': second['id'], 'name': second['name'], 'how': how})
                result[second['id']].append({'id': first['id'], 'name': first['name'], 'how': MIRROR.get(how, how)})
    return result


# How the user can say two people know each other (set_tie); '' is not at all.
TIE_WORDS = ('friends', 'old friends', 'family', 'coworkers', 'known for years', 'rivals', 'married', 'partners',
             'divorced', 'separated', *MIRROR, '')


def set_tie(connection, person_id: str, other_id: str, how: str | None, now) -> dict:
    """The user's word on how two of them know each other, kept on both (by seed, so a timeline's copy keeps it), each
    as they see it ('knows of' on one is 'known by' on the other); None hands it back to the app."""
    row, other = person(connection, person_id), person(connection, other_id)
    require(row['timeline_id'] == other['timeline_id'] and row['id'] != other['id'],
            'Pick someone else in the same circle.', 422)
    require(how is None or how in TIE_WORDS, 'Pick one of the ways listed.', 422)
    for one_side, far, word in ((row, other, how), (other, row, MIRROR.get(how, how))):
        details = details_of(one_side)
        told = {key: value for key, value in details.get('own_ties', {}).items() if key != far['seed']}
        told |= {} if word is None else {far['seed']: word}
        details = {key: value for key, value in details.items() if key != 'own_ties'} | (
            {'own_ties': told} if told else {})
        connection.execute('UPDATE circle_people SET details=?, revision=revision+1, updated_at=? WHERE id=?',
                           (encode(details), stamp(now), one_side['id']))
    return one(connection, 'SELECT * FROM circle_people WHERE id=?', (person_id,))


def ties_text(known: list[dict]) -> str:
    """"Married to Rui. Knows Ana (family), Dev (coworkers). Knows of Kim, who doesn't know them.": for the chat
    context."""
    partners = [f"{PARTED.get(item['how'], 'Married to')} {item['name']}." for item in known if item['how'] in COUPLED]
    others = [f"{item['name']} ({item['how']})" for item in known if item['how'] not in (*COUPLED, *MIRROR)]
    one_sided = [f"Knows of {item['name']}, who doesn't know them." if item['how'] == 'knows of' else
                 f"{item['name']} knows of them; they don't know {item['name']}." for item in known
                 if item['how'] in MIRROR]
    return ' '.join(partners + ([f"Knows {', '.join(others)}."] if others else []) + one_sided)


def knowing(row: dict) -> str:
    """Whether they and the companion know each other (KNOWING): what the user set, else what the role and note of
    someone in a role the defaults don't know say, as pairs.word_start reads them (someone never met is one-sided; a
    fan or admirer knows the companion, anyone else is someone the companion knows of). Family always know them."""
    from companion.memory import pairs
    details = details_of(row)
    if details.get('knowing') in KNOWING:
        return details['knowing']
    role = row.get('role') or ''
    text = f"{role}. {details.get('note') or ''}"
    if role_kind(role) in pairs.ROLE_DEFAULTS or role in pairs.ROLE_DEFAULTS or role_kind(role) in KIN or \
            not (NEVER_MET.search(text) or role.casefold() == 'stranger'):
        return 'both'
    return 'they' if ADMIRER.search(text) else 'companion'


def knowing_text(found: str) -> str:
    """"They know who you are, but you don't know them.": for the chat context, '' when they know each other."""
    return {'they': "They know who you are, but you don't know them.",
            'companion': "You know of them, but they don't know you."}.get(found, '')


def city_of_timeline(connection, timeline_id: str) -> dict | None:
    """The city of the timeline's companion, None for a place the app doesn't know."""
    from companion.characters import by_id
    row = optional(connection, 'SELECT companion_id FROM timelines WHERE id=?', (timeline_id,))
    companion = row and by_id(connection, row['companion_id'])
    return ages.city_of(connection, companion['version']['definition']) if companion else None


def voice_of(connection, timeline_id: str) -> str:
    """`voice` for the timeline's companion's city: 'older', 'british' or ''."""
    from companion.characters import by_id
    from companion.world import newcomers
    row = optional(connection, 'SELECT companion_id FROM timelines WHERE id=?', (timeline_id,))
    companion = row and by_id(connection, row['companion_id'])
    return voice(newcomers.city_for(connection, companion['version']['definition'])) if companion else ''


def older_era(connection, timeline_id: str) -> bool:
    """The timeline's companion lives in an older city (before 1950), as breakups.separated reads it."""
    from companion.characters import by_id
    from companion.world import newcomers, townsfolk
    row = optional(connection, 'SELECT companion_id FROM timelines WHERE id=?', (timeline_id,))
    companion = row and by_id(connection, row['companion_id'])
    return bool(companion) and not townsfolk.modern(newcomers.city_for(connection, companion['version']['definition']))
