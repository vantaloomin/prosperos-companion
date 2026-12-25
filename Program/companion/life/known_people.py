"""Someone already met, as part of a companion's life (tester, 2026-12-24).

She met Yone in her story and wanted him in his brother Yasuo's life, but only the people in another companion's
circle could be picked (companion/life/shared_people.py). Townsfolk, matches and friends of friends can now be too:
whoever a companion has met around town or through others, and whoever the user has met in the Story or matched with.

Nothing about them is copied: a row says which companion knows whom and as what ("brother"), and the person is read
from their own key each time, so they stay the one person everywhere, in town, in the Story and in the web. They show
in that companion's circle list and chat like someone shared in from another circle. It is also how the user says that
two people know each other when the app has no record of it.

They keep their spot in town while they are in someone's life (network.kept), as a townsperson who became a companion
does. Once they do become a companion they are left out here, and the two companions know each other as told here
(`tie`, companion/memory/pairs.py) until the user says otherwise.
"""
from companion.clock import stamp, zone
from companion.database import decode, identifier, many, optional
from companion.errors import DomainError, require

ROLE_MAX = 40
TOWN = 'town:'


# Who they are ---------------------------------------------------------------------------------------

def is_key(person_id: str) -> bool:
    """A person key rather than a circle row's id: how the picker names someone from outside every circle."""
    return ':' in person_id


def become(connection) -> dict[str, str]:
    """{person key: companion id} for everyone who became a companion."""
    return {row['townsfolk_key']: row['id'] for row in many(
        connection, "SELECT id, townsfolk_key FROM companions WHERE COALESCE(townsfolk_key, '')!=''")}


def person(connection, key: str, town: str, now, full: str = '') -> dict | None:
    """The person a key names, as a circle list has someone; None once they are gone or can't be found. `full`: the name
    they were met by, which stays theirs: a town gives nobody the surname of the companion whose chat is open, so a
    stranger's own can read differently from another companion's chat."""
    found = townsperson(connection, key, town, now) if key.startswith(TOWN) else friend_of_friend(connection, key)
    return found and found | {'full_name': full or found['full_name']}


def townsperson(connection, key: str, town: str, now) -> dict | None:
    from companion import dating
    from companion.world import townsfolk
    try:
        sheet, data = dating.person(connection, key, town)
    except DomainError:
        return None  # Their city or place has gone.
    local = now.astimezone(zone(data['timezone'])).replace(tzinfo=None)
    if key == data.get('you') or townsfolk.gone(sheet, data, local.date()):
        return None
    job = sheet.get('occupation') or sheet['role']
    doing = townsfolk.whereabouts(sheet, data, local)['doing']
    return shape(key, sheet['name'], sheet['full'], sheet['pronouns'], sheet['age']) | {
        'career': job[:1].upper() + job[1:], 'employer': sheet['place']['name'] if sheet['staff'] else None,
        'neighborhood': townsfolk.neighborhood_name(data, sheet['home']) or None, 'city': data['name'],
        'note': (sheet.get('about') or f"{sheet['temperament'].capitalize()}, {sheet['quirk']}.").strip(),
        'now': {'label': doing, 'kind': 'sleep' if doing == 'asleep' else 'leisure'}, 'place_of': data}


def friend_of_friend(connection, key: str) -> dict | None:
    """Someone met through a companion's circle (companion/life/network.py), as they were kept that evening."""
    row = optional(connection, 'SELECT person FROM acquaintances WHERE key=? ORDER BY met_at DESC LIMIT 1', (key,))
    if not row:
        return None
    found = decode(row['person'])
    job = found.get('occupation') or ''
    return shape(key, found['name'], found['full'], found.get('pronouns') or '', found['age']) | {
        'career': job[:1].upper() + job[1:] or None}


def shape(key: str, name: str, full: str, pronouns: str, age: int) -> dict:
    return {'id': key, 'key': key, 'name': name, 'full_name': full, 'pronouns': pronouns, 'age': age,
            'status': 'active', 'revision': 0, 'career': None, 'employer': None, 'neighborhood': None, 'city': None,
            'birthday': '', 'local': True, 'now': None, 'recent': [], 'knows': [], 'knowing': 'both'}


# Whose life they are in -----------------------------------------------------------------------------

def rows(connection, companion_id: str) -> list[dict]:
    taken = become(connection)
    return [row for row in many(connection, 'SELECT * FROM known_people WHERE companion_id=? ORDER BY created_at, id',
                                (companion_id,)) if row['person_key'] not in taken]


def row_of(connection, companion: dict, person_id: str) -> dict | None:
    return optional(connection, 'SELECT * FROM known_people WHERE companion_id=? AND (id=? OR person_key=?)',
                    (companion['id'], person_id, person_id))


def in_life(connection, companion: dict, now) -> list[dict]:
    """The people met elsewhere who are part of this companion's life, for the circle list and the chat, with `known`:
    how they came to be known."""
    from companion.life import ages, circle, shared_people
    said, home, result = circle.voice_of(connection, companion['active_timeline_id']), None, []
    for row in rows(connection, companion['id']):
        found = person(connection, row['person_key'], row['town'], now, row['name'])
        if not found:
            continue
        if data := found.pop('place_of', None):
            home = home or ages.city_of(connection, companion['version']['definition'])
            found['local'] = shared_people.same_place(data, home)
        result.append({**found, 'id': row['id'], 'role': circle.era_word(row['role'], said),
                       'known': {'how': row['how']}})
    return result


def keys_of(connection, companion_id: str) -> set[str]:
    return {row['person_key'] for row in rows(connection, companion_id)}


def who_knows(connection, key: str) -> list[dict]:
    """[{companion_id, first, role}]: the companions whose life someone is part of."""
    if not key.startswith(TOWN):
        return []
    return [{'companion_id': row['companion_id'], 'first': row['name'].split()[0], 'role': row['role']} for row in many(
        connection, 'SELECT known.companion_id, known.role, version.name FROM known_people known '
        'JOIN companions ON companions.id=known.companion_id '
        'JOIN character_versions version ON version.id=companions.active_version_id '
        'WHERE known.person_key=? ORDER BY known.created_at, known.id', (key,))]


def narrator_text(knows: list[dict]) -> str:
    """" Yasuo's brother.": who someone in the scene is to the companions, for the narrator."""
    names = [f"{item['first']}'s {item['role']}" for item in knows]
    return f" {', '.join(names)}." if names else ''


def tie(connection, first_id: str, second_id: str) -> dict | None:
    """How two companions know each other, when one was part of the other's life before becoming a companion:
    {level, how}."""
    from companion.memory import pairs
    found = optional(connection, 'SELECT known.role, known.person_key, whose.name AS whose, who.name AS who '
                     'FROM known_people known '
                     'JOIN companions became ON became.townsfolk_key=known.person_key '
                     'JOIN character_versions who ON who.id=became.active_version_id '
                     'JOIN companions owner ON owner.id=known.companion_id '
                     'JOIN character_versions whose ON whose.id=owner.active_version_id '
                     'WHERE (owner.id=? AND became.id=?) OR (owner.id=? AND became.id=?) ORDER BY known.created_at LIMIT 1',
                     (first_id, second_id, second_id, first_id))
    return found and {'level': pairs.role_default(found['role'], found['person_key'])['level'],
                      'how': f"{found['who'].split()[0]} is {found['whose'].split()[0]}'s {found['role']}"}


# Adding and taking out ------------------------------------------------------------------------------

def candidates(connection, companion: dict, now) -> list[dict]:
    """Everyone met who could be part of this companion's life, each once: those the user has met or matched with
    first, then those this companion has met, then the others' own."""
    from companion.life import web
    skip = set(become(connection)) | keys_of(connection, companion['id'])
    result = []

    def offer(key: str, town: str, how: str, group: str, full: str = ''):
        if key in skip:
            return
        skip.add(key)
        if found := person(connection, key, town, now, full):
            result.append({'id': key, 'name': found['name'], 'full_name': found['full_name'],
                           'role': found['career'] or '', 'how': how, 'group': group, 'town': town})

    for key, town, how, full in yours(connection):
        offer(key, town, how, "People you've met", full)
    others = [other for other in web.companions(connection) if other['id'] != companion['id']]
    for who in [companion, *others]:
        name = who['version']['name'].split()[0]
        if who['active_timeline_id']:
            for key, place, full in met_by(connection, who, now):
                offer(key, who.get('town_seed') or '', f'{name} met them at {place}' if place else f'{name} met them',
                      f'People {name} has met', full)
    return result


def yours(connection) -> list[tuple[str, str, str, str]]:
    """(key, town, how, full name) for the townsfolk the user has met in the Story, or matched with."""
    from companion import story, story_people
    towns, found = {}, []
    for key, row in story_people.known(connection).items():
        if not key.startswith(TOWN):
            continue  # Someone in a companion's circle is offered from there.
        if row['city_id'] not in towns:
            towns[row['city_id']] = (story.city_or_none(connection, row['city_id']) or {}).get('town') or ''
        found.append((key, towns[row['city_id']], 'You met in your story', row['name']))
    return found + [(row['person_key'], row['town'], 'Your match', '') for row in many(
        connection, 'SELECT person_key, town FROM dating_swipes WHERE matched=1')]


def met_by(connection, companion: dict, now) -> list[tuple[str, str, str]]:
    """(key, place, full name) for the townsfolk a companion has met, most recent first, and the friends of friends."""
    from companion.life import encounters, network
    data = network.city(connection, companion)
    cast = encounters.town_cast(connection, companion, data)
    history = encounters.history_for(connection, companion, cast, now)
    town = sorted(((meetings[-1]['met_at'], key, meetings[0]['place']) for key, meetings in history.items()
                   if key.startswith(TOWN)), reverse=True)
    return [(key, place, (encounters.resolve(data, key, cast) or {}).get('full', '')) for _when, key, place in town] + [
        (found['key'], found['occasion'], found['full']) for found in network.acquaintances(connection, companion['active_timeline_id'], now)]


def add(connection, companion: dict, key: str, role: str, now) -> list[dict]:
    """Someone met becomes part of this companion's life, or is known as something else from now on. Returns the
    app-made people who stepped aside for them (shared_people.step_aside)."""
    from companion.life import shared_people
    role = ' '.join(role.split()).casefold()[:ROLE_MAX] or 'friend'
    row = row_of(connection, companion, key)
    if row:
        connection.execute('UPDATE known_people SET role=? WHERE id=?', (role, row['id']))
        key = row['person_key']
    else:
        found = next((item for item in candidates(connection, companion, now) if item['id'] == key), None)
        require(found is not None, 'Nobody here has met them, or they are already in this life.', 404)
        connection.execute('INSERT INTO known_people (id, person_key, name, companion_id, town, role, how, created_at) '
                           'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                           (identifier(), key, found['full_name'], companion['id'], found['town'], role, found['how'], stamp(now)))
    shared_people.step_back(connection, companion, key, now)
    return shared_people.step_aside(connection, companion, key, role, now)


def remove(connection, companion: dict, person_id: str, now) -> bool:
    """They are no longer part of this companion's life; everything else about them stays. Whether they were."""
    from companion.life import shared_people
    row = row_of(connection, companion, person_id)
    if not row:
        return False
    connection.execute('DELETE FROM known_people WHERE id=?', (row['id'],))
    shared_people.step_back(connection, companion, row['person_key'], now)
    return True


def reseeded(connection, companion_id: str, moved: dict[str, str], town: str, now) -> None:
    """New townsfolk were seeded for the companion (cast.reseed_town): only the city's well-known people are still
    there, under the key they have now (`moved`)."""
    from companion.characters import by_id
    companion = by_id(connection, companion_id)
    for row in many(connection, "SELECT * FROM known_people WHERE companion_id=? AND person_key LIKE 'town:%'",
                    (companion_id,)):
        if row['person_key'] in moved:
            connection.execute('UPDATE known_people SET person_key=?, town=? WHERE id=?',
                               (moved[row['person_key']], town, row['id']))
        else:
            remove(connection, companion, row['id'], now)
