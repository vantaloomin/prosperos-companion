"""The shortcuts in tests/quick_worlds.py give tests the world the app itself would make."""
import sqlite3

import quick_worlds

from companion import database


def dump(path):
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump()), connection.execute('PRAGMA journal_mode').fetchone()[0]
    finally:
        connection.close()


def test_a_copied_world_is_the_one_the_app_makes(tmp_path, clock, monkeypatch):
    copied = tmp_path / 'copied.sqlite3'
    database.Database(copied, clock=clock)
    monkeypatch.setattr(database, 'upgrade_needed', quick_worlds.REAL.upgrade_needed)
    monkeypatch.setattr(database, 'initialize', quick_worlds.REAL.initialize)
    made = tmp_path / 'made.sqlite3'
    database.Database(made, clock=clock)
    assert dump(copied) == dump(made)


def test_a_test_gets_the_same_ids_every_run():
    first, again, other = (quick_worlds.ids(name) for name in ('one', 'one', 'two'))
    drawn = [first() for _ in range(50)]
    assert drawn == [again() for _ in range(50)] and len(set(drawn)) == 50
    assert other() not in drawn
