"""World locks (companion/world_locks.py): one running copy of the app per world, and one list of worlds for all."""
import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from test_launch import health_server

from companion import launch, main, world_locks, worlds
from companion.errors import DomainError
from companion.identity import APP_ID, DATABASE_ENV
from companion.main import create_app
from companion.providers.vault import MemoryVault

SOMEONE = 'another-copy'


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def held(path: Path) -> dict | None:
    return world_locks.read_json(world_locks.held_file(path))


@pytest.fixture(scope='module')
def running():
    """A process that stays up for these tests, standing in for another running copy of the app."""
    process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])
    yield process.pid
    process.kill()
    process.wait()


@pytest.fixture
def another_copy(running):
    """Writes the lock another running copy of the app would have written for the world whose database is `path`."""
    def write(path: Path, world_id: str, port=None, pid=None, beat=None):
        world_locks.write_json(world_locks.held_file(path), {
            'token': SOMEONE, 'pid': pid or running, 'port': port, 'world': world_id,
            'beat': time.time() if beat is None else beat})
    return write


def gone_pid() -> int:
    process = subprocess.Popen([sys.executable, '-c', 'pass'])
    process.wait()
    return process.pid


def path_of(app, world: dict) -> Path:
    return worlds.world_path(app.state.database.home, world)


def test_a_copy_holds_the_world_it_is_in_and_the_lock_moves_with_it(client, companion, app):
    database = app.state.database
    first = held(database.home)
    assert first['token'] == world_locks.TOKEN and first['pid'] == os.getpid() and first['world'] == database.world
    made = ok(client.post('/api/worlds', json={}))
    assert held(path_of(app, made)) is None  # Made, not opened.
    ok(client.post(f"/api/worlds/{made['id']}/switch"))
    assert held(path_of(app, made))['world'] == made['id']
    assert held(database.home) is None  # The world it left is free for another copy.


def test_a_world_open_in_another_window_is_not_switched_to(client, companion, app, another_copy):
    made = ok(client.post('/api/worlds', json={}))
    another_copy(path_of(app, made), made['id'], port=8791)
    response = client.post(f"/api/worlds/{made['id']}/switch")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body['code'] == 'world_held' and body['address'] == 'http://127.0.0.1:8791/'
    # This copy stays where it was, in a world that still works.
    assert app.state.database.world != made['id'] and held(path_of(app, made))['token'] == SOMEONE
    assert ok(client.get('/api/companion'))['companion']['version']['name'] == 'Mira'
    listed = next(world for world in ok(client.get('/api/worlds'))['personas'][0]['worlds'] if world['id'] == made['id'])
    assert listed['elsewhere'] == {'address': 'http://127.0.0.1:8791/'}
    assert listed['away_since'] is None and not listed['catches_up'] and not listed['active']


def test_a_lock_left_by_a_copy_that_is_gone_is_taken_over(client, companion, app, another_copy):
    made = ok(client.post('/api/worlds', json={}))
    another_copy(path_of(app, made), made['id'], port=8791, pid=gone_pid())
    assert ok(client.get('/api/worlds'))['personas'][0]['worlds'][0]['elsewhere'] is None
    ok(client.post(f"/api/worlds/{made['id']}/switch"))
    assert held(path_of(app, made))['token'] == world_locks.TOKEN


def test_a_quiet_copy_is_asked_before_its_world_is_taken(client, companion, app, monkeypatch, another_copy):
    monkeypatch.setattr(world_locks, 'PROBE_WAIT', 0.5)
    made = ok(client.post('/api/worlds', json={}))
    quiet = time.time() - world_locks.STALE - 5
    # It still answers at its port as itself (the PC slept): the world stays with it.
    server, url = health_server({'app_id': APP_ID, 'copy': SOMEONE})
    try:
        another_copy(path_of(app, made), made['id'], port=server.server_address[1], beat=quiet)
        assert client.post(f"/api/worlds/{made['id']}/switch").json()['code'] == 'world_held'
    finally:
        server.shutdown()
    # Something else answers there now, or nothing does: the lock is stale.
    server, url = health_server({'app_id': APP_ID, 'copy': 'a-newer-copy'})
    try:
        another_copy(path_of(app, made), made['id'], port=server.server_address[1], beat=quiet)
        assert world_locks.other(path_of(app, made)) is None
    finally:
        server.shutdown()
    another_copy(path_of(app, made), made['id'], beat=quiet)
    ok(client.post(f"/api/worlds/{made['id']}/switch"))
    assert held(path_of(app, made))['token'] == world_locks.TOKEN


def test_a_second_copy_cannot_start_in_a_world_the_first_holds(client, companion, app, tmp_path, another_copy):
    another_copy(app.state.database.home, app.state.database.world, port=8791)  # As the first copy, to a second.
    with pytest.raises(DomainError) as refused:
        create_app(tmp_path / 'workspace' / 'companion.sqlite3', vault=MemoryVault(), life_tasks=False)
    assert refused.value.code == 'world_held' and refused.value.status == 409
    assert refused.value.extra == {'address': 'http://127.0.0.1:8791/'}


def test_a_world_open_in_another_window_cannot_be_deleted(client, companion, app, another_copy):
    made = ok(client.post('/api/worlds/personas', json={'name': 'Jordan'}))
    world = made['worlds'][0]
    another_copy(path_of(app, world), world['id'])
    for url in (f"/api/worlds/{world['id']}", f"/api/worlds/personas/{made['id']}"):
        response = client.delete(url)
        assert response.status_code == 409 and response.json()['code'] == 'world_held', response.text
    assert path_of(app, world).exists()
    world_locks.held_file(path_of(app, world)).unlink()
    ok(client.delete(f"/api/worlds/personas/{made['id']}"))
    assert not path_of(app, world).exists()


def test_the_heartbeat_keeps_the_lock_fresh_and_stops_a_copy_that_lost_its_world(client, app, monkeypatch, another_copy):
    database = app.state.database
    before = held(database.home)['beat']
    time.sleep(0.01)
    assert world_locks.beat(database.root, database.home, database.world)
    assert held(database.home)['beat'] > before
    # Another copy took the world while this one looked gone: this one stops, and leaves the lock alone.
    another_copy(database.home, database.world)
    stopped = []
    monkeypatch.setattr(world_locks, 'BEAT', 0.01)
    monkeypatch.setattr(world_locks, 'EXIT', [lambda: stopped.append(True)])
    asyncio.run(asyncio.wait_for(main.keep_world(app), 5))
    assert stopped == [True] and held(database.home)['token'] == SOMEONE


def test_closing_the_app_hands_its_world_back(tmp_path):
    from fastapi.testclient import TestClient
    path = tmp_path / 'workspace' / 'companion.sqlite3'
    with TestClient(create_app(path, vault=MemoryVault(), life_tasks=False)) as client:
        assert held(path)['token'] == world_locks.TOKEN
        assert ok(client.get('/api/health'))['copy'] == world_locks.TOKEN
    assert held(path) is None


def test_a_lock_under_this_copys_own_process_id_is_from_before_a_restart(client, companion, app, another_copy):
    made = ok(client.post('/api/worlds', json={}))
    another_copy(path_of(app, made), made['id'], port=8791, pid=os.getpid())
    ok(client.post(f"/api/worlds/{made['id']}/switch"))
    assert held(path_of(app, made))['token'] == world_locks.TOKEN


def test_changes_to_the_list_of_worlds_in_two_windows_keep_both(client, companion, app):
    database = app.state.database
    world = ok(client.get('/api/worlds'))['world']
    failures = []

    def rename():
        for number in range(15):
            response = client.patch(f"/api/worlds/{world['id']}", json={'name': f'Home {number}'})
            failures.extend([response.text] if response.status_code != 200 else [])

    def add():
        for number in range(15):
            worlds.add_persona(database, {'id': f'p{number}', 'name': f'Persona {number}', 'gender': '', 'age': None,
                                          'about': '', 'birthday': '', 'created_at': database.now()})

    threads = [threading.Thread(target=rename), threading.Thread(target=add)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    data = worlds.registry(database)
    assert not failures
    assert {f'p{number}' for number in range(15)} <= {persona['id'] for persona in data['personas']}
    assert worlds.found(data['worlds'], world['id'], 'world')['name'] == 'Home 14'


COUNTING = """
import sys
from pathlib import Path
from companion import world_locks
root = Path(sys.argv[1])
for _ in range(int(sys.argv[2])):
    with world_locks.registry_lock(root):
        data = world_locks.read_json(root / 'count.json') or {'count': 0}
        data['count'] += 1
        world_locks.write_json(root / 'count.json', data)
"""


def test_the_registry_lock_holds_between_two_running_copies(tmp_path):
    """Two processes each read, change and write the same file 60 times; without the lock, counts would be lost."""
    copies = [subprocess.Popen([sys.executable, '-c', COUNTING, str(tmp_path), '60'],
                               cwd=Path(__file__).parent.parent) for _ in range(2)]
    assert [copy.wait(timeout=120) for copy in copies] == [0, 0]
    assert json.loads((tmp_path / 'count.json').read_text(encoding='utf-8')) == {'count': 120}


def test_launching_again_on_another_port_reuses_the_copy_that_holds_the_world(client, app, monkeypatch, capsys, another_copy):
    database = app.state.database
    monkeypatch.setenv(DATABASE_ENV, str(database.home))
    assert launch.already_open() is None  # The lock is this copy's own.
    another_copy(database.home, database.world, port=8791)
    assert launch.already_open() == 'http://127.0.0.1:8791/'
    opened = []
    monkeypatch.setattr(launch, 'open_interface', opened.append)
    assert launch.reuse_open('http://127.0.0.1:8791/', no_browser=False) == 0
    assert opened == ['http://127.0.0.1:8791/'] and 'already running at http://127.0.0.1:8791/' in capsys.readouterr().out
    # A copy that never said where it serves cannot be opened, and the world is still not run twice.
    another_copy(database.home, database.world)
    assert launch.already_open() == '' and launch.reuse_open('', no_browser=True) == 1
