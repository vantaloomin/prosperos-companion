"""One person, not two: a companion who is someone the user had already met.

Starting to talk to someone met makes that person a companion (companion/cast.py), and so does importing a card for
them (companion/imports/known.py). A companion written from scratch, or made before the app could tell, stood beside the
person they were meant to be: the primary tester had two Yasuos (2026-12-24). Here the two become one. Everywhere in the
app a companion is a townsperson through `companions.townsfolk_key`, so that is all joining sets, and nothing is moved
or deleted: the companion keeps their chat, memories, days and who they are, and the times the user met them in the
Story and around town are theirs from then on.

Two people can share a name, so the app never joins a pair that is already there by itself: the user says so with one
button (`offered`). Only someone new, written with the very name of the one person met by it in that town, is taken to
be them at once (`recognise`). Either way it can be taken back (`part`).

`companions.joined` marks a companion joined this way: the words added about how they and the user met ('' for none).
"""
from companion import characters
from companion.database import decode, many, one, optional
from companion.errors import require
from companion.models import CharacterDefinition
from companion.world import newcomers

HISTORY = 2000  # The most "How you and the user know each other" holds (companion/models.py).


# Whose name it is -----------------------------------------------------------------------------------

def same(name: str, full: str, given: str) -> bool:
    """Whether a name is theirs: the whole name, or a single name where the other is longer ("Yasuo" and
    "Yasuo the Unforgiven"). Two different full names are two people."""
    said, full, given = (text.strip().casefold() for text in (name, full, given))
    return bool(said) and (said in (full, given) or (' ' not in full and said.split()[0] == full))


def apart(connection) -> list[dict]:
    """The companions who are nobody from town: {id, name, city, town}."""
    rows = many(connection, 'SELECT c.id, c.town_seed, v.definition FROM companions c JOIN character_versions v ON '
                "v.id=c.active_version_id WHERE COALESCE(c.townsfolk_key, '')='' ORDER BY c.created_at, c.id")
    found = []
    for row in rows:
        definition = decode(row['definition'])
        found.append({'id': row['id'], 'name': definition['name'].strip(), 'town': row['town_seed'] or '',
                      'city': newcomers.city_for(connection, definition)['id']})
    return found


def can_be(data: dict, sheet: dict, companion: dict) -> bool:
    """Whether they live in the same city, among the same townsfolk; and never a person from the companion's own
    circle, whom they know as someone else."""
    return companion['city'] == data['id'] and companion['town'] == (data.get('town') or '') and \
        sheet.get('host') != companion['id']


def offered(data: dict, sheet: dict, companions: list[dict]) -> dict | None:
    """The companion (one of `apart`) this person may be, for the button that says so: {id, name}."""
    found = next((item for item in companions if can_be(data, sheet, item) and same(item['name'], sheet['full'], sheet['name'])),
                 None)
    return found and {'id': found['id'], 'name': found['name']}


# Joining --------------------------------------------------------------------------------------------

def join(database, key: str, companion_id: str) -> dict:
    """The user says someone met and this companion are the same person. Their chat opens."""
    from companion import cast
    with database.connect(write=True) as connection:
        found = cast.candidate(connection, key, database.clock.now())
        mine = next((item for item in apart(connection) if item['id'] == companion_id), None)
        require(mine is not None, 'That companion already is someone from town, or is no longer here.', 409)
        require(fits(found, mine), f"{mine['name']} doesn't live in the same town, so they can't be the same person.", 409)
        attach(connection, database.now(), found, companion_id)
        if characters.current(connection)['id'] != companion_id:
            cast.step_back(connection, database.now(), companion_id)
        return characters.current(connection)


def fits(found: dict, mine: dict) -> bool:
    """`can_be`, for what companion/cast.py `candidate` found."""
    match, family = found['match'], found.get('family')
    town = match['town'] if match else found['focus'].get('town_seed')
    return can_be({'id': found['data']['id'], 'town': town}, {'host': family and family['host']['id']}, mine)


def attach(connection, timestamp: str, found: dict, companion_id: str) -> None:
    line, history = how_met(found, companion_id), saved(connection, companion_id).get('history_together') or ''
    if line in history or len(history) + len(line) + 1 > HISTORY:
        line = ''
    connection.execute('UPDATE companions SET townsfolk_key=?, joined=? WHERE id=?',
                       (found['sheet']['key'], line, companion_id))
    if line:
        rewrite(connection, timestamp, companion_id, f'{history.rstrip()} {line}'.strip(),
                f"The same {found['sheet']['name']} you had already met.")


def how_met(found: dict, companion_id: str) -> str:
    """What their profile says about the times they were met, as it would had they been started from there."""
    from companion import cast, family_companion
    if family := found.get('family'):
        host = family['host']['version']['definition']['name']
        return family_companion.met_text(found['in_story']['meetings'], host, f"{found['sheet']['name']} is {family['role']}.")
    if found['focus'] and found['focus']['id'] == companion_id:  # Nobody has run into themself.
        found = found | {'meetings': []}
    return cast.met_text(found)


def saved(connection, companion_id: str) -> dict:
    """Their definition as saved, without the life chapters laid over it (companion/characters.py with_chapters)."""
    return decode(one(connection, 'SELECT v.definition FROM companions c JOIN character_versions v ON '
                      'v.id=c.active_version_id WHERE c.id=?', (companion_id,))['definition'])


def rewrite(connection, timestamp: str, companion_id: str, history: str, note: str) -> None:
    """A new version of them with only how they and the user know each other changed."""
    top = one(connection, 'SELECT MAX(number) AS top FROM character_versions WHERE companion_id=?', (companion_id,))['top']
    made = CharacterDefinition.model_validate(saved(connection, companion_id) | {'history_together': history})
    version_id = characters.insert_version(connection, companion_id, top + 1, made, note, timestamp)
    connection.execute('UPDATE companions SET active_version_id=? WHERE id=?', (version_id, companion_id))


def recognise(connection, name: str, now) -> dict | None:
    """Who a companion about to be written from scratch is, when they have the very name of one person met: what
    companion/cast.py `candidate` finds, for `attach`. None when nobody or more than one person goes by it."""
    from companion.imports import known
    wanted = name.strip().casefold()
    people = [person for person in known.met(connection, name, now) if person['name'].strip().casefold() == wanted]
    return people[0]['found'] if len(people) == 1 else None


def attach_new(connection, timestamp: str, found: dict | None, companion_id: str) -> None:
    """Someone new is the person `recognise` found, when they were given a home in the same town."""
    mine = next(item for item in apart(connection) if item['id'] == companion_id)
    if found and fits(found, mine):
        attach(connection, timestamp, found, companion_id)


def part(database, companion_id: str) -> dict:
    """Takes a join back: two people again, each with what was theirs. What was said since stays with the companion."""
    with database.connect(write=True) as connection:
        row = optional(connection, 'SELECT joined FROM companions WHERE id=? AND joined IS NOT NULL', (companion_id,))
        require(row is not None, 'There is nothing to undo.', 409)
        connection.execute('UPDATE companions SET townsfolk_key=NULL, joined=NULL WHERE id=?', (companion_id,))
        history = saved(connection, companion_id).get('history_together') or ''
        if row['joined'] and row['joined'] in history:
            rewrite(connection, database.now(), companion_id, history.replace(row['joined'], '').strip(),
                    'Not the same person after all.')
        return characters.current(connection)

