"""An imported character who is someone the user already knows (companion/imports/characters.py).

A tester met Yasuo in her story, then had a card made for him, and importing it could only make a second Yasuo
(2026-12-24). A card that names someone the user has met is about that person: they become a companion the way anyone
met does (companion/cast.py), with their meetings, job, home and week, and the card says who they are. A card for one
of the user's companions updates them the same way, as a new version, and nothing they shared is touched.

So is a card for someone who lives here whom the user has not met yet: one of the city's well-known people, someone in a
companion's circle, or someone only another companion has run into. A second Yasuo stood beside the city's own until the
two had met. They become a companion with the life they have here, and what they are to the user is the card's to say.

The app picks who it is by name ("The world exists outside of User"); the user can say it is someone new instead.
"""
import re

from companion import cast, characters, dating, family_companion, story_family, story_people, worlds
from companion.database import decode, many, one
from companion.errors import DomainError, require
from companion.models import CharacterDefinition
from companion.same_person import same
from companion.world import looks, townsfolk

# What a card never changes about someone who already has a life here: their name, where they live, what they do all
# week, and what they and the user are to each other.
THEIRS = ('name', 'location', 'home_city', 'timezone', 'money', 'schedule', 'routine', 'life_themes', 'relationship',
          'starting_closeness', 'history_together')
# What the card does say of someone the user has not met.
TOGETHER = ('relationship', 'starting_closeness', 'history_together')
# What the town's rules drew about how they come across, which a card's own description replaces.
DRAWN = ('personality', 'voice', 'flaws', 'background', 'seen_as', 'sees_self')
AGE = re.compile(r'\b[\w-]+[\s-]*years?[\s-]*old\b|\b\d+\s*y/?o\b|\bage[d:]?\s*:?\s*\d|'
                 r'\bin (?:his|her|their) (?:(?:early|mid|late)[\s-]*)?(?:teens|\w+ties|\d+s)\b', re.IGNORECASE)


# Who the card is about ------------------------------------------------------------------------------

def names(connection, now) -> dict[str, tuple[str, str]]:
    """{key: (full name, first name)} of everyone who may be someone the user can start talking to."""
    found = {row['key']: (row['name'], row['name'].split()[0]) for row in many(connection, 'SELECT * FROM story_people')}
    for row in many(connection, 'SELECT person_key FROM dating_swipes WHERE matched=1'):
        try:
            sheet = dating.match(connection, row['person_key'])['sheet']
        except DomainError:
            continue  # Their city is no longer here.
        found[row['person_key']] = (sheet['full'], sheet['name'])
    focus = characters.current(connection)
    if focus:
        found |= around(connection, focus, now)
    return found


def around(connection, companion: dict, now) -> dict[str, tuple[str, str]]:
    """`names` for whoever this companion has met around town."""
    data, _cast, history = cast.met(connection, companion, now)
    sheets = {key: townsfolk.find(data, key) for key in history if not key.startswith('cast:')}
    return {key: (sheet['full'], sheet['name']) for key, sheet in sheets.items() if sheet}


def person(connection, key: str, now) -> dict:
    """Someone met: what companion/cast.py `candidate` finds, and how the user knows them; refused as it refuses."""
    return told(key, cast.candidate(connection, key, now))


def told(key: str, found: dict) -> dict:
    how = 'match' if found['match'] else 'story' if found['in_story'] else 'town'
    return {'key': key, 'name': found['sheet']['full'], 'given': found['sheet']['name'], 'how': how, 'found': found,
            'by': found['focus']['version']['name'] if how == 'town' else None}


def met(connection, name: str, now) -> list[dict]:
    """Everyone met by this name who is not a companion yet, the best fit first: the very same name, then whoever has
    been met most."""
    people = []
    for key, (full, given) in names(connection, now).items():
        if not same(name, full, given):
            continue
        try:
            people.append(person(connection, key, now))
        except DomainError:
            continue  # A companion already, or they have left town.
    wanted = name.strip().casefold()
    return sorted(people, key=lambda item: (item['name'].casefold() != wanted, -times(item['found'])))


# Someone who lives here, not met yet -----------------------------------------------------------------

def unmet(connection, name: str, now) -> list[dict]:
    """People by this name whom the user could only have met later, in the shape `person` gives: whoever another
    companion has run into, the city's well-known people, and the companions' own people. A first name alone is never
    enough for a companion's own: "Sarah" is not their coworker Sarah Lee."""
    focus, found = characters.current(connection), {}
    for companion in cast.others(connection):
        if focus and companion['id'] != focus['id']:
            for key, (full, given) in around(connection, companion, now).items():
                if same(name, full, given):
                    keep(found, key, lambda key=key, by=companion: told(key, cast.candidate(connection, key, now, by)))
    data = worlds.city_of(connection)
    for sheet in story_family.notables(data):
        if same(name, sheet['full'], sheet['name']):
            keep(found, sheet['key'], lambda sheet=sheet: well_known(data, sheet, focus, now))
    for host, row in story_family.rows(connection, data):
        sheet = story_family.sheet_of(data, host, row)
        if same(name, sheet['full'], sheet['full']):
            keep(found, sheet['key'], lambda sheet=sheet, host=host: circle_person(connection, data, sheet, host, now))
    gone = story_people.became(connection)
    return [item for key, item in found.items() if key not in gone]


def keep(found: dict, key: str, find) -> None:
    if key not in found:
        try:
            found[key] = find()
        except DomainError:
            pass  # A companion already, or they have left town.


def well_known(data: dict, sheet: dict, focus: dict | None, now) -> dict:
    cast.still_here(data, sheet, now)
    return {'key': sheet['key'], 'name': sheet['full'], 'given': sheet['name'], 'how': 'known', 'by': data['name'],
            'found': {'data': data, 'sheet': sheet, 'meetings': [], 'focus': focus, 'match': None, 'in_story': None,
                      'unmet': True}}


def circle_person(connection, data: dict, sheet: dict, host: dict, now) -> dict:
    found = family_companion.candidate(connection, sheet['key'], now, data['id'])
    return {'key': sheet['key'], 'name': sheet['full'], 'given': sheet['name'], 'how': 'circle', 'by': sheet['role'],
            'found': found | {'focus': host, 'unmet': True}}


def here(connection, name: str, now) -> list[dict]:
    """Everyone the card can be about, those the user has met first."""
    people = met(connection, name, now)
    keys = {item['key'] for item in people}
    return people + [item for item in unmet(connection, name, now) if item['key'] not in keys]


def times(found: dict) -> int:
    return len(found['meetings']) + (found['in_story']['meetings'] if found['in_story'] else 0)


def who(connection, name: str, picked: str, now) -> tuple[dict | None, dict | None]:
    """(companion, person met) the card is about, at most one of them; neither for someone new. `picked` is the
    user's choice (companion/models.py ImportPick `who`), '' for the app's."""
    if picked == 'new':
        return None, None
    if picked:
        mine = characters.by_id(connection, picked)
        if mine:
            return mine, None
        someone = next((item for item in unmet(connection, name, now) if item['key'] == picked), None)
        return None, someone or person(connection, picked, now)
    wanted = name.strip().casefold()
    mine = next((item for item in cast.others(connection) if wanted and
                 item['version']['definition']['name'].strip().casefold() == wanted), None)
    return (mine, None) if mine else (None, next(iter(here(connection, name, now)), None))


# Who they are, from the card ------------------------------------------------------------------------

def on_card(character: dict, prospero: dict | None, name: str, theirs=THEIRS) -> tuple[dict, str]:
    """What the card says of them, without what it leaves empty or what is `theirs`, and any description past the
    background's limit."""
    from companion.imports import characters as cards
    written = cards.from_dramatis(prospero)
    if written is not None:
        return {key: value for key, value in written.items() if key not in theirs and not cards.unset(key, value)}, ''
    fields, description = cards.texts(character, name)
    said = {key: value for key, value in fields.items() if value and key != 'name'}
    if sliders := cards.card_sliders(fields, description):
        said['personality_sliders'] = sliders
    return said, description[cards.BACKGROUND:].strip()


def together(base: dict, said: dict) -> CharacterDefinition:
    """Their definition with the card's words over it. Personality sliders the user set stay as set."""
    sliders = {**(base.get('personality_sliders') or {}), **(said.get('personality_sliders') or {})}
    sliders |= {key: value for key, value in (base.get('personality_sliders') or {}).items() if value['source'] == 'you'}
    return CharacterDefinition.model_validate({**base, **said, 'personality_sliders': sliders or None})


def described(connection, met_: dict, character: dict, prospero: dict | None, now) -> tuple[CharacterDefinition, str]:
    """Someone met, or living here, as the card describes them."""
    from companion.imports import characters as cards
    found = met_['found']
    base = cast.drafted(connection, found, met_['key'], now)['definition']
    theirs = tuple(key for key in THEIRS if key not in TOGETHER) if found.get('unmet') else THEIRS
    said, overflow = on_card(character, prospero, base['name'], theirs)
    if said.get('background') or said.get('personality'):
        # The card's pronouns, or the ones they were met with when it doesn't say.
        met_as = looks.pronouns_of(base)
        base['pronouns'] = {'she': 'she/her', 'he': 'he/him'}.get(cards.pronouns_of(character), met_as)
        base |= {key: CharacterDefinition.model_fields[key].get_default(call_default_factory=True) for key in DRAWN}
        words = ' '.join(str(said.get(key) or '') for key in ('identity', 'background', 'personality'))
        aged = AGE.search(words)
        if aged or base['pronouns'] != met_as:  # "34-year-old woman." as drawn in town would contradict the card.
            base['identity'] = base['identity'].split('. ', 1)[-1]
        if aged:
            base['looks'] = without_age(base['looks'])
    return together(base, said), overflow


def without_age(found: dict | None) -> dict | None:
    if not found:
        return found
    drawn = {key: value for key, value in (found.get('drawn') or {}).items() if key != 'age'}
    return {key: value for key, value in found.items() if key != 'age'} | {'drawn': drawn}


def updated(connection, mine: dict, character: dict, prospero: dict | None) -> tuple[CharacterDefinition, str]:
    """A companion the user already has, as the card describes them; what the card leaves out stays as it is. From
    the version as saved, without the life chapters laid over it (companion/characters.py with_chapters)."""
    saved = one(connection, 'SELECT definition FROM character_versions WHERE id=?', (mine['active_version_id'],))
    base = CharacterDefinition.model_validate(decode(saved['definition'])).model_dump()
    said, overflow = on_card(character, prospero, base['name'])
    require(said, 'The card says nothing about them.', 422)
    return together(base, said), overflow


def revise(connection, timestamp: str, mine: dict, made: CharacterDefinition, note: str) -> None:
    version_id = characters.insert_version(connection, mine['id'], mine['version']['number'] + 1, made, note, timestamp)
    connection.execute('UPDATE companions SET active_version_id=? WHERE id=?', (version_id, mine['id']))
