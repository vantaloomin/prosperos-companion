"""Two worlds open at once (companion/tabs.py): the second copy of the app, for the user's other tab."""
import asyncio
import json
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from test_launch import health_server
from test_world_locks import SOMEONE, another_copy, held, ok, path_of, running  # noqa: F401 - fixtures

from companion import auto_backup, launch, tabs, world_locks, worlds
from companion.identity import APP_ID, CLIENT_HEADER, DATABASE_ENV
from companion.main import create_app
from companion.providers import builtin_chat
from companion.providers.vault import MemoryVault

MAIN = 'http://127.0.0.1:8775/'


@pytest.fixture
def two_worlds(client, companion, app, another_copy):  # noqa: F811
    """The main tab's copy as another running copy sees it (port 8775), and a second world to open."""
    database = app.state.database
    ok(client.put('/api/settings', json={'chat_style': 'retro'}))
    made = ok(client.post('/api/worlds', json={'name': 'Elsewhere'}))
    main_world = database.world
    another_copy(database.home, main_world, port=8775)
    return {'home': database.home, 'main': main_world, 'other': made}


def follower_app(home: Path, world_id: str, **more):
    return create_app(home, vault=MemoryVault(), life_tasks=False, follower=world_id, **more)


def tab_client(app):
    return TestClient(app, headers={CLIENT_HEADER: 'workspace'})


def test_the_second_copy_opens_its_own_world_and_leaves_the_main_tabs_alone(two_worlds, app):
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    database = other.state.database
    assert database.follower and database.world == two_worlds['other']['id']
    assert database.active == path_of(app, two_worlds['other']) and database.root == app.state.database.root
    lock = held(database.active)
    assert lock['token'] == world_locks.TOKEN and lock['world'] == database.world
    assert worlds.registry(database)['active'] == two_worlds['main']
    with tab_client(other) as client:
        listing = ok(client.get('/api/worlds'))
        assert listing['active_world_id'] == two_worlds['other']['id'] and listing['world']['name'] == 'Elsewhere'
        assert listing['tabs'] == {'other': True, 'address': MAIN}
        first = next(world for world in listing['personas'][0]['worlds'] if world['id'] == two_worlds['main'])
        assert first['elsewhere'] == {'address': MAIN} and not first['active']
        # The user's settings came along, as on a switch; what happens once per PC stays with the main copy.
        settings = ok(client.get('/api/settings'))
        assert settings['chat_style'] == 'retro' and settings['other_tab'] and not settings['lora_maker']
        assert ok(client.get('/api/companion'))['companion'] is None
    # Stopping hands the world back: it waits from now, like a world the user left.
    assert held(database.active) is None
    data = worlds.registry(database)
    assert worlds.found(data['worlds'], two_worlds['other']['id'], 'world').get('left_at')
    assert data['active'] == two_worlds['main']


def test_the_other_tab_can_move_on_without_moving_the_main_tab(two_worlds, client, app):
    third = ok(client.post('/api/worlds', json={'name': 'Third'}))
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    with tab_client(other) as tab:
        refused = tab.post(f"/api/worlds/{two_worlds['main']}/switch")
        assert refused.status_code == 409 and refused.json() == {
            'address': MAIN, 'detail': 'That world is open in your other tab.', 'code': 'world_held'}
        moved = ok(tab.post(f"/api/worlds/{third['id']}/switch"))
        assert moved['world']['name'] == 'Third' and moved['tabs']['other']
    data = worlds.registry(other.state.database)
    assert data['active'] == two_worlds['main']
    assert worlds.found(data['worlds'], two_worlds['other']['id'], 'world').get('left_at')


def test_each_copy_backs_up_its_own_world(two_worlds, app, another_copy):  # noqa: F811
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    assert auto_backup.world_paths(other.state.database) == [path_of(app, two_worlds['other'])]
    # Seen from the main copy. Both copies are this test's process here, so each lock is written as its copy would.
    mine_again(app, two_worlds)
    another_copy(path_of(app, two_worlds['other']), two_worlds['other']['id'], port=8791)
    assert auto_backup.world_paths(app.state.database) == [app.state.database.home]


def mine_again(app, two_worlds):
    """The main tab's world held by this test's own copy again, after `two_worlds` wrote it as another copy's."""
    world_locks.write(app.state.database.home, two_worlds['main'])


def watch_until_stopped(app, monkeypatch, seconds=5):
    stopped = []
    monkeypatch.setattr(tabs, 'TICK', 0.01)
    monkeypatch.setattr(world_locks, 'EXIT', [lambda: stopped.append(True)])
    try:
        asyncio.run(asyncio.wait_for(tabs.watch(app), seconds))
    except TimeoutError:
        pass
    return stopped


def test_the_second_copy_stops_when_nobody_has_its_tab_open(two_worlds, monkeypatch):
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    monkeypatch.setattr(tabs, 'IDLE_SECONDS', 0.05)
    assert watch_until_stopped(other, monkeypatch) == [True]


def test_the_second_copy_stays_while_its_tab_is_open_and_the_main_copy_runs(two_worlds, monkeypatch):
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    assert watch_until_stopped(other, monkeypatch, seconds=0.5) == []


def test_the_second_copy_stops_when_the_main_copy_is_gone(two_worlds, monkeypatch):
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    world_locks.held_file(two_worlds['home']).unlink()  # Closing the app closes both.
    assert watch_until_stopped(other, monkeypatch) == [True]


def test_a_world_already_in_the_other_tab_is_only_pointed_to(two_worlds, client, app, another_copy):  # noqa: F811
    another_copy(path_of(app, two_worlds['other']), two_worlds['other']['id'], port=8791)
    mine_again(app, two_worlds)
    spawned = []
    app.state.tab_spawn = lambda *args, **more: spawned.append(args)
    assert ok(client.post(f"/api/worlds/{two_worlds['other']['id']}/tab")) == {'address': 'http://127.0.0.1:8791/'}
    assert not spawned
    assert client.post(f"/api/worlds/{two_worlds['main']}/tab").status_code == 409  # The world of this tab.


def test_with_both_tabs_open_a_third_world_moves_the_other_tab(two_worlds, client, app, another_copy):  # noqa: F811
    another_copy(path_of(app, two_worlds['other']), two_worlds['other']['id'], port=8791)
    mine_again(app, two_worlds)
    third = ok(client.post('/api/worlds', json={'name': 'Third'}))
    asked = []

    def other_tab(request: httpx.Request):
        asked.append((request.method, str(request.url), request.headers.get(CLIENT_HEADER)))
        if len(asked) == 1:
            return httpx.Response(409, json={'detail': 'A reply is still being written. Switch when it has finished.',
                                             'code': 'request'})
        return httpx.Response(200, json={})

    app.state.tab_transport = httpx.MockTransport(other_tab)
    busy = client.post(f"/api/worlds/{third['id']}/tab")
    assert busy.status_code == 409 and busy.json()['detail'] == (
        'Your other tab is busy. A reply is still being written. Switch when it has finished.')
    assert ok(client.post(f"/api/worlds/{third['id']}/tab")) == {'address': 'http://127.0.0.1:8791/'}
    assert asked[-1] == ('POST', f"http://127.0.0.1:8791/api/worlds/{third['id']}/switch", 'workspace')


class FakeProcess:
    def __init__(self, code=None):
        self.code, self.terminated = code, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True


def test_open_in_a_new_tab_starts_the_second_copy_and_says_where_it_is(client, companion, app, another_copy):  # noqa: F811
    made = ok(client.post('/api/worlds', json={'name': 'Elsewhere'}))
    server, url = health_server({'app_id': APP_ID, 'copy': SOMEONE})
    started = []

    def spawn(command, **more):
        started.append((command, more))
        # As the second copy does once it is up: it holds the world and answers at its port.
        another_copy(path_of(app, made), made['id'], port=server.server_address[1])
        return FakeProcess()

    app.state.tab_spawn = spawn
    try:
        assert ok(client.post(f"/api/worlds/{made['id']}/tab")) == {'address': url}
    finally:
        server.shutdown()
    command, more = started[0]
    assert command[0] == sys.executable and command[-8:] == [
        '-m', 'companion.launch', '--follower', '--world', made['id'], '--port', '0', '--no-browser']
    assert more['env'][DATABASE_ENV] == str(app.state.database.home) and more['cwd'] == str(launch.ROOT)
    # The tab it was pressed in stays where it is.
    assert app.state.database.world != made['id'] and ok(client.get('/api/worlds'))['tabs'] == {
        'other': False, 'address': url}


def test_a_second_copy_that_cannot_start_says_why(client, companion, app):
    made = ok(client.post('/api/worlds', json={}))

    def spawn(command, stdout=None, **more):
        stdout.write(b'Traceback...\nSomething broke at startup.\n')
        stdout.flush()
        return FakeProcess(1)

    app.state.tab_spawn = spawn
    response = client.post(f"/api/worlds/{made['id']}/tab")
    assert response.status_code == 503 and 'Something broke at startup.' in response.json()['detail']


def test_only_the_copy_the_user_launched_starts_another(two_worlds, client, app):
    third = ok(client.post('/api/worlds', json={'name': 'Third'}))
    other = follower_app(two_worlds['home'], two_worlds['other']['id'])
    world_locks.held_file(two_worlds['home']).unlink()  # The main copy is gone.
    with tab_client(other) as tab:
        assert ok(tab.get('/api/worlds'))['tabs'] == {'other': True, 'address': None}
        response = tab.post(f"/api/worlds/{third['id']}/tab")
        assert response.status_code == 409 and 'again to open another tab' in response.json()['detail']


WRAPPER = ('import sys; from companion import launch; launch.built = lambda: True; '
           'raise SystemExit(launch.main(sys.argv[1:]))')


def fetch(url: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=10) as response:
        return json.loads(response.read())


def test_a_real_second_copy_runs_on_its_own_port_and_stops_with_the_main_one(client, companion, app):
    """The launcher itself, in a process of its own: its port, its lock, its world, and its end."""
    database = app.state.database
    made = ok(client.post('/api/worlds', json={'name': 'Elsewhere'}))
    processes = []

    def spawn(command, **more):
        # The interface is not built where tests run, so the launcher is told it is.
        processes.append(subprocess.Popen([command[0], '-c', WRAPPER, *command[command.index('--follower'):]], **more))
        return processes[-1]

    app.state.tab_spawn = spawn
    try:
        address = ok(client.post(f"/api/worlds/{made['id']}/tab"))['address']
        lock = held(path_of(app, made))
        assert lock['follower'] and lock['pid'] == processes[0].pid and lock['world'] == made['id']
        assert address == f"http://127.0.0.1:{lock['port']}/" and lock['port'] not in (0, 8775)
        listing = fetch(address + 'api/worlds')
        assert listing['active_world_id'] == made['id'] and listing['tabs']['other']
        assert fetch(address + 'api/settings')['other_tab']
        assert worlds.registry(database)['active'] == database.world  # The main tab is where it was.
        # Closing the app closes both: with the main copy's lock gone, the second copy stops and hands back its world.
        world_locks.release(database.home)
        assert processes[0].wait(timeout=60) == 0
        assert held(path_of(app, made)) is None
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait()


def test_the_other_tab_uses_the_chat_model_the_main_copy_loaded(tmp_path):
    """A server another copy of the app runs for the same model is used as it is, never loaded twice."""
    model = tmp_path / 'chat' / 'models' / 'qwen-test.gguf'
    model.parent.mkdir(parents=True)
    model.write_bytes(b'GGUF')
    taken = socket.socket()
    taken.bind(('127.0.0.1', 0))  # The main copy's server holds the saved port.
    port = taken.getsockname()[1]
    builtin_chat.write_state(tmp_path, {'status': 'ready', 'model_path': str(model), 'port': port})
    asked = []

    def server(request: httpx.Request):
        asked.append(str(request.url))
        return httpx.Response(200, json={'data': [{'id': 'qwen-test'}]})

    class Database:
        root = tmp_path

    def never(*args, **more):
        raise AssertionError('A second server was started.')

    chat = builtin_chat.BuiltinChat(Database(), never, httpx.MockTransport(server))
    chat.server = lambda: 'llama-server'
    try:
        assert asyncio.run(chat.address()) == f'http://127.0.0.1:{port}/v1'
        assert asked == [f'http://127.0.0.1:{port}/v1/models']
        # Another model answers there: not ours to use.
        builtin_chat.write_state(tmp_path, {'status': 'ready', 'model_path': str(model.with_name('other.gguf')),
                                            'port': port})
        assert asyncio.run(chat.borrowed()) is None
    finally:
        taken.close()
