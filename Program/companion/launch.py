"""One foreground server that opens the browser and safely reuses its own running copy.

Adapted from prosperos-study scripts/launch_interface.py at bbcbde4: Companion identity, port and
health check; the server factory is companion.main:create_app.
"""
import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from companion.identity import APP_ID, APP_NAME, DEFAULT_PORT

ROOT = Path(__file__).resolve().parent.parent
HOST = '127.0.0.1'
# Prospero's Draft Table, the place builder, is a page of the same server in a window of its own.
DRAFT_PAGE = 'draft.html'


def probe(url) -> str:
    """'ready' when a Companion answers at url, 'foreign' for anything else, 'waiting' when nothing does."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url + 'api/health', timeout=0.4) as response:
            body = json.loads(response.read(4096))
        return 'ready' if isinstance(body, dict) and body.get('app_id') == APP_ID else 'foreign'
    except (urllib.error.HTTPError, ValueError):
        return 'foreign'
    except (urllib.error.URLError, OSError):
        return 'waiting'


def open_interface(url):
    try:
        if webbrowser.open(url):
            return
    except OSError:
        pass
    print(f'Open {url} in your browser.', flush=True)


def reuse(url, no_browser, wait=10.0, page='') -> int:
    """The port is taken: reuse it only if it is this app, and never stop another process."""
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        state = probe(url)
        if state == 'ready':
            print(f'{APP_NAME} is already running at {url} Reusing it; no second server was started.', flush=True)
            if not no_browser:
                open_interface(url + page)
            return 0
        if state == 'foreign':
            break
        time.sleep(0.1)
    print(f'Cannot start: {url} is used by another program. Nothing was stopped. Close it or choose another '
          'port with --port, then retry.', flush=True)
    return 1


def answers(port) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((HOST, port)) == 0


def reserve_port(port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == 'nt':
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            # Without SO_REUSEADDR, connections our own last run closed (TIME_WAIT) hold the port for a
            # minute after a stop, so relaunching right away would report it as taken. On macOS it also lets
            # 127.0.0.1 be bound beside another program's wildcard listener, so check nothing answers first.
            if port and answers(port):
                listener.close()
                return None
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        if os.name != 'nt':
            # Two bound sockets may share an address under SO_REUSEADDR until one listens; listening now keeps
            # the reservation exclusive (Windows has SO_EXCLUSIVEADDRUSE for that).
            listener.listen()
        return listener
    except OSError:
        listener.close()
        return None


def open_when_ready(server, stopped, url):
    while not stopped.wait(0.1):
        if server.started:
            open_interface(url)
            return


def prepare_workspace() -> bool:
    """Open the workspace before serving, so a refused or failed upgrade is explained plainly."""
    from companion.database import Database
    from companion.errors import DomainError
    try:
        Database()
        return True
    except DomainError as error:
        print(f'{APP_NAME} could not open its workspace. {error.message}', flush=True)
        return False


def report_restore(name: str, result) -> int:
    from companion.errors import DomainError
    if isinstance(result, DomainError):
        print(f'Nothing was restored from {name}. {result.message}', flush=True)
        return 1
    assets = result['assets']
    print(f"Restored {name}. The workspace is paused, with automatic memory and background activity off, "
          'until you review it in Settings. Saved keys were not restored; add them again.', flush=True)
    if result['previous']:
        print(f"The workspace it replaced was moved to {result['previous']}.", flush=True)
    deletions = result['deletions']
    if deletions['memories_deleted'] or deletions['messages_redacted']:
        print(f"Kept later deletions: {deletions['memories_deleted']} memories and "
              f"{deletions['messages_redacted']} messages from the backup stay deleted.", flush=True)
    if assets['missing']:
        print(f"{len(assets['missing'])} images, reference pictures or adapters named in the backup are missing.",
              flush=True)
    if assets['excluded']:
        print(f"{len(assets['excluded'])} reference pictures were left out of this backup.", flush=True)
    return 0


def restore_backup(archive: Path) -> int:
    """Replace the active world with a backup while nothing else can open it (the port is held)."""
    from companion import restore, worlds
    from companion.errors import DomainError
    from companion.identity import database_path
    try:
        result = restore.replace_workspace(archive, worlds.active_path(database_path()))
    except DomainError as error:
        result = error
    return report_restore(archive.name, result)


def move_chosen_data():
    """Moving data into the app folder, chosen in Settings, runs here before anything opens it."""
    from companion import data_folder
    from companion.identity import database_path
    told = data_folder.apply_pending(database_path().parent)
    if told:
        print(told, flush=True)


def restore_chosen_backup():
    """A restore chosen in Settings runs here, before the workspace is opened."""
    from companion import restore, worlds
    from companion.identity import database_path
    chosen = restore.apply_pending(worlds.active_path(database_path()))
    if chosen:
        report_restore(*chosen)


def already_open() -> str | None:
    """Where another running copy of the app has the user's world open (a copy started on another port): its
    address, or '' when it never said one. None when the world is free."""
    from companion import world_locks, worlds
    from companion.identity import database_path
    lock = world_locks.other(worlds.active_path(database_path()))
    return None if lock is None else world_locks.address(lock) or ''


def reuse_open(address: str, no_browser, page='') -> int:
    """The user's world is open in a copy on another port: that copy is used, and no second one runs the world."""
    if not address:
        print(f'{APP_NAME} is already running with this data folder. Close it first, then retry.', flush=True)
        return 1
    print(f'{APP_NAME} is already running at {address} Reusing it; no second server was started.', flush=True)
    if not no_browser:
        open_interface(address + page)
    return 0


def others_running() -> bool:
    """Whether another copy of the app still holds any world in this data folder (the other tab's copy, which stops
    within moments of the main one, companion/tabs.py)."""
    from companion import world_locks, worlds
    from companion.identity import database_path
    home = database_path()
    data = worlds.load(home.parent)
    return bool(data) and any(world_locks.other(worlds.world_path(home, world)) for world in data['worlds'])


def changes_waiting(archive) -> bool:
    """Whether this start moves the data folder or restores a backup, which nothing else may have open."""
    from companion import data_folder, restore
    from companion.identity import database_path
    workspace = database_path().parent
    return bool(archive) or data_folder.pending(workspace) or restore.pending(workspace) is not None


def clear_for_changes(archive=None, wait=20.0) -> bool:
    """Before data moves or a backup is restored, the other tab's copy is given time to stop."""
    if not changes_waiting(archive):
        return True
    deadline = time.monotonic() + wait
    while others_running():
        if time.monotonic() >= deadline:
            print(f'Another copy of {APP_NAME} is still running. Close its browser tab, wait a moment, then retry.',
                  flush=True)
            return False
        time.sleep(0.5)
    return True


def serve(listener, url, port, no_browser, page='', follower=None) -> int:
    import uvicorn

    from companion import logs, tabs, world_locks

    # No request log: a URL can carry a search query. See companion/logs.py.
    log_config = logs.config(name=tabs.LOG_NAME) if follower else logs.config()
    config = uvicorn.Config('companion.main:create_app', factory=True, host=HOST, port=port, access_log=False,
                            timeout_graceful_shutdown=10, log_config=log_config)
    server = uvicorn.Server(config)
    # What this copy writes into the lock of the world it holds, and how it stops if that world is taken over.
    world_locks.PORT[0] = port
    world_locks.EXIT[0] = lambda: setattr(server, 'should_exit', True)
    world_locks.FOLLOWER[0] = follower
    stopped = threading.Event()
    if not no_browser:
        threading.Thread(target=open_when_ready, args=(server, stopped, url + page), daemon=True).start()
    if not follower:
        print(f'{APP_NAME}: {url}\nKeep this window open while you use it. Press Ctrl+C to stop.', flush=True)
    try:
        server.run(sockets=[listener])
        return 0 if server.started else 1
    except KeyboardInterrupt:
        return 0
    finally:
        stopped.set()
        listener.close()


def built() -> bool:
    return (ROOT / 'dist' / 'index.html').is_file()


def serve_follower(world: str) -> int:
    """The second copy of the app, started by the first for the user's other tab (companion/tabs.py): the world it
    was asked to open, on a free port the system picks. It moves no data and restores nothing: those belong to the
    copy the user launched."""
    listener = reserve_port(0)
    if listener is None:
        print('No free port for the other tab.', flush=True)
        return 1
    with listener:
        port = listener.getsockname()[1]
        return serve(listener, f'http://{HOST}:{port}/', port, True, follower=world)


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=DEFAULT_PORT)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--draft', action='store_true', help="Open Prospero's Draft Table, the place builder.")
    parser.add_argument('--restore', type=Path, metavar='BACKUP',
                        help='Replace the world you are in with a backup (the current one is set aside), then exit.')
    # How the app starts its own second copy for "Open in a new tab"; not for use by hand.
    parser.add_argument('--follower', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--world', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.follower and not args.world:
        parser.error('--follower needs --world.')
    if not args.follower and not 1024 <= args.port <= 65535:
        parser.error('Choose a port between 1024 and 65535.')
    return args


def restore_now(archive: Path, port: int) -> int:
    listener = reserve_port(port)
    if listener is None:
        print(f'Close {APP_NAME} before restoring a backup.', flush=True)
        return 1
    with listener:
        return restore_backup(archive) if clear_for_changes(archive) else 1


def main(argv=None) -> int:
    args = arguments(argv)
    # A backup named by a relative path is found from where the user ran this, before the app moves to its own folder.
    args.restore = args.restore.resolve() if args.restore else None
    os.chdir(ROOT)
    url = f'http://{HOST}:{args.port}/'
    page = DRAFT_PAGE if args.draft else ''
    if args.restore:
        return restore_now(args.restore, args.port)
    if not built():
        installer = {'win32': 'install.bat', 'darwin': 'install.command'}.get(sys.platform, 'npm run build')
        print(f'The interface is not built. Run {installer} first.', flush=True)
        return 1
    if args.follower:
        return serve_follower(args.world)
    listener = reserve_port(args.port)
    if listener is None:
        return reuse(url, args.no_browser, page=page)
    with listener:
        address = already_open()
        if address is not None:
            return reuse_open(address, args.no_browser, page)
        if not clear_for_changes():
            return 1
        move_chosen_data()
        restore_chosen_backup()
        if not prepare_workspace():
            return 1
        return serve(listener, url, args.port, args.no_browser, page)


if __name__ == '__main__':
    raise SystemExit(main())
