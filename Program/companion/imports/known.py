"""An imported character who is someone the user already knows (companion/imports/characters.py).

A tester met Yasuo in her story, then had a card made for him, and importing it could only make a second Yasuo
(2026-12-24). A card that names someone the user has met is about that person: they become a companion the way anyone
met does (companion/cast.py), with their meetings, job, home and week, and the card says who they are. A card for one
of the user's companions updates them the same way, as a new version, and nothing they shared is touched.

The app picks who it is by name ("The world exists outside of User"); the user can say it is someone new instead.
"""
import re

from companion import cast, characters, dating
from companion.database import decode, many, one
from companion.errors import DomainError, require
from companion.models import CharacterDefinition
from companion.world import looks, townsfolk

# What a card never changes about someone who already has a life here: their name, where they live, what they do all
# week, and what they and the user are to each other.
THEIRS = ('name', 'location', 'home_city', 'timezone', 'money', 'schedule', 'routine', 'life_themes', 'relationship',
          'starting_closeness', 'history_together')
# What the town's rules drew about how they come across, which a card's own description replaces.
DRAWN = ('personality', 'voice', 'flaws', 'background', 'seen_as', 'sees_self')
AGE = re.compile(r'\b[\w-]+[\s-]*years?[\s-]*old\b|\b\d+\s*y/?o\b|\bage[d:]?\s*:?\s*\d|'
                 r'\bin (?:his|her|their) (?:(?:early|mid|late)[\s-]*)?(?:teens|\w+ties|\d+s)\b', re.IGNORECASE)


# Who the card is about ------------------------------------------------------------------------------

def same(name: str, full: str, given: str) -> bool:
    """Whether a card's name is theirs: the whole name, or a single name where the other is longer ("Yasuo" and
    "Yasuo the Unforgiven"). Two different full names are two people."""
    card, full, given = (text.strip().casefold() for text in (name, full, given))
    return bool(card) and (card in (full, given) or (' ' not in full and card.split()[0] == full))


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
        data, _cast, history = cast.met(connection, focus, now)
        for key in history:
            sheet = None if key.startswith('cast:') else townsfolk.find(data, key)
            if sheet:
                found[key] = (sheet['full'], sheet['name'])
    return found


def person(connection, key: str, now) -> dict:
    """Someone met: what companion/cast.py `candidate` finds, and how the user knows them; refused as it refuses."""
    found = cast.candidate(connection, key, now)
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


def times(found: dict) -> int:
    return len(found['meetings']) + (found['in_story']['meetings'] if found['in_story'] else 0)


def who(connection, name: str, picked: str, now) -> tuple[dict | None, dict | None]:
    """(companion, person met) the card is about, at most one of them; neither for someone new. `picked` is the
    user's choice (companion/models.py ImportPick `who`), '' for the app's."""
    if picked == 'new':
        return None, None
    if picked:
        mine = characters.by_id(connection, picked)
        return (mine, None) if mine else (None, person(connection, picked, now))
    wanted = name.strip().casefold()
    mine = next((item for item in cast.others(connection) if wanted and
                 item['version']['definition']['name'].strip().casefold() == wanted), None)
    return (mine, None) if mine else (None, next(iter(met(connection, name, now)), None))


# Who they are, from the card ------------------------------------------------------------------------

def on_card(character: dict, prospero: dict | None, name: str) -> tuple[dict, str]:
    """What the card says of them, without what it leaves empty, and any description past the background's limit."""
    from companion.imports import characters as cards
    written = cards.from_dramatis(prospero)
    if written is not None:
        return {key: value for key, value in written.items() if key not in THEIRS and not cards.unset(key, value)}, ''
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
    """Someone met, as the card describes them."""
    from companion.imports import characters as cards
    base = cast.draft_in(connection, met_['key'], now)['definition']
    said, overflow = on_card(character, prospero, base['name'])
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
