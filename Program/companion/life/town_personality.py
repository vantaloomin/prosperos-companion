"""Townsfolk personality sliders (companion/world/personality.py) and the user's changes to them.

Every townsperson's sliders are rolled from their sheet; the user can change any of them on the person's profile
(Today > Around town > Edit). Changes are kept per town (a companion's own town seed, '' for the city's shared
townsfolk), so every companion living in that town meets the same person, and carry over when the townsperson
becomes a companion (companion/cast.py).

Someone who is a companion is one person: their profile in town shows the personality on their Character page
(`as_companion`), which is where it is changed.
"""
from companion.database import decode, encode, many, optional
from companion.world import personality, townsfolk


def town_of(companion: dict | None) -> str:
    return (companion or {}).get('town_seed') or ''


def edited(connection, town: str, key: str) -> dict:
    row = optional(connection, 'SELECT sliders FROM townsfolk_personality WHERE town=? AND key=?', (town, key))
    return decode(row['sliders']) if row else {}


def all_edited(connection, town: str) -> dict[str, dict]:
    rows = many(connection, 'SELECT key, sliders FROM townsfolk_personality WHERE town=?', (town,))
    return {row['key']: decode(row['sliders']) for row in rows}


def sliders(sheet: dict, changed: dict | None) -> dict[str, dict]:
    return personality.for_sheet(townsfolk.drawn(sheet), sheet, changed)


def view(sheet: dict, changed: dict | None) -> dict:
    """What their profile shows: the summary chips, and the sliders Edit opens."""
    return {**personality.view(sliders(sheet, changed)), 'traits': personality.form_traits()}


def companions(connection, town: str) -> dict[str, tuple[str, dict]]:
    """{person key: (companion id, character sheet)} for every companion, under the key they have in town
    (`cast:<id>`) and, in the town they come from, the townsperson they were: someone who has since moved to another
    city is still listed there by it."""
    result = {}
    for row in many(connection, 'SELECT c.id, c.townsfolk_key, c.town_seed, v.definition FROM companions c '
                                'JOIN character_versions v ON v.id=c.active_version_id'):
        found = row['id'], decode(row['definition'])
        result[f"cast:{row['id']}"] = found
        if row['townsfolk_key'] and (row['town_seed'] or '') == town:
            result[row['townsfolk_key']] = found
    return result


def as_companion(person: dict, companion_id: str, definition: dict) -> dict:
    """Someone known around town (companion/life/encounters.py `known`) who is a companion, by their Character page: its
    sliders and first flaw, without the temperament, habit and want the town drew for them."""
    flaw = next((text.strip().rstrip('.') for text in definition.get('flaws') or [] if text.strip()), None)
    own = personality.settle(definition, companion_id)
    return {**person, 'companion_id': companion_id, 'temperament': None, 'quirk': None, 'desire': None,
            'flaw': flaw if person['flaw'] else None,
            'personality': {**personality.view(own), 'traits': personality.form_traits()}}


def save(connection, town: str, key: str, changed: dict, timestamp: str):
    """Keep only the sliders the user set; the rest go back to the roll."""
    mine = {trait: value for trait, value in personality.clean(changed).items() if value['source'] == 'you'}
    if not mine:
        connection.execute('DELETE FROM townsfolk_personality WHERE town=? AND key=?', (town, key))
        return
    connection.execute('INSERT INTO townsfolk_personality (town, key, sliders, updated_at) VALUES (?, ?, ?, ?) '
                       'ON CONFLICT(town, key) DO UPDATE SET sliders=excluded.sliders, updated_at=excluded.updated_at',
                       (town, key, encode(mine), timestamp))
