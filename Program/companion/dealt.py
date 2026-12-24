"""What the app deals a new companion by rules, with no model involved ("the world exists outside of User").

- `person`: a whole character for the quick start when no text model is connected: someone of the picked city, age
  and pronouns from a town of their own (companion/world/townsfolk.py), so nobody in the user's town is copied. The
  user's name, idea and vibe win over what was dealt.
- `rest`: a form the user filled in themselves, completed when they create the companion: everything of someone left
  blank, or only the job and week of someone they described.
- `with_family`: whether they already have a child, settled before the draft is shown rather than after it is saved
  (companion/life/kids.py `decide` leaves a `family_told` companion as their description says).
"""
import re

from companion import consequences, dating, drafting
from companion.clock import zone
from companion.database import identifier
from companion.life import families, kids, parenthood
from companion.models import CharacterDefinition
from companion.world import catalog, custom, generators, intimacy, looks, newcomers, personality, townsfolk

TOWNS = 10  # Seeded towns looked through for someone of the picked age and pronouns.
AGE_SPAN = {'twenties': (20, 29), 'thirties': (30, 39), 'forties': (40, 49), 'fifties': (50, 59),
            'sixty or older': (60, 120)}
ANY_AGE = (22, 58)
# Words that say how they spend their days though no career matches them ("runs a lighthouse"): office hours then.
WORKS = re.compile(r"\b(?:works?|working|job|runs?|owns?|teach\w*|stud(?:y|ies|ent)\w*|freelance\w*|manages?|shifts?|"
                   r"career|business|employed|makes? a living)\b", re.IGNORECASE)
RETIRED = re.compile(r'\bretired\b', re.IGNORECASE)
NO_WORK = re.compile(r"\b(?:unemployed|out of work|between jobs|(?:doesn'?t|does not|don'?t) work)\b", re.IGNORECASE)
ALONE = re.compile(r'\b(?:lives?|living) (?:alone|by (?:him|her)self|by themselves|on (?:his|her|their) own)\b',
                   re.IGNORECASE)
CHILD_WORDS = {'she/her': 'daughter', 'he/him': 'son'}
KEPT = ('name', 'relationship', 'home_city', 'timezone', 'starting_closeness', 'history_together', 'pronouns')


def near(database, timezone: str) -> str:
    """A real city of today in this time zone, else on its continent, else Baltimore (places.ts `defaultCity`)."""
    today = [city for city in catalog.cities().values() if city['era'] == 'modern' and city['setting'] == 'real']
    continent = timezone.split('/')[0]
    return next((city['id'] for city in today if city['timezone'] == timezone), None) or \
        next((city['id'] for city in today if city['timezone'].split('/')[0] == continent), 'baltimore')


# Someone whole ----------------------------------------------------------------------------------------

def neighbor(connection, city_id: str, seed: str, age: str, pronouns: str) -> tuple[dict, dict]:
    """(city, sheet) of a grown-up with a job in a seeded town of this city, of the age and pronouns asked for; the
    nearest in age when none of the towns has one."""
    low, high = AGE_SPAN.get(age, ANY_AGE)
    middle, spare = (low + min(high, 75)) / 2, []
    for index in range(TOWNS):
        town = f'{seed[:12]}{index:04d}'
        data = dating.city_for(connection, city_id, town)
        people = [sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'])
                  if sheet['kind'] != 'staff' and sheet['age'] >= 21 and not sheet.get('notable') and not sheet.get('folk')
                  and (not pronouns or sheet.get('pronouns') == pronouns)]
        fitting = [sheet for sheet in people if low <= sheet['age'] <= high]
        if fitting:
            return data, min(fitting, key=lambda sheet: generators.unit(sheet['key'], 'dealt', seed))
        spare += [(abs(sheet['age'] - middle), index, sheet['key'], data, sheet) for sheet in people]
    if not spare:  # A small custom city: whoever lives there.
        data = dating.city_for(connection, city_id, seed[:16])
        people = [sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'])]
        return data, (people or [None])[0]
    return min(spare, key=lambda item: item[:3])[3:]


def person(database, body) -> dict:
    """A whole definition for the quick start's picks, for the form to review; nothing is saved."""
    from companion import cast
    drafting.adults_only({}, body.age)
    seed, city_id = identifier(), body.home_city or near(database, body.timezone)
    with database.connect() as connection:
        data, sheet = neighbor(connection, city_id, seed, body.age, body.pronouns)
        if sheet is None:
            data, sheet = neighbor(connection, 'baltimore', seed, body.age, body.pronouns)
        if name := body.name.strip():
            sheet = {**sheet, 'name': name.split()[0], 'full': name}
        met = {'match': None, 'meetings': [], 'focus': None, 'in_story': None}
        today = database.clock.now().astimezone(zone(data['timezone'])).date()
        found = cast.profile(data, sheet, met, today) | {'history_together': '', 'relationship': body.relationship,
                                                         'starting_closeness': 1, 'pronouns': body.pronouns}
        found = as_told(found, body, data, sheet, seed)
        found['routine'] = drafting.schedule_text(found['schedule'])
        drafting.adults_only(found, body.age)
        return with_family(connection, found, data, seed)


def as_told(found: dict, body, data: dict, sheet: dict, seed: str) -> dict:
    """The dealt person with the user's idea and vibe put first: the idea replaces their job when it names one."""
    found = dict(found)
    idea = body.idea.strip()
    if idea:
        idea = idea if idea.endswith(('.', '!', '?')) else f'{idea}.'
        age = intimacy.own_age({'identity': idea}) or intimacy.own_age(found)
        home = townsfolk.neighborhood_name(data, sheet['home'])
        opening = '' if intimacy.own_age({'identity': idea}) else f'{age} years old. '
        found |= {'identity': f'{opening}{idea} Lives in {home}.', 'schedule': [], 'money': {'career': ''},
                  'life_themes': [], 'routine': '', 'skills': [], 'looks': {}}
        found = with_week(found, data, seed)
    if vibe := ', '.join(part.strip() for part in body.vibe.split(',') if part.strip()):
        found['personality'] = f"{vibe[:1].upper()}{vibe[1:].lower()}. {found['personality']}"
    if idea or vibe:
        found['personality_sliders'] = personality.settle({}, seed, personality.from_words(f'{idea} {vibe}'))
    if body.emotional_edges:
        found['emotional_traits'] = [{'name': 'Misses you openly', 'intensity': 'mild', 'note': ''}]
    return CharacterDefinition.model_validate(found).model_dump()


# The rest of someone the user wrote --------------------------------------------------------------------

def blank(definition: dict) -> bool:
    return not any(str(definition.get(key) or '').strip() for key in ('identity', 'personality', 'background'))


def rest(database, definition) -> dict:
    """The user's own form with what they left empty dealt; nothing they wrote is changed."""
    given = definition.model_dump()
    if blank(given):
        from companion.models import CharacterDraftRequest
        dealt = person(database, CharacterDraftRequest(
            name=given['name'], relationship=given['relationship'], home_city=given['home_city'],
            timezone=given['timezone'], pronouns=given['pronouns']))
        empty = CharacterDefinition().model_dump()
        kept = {key: value for key, value in given.items() if key in KEPT or value != empty.get(key)}
        # Someone they named without a city still gets one to live in, with its clock.
        placed = {} if given['home_city'] else {key: dealt[key] for key in ('home_city', 'timezone')}
        kept['name'] = given['name'].strip() or dealt['name']
        return CharacterDefinition.model_validate({**dealt, **kept, **placed}).model_dump()
    with database.connect() as connection:
        data = newcomers.city_for(connection, given) if given['home_city'] or given['location'] else None
    data = data if data and data.get('places') else catalog.city(near(database, given['timezone']), custom.known())
    return CharacterDefinition.model_validate(with_week(given, data, identifier())).model_dump()


def with_week(definition: dict, data: dict, seed: str) -> dict:
    """A job and a week for someone without them: the career their words name, else office hours when they say they
    work, else a career of the city's, said in Who they are. A week or job the user set stays."""
    from companion.life import money
    if definition.get('schedule'):
        return definition
    found = dict(definition)
    words = ' '.join(str(found.get(key) or '') for key in ('identity', 'background', 'routine'))
    career, _guessed = money.career_for(found, data)
    if career is None and RETIRED.search(words):
        return found | {'schedule': [{**block} for block in generators.RETIRED_SCHEDULE]}
    if career is None and (NO_WORK.search(words) or found.get('money', {}).get('employment') == 'none'):
        return found
    if career is None and WORKS.search(words):
        return found | {'schedule': generators.week('Work', 'work', range(5), '09:00', '17:00', '23:00', '07:00', ['work'])}
    if career is None:
        career = generators.town_career(data, seed, pronouns=looks.pronouns_of(found), age=intimacy.own_age(found))
        if career is None:
            return found
        job = career['name'][:1].lower() + career['name'][1:]
        found['identity'] = f"{found.get('identity', '').strip()} Works as {article(job)} {job}.".strip()
    if career['id'] in catalog.careers_for(data):
        found['money'] = {**(found.get('money') or {}), 'career': career['id']}
    return found | {'schedule': generators.schedule(career, seed),
                    'life_themes': found.get('life_themes') or list(career['themes'][:5])}


def article(word: str) -> str:
    return 'an' if word[:1].lower() in 'aeiou' else 'a'


# Their family ----------------------------------------------------------------------------------------

def with_family(connection, definition: dict, data: dict | None, seed: str, told: str = '') -> dict:
    """The drafted character with a child of theirs written into Background when the engine gives them one (kids:has,
    the same odds as after saving), and `family_told` either way. `told` is what the user asked for, which counts as
    said: "never wanted kids" in the idea stands even when the draft leaves it out."""
    found = definition | {'family_told': True}
    said = found | {'background': f"{found.get('background') or ''} {told}"}
    age = intimacy.own_age(found)
    described = kids.described(said)
    if not kids.ACTIVE or age is None or described['kids'] or described['none'] or kids.still_to_come(said) or not kids.may_have(found):
        return found
    facts = {'age': age, 'said_no': int(parenthood.described(said) == 'no'), 'growing': families.level(connection),
             'sheet': {group for group in consequences.WORDS if consequences.sheet_has(said, group)}}
    if consequences.roll(f'kids:has:{seed}', consequences.odds('kids:has', facts, {'name': ''})) != 1:
        return found
    return found | {'background': f"{found['background'].rstrip()} {child_text(found, data, seed, age)}".strip()}


def child_text(definition: dict, data: dict | None, seed: str, age: int) -> str:
    """One child in words companion/life/kids.py `described` reads back, name, age and where they live included."""
    oldest = min(kids.GROWN - 1, age - kids.PARENT_FROM - 3)
    years = 1 + int(generators.unit(seed, 'kids', 'age') * max(1, oldest))
    family = newcomers.surname(definition['name'])
    child = generators.name(data or drafting.NO_CITY, seed=f'{seed}-child', age=years, avoid=[family] if family else (),
                            pronouns='she' if generators.unit(seed, 'kids', 'sex') < 0.49 else 'he')
    word, them = CHILD_WORDS[child['pronouns']], {'she/her': 'her', 'he/him': 'him'}[child['pronouns']]
    first = definition['name'].split()[0]
    weekends = ALONE.search(definition['identity']) or generators.unit(seed, 'kids', 'custody') < 0.5
    where = f'and spends every other weekend with {them}' if weekends else 'and has shared custody'
    return f"{first} has a {word}, {child['given']} ({years}), {where}."
