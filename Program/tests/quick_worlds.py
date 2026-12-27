"""Makes the thousands of small worlds the tests open cheap to make, and the same on every run.

Three things, all in place for every test (tests/conftest.py):

- A new world's database is copied from one made by the app itself once per test process, in place of building about 150
  tables again (0.7 seconds, most of an ordinary test). Only a brand-new world is copied: opening, upgrading or
  restoring an existing one runs the app's own code. tests/test_quick_worlds.py checks the copy against the real thing.
- The app's connections do not wait for the disk to confirm each save (`PRAGMA synchronous=OFF`). That only matters if
  the machine loses power, and the wait is what made some Windows runs three times slower than others.
- Ids come from the test's own name in place of chance. Nearly everything the app draws (names, schedules, tastes) is
  seeded by an id, so with random ids a test met a different world each run and now and then failed for no reason.
  COMPANION_TEST_SEED=anything gives every test another world, to look for tests that only pass with this one.
"""
import os
import random
import shutil
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from companion import database

SEED = os.environ.get('COMPANION_TEST_SEED', '')
# What a world made without the shortcuts goes through (tests/test_quick_worlds.py compares against it).
REAL = SimpleNamespace(upgrade_needed=database.upgrade_needed, initialize=database.initialize)
# The one timestamp a new world's settings rows hold; a copy gets its own.
STAMPED = ('workspace_settings', 'life_settings', 'image_settings', 'context_settings', 'lora_settings',
           'notification_settings', 'phone_settings', 'builtin_recall', 'voice_settings')
_template: dict = {}
_copied: set[str] = set()


def template(folder: Path) -> Path | None:
    """An empty world as this version of the app makes it; None when a test has changed the schema."""
    digest = database.schema_digest()
    if not _template:
        path = folder / 'template.sqlite3'
        connection = sqlite3.connect(path, isolation_level=None)
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA journal_mode=WAL')
        connection.execute('PRAGMA synchronous=OFF')
        connection.execute('BEGIN IMMEDIATE')
        REAL.initialize(connection, '2026-01-01T00:00:00.000000+00:00')
        connection.commit()
        connection.close()
        _template.update(path=path, digest=digest)
    return _template['path'] if _template['digest'] == digest else None


def install(folder: Path):
    """Database.open asks `upgrade_needed` just before it creates the file, and `initialize` just after."""
    def upgrade_needed(path: Path) -> bool:
        if not path.exists() and (source := template(folder)):
            shutil.copyfile(source, path)
            _copied.add(str(path.resolve()))
            return False
        return REAL.upgrade_needed(path)

    def initialize(connection, timestamp: str):
        file = connection.execute('PRAGMA database_list').fetchone()[2]
        name = str(Path(file).resolve()) if file else ''
        if name not in _copied:
            return REAL.initialize(connection, timestamp)
        _copied.discard(name)
        for table in STAMPED:
            connection.execute(f'UPDATE {table} SET updated_at=?', (timestamp,))

    def connect(path, **options):
        connection = sqlite3.connect(path, **options)
        if not options.get('uri'):
            connection.execute('PRAGMA synchronous=OFF')
        return connection

    database.upgrade_needed, database.initialize = upgrade_needed, initialize
    database.sqlite3 = SimpleNamespace(**{**vars(sqlite3), 'connect': connect})


def ids(name: str):
    """A stand-in for uuid4 that gives the test called `name` the same ids every run."""
    draw = random.Random(f'{SEED}{name}')
    return lambda: UUID(int=draw.getrandbits(128), version=4)
