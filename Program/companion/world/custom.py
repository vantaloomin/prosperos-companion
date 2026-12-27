"""The user's own cities (PRD W5), stored in the workspace so backups and restores carry them.

A user city is validated exactly like a built-in one, so every generator works on it. Ids are
shared with the built-in cities and cannot shadow them.
"""
import logging
import sqlite3

from pydantic import ValidationError

from companion import lore
from companion.characters import current
from companion.database import decode, encode, optional
from companion.errors import DomainError, require
from companion.world import catalog, mend

TEMPLATE_SOURCE = 'user'
LOG = logging.getLogger(__name__)
_reported: set[tuple[str, str]] = set()
# The world open now (Database.follow), so code that runs without a connection, such as the budget
# (companion/life/money.py), still finds the user's own cities and the cities that came from a world map.
FOLLOWED: list = [None]
# Its cities as last read, by database file: kept while no city was added, changed or deleted (`changed`), and no
# pack reloaded.
_known: dict = {}
_version = [0]


def _invalid(error: Exception) -> DomainError:
    if isinstance(error, ValidationError):
        details = '; '.join(f"{'.'.join(map(str, issue['loc'])) or 'city'}: {issue['msg']}"
                            for issue in error.errors()[:8])
    else:
        details = str(error)
    return DomainError(f'This city is not valid. {details}', 422, 'invalid_city')


def check(definition: dict) -> dict:
    """The prepared city, small mistakes mended, or a DomainError listing what is still wrong."""
    try:
        return catalog.prepare(definition, mend=True)
    except (ValidationError, ValueError) as error:
        failure = _invalid(error)
        notes = mend.mend(definition)[1] if isinstance(definition, dict) else []
        if notes:
            failure.message += ' Mended on the way: ' + ' '.join(notes[:8])
        raise failure from None


def _view(row) -> dict:
    data = catalog.prepare(decode(row['definition']), mend=True)
    return data | {'builtin': False, 'origin': 'user', 'revision': row['revision'], 'created_at': row['created_at'],
                   'updated_at': row['updated_at']}


def _load(connection) -> tuple[dict[str, dict], list[dict]]:
    """The user's cities that still validate, and the ones that no longer do (an older app's rules, a hand edit)."""
    cities, broken = {}, []
    for row in connection.execute('SELECT * FROM world_cities ORDER BY id').fetchall():
        try:
            cities[row['id']] = _view(row)
        except Exception as error:  # one city that no longer loads must not empty every list
            if not isinstance(error, (ValidationError, ValueError, KeyError, TypeError)):
                LOG.exception('Your city %r crashed while loading', row['id'])
            try:
                definition = decode(row['definition'])
            except ValueError:
                definition = None
            name = definition.get('name') if isinstance(definition, dict) else None
            broken.append({'id': row['id'], 'name': name if isinstance(name, str) and name else row['id'],
                           'error': _invalid(error).message, 'definition': definition})
    # A city the app now ships, or a pack now holds, wins over the user's own copy of it (a Los Angeles the user
    # imported before it became built-in), so no list shows it twice. The saved copy stays, and can be deleted.
    shipped = catalog.cities()
    return {key: value for key, value in cities.items() if key not in shipped}, broken


def all_cities(connection) -> dict[str, dict]:
    """The user's cities. One that no longer validates is left out, so it cannot empty every city list."""
    cities, broken = _load(connection)
    for item in broken:
        if (item['id'], item['error']) not in _reported:
            _reported.add((item['id'], item['error']))
            LOG.warning('Your city %r no longer loads and was skipped: %s', item['id'], item['error'])
    return cities


def follow(database) -> None:
    """A world was opened, or its database replaced by another."""
    FOLLOWED[0] = database
    changed()


def changed() -> None:
    """Whatever writes `world_cities` says so here once it is saved, so `known` reads them again."""
    _version[0] += 1


def known() -> dict[str, dict]:
    """The open world's own cities, read again only after one changes: the budget asks thousands of times in a
    catch-up, and opening the database each time was most of the work. Read-only, like catalog.cities()."""
    database = FOLLOWED[0]
    if database is None or not database.path.exists():
        return {}
    # Taken before reading, so cities read just before a change are not kept after it.
    path, mark = database.path, (_version[0], id(catalog.cities()))
    held = _known.get(path)
    if held is None or held[0] != mark:
        try:
            with database.connect() as connection:
                held = _known[path] = (mark, all_cities(connection))
        except sqlite3.Error:  # A world being made or removed: no cities of its own yet.
            return {}
    return held[1]


def broken(database) -> list[dict]:
    """The user's cities that no longer load, with their saved definition so they can be fixed or deleted."""
    with database.connect() as connection:
        return _load(connection)[1]


def read(database) -> dict[str, dict]:
    with database.connect() as connection:
        return all_cities(connection)


def _definition(data: dict) -> dict:
    return {key: value for key, value in data.items()
            if key not in {'data_version', 'builtin', 'origin', 'pack_file', 'revision', 'created_at', 'updated_at',
                           'import_notes'}}


def _notes(data: dict) -> dict:
    """What mending changed on the way in; the saved definition is already the mended one."""
    return {'import_notes': data['import_notes']} if data.get('import_notes') else {}


def create(database, definition: dict, also=None) -> dict:
    """Save a new city. `also(connection, timestamp)` writes what comes with it (a world map's lore) in the same
    transaction, so the two arrive together or not at all."""
    data = check(definition)
    require(data['id'] not in catalog.cities(), f'{data["id"]!r} is a built-in or pack city. Choose another id.',
            409)
    with database.connect(write=True) as connection:
        exists = optional(connection, 'SELECT id FROM world_cities WHERE id=?', (data['id'],))
        require(exists is None, f'You already have a city with id {data["id"]!r}.', 409)
        now = database.now()
        connection.execute('INSERT INTO world_cities (id, definition, created_at, updated_at) VALUES (?, ?, ?, ?)',
                            (data['id'], encode(_definition(data)), now, now))
        if also:
            also(connection, now)
        saved = all_cities(connection)[data['id']] | _notes(data)
    changed()
    return saved


def _not_builtin(city_id: str) -> None:
    require(city_id not in catalog.cities(), 'Built-in and pack cities cannot be changed here. Copy one to make it '
            'yours.', 409)


def update(database, city_id: str, definition: dict, expected_revision: int) -> dict:
    _not_builtin(city_id)
    data = check(definition)
    require(data['id'] == city_id, 'A city keeps its id. Copy it to use a new one.', 422)
    with database.connect(write=True) as connection:
        row = optional(connection, 'SELECT * FROM world_cities WHERE id=?', (city_id,))
        if row is None:
            raise DomainError(_missing(city_id), 404, 'unknown_city')
        require(row['revision'] == expected_revision, 'This city changed since you opened it. Reload it first.', 409)
        connection.execute('UPDATE world_cities SET definition=?, revision=revision+1, updated_at=? WHERE id=?',
                           (encode(_definition(data)), database.now(), city_id))
        saved = all_cities(connection)[city_id] | _notes(data)
    changed()
    return saved


def delete(database, city_id: str) -> None:
    _delete(database, city_id)
    changed()


def _delete(database, city_id: str) -> None:
    with database.connect(write=True) as connection:
        if optional(connection, 'SELECT id FROM world_cities WHERE id=?', (city_id,)) is None:
            _not_builtin(city_id)
            raise DomainError(_missing(city_id), 404, 'unknown_city')
        if city_id in catalog.cities():
            # Only the user's saved copy of a city that is now built in goes; the built-in one stays.
            connection.execute('DELETE FROM world_cities WHERE id=?', (city_id,))
            return
        companion = current(connection)
        home = companion['version']['definition'].get('home_city') if companion else None
        require(home != city_id, 'Your companion lives in this city. Move them to another city first.', 409)
        row = optional(connection, 'SELECT definition FROM world_cities WHERE id=?', (city_id,))
        lore.forget_city(connection, {**_decoded(row['definition']), 'id': city_id})
        connection.execute('DELETE FROM world_cities WHERE id=?', (city_id,))


def copy(database, source_id: str, new_id: str, name: str) -> dict:
    """Start a city of one's own from any city, built-in or the user's."""
    with database.connect() as connection:
        source = catalog.city(source_id, all_cities(connection))
    return create(database, _definition(source) | {'id': new_id, 'name': name, 'aliases': []})


def template(today: str, kind: str = 'city') -> dict:
    """The smallest valid city, for the interface's "start from scratch", or a small ship ("Start from a ship")."""
    if kind == 'ship':
        return ship_template(today)
    return {
        'schema_version': 1, 'id': 'my-city', 'name': 'My city', 'setting': 'original', 'era': 'modern',
        'region': 'Region', 'country': 'Country', 'timezone': 'UTC', 'summary': 'A few words about the city.',
        'lat': 0.0, 'lon': 0.0,
        'sources': {TEMPLATE_SOURCE: {'kind': 'user', 'title': 'Written by the user', 'license': 'User content',
                                      'retrieved': today}},
        'neighborhoods': [{'id': 'old-town', 'name': 'Old Town', 'summary': 'The oldest streets in the city.',
                           'vibe': ['historic'], 'lat': 0.0, 'lon': 0.0, 'housing': ['apartment'],
                           'walkability': 'high', 'source': TEMPLATE_SOURCE}],
        'places': [{'id': 'corner-cafe', 'name': 'The corner cafe', 'kind': 'cafe', 'neighborhood': 'old-town',
                    'summary': 'A small cafe on the main square.', 'cost': '$', 'setting': 'indoor',
                    'good_for': ['solo', 'friends'], 'day_parts': ['morning', 'afternoon'],
                    'source': TEMPLATE_SOURCE}],
    }


def ship_template(today: str) -> dict:
    """A small generation ship to build on: future era and enclosed (no weather, Earth seasons or cars), three decks
    with somewhere to eat, a lift, a holiday of its own, and the built-in Port Vesper as the station it docks at."""
    def deck(key, name, summary, vibe, lon, housing):
        return {'id': key, 'name': name, 'summary': summary, 'vibe': vibe, 'lat': 0.0, 'lon': lon,
                'housing': housing, 'walkability': 'high', 'transit': ['lifts'], 'source': TEMPLATE_SOURCE}

    def spot(key, name, kind, hood, summary, cost, good_for, day_parts):
        return {'id': key, 'name': name, 'kind': kind, 'neighborhood': hood, 'summary': summary, 'cost': cost,
                'setting': 'indoor', 'good_for': good_for, 'day_parts': day_parts, 'source': TEMPLATE_SOURCE}

    return {
        'schema_version': 1, 'id': 'my-ship', 'name': 'My ship', 'setting': 'original', 'era': 'future',
        'region': 'Between the stars', 'country': 'Generation ship', 'timezone': 'UTC', 'enclosed': True,
        'summary': 'A few words about the ship: how many aboard, how long it has been traveling and where to.',
        'lat': 0.0, 'lon': -140.0, 'calendar': 'none',
        'currency': {'code': 'CR', 'symbol': 'cr', 'name': 'credits'},
        'speeds': {'walk': 4.5, 'lift': 18},
        'sources': {TEMPLATE_SOURCE: {'kind': 'user', 'title': 'Written by the user', 'license': 'User content',
                                      'retrieved': today}},
        'neighbours': [{'city': 'port-vesper', 'hours': 3}],
        'neighborhoods': [
            deck('command-deck', 'Command Deck', 'The bridge and the offices that run the ship.', ['civic'],
                 -139.99, ['cabin']),
            deck('habitat-ring', 'Habitat Ring', 'Family cabins, the mess hall and the school.', ['family'],
                 -140.0, ['cabin', 'family-berth']),
            deck('green-deck', 'Green Deck', 'Hydroponic farms under purple light.', ['farming'], -140.01,
                 ['crew-berth']),
        ],
        'places': [
            spot('observation-lounge', 'The observation lounge', 'bar', 'command-deck',
                 'A quiet lounge with a window onto the stars.', '$$', ['solo', 'date', 'friends'],
                 ['evening', 'late']),
            spot('mess-hall', 'The mess hall', 'restaurant', 'habitat-ring',
                 'Long tables and a different stew every day.', '$', ['friends', 'family', 'coworkers'],
                 ['morning', 'afternoon', 'evening']),
            spot('green-deck-cafe', 'The growers\' cafe', 'cafe', 'green-deck',
                 'Mint tea and toast before the farm shift.', '$', ['solo', 'friends'], ['morning', 'afternoon']),
        ],
        'transit': [{'id': 'lifts', 'name': 'Deck lifts', 'kind': 'lift',
                     'summary': 'Lifts between the decks, every few minutes.', 'source': TEMPLATE_SOURCE}],
        'holidays': [{'id': 'launch-day', 'name': 'Launch Day', 'kind': 'public', 'month': 4, 'day': 9,
                      'summary': 'The day the ship set out.'}],
    }


def _decoded(text: str) -> dict:
    try:
        found = decode(text)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def _missing(city_id: str) -> str:
    return f'You have no city with id {city_id!r}.'
