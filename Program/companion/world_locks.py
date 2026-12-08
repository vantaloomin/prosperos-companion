"""World locks: one running copy of the Companion per world (v1.6, several worlds live at once).

Two copies of the app can run on one data folder, each in a world of its own (the user's main tab and their other
tab, companion/tabs.py). They must never
open the same world: each would run its background life, and texts, events and catch-up would double. So a copy
that opens a world writes `held.json` beside that world's database, saying who it is, and writes it again every
BEAT seconds. Another copy may open the world only when the lock is missing or stale: the process that wrote it is
gone, or it has been quiet for STALE seconds and no longer answers at its port (a PC that slept leaves every
heartbeat old, so a quiet lock is asked before it is taken over). A lock left by a crash is taken over quietly.

`worlds.json` is the one list of worlds for every copy. Each change to it is read, made and written under a small
file lock (`worlds.json.lock`), so a world made in one window while another window switches loses neither.
"""
import contextlib
import json
import os
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from companion.errors import DomainError, require
from companion.identity import APP_ID
from companion.pids import alive

HELD = 'held.json'
REGISTRY_LOCK = 'worlds.json.lock'
BEAT = 30
STALE = 90
# How long a quiet copy has to answer before its world is taken over, and how long a change to worlds.json waits
# for another copy's change to finish.
PROBE_WAIT = 2.0
LOCK_WAIT = 30.0
HOST = '127.0.0.1'
# This running copy: a new one each time the app starts, so a lock from before a crash is never mistaken for ours.
TOKEN = uuid4().hex
# The port this copy serves on, set as it starts (companion/launch.py); None where nothing serves (tests).
PORT: list[int | None] = [None]
# How to stop this copy, set as it starts: a copy whose world another copy took over stops rather than double it.
EXIT: list = [None]
# The world a second copy of the app was started to open, for the user's other tab (companion/tabs.py); None in the
# copy the user launched.
FOLLOWER: list[str | None] = [None]
# Windows refuses to read or swap a file for the instant another copy is swapping it in.
TRIES = 20
_held = threading.local()


def read_json(path: Path):
    """The file's JSON; None when it is not there or cannot be read."""
    for _attempt in range(TRIES):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            return None
        except OSError:
            time.sleep(0.05)
    return None


def write_json(path: Path, data, indent: int | None = None):
    """Written whole and swapped in, so a crash never leaves half a file and a reader never sees one."""
    path = Path(path)
    partial = path.with_name(f'{path.name}.{os.getpid()}.partial')
    partial.write_text(json.dumps(data, indent=indent, ensure_ascii=False), encoding='utf-8')
    for attempt in range(TRIES):
        try:
            os.replace(partial, path)
            return
        except PermissionError:
            if attempt == TRIES - 1:
                raise
            time.sleep(0.05)


def lock_file(handle, wait: float) -> bool:
    """An exclusive lock on an open file, tried until `wait` seconds have passed."""
    deadline = time.monotonic() + wait
    while True:
        try:
            if sys.platform == 'win32':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)


def unlock_file(handle):
    if sys.platform == 'win32':
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def registry_lock(root: Path):
    """One piece of work at a time, in any copy, reads and changes worlds.json and the world locks. Work that
    already holds it may ask again."""
    if getattr(_held, 'depth', 0):
        _held.depth += 1
        try:
            yield
        finally:
            _held.depth -= 1
        return
    Path(root).mkdir(parents=True, exist_ok=True)
    with open(Path(root) / REGISTRY_LOCK, 'a+b') as handle:
        if not lock_file(handle, LOCK_WAIT):
            raise DomainError('Another window is changing the list of worlds. Try again in a moment.', 409)
        _held.depth = 1
        try:
            yield
        finally:
            _held.depth = 0
            unlock_file(handle)


def held_file(path: Path) -> Path:
    """The lock of the world whose database is `path`."""
    return Path(path).parent / HELD


def address(lock: dict) -> str | None:
    """Where the copy that wrote a lock serves its pages; None when it never said."""
    port = lock.get('port')
    return f'http://{HOST}:{port}/' if isinstance(port, int) and not isinstance(port, bool) else None


def answers(lock: dict) -> bool:
    """Whether the copy that wrote a lock still answers at its port as itself."""
    url = address(lock)
    if not url:
        return False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url + 'api/health', timeout=PROBE_WAIT) as response:
            body = json.loads(response.read(4096))
    except (OSError, ValueError):
        return False
    return isinstance(body, dict) and body.get('app_id') == APP_ID and body.get('copy') == lock.get('token')


def live(lock: dict) -> bool:
    """Whether the copy that wrote a lock is still running. A heartbeat gone quiet is not enough to say no (the PC
    slept, or the copy was busy for a while): then the copy is asked."""
    pid = lock.get('pid')
    # Another copy's lock under this very process id was written before a restart: the id has come round again.
    if pid == os.getpid() or not alive(pid):
        return False
    beat = lock.get('beat')
    if isinstance(beat, (int, float)) and abs(time.time() - beat) < STALE:
        return True
    return answers(lock)


def other(path: Path) -> dict | None:
    """The other running copy that holds the world whose database is `path`; None when the world is free or this
    copy's own."""
    lock = read_json(held_file(path))
    if not isinstance(lock, dict) or lock.get('token') == TOKEN or not live(lock):
        return None
    return lock


def held_error(lock: dict, message: str = 'That world is open in your other tab.') -> DomainError:
    """The page is told where the other copy is, so it can bring that tab forward (`address`)."""
    return DomainError(message, 409, 'world_held', {'address': address(lock)})


def write(path: Path, world_id: str | None):
    write_json(held_file(path), {'token': TOKEN, 'pid': os.getpid(), 'port': PORT[0], 'world': world_id,
                                 'beat': time.time(), 'follower': FOLLOWER[0] is not None})


def take(root: Path, path: Path, world_id: str | None):
    """This copy takes the world whose database is `path`, or is told who holds it."""
    with registry_lock(root):
        require(Path(path).exists(), "That world's folder is missing from the data folder.", 404)
        lock = other(path)
        if lock:
            raise held_error(lock)
        write(path, world_id)


def release(path: Path):
    """Hand a world back as this copy leaves it; a lock another copy has since taken stays."""
    file = held_file(path)
    lock = read_json(file)
    if isinstance(lock, dict) and lock.get('token') == TOKEN:
        with contextlib.suppress(OSError):
            file.unlink()


def beat(root: Path, path: Path, world_id: str | None) -> bool:
    """Say this copy still holds its world. False when another running copy has taken it meanwhile."""
    with registry_lock(root):
        if other(path):
            return False
        write(path, world_id)
        return True
