"""Worlds and personas: more than one life for the user, each in its own world.

A persona is the user as someone in particular: a name, a gender, an age, a birthday and a few lines about them.
A world is everything that happened to one persona there: its companions, their lives and town, the chats,
memories, feed and pictures. Each persona has one or more worlds, and two worlds may share a city.

Each world is a workspace of its own, one database in its own folder (the first world keeps the data folder's
own database, `Database.root`), so nothing in one world can reach another. Which worlds and personas there are
lives in `worlds.json` beside the first world. Switching points the app's one Database at the other world's file
(`Database.use`); what belongs to the user rather than to a world (model connections, image backends, voices,
settings, their own cities, paired phones) is carried over from the world they leave, so it follows them.

More than one copy of the app can run on one data folder, each in a world of its own (companion/world_locks.py): a
copy holds the world it is in, no other copy may open it meanwhile, and every change to `worlds.json` is read, made
and written in one step (`changing`). `active` in the registry is the world of the copy the user launched, which a
fresh launch opens; the world a copy is in is `database.world` (`current`).

"The world exists outside of User" (Vanta, 2026-10-08): nobody sets anything up. An existing workspace silently
becomes the first world, with a persona made from what the app already knows about the user; a new persona or
world arrives ready in the city the user picked (the form starts on a featured one the app picks), and the user
makes its first companion there, as on a first run (Vanta, 2026-10-12: a new world starts with a blank companion to
create, not a townsperson). Becoming a townsperson is the exception: that world starts with someone from their
circle.
"""
import json
import re
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from companion import (
    backup,
    cast,
    characters,
    dating,
    library,
    lore,
    observer,
    restore,
    story,
    workspace,
    world_locks,
    world_year,
)
from companion.clock import AppClock, parse, stamp, zone
from companion.database import Database, identifier, optional
from companion.errors import require
from companion.life import ages, kitchen, narrator, pets, where, your_food
from companion.memory import own_words
from companion.models import PERSONA_AGES, CharacterDefinition, PersonaInput
from companion.world import catalog, changes, custom, generators, lifespans, mix, townsfolk

REGISTRY = 'worlds.json'
FOLDER = 'worlds'
DATABASE = 'companion.sqlite3'
GENDERS = ('woman', 'man', 'nonbinary')
# What belongs to the user rather than to a world: carried from the world they leave into the one they enter, as a
# restore keeps them (companion/restore.py). Debug time stays with its world; their own cities follow them.
SHARED = tuple(table for table in restore.KEPT_SETTINGS if table != 'debug_time') + ('world_cities',)
# Revisions only ever move forward in a world, so queued work there can tell it went stale.
REVISIONS = ('permission_revision', 'memory_revision')
# A starter companion is a grown-up townsperson who has a life of their own to bring.
STARTER_AGES = (21, 45)
# The city picker's "Somewhere new (picked for you)": a featured city other than the one the user is in.
SOMEWHERE_NEW = 'somewhere-new'


# The registry -------------------------------------------------------------------------------------------

def registry_path(root: Path) -> Path:
    return Path(root) / REGISTRY


def load(root: Path) -> dict | None:
    data = world_locks.read_json(registry_path(root))
    if not isinstance(data, dict) or not data.get('worlds') or not data.get('personas'):
        return None
    return data


def save(root: Path, data: dict):
    """Written whole and swapped in, so a crash never leaves half a registry."""
    world_locks.write_json(registry_path(root), data, indent=2)


def world_path(home: Path, world: dict) -> Path:
    """The first world keeps the database the app was opened with; every other world has its own folder."""
    return Path(home).parent / world['folder'] / DATABASE if world['folder'] else Path(home)


def active_path(home: Path) -> Path:
    """The active world's database, read without opening anything (the launcher applies a restore there)."""
    data = load(Path(home).parent)
    world = data and find(data['worlds'], data.get('active'))
    path = world_path(home, world) if world else Path(home)
    return path if path.exists() else Path(home)


def find(items: list[dict], item_id: str | None) -> dict | None:
    return next((item for item in items if item['id'] == item_id), None)


def found(items: list[dict], item_id: str, what: str) -> dict:
    item = find(items, item_id)
    require(item is not None, f'That {what} is no longer here.', 404)
    return item


def registry(database: Database) -> dict:
    data = load(database.root)
    require(data is not None, 'The list of worlds could not be read. Restart the Companion.', 409)
    return data


@contextmanager
def changing(database: Database):
    """The registry as it is now, to change: read, changed and written as one step while no other copy of the app
    does the same (companion/world_locks.py), so a change made in the other tab meanwhile is never lost. Nothing is
    written when the change fails."""
    with world_locks.registry_lock(database.root):
        data = registry(database)
        yield data
        save(database.root, data)


def current(database: Database, data: dict) -> dict:
    """The world this copy of the app is in. `active` in the registry is the world of the copy the user launched;
    the second copy, for their other tab, is in a world of its own."""
    return found(data['worlds'], database.world or data['active'], 'world')


# The first world ----------------------------------------------------------------------------------------

def persona_from(connection, timestamp: str) -> dict:
    """The user as the workspace already knows them: their Matchlight profile and the birthday they mentioned."""
    profile = dating.profile(connection) or {}
    life = optional(connection, 'SELECT user_birthday FROM life_settings WHERE id=1') or {}
    return {'id': identifier(), 'name': profile.get('name', ''), 'gender': profile.get('gender', ''),
            'age': profile.get('age'), 'about': profile.get('bio', ''), 'birthday': life.get('user_birthday', ''),
            'created_at': timestamp}


def city_of(connection) -> dict:
    """The city a world takes place in: its main character's, else the default one."""
    return story.city_data(connection, story.default_city(connection))


def first_registry(database: Database) -> dict:
    """Everything already here becomes the first world, with a persona made from what the app knows."""
    timestamp = database.now()
    with database.connect() as connection:
        persona = persona_from(connection, timestamp)
        city = city_of(connection)
    world = {'id': identifier(), 'name': city['name'], 'persona_id': persona['id'], 'folder': '',
             'city_id': city['id'], 'created_at': timestamp, 'used_at': timestamp}
    world['home'] = where.picked(city, world['id'])
    return {'version': 1, 'active': world['id'], 'personas': [persona], 'worlds': [world]}


def follow_first_companion(database: Database):
    """A world named for the default city before anyone lived in it takes the city of its first companion (a world
    started in Baltimore whose first companion lives in Haddon Harbor becomes "Haddon Harbor"). A name the user gave
    it stays."""
    data = load(database.root)
    world = data and find(data['worlds'], database.world or data.get('active'))
    if not world:
        return
    with database.connect() as connection:
        count = connection.execute('SELECT COUNT(*) FROM companions').fetchone()[0]
        city = city_of(connection)
        known = changes.resolve(world.get('city_id') or '', custom.all_cities(connection))
    named = known and re.fullmatch(rf"{re.escape(known['name'])}(?: \d+)?", world['name'])
    if count != 1 or not named or city['id'] == world.get('city_id'):
        return
    with changing(database) as data:
        world = found(data['worlds'], world['id'], 'world')
        others = {**data, 'worlds': [item for item in data['worlds'] if item['id'] != world['id']]}
        world |= {'name': unique_name(others, city['name']), 'city_id': city['id']}
        with database.connect(write=True) as connection:
            # A home the app picked moves with the world's city; one the user picked stays.
            if settle_home(connection, world):
                write_persona(connection, found(data['personas'], world['persona_id'], 'persona'), database.now(),
                              world['home'])


def start(database: Database):
    """At startup: the registry (made on the first run of this version) and the world the user was last in, which
    this copy of the app now holds (companion/world_locks.py). A world another running copy holds is not opened."""
    with world_locks.registry_lock(database.root):
        data = load(database.root)
        if data is None:
            data = first_registry(database)
        world = find(data['worlds'], data.get('active')) or next(item for item in data['worlds'] if not item['folder'])
        path = world_path(database.home, world)
        if not path.exists():  # A world folder removed by hand: back to the first world.
            world = next(item for item in data['worlds'] if not item['folder'])
            path = database.home
        world_locks.take(database.root, path, world['id'])
        data['active'] = database.world = world['id']
        save(database.root, data)
    if path != database.path:
        database.use(path)
    mix.load(database)
    with database.connect(write=True) as connection:
        moved = restored_home(connection, world) | settle_home(connection, world)
        write_persona(connection, found(data['personas'], world['persona_id'], 'persona'), database.now(),
                      world['home'])
    if moved:
        with changing(database) as data:
            found(data['worlds'], world['id'], 'world')['home'] = world['home']


def follower_path(home: Path, world_id: str) -> Path:
    """The database of the world a second copy of the app was started to open, read without opening anything."""
    data = load(Path(home).parent)
    world = data and find(data['worlds'], world_id)
    require(world is not None, 'That world is no longer here.', 404)
    return world_path(home, world)


def start_follower(database: Database, world_id: str):
    """At startup in a second copy of the app, for the user's other tab (companion/tabs.py): it holds the world it
    was started for, opened as a switch into it from the main tab's world would (the user's settings come along), and
    leaves `active`, the main tab's world, alone."""
    with changing(database) as data:
        world = found(data['worlds'], world_id, 'world')
        world_locks.take(database.root, database.active, world['id'])
        database.world, database.follower = world['id'], True
        world['used_at'] = stamp(database.clock.real())
    source = world_path(database.home, found(data['worlds'], data['active'], 'world'))
    if source != database.active and source.exists():
        carry_settings(database.active, source, database.now())
    mix.load(database)
    with database.connect(write=True) as connection:
        moved = settle_home(connection, world)
        write_persona(connection, found(data['personas'], world['persona_id'], 'persona'), database.now(),
                      world['home'])
    if moved:
        with changing(database) as data:
            found(data['worlds'], world['id'], 'world')['home'] = world['home']


def leave(database: Database):
    """A second copy of the app hands its world back as it stops: the world waits from now, like one the user left
    (`paused`). The main tab's world stays the one the user is in."""
    if not database.follower:
        return
    with changing(database) as data:
        world = find(data['worlds'], database.world)
        if world:
            world['left_at'] = stamp(database.clock.real())


def other_copy(database: Database, data: dict) -> dict | None:
    """The lock of the other running copy of the app on this data folder (two at most: the main tab's and the other
    tab's), or None when this copy is alone."""
    for world in data['worlds']:
        if world['id'] != database.world:
            lock = world_locks.other(world_path(database.home, world))
            if lock:
                return lock
    return None


def main_running(database: Database) -> bool:
    """Whether the copy the user launched is still running, asked by the second copy (companion/tabs.py)."""
    data = load(database.root)
    world = data and find(data['worlds'], data.get('active'))
    lock = world and world_locks.other(world_path(database.home, world))
    return bool(lock) and not lock.get('follower')


# Personas in a world ------------------------------------------------------------------------------------

def write_persona(connection, persona: dict, timestamp: str, home: dict | None = None):
    """Who the user is in this world, and where they live in it (`home`, the world's), for the prompt
    (companion/memory/context.py), Matchlight and Where you are (companion/life/where.py)."""
    home = home or {}
    before = optional(connection, 'SELECT home_city_id FROM persona WHERE id=1')
    age = age_here(connection, persona.get('age'))
    dating.follow_home(connection, before['home_city_id'] if before else '', home.get('city_id', ''))
    connection.execute('INSERT OR REPLACE INTO persona (id, persona_id, name, gender, age, about, updated_at, '
                       'townsfolk_key, town_seed, pets, home_city_id, home_neighbourhood, kind, lifespan, looks, '
                       'picture, diet, avoids) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (persona['id'], persona['name'], persona['gender'], age, persona['about'],
                        timestamp, persona.get('townsfolk_key', ''), persona.get('town_seed', ''),
                        json.dumps(persona.get('pets') or []), home.get('city_id', ''), home.get('neighbourhood', ''),
                        persona.get('kind') or '', persona.get('lifespan'), persona.get('looks') or '',
                        persona.get('picture') or '', persona.get('diet') or '',
                        '' if persona.get('avoids') is None else json.dumps(persona['avoids'])))
    connection.execute('UPDATE life_settings SET user_birthday=? WHERE id=1', (persona.get('birthday') or '',))


def age_here(connection, age: int | None) -> int | None:
    """The persona's age in this world: younger by the years a Back when world goes back (companion/back_when.py),
    never under 18."""
    row = optional(connection, 'SELECT persona_years FROM back_when WHERE id=1')
    return max(age - row['persona_years'], ages.ADULT) if row and age else age


def world_city(connection, world: dict, cities: dict[str, dict]) -> dict:
    """The city the world is in: the one it was made in, else (a city since deleted) its companion's."""
    return cities.get(world.get('city_id') or '') or city_of(connection)


def restored_home(connection, world: dict) -> bool:
    """A world restored from a backup (or brought from another install) remembers where the user lived in it; a home
    the app picked in this registry gives way to it. True when the home changed."""
    row = optional(connection, 'SELECT home_city_id, home_neighbourhood FROM persona WHERE id=1')
    home = world.get('home') or {}
    if not row or not row['home_city_id'] or home.get('set_by') == where.YOURS or \
            (row['home_city_id'], row['home_neighbourhood']) == (home.get('city_id'), home.get('neighbourhood')):
        return False
    world['home'] = {'city_id': row['home_city_id'], 'neighbourhood': row['home_neighbourhood'], 'set_by': where.YOURS}
    return True


def settle_home(connection, world: dict) -> bool:
    """The world's home for its persona, picked when it has none (companion/life/where.py). True when it changed."""
    cities = where.known_cities(connection)
    return where.settle(world, world_city(connection, world, cities), cities)


def birthday_said(database: Database) -> str:
    """A birthday the user mentioned in chat was saved in the world; the persona keeps it when they leave
    (`arrive`)."""
    with database.connect() as connection:
        life = optional(connection, 'SELECT user_birthday FROM life_settings WHERE id=1')
    return life['user_birthday'] if life and life['user_birthday'] else ''


# Views ----------------------------------------------------------------------------------------------------

def read_only(path: Path, query: str) -> list[tuple]:
    """Rows from a world's database, read without opening it for writing; none when it can't be read."""
    if not path.exists():
        return []
    try:
        connection = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()
    except sqlite3.DatabaseError:
        return []


def companions_in(path: Path) -> list[str]:
    """The names of a world's companions, main character first."""
    return [row[0] for row in read_only(path, 'SELECT v.name FROM companions c JOIN character_versions v ON '
                                              'v.id=c.active_version_id ORDER BY c.slot IS NULL, c.stepped_back_at DESC')]


def watching_in(path: Path) -> bool:
    """Whether the user is just watching that world (companion/observer.py)."""
    return bool(read_only(path, 'SELECT watching FROM observer WHERE id=1 AND watching=1'))


def back_when_in(path: Path) -> dict | None:
    """A Back when world's year and who it was made for (companion/back_when.py); None for any other world."""
    rows = read_only(path, 'SELECT year, name, companion_id FROM back_when WHERE id=1')
    return {'year': rows[0][0], 'name': rows[0][1], 'companion_id': rows[0][2]} if rows else None


def held_in(path: Path) -> str | None:
    """When the user paused that world in Settings > Pause (companion/workspace.py), in real time; None when they
    didn't. A world in a past year stamps its pause in its own year, so its offset is added back."""
    rows = read_only(path, 'SELECT paused_at FROM workspace_settings WHERE id=1 AND paused_at IS NOT NULL')
    if not rows:
        return None
    year = world_year.stored(path)
    return stamp(parse(rows[0][0]) + timedelta(days=year['offset_days'])) if year else rows[0][0]


def paused(world: dict, active: bool, path: Path) -> dict:
    """Whether the user paused a world (Settings > Pause, or its ⋯ on the Worlds page), and since when. A paused
    world skips that time, even while they are in it. Leaving a world is not a pause: the app has one database open,
    so a world they left fills in highlights of its time away when they go back (companion/life/simulation.py). `away_since`
    is when they left (worlds from before 1.2.2 never said); `catches_up` is whether going back fills that time in
    (Settings > Life, catch up on return)."""
    held = held_in(path)
    away = None if active else world.get('left_at')
    if held:
        return {'paused': True, 'paused_since': held, 'paused_in_settings': True, 'away_since': away,
                'catches_up': False}
    # Nobody to catch up on in a world without companions yet.
    catches_up = not active and bool(read_only(path, 'SELECT 1 FROM life_settings, companions WHERE life_settings.id=1 '
                                                     'AND catch_up_on_return=1 LIMIT 1'))
    return {'paused': False, 'paused_since': None, 'paused_in_settings': False, 'away_since': away,
            'catches_up': catches_up}


def set_paused(database: Database, world_id: str, on: bool) -> dict:
    """Pause or resume any world from the Worlds page, the one the user is in or one they left. A world they left is
    written in place, in its own time (a world in a past year runs its clock behind)."""
    data = registry(database)
    world = found(data['worlds'], world_id, 'world')
    change = workspace.hold if on else workspace.release
    if world['id'] == current(database, data)['id']:
        with database.connect(write=True) as connection:
            change(connection, database.now())
        return view(database)
    path = world_path(database.home, world)
    require(path.exists(), "That world's folder is missing from the data folder.", 404)
    year = world_year.stored(path)
    moment = database.clock.real() - timedelta(days=year['offset_days'] if year else 0)
    connection = sqlite3.connect(path, timeout=15, isolation_level=None)
    try:
        connection.execute('BEGIN IMMEDIATE')
        change(connection, stamp(moment))
        connection.execute('COMMIT')
    except BaseException:
        if connection.in_transaction:
            connection.execute('ROLLBACK')
        raise
    finally:
        connection.close()
    return view(database)


def tabs_view(database: Database, data: dict) -> dict:
    """The user's two tabs (companion/tabs.py): whether this page is the other tab's, and where the other running
    copy of the app serves its pages (the main tab's, seen from the other tab), None when this copy is alone."""
    lock = other_copy(database, data)
    return {'other': database.follower, 'address': world_locks.address(lock) if lock else None}


def world_view(database: Database, data: dict, world: dict, cities: dict[str, dict] | None = None) -> dict:
    if cities is None:
        with database.connect() as connection:
            cities = where.known_cities(connection)
    path, here = world_path(database.home, world), world['id'] == current(database, data)['id']
    shown = {**world, 'active': here, 'first': not world['folder'], 'companions': companions_in(path),
             'watching': watching_in(path), 'year': world_year.year_in(path, database.clock.real()),
             'back_when': back_when_in(path), 'home': where.view(world.get('home'), cities),
             'elsewhere': None, **paused(world, here, path)}
    lock = None if here else world_locks.other(path)
    if lock:
        # Open in the user's other tab (companion/world_locks.py): it is running there, not waiting to catch up.
        shown |= {'elsewhere': {'address': world_locks.address(lock)}, 'away_since': None, 'catches_up': False}
    return shown


def view(database: Database) -> dict:
    data = registry(database)
    active = current(database, data)
    with database.connect() as connection:
        cities = where.known_cities(connection)
        here = city_of(connection)
        said = your_food.told(connection, None, database.clock.now())
    personas = [{**persona, 'active': persona['id'] == active['persona_id'], 'kind_shown': kind_shown(persona, here),
                 'food_shown': food_shown(persona, said if persona['id'] == active['persona_id'] else []),
                 'worlds': [world_view(database, data, world, cities) for world in
                            sorted(data['worlds'], key=lambda item: item['used_at'], reverse=True)
                            if world['persona_id'] == persona['id']]}
                for persona in data['personas']]
    return {'active_world_id': active['id'], 'active_persona_id': active['persona_id'],
            'tabs': tabs_view(database, data), 'world': world_view(database, data, active, cities),
            'persona': find(personas, active['persona_id']), 'personas': personas, 'genders': list(GENDERS)}


# Switching ------------------------------------------------------------------------------------------------

REPLY_UNDERWAY = 'A reply is still being written. Switch when it has finished.'


def busy(state) -> str | None:
    """Why the app cannot leave its world right now, if it cannot."""
    if state.conversation.running or state.groups.rounds:
        return REPLY_UNDERWAY
    if getattr(state.training, 'active', False):
        return 'A LoRA is training in this world. Switch when it has finished.'
    with state.database.connect() as connection:
        if optional(connection, 'SELECT id FROM debug_time WHERE id=1'):
            return 'Debug time is on in this world. Return to real time in Settings > Data first.'
    return None


def carry_settings(target: Path, source: Path, timestamp: str):
    """What follows the user, from the world they leave into `target`; its revisions keep moving forward."""
    connection = sqlite3.connect(target, isolation_level=None)
    try:
        before = connection.execute(f"SELECT {', '.join(REVISIONS)} FROM workspace_settings WHERE id=1").fetchone()
    finally:
        connection.close()
    # Each world keeps its own pause: pausing one never pauses the next (tester, 1.3.0).
    restore.copy_settings(target, source, SHARED, timestamp, own_pause=True)
    connection = sqlite3.connect(target, isolation_level=None)
    try:
        # Lore of a city deleted in another world goes with it (companion/lore.py).
        lore.drop_orphaned(connection)
        # Their own words: the user's rules for every world (companion/memory/own_words.py).
        own_words.carry(connection, Path(source).resolve())
        assignments = ', '.join(f'{column}=MAX({column}, ?) + 1' for column in REVISIONS)
        connection.execute(f'UPDATE workspace_settings SET {assignments} WHERE id=1', tuple(before or (0, 0)))
        # Memories still waiting from the world's last visit were queued under its own settings; they stay due, and
        # forming one still checks automatic memory is on (companion/memory/formation.py).
        if before:
            connection.execute("UPDATE memory_jobs SET permission_revision=(SELECT permission_revision FROM "
                               "workspace_settings WHERE id=1) WHERE status='queued' AND permission_revision=?",
                               (before[0],))
    finally:
        connection.close()


def recover(state):
    """Work the world left half done when it was last open, as a start does (companion/main.py lifespan)."""
    from companion import conversation, groups
    from companion.images import jobs as image_jobs
    conversation.recover(state.database)
    groups.recover(state.database)
    image_jobs.recover(state.database)
    state.memory.kick()
    state.images.wake()


def arrive(database: Database, data: dict, world: dict, left_id: str | None, birthday: str):
    """The registry and the world as this copy arrives in `world` from the one it left."""
    # The registry orders worlds by real time: a world in a past year would otherwise sort as used long ago. The world
    # they leave catches up from now when they go back (`paused`).
    now = stamp(database.clock.real())
    left = find(data['worlds'], left_id)
    if left:
        left['left_at'] = now
        persona = find(data['personas'], left['persona_id'])
        if persona and birthday:
            persona['birthday'] = birthday
    world['used_at'] = now
    # `active` is the world of the copy the user launched: their other tab moving on leaves it where it is.
    if not database.follower and data['active'] == left_id:
        data['active'] = world['id']
    database.world = world['id']
    with database.connect(write=True) as connection:
        settle_home(connection, world)
        write_persona(connection, found(data['personas'], world['persona_id'], 'persona'), database.now(),
                      world['home'])


def switch(state, world_id: str) -> dict:
    database = state.database
    data = registry(database)
    world = found(data['worlds'], world_id, 'world')
    if world['id'] == current(database, data)['id']:
        return view(database)
    reason = busy(state)
    require(reason is None, reason or '', 409)
    target = world_path(database.home, world)
    require(target.exists(), "That world's folder is missing from the data folder.", 404)
    previous, left_id, birthday = database.path, database.world, birthday_said(database)
    # This copy holds the world it goes to before it opens it: a world open in the other tab stays there, and
    # the page is told where (409 `world_held`, companion/world_locks.py).
    world_locks.take(database.root, target, world['id'])
    try:
        restore.settle(previous)
        database.use(target)
    except BaseException:
        world_locks.release(target)
        raise
    mix.load(database)
    carry_settings(target, previous, database.now())
    with changing(database) as data:
        arrive(database, data, found(data['worlds'], world_id, 'world'), left_id, birthday)
    world_locks.release(previous)
    recover(state)
    return view(database)


def switch_persona(state, persona_id: str) -> dict:
    """A persona's world is the one they were last in."""
    data = registry(state.database)
    found(data['personas'], persona_id, 'persona')
    theirs = [world for world in data['worlds'] if world['persona_id'] == persona_id]
    require(bool(theirs), 'That persona has no world yet.', 409)
    return switch(state, max(theirs, key=lambda item: item['used_at'])['id'])


# New worlds -----------------------------------------------------------------------------------------------

def starter_sheet(data: dict, seed: str) -> dict | None:
    """A grown-up townsperson to be the new world's first companion, the same one for the same world. Never one of a
    pack's own named characters: they belong to the setting's author."""
    people = [sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'])
              if STARTER_AGES[0] <= sheet['age'] <= STARTER_AGES[1] and not sheet.get('notable')]
    return min(people, key=lambda sheet: generators.unit(sheet['key'], 'starter', seed), default=None)


def starter(connection, data: dict, seed: str, timestamp: str, today: date, persona: dict | None = None):
    """Their profile from their town sheet, no model involved (companion/cast.py): a friend the user knows from
    around town, or, when the user became a townsperson, someone from that person's own circle. The user can change
    them, find someone on Matchlight or make their own afterwards."""
    you = (persona or {}).get('townsfolk_key')
    sheet = circle_sheet(data, you, seed) if you else starter_sheet(data, seed)
    if sheet is None:
        return
    met = {'match': None, 'meetings': [], 'focus': None, 'in_story': None}
    definition = cast.profile(data, sheet, met, today) | {'starting_closeness': 2}
    if you:
        definition |= {'starting_closeness': 3,
                       'history_together': known_from(data, sheet, you, persona['name']) or definition['history_together']}
    made = characters.create_in(connection, timestamp, CharacterDefinition.model_validate(definition),
                                'The first companion of a new world.')
    connection.execute('UPDATE companions SET townsfolk_key=?, town_seed=? WHERE id=?',
                       (sheet['key'], data.get('town', ''), made['id']))


def build(database: Database, path: Path, persona: dict, city_id: str, seed: str, town: str | None = None,
          town_mix: dict | None = None, home: dict | None = None, watch: bool = False, year: int | None = None):
    """A new world's database: the user's settings and the persona; when the user became one of a town's people
    (`town`), also a starter companion from that person's circle. Its townsfolk mix (companion/world/mix.py) is
    `town_mix`, else the one of the world it was made from. `year` starts it in a past year (companion/world_year.py)."""
    restore.settle(database.path)
    if town_mix is None:
        with database.connect() as connection:
            town_mix = mix.read(connection)
    try:
        made = Database(path, AppClock(database.clock.base), year)
        fill(made, database.path, persona, city_id, seed, town, town_mix, home, watch)
    finally:
        # Opening it pointed the app-wide clocks at the new world; the user is still in this one.
        database.follow()


def fill(made: Database, source: Path, persona: dict, city_id: str, seed: str, town: str | None, town_mix: dict,
         home: dict | None, watch: bool):
    path = made.path
    carry_settings(path, source, made.now())
    with made.connect(write=True) as connection, mix.using(town_mix):
        if town_mix != mix.DEFAULTS:
            mix.write(connection, town_mix, made.now())
        write_persona(connection, persona, made.now(), home)
        observer.watch(connection, watch, made.now())  # "Watch a city": the new world starts just watching.
        data = dating.city_for(connection, city_id, seed[:16] if town is None else town)
        if town is not None:
            today = made.clock.now().astimezone(zone(data['timezone'])).date()
            starter(connection, data, seed, made.now(), today, persona)
    lore.carry_city_lore(path, source, data)
    library.carry_city_books(path, source, data)


def somewhere_new(connection, here: str, seed: str, now=None) -> str:
    """A featured city other than `here`, the same one for the same world; `here` when nothing else is featured. It
    leans toward cities within NEAR_HOURS of the user's clock, so the companion found there is awake on the user's
    evenings more often (companion/life/their_hours.py), without ruling the far ones out."""
    from companion.life import their_hours
    others = [city for city in catalog.featured(custom.all_cities(connection))['cities'] if city['id'] != here]
    mine = their_hours.user_zone(connection) if their_hours.known(connection) else None

    def weight(city: dict) -> float:
        if mine is None or not now or not city.get('timezone'):
            return 1.0
        return NEAR_WEIGHT if abs(their_hours.gap(city['timezone'], mine, now)) <= NEAR_HOURS * 60 else 1.0
    # A weighted draw with one roll per city: the highest roll ** (1 / weight) wins.
    picked = max(others, key=lambda city: generators.unit(city['id'], 'somewhere-new', seed) ** (1 / weight(city)),
                 default=None)
    return picked['id'] if picked else here


# "Somewhere new" leans this many times toward a featured city within NEAR_HOURS of the user's clock.
NEAR_HOURS = 4
NEAR_WEIGHT = 4.0


def unique_name(data: dict, wanted: str) -> str:
    taken = {world['name'] for world in data['worlds']}
    if wanted not in taken:
        return wanted
    return next(f'{wanted} {number}' for number in range(2, 1000) if f'{wanted} {number}' not in taken)


def create_world(database: Database, persona_id: str | None = None, name: str | None = None,
                 city_id: str | None = None, town: str | None = None, town_mix: dict | None = None,
                 watch: bool = False, year: int | None = None) -> dict:
    """A new world for a persona (the active one by default), in the current city unless another is named. `town`
    reuses a town's people instead of seeding new ones (Become a townsperson). `SOMEWHERE_NEW` lets the app pick.
    `town_mix` is its townsfolk mix (Settings > Data), else the current world's. `watch` starts it just watching
    (Watch a city, companion/observer.py). `year` starts it in a past year (Back when, companion/world_year.py)."""
    if year is not None:
        world_year.check(year, database.clock.real().date())
    data = registry(database)
    persona = found(data['personas'], persona_id or current(database, data)['persona_id'], 'persona')
    world_id = identifier()
    with database.connect() as connection:
        if city_id == SOMEWHERE_NEW:
            city_id = somewhere_new(connection, city_of(connection)['id'], world_id, database.clock.now())
        city = story.city_data(connection, city_id) if city_id else city_of(connection)
    folder = f'{FOLDER}/{world_id}'
    path = database.root / folder / DATABASE
    home = where.picked(city, world_id)
    try:
        build(database, path, persona, city['id'], world_id, town, town_mix, home, watch, year)
        timestamp = database.now()
        with changing(database) as data:
            world = {'id': world_id, 'name': (name or '').strip()[:80] or unique_name(data, city['name']),
                     'persona_id': persona['id'], 'folder': folder, 'city_id': city['id'], 'home': home,
                     'created_at': timestamp, 'used_at': timestamp}
            data['worlds'].append(world)
    except BaseException:
        shutil.rmtree(path.parent, ignore_errors=True)
        raise
    return world_view(database, data, world)


# Becoming a townsperson (Feature Hit List #43) -------------------------------------------------------------
# The user picks someone they or their companion met around town and starts a new life as them: a new world in the
# same city with the same town's people, where that person is the user's persona. They never play two people in
# one world, nothing carries over from the world they left (it waits as it was), and their persona text starts
# from the person's town sheet, drafted by rules (companion/cast.py), for them to change like any persona.

PRONOUN_GENDERS = {'she': 'woman', 'he': 'man', 'they': 'nonbinary'}


def gender_of(sheet: dict) -> str:
    """A townsperson's pronouns ("she/her") as a persona gender."""
    return PRONOUN_GENDERS.get(str(sheet.get('pronouns') or '').split('/')[0].strip().casefold(), '')


def circle_sheet(data: dict, you: str, seed: str) -> dict | None:
    """Someone from the person's own circle at their usual place: a coworker, or a regular they see there."""
    sheet = townsfolk.find(data, you)
    if sheet is None:
        return starter_sheet(data, seed)
    around = [other for other in townsfolk.at_place(data, sheet['place']['id'])
              if other['key'] != you and other['age'] >= STARTER_AGES[0]]
    grown = [other for other in around if other['age'] <= STARTER_AGES[1]] or around
    pick = min(grown, key=lambda other: generators.unit(other['key'], 'starter', seed), default=None)
    return pick or next((other for other in [starter_sheet(data, seed)] if other and other['key'] != you), None)


def known_from(data: dict, sheet: dict, you: str, name: str) -> str:
    """How the starter companion knows the user, from where the two of them are in town."""
    person = townsfolk.find(data, you)
    if person is None:
        return ''
    first = name.split()[0] if name.split() else name
    place = person['place']['name']
    together = 'they work together' if person['staff'] and sheet['staff'] else \
        'the user works' if person['staff'] else 'they are both regulars'
    return f'Knows the user, {first}, from {place}, where {together}.'


def sheet_text(definition: dict) -> str:
    """The persona's starting text from the person's drafted profile, without how a companion met them."""
    parts = (definition['identity'], definition['personality'], definition['background'], f"Usually: {definition['routine']}",
             definition.get('seen_as') and f"Comes across as: {definition['seen_as']}")
    return '\n'.join(part for part in parts if part)


def persona_for(data: dict, sheet: dict, today: date, timestamp: str) -> dict:
    met = {'match': None, 'meetings': [], 'focus': None, 'in_story': None}
    definition = cast.profile(data, sheet, met, today)
    return {'id': identifier(), 'name': sheet['full'], 'gender': gender_of(sheet),
            'age': sheet['age'], 'about': sheet_text(definition)[:2000], 'birthday': '', 'created_at': timestamp,
            'townsfolk_key': sheet['key'], 'town_seed': data.get('town', ''),
            # Their kind comes with them: an elven townsperson is an elf of their real age (companion/cast.py).
            'kind': definition.get('kind') or '', 'lifespan': None}


def become(state, key: str) -> dict:
    """Start a new life as a townsperson the user or their companion has met, and switch to it."""
    database = state.database
    now = database.clock.now()
    with database.connect() as connection:
        already = optional(connection, 'SELECT id FROM companions WHERE townsfolk_key=?', (key,))
        name = already and characters.by_id(connection, already['id'])['version']['name']
        require(not name, f"{name} is already one of your companions, so you can't become them.", 409)
        # Someone the user is just watching (companion/observer.py) can be stepped into without having been met.
        place_data, sheet = narrator.watched_person(connection, key) or \
            cast.townsperson(connection, characters.require_current(connection), key, now)[:2]
        cast.still_here(place_data, sheet, now, "you can't become them")
        today = now.astimezone(zone(place_data['timezone'])).date()
        sheet = {**sheet, 'age': ages.town_age(connection, sheet, today)}  # Birthdays since the town began count.
    town = place_data.get('town', '')
    persona = persona_for(place_data, sheet, today, database.now())
    add_persona(database, persona)
    try:
        world = create_world(database, persona['id'], sheet['full'], place_data['id'], town)
    except BaseException:
        drop_persona(database, persona['id'])
        raise
    return switch(state, world['id'])


def add_persona(database: Database, persona: dict):
    with changing(database) as data:
        data['personas'].append(persona)


def drop_persona(database: Database, persona_id: str):
    with changing(database) as data:
        data['personas'] = [item for item in data['personas'] if item['id'] != persona_id]


# Personas -------------------------------------------------------------------------------------------------

def food_shown(persona: dict, said: list[str]) -> dict:
    """The Persona page's What you eat (companion/life/your_food.py): the app's own reading of their words, there and
    in the world they are in, and what the pickers offer."""
    return {'found': your_food.read(persona.get('about') or '', said), 'diets': list(kitchen.DIETS),
            'avoid_choices': list(kitchen.AVOIDS)}


def kind_shown(persona: dict, data: dict | None) -> dict:
    """The Persona page's Kind and How long they live (companion/world/lifespans.py): what applies, the app's pick from
    their words, and what the pickers offer where they are."""
    found = lifespans.from_words(persona.get('about') or '', data)
    shown = lifespans.described(lifespans.persona_kind(persona, data), persona.get('lifespan'), persona.get('age'), data)
    return shown | {'found': found, 'found_label': lifespans.kinds(data)[found]['label'],
                    'picked': persona.get('kind') or '', **lifespans.choices(data)}


def check_kind(database: Database, persona: dict):
    """A kind picked must be one listed where they are; an age past 120 is only for a long-lived kind, picked or read
    from their words."""
    with database.connect() as connection:
        data = city_of(connection)
    require(not persona.get('kind') or persona['kind'] in lifespans.kinds(data), 'Pick one of the kinds listed.', 422)
    require((persona.get('age') or 0) <= PERSONA_AGES[0] or lifespans.long_lived(lifespans.persona_lifespan(persona, data)),
            f'An age past {PERSONA_AGES[0]} is only for a long-lived kind: pick one under Kind.', 422)


def create_persona(database: Database, body) -> dict:
    """A new persona with a world of their own. Who the user is stays theirs to say (Vanta, 2026-10-09): the name
    they typed, and nothing the app makes up; what they leave blank stays blank. Where they live is theirs to pick
    too (the form starts on somewhere new, picked for them); everyone in it is decided for them."""
    name = (body.name or '').strip()
    require(bool(name), 'Give the new persona a name.', 422)
    persona = {'id': identifier(), 'name': name, 'gender': body.gender or '', 'age': body.age,
               'about': (body.about or '').strip(), 'looks': (body.looks or '').strip(), 'birthday': body.birthday or '',
               'created_at': database.now(),
               'pets': pets.persona_entries([], [pet.model_dump() for pet in body.pets or []],
                                            database.clock.now().date()),
               'kind': body.kind or '', 'lifespan': body.lifespan, 'diet': body.diet or '', 'avoids': body.avoids}
    check_kind(database, persona)
    return with_world(database, persona, getattr(body, 'city_id', None))


def with_world(database: Database, persona: dict, city_id: str | None) -> dict:
    """A persona joins the list with a new world of their own in `city_id`; neither stays if the world fails."""
    add_persona(database, persona)
    try:
        world = create_world(database, persona['id'], city_id=city_id)
    except BaseException:
        drop_persona(database, persona['id'])
        raise
    return {**persona, 'worlds': [world]}


# What a copy of a persona takes from them: who they are, never what belongs to their worlds (where they live there,
# or the townsperson they became in one).
COPIED = ('name', 'gender', 'age', 'about', 'looks', 'picture', 'birthday', 'pets', 'kind', 'lifespan', 'diet',
          'avoids')


def copy_persona(database: Database, persona_id: str, city_id: str | None) -> dict:
    """A separate persona made from this one, with a world of their own where everyone is new, so the user need not
    type them again. Changing either one later leaves the other as it was; the app picks their home as in any new
    world."""
    persona = found(registry(database)['personas'], persona_id, 'persona')
    copy = json.loads(json.dumps({key: persona.get(key) for key in COPIED}))
    return with_world(database, {**copy, 'id': identifier(), 'created_at': database.now()}, city_id)


def update_persona(database: Database, persona_id: str, body) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if 'name' in changes:
        changes['name'] = (changes['name'] or '').strip()
    with changing(database) as data:
        persona = found(data['personas'], persona_id, 'persona')
        if 'pets' in changes:
            changes['pets'] = pets.persona_entries(persona.get('pets') or [], changes['pets'] or [],
                                                   database.clock.now().date())
        persona.update({key: '' if value is None and key not in ('age', 'lifespan', 'avoids') else value
                        for key, value in changes.items()})
        check_kind(database, persona)
        active = current(database, data)
    if active['persona_id'] == persona_id:
        with database.connect(write=True) as connection:
            write_persona(connection, persona, database.now(), active.get('home'))
    return view(database)


def fill_persona(database: Database, profile: dict):
    """What the user tells Matchlight about themselves also fills what is still blank in You here, so nothing is asked
    twice. What they wrote there stays, and a world in a past year keeps its younger age to itself."""
    with database.connect() as connection:
        past = optional(connection, 'SELECT persona_years FROM back_when WHERE id=1')
    said = {'name': profile['name'].strip(), 'gender': profile['gender'], 'about': profile['bio'].strip(),
            'age': None if past and past['persona_years'] else profile['age']}
    data = registry(database)
    persona = found(data['personas'], current(database, data)['persona_id'], 'persona')
    blank = {key: value for key, value in said.items() if value and not persona.get(key)}
    if blank:
        update_persona(database, persona['id'], PersonaInput(**blank))


def update_world(database: Database, world_id: str, body) -> dict:
    """Rename a world, or give it to another persona."""
    with changing(database) as data:
        world = found(data['worlds'], world_id, 'world')
        if body.name is not None:
            require(body.name.strip(), 'Give the world a name.', 422)
            world['name'] = body.name.strip()[:80]
        if body.persona_id is not None:
            persona = found(data['personas'], body.persona_id, 'persona')
            world['persona_id'] = persona['id']
            if world['id'] == current(database, data)['id']:
                with database.connect(write=True) as connection:
                    write_persona(connection, persona, database.now(), world.get('home'))
    return view(database)


def home_choices(database: Database, world_id: str, city_id: str | None = None) -> dict:
    """Where the persona can live in a world (companion/life/where.py): its home, the cities they can pick and the
    neighbourhoods of `city_id` (else of their home's city)."""
    data = registry(database)
    world = found(data['worlds'], world_id, 'world')
    with database.connect() as connection:
        cities = where.known_cities(connection)
        here = world_city(connection, world, cities)
    listed = where.choices(here, cities)
    shown = cities.get(city_id or (world.get('home') or {}).get('city_id') or '') or here
    return {'home': where.view(world.get('home'), cities),
            'cities': [{'id': city['id'], 'name': city['name'], 'region': city.get('region', ''),
                        'country': city.get('country', ''), 'category': catalog.category(city)} for city in listed],
            'city_id': shown['id'],
            'neighbourhoods': [{'id': hood['id'], 'name': hood['name']}
                               for hood in sorted(shown.get('neighborhoods') or [], key=lambda hood: hood['name'])]}


def change_home(database: Database, world_id: str, body) -> dict:
    """The user moves: a city they can live in from this world and a neighbourhood there (blank lets the app pick)."""
    with changing(database) as data, database.connect(write=True) as connection:
        world = found(data['worlds'], world_id, 'world')
        cities = where.known_cities(connection)
        city = cities.get(body.city_id)
        require(city is not None, 'That city is no longer here.', 404)
        where.change(world, world_city(connection, world, cities), city, body.neighbourhood or '')
        if world['id'] == current(database, data)['id']:
            write_persona(connection, found(data['personas'], world['persona_id'], 'persona'), database.now(),
                          world['home'])
            from companion.life import long_distance
            long_distance.settle_all(connection, database.clock.now())  # Visits planned for the old home.
    return view(database)


def set_aside(database: Database, world: dict) -> str:
    """A verified backup of a world about to be deleted, in the data folder's backups/deleted-worlds; it is not
    listed in Settings > Backups, where restoring it would replace the world the user is in."""
    created_at = database.now()
    name = f"before-delete-world-{created_at[:19].replace(':', '').replace('-', '')}-{world['id'][:6]}.zip"
    path = world_path(database.home, world)
    backup.archive(path, database.root / 'backups' / 'deleted-worlds' / name, created_at, include_datasets=True)
    return name


def delete_world(database: Database, world_id: str) -> dict:
    """A world goes with everything in it, after a backup. Not the one the user is in, nor the first world, whose
    folder holds all the others (Start over empties it instead)."""
    world = deletable(database, registry(database), world_id)
    if world_path(database.home, world).exists():
        set_aside(database, world)
    # The backup can take a while, so the world is checked again as it goes: no window opened it meanwhile.
    with changing(database) as data:
        world = deletable(database, data, world_id)
        shutil.rmtree(database.root / world['folder'], ignore_errors=True)
        data['worlds'].remove(world)
    return view(database)


def deletable(database: Database, data: dict, world_id: str) -> dict:
    """The world, when it may go: not the one this copy is in, not the first, and not open in the other tab."""
    world = found(data['worlds'], world_id, 'world')
    require(world['id'] != current(database, data)['id'], 'Switch to another world before deleting this one.', 409)
    require(bool(world['folder']), 'The first world holds the others, so it stays. Settings > Start over can empty '
            'it instead.', 409)
    lock = world_locks.other(world_path(database.home, world))
    if lock:
        raise world_locks.held_error(lock, 'That world is open in your other tab. Leave it there before deleting it.')
    return world


def delete_persona(database: Database, persona_id: str) -> dict:
    data = registry(database)
    persona = found(data['personas'], persona_id, 'persona')
    theirs = [world for world in data['worlds'] if world['persona_id'] == persona_id]
    require(all(world['id'] != current(database, data)['id'] for world in theirs),
            'Switch to another persona before deleting this one.', 409)
    require(all(world['folder'] for world in theirs), 'This persona lives in the first world, so they stay. '
            'Give that world to another persona first.', 409)
    for world in theirs:  # None of their worlds goes when one is open in the other tab.
        deletable(database, data, world['id'])
    for world in theirs:
        delete_world(database, world['id'])
    drop_persona(database, persona['id'])
    return view(database)
