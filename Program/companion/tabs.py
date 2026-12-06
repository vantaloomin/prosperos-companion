"""Two worlds open at once: the user's main tab and their other tab (v1.6).

The app holds one open world. To keep a second world open beside it, the copy the user launched starts a second copy
of itself on a free port, with the same data folder, in that world: "Open in a new tab" on Worlds. The page then
opens that copy's address in a new browser tab, and the tab it was pressed in stays where it is. Each copy holds its
own world (companion/world_locks.py), so no world ever runs twice.

Two tabs at most. With both open, "Open in your other tab" on a third world moves the other tab there: whichever
copy is asked tells the other one to switch.

The second copy leaves to the main one what must happen once per PC: the phone listener and phone notifications,
starting local programs, "Set it up for me" and its downloads, LoRA training and updates. It uses the chat model
the main copy already loaded (companion/providers/builtin_chat.py). Nothing sets it up and no port is chosen
("the world exists outside of User").

It never outlives its use: it stops when no page has asked it anything for IDLE_SECONDS (its tab was closed), or
when the main copy is gone (closing the app closes both), handing its world back as it goes.
"""
import asyncio
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from companion import world_locks, worlds
from companion.errors import DomainError, require
from companion.identity import APP_NAME, CLIENT_HEADER, DATABASE_ENV

ROOT = Path(__file__).resolve().parent.parent
# How long the second copy may take to open its world (an upgrade of a world not visited for a while takes longest).
START_SECONDS = 120
SWITCH_SECONDS = 120
# The second copy looks this often at whether it is still wanted.
TICK = 5
IDLE_SECONDS = 600
# Looks in a row that find the main copy gone before the second one stops: one look can land mid-restart.
MISSES = 2
LOG_NAME = 'companion-other-tab.log'
log = logging.getLogger('companion')


def command(world_id: str) -> list[str]:
    """The same Python, started the same way, as a second copy in `world_id` on a port the system picks."""
    isolated = ['-I'] if sys.flags.isolated else []
    return [sys.executable, *isolated, '-m', 'companion.launch', '--follower', '--world', world_id, '--port', '0',
            '--no-browser']


def log_tail(path: Path, lines: int = 4) -> str:
    try:
        return ' '.join(path.read_text(encoding='utf-8', errors='replace').splitlines()[-lines:])
    except OSError:
        return ''


async def opened(process, path: Path, world_id: str, output: Path) -> str:
    """The address of the second copy once it holds the world and answers there."""
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        lock = world_locks.other(path)
        if lock and lock.get('world') == world_id and await asyncio.to_thread(world_locks.answers, lock):
            return world_locks.address(lock)
        if process.poll() is not None:
            raise DomainError(f'The other tab could not start. {log_tail(output)}'.strip(), 503)
        await asyncio.sleep(0.25)
    process.terminate()
    raise DomainError('The other tab took too long to start. Try again.', 503)


async def start(state, world: dict, path: Path) -> str:
    """Start the second copy in `world` and wait until its pages can be opened."""
    database = state.database
    output = database.root / 'logs' / 'other-tab-start.log'
    output.parent.mkdir(parents=True, exist_ok=True)
    # The same data folder, whatever told this copy where it is.
    environment = {**os.environ, DATABASE_ENV: str(database.home)}
    with output.open('wb') as stream:
        process = state.tab_spawn(command(world['id']), cwd=str(ROOT), env=environment, stdin=subprocess.DEVNULL,
                                  stdout=stream, stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    state.tab_process = process
    return await opened(process, path, world['id'], output)


def cannot_move(detail) -> str:
    """Why the other tab stayed where it is, in the words of the tab that asked."""
    if detail == worlds.REPLY_UNDERWAY:
        return "Your other tab is still writing a reply. Try again when it's done."
    return f"Your other tab can't move yet. {detail if isinstance(detail, str) else 'It could not switch worlds.'}"


async def move(address: str, world: dict, transport=None) -> str:
    """Both tabs are open: the other copy is told to switch to `world`, as "Go there" in its own tab would."""
    try:
        async with httpx.AsyncClient(transport=transport, timeout=SWITCH_SECONDS, trust_env=False) as client:
            response = await client.post(f"{address}api/worlds/{world['id']}/switch",
                                         headers={CLIENT_HEADER: 'workspace'})
    except httpx.HTTPError as error:
        raise DomainError('Your other tab did not answer. Try again in a moment.', 503) from error
    if response.status_code != 200:
        detail = response.json().get('detail') if response.headers.get('content-type', '').startswith(
            'application/json') else None
        raise DomainError(cannot_move(detail), 409)
    return address


async def open_tab(state, world_id: str) -> dict:
    """Open a world in the user's other tab, and say where that tab's copy serves its pages (`address`). A world
    already open there is only pointed to; with both tabs open the other one moves; otherwise the second copy starts
    (only the copy the user launched starts one)."""
    database = state.database
    data = worlds.registry(database)
    world = worlds.found(data['worlds'], world_id, 'world')
    require(world['id'] != database.world, 'That world is open in this tab.', 409)
    path = worlds.world_path(database.home, world)
    require(path.exists(), "That world's folder is missing from the data folder.", 404)
    there = world_locks.other(path)
    if there:
        return {'address': world_locks.address(there)}
    other = worlds.other_copy(database, data)
    if other:
        return {'address': await move(world_locks.address(other), world, state.tab_transport)}
    require(not database.follower, f'Start {APP_NAME} again to open another tab.', 409)
    return {'address': await start(state, world, path)}


def wanted(state, idle: float, misses: int) -> bool:
    """Whether the second copy should keep running."""
    if misses >= MISSES:
        log.info('The main copy of %s is gone, so the other tab is stopping too.', APP_NAME)
        return False
    if idle >= IDLE_SECONDS and not (state.conversation.running or state.groups.rounds):
        log.info('No page has been open in the other tab for a while, so it is handing its world back.')
        return False
    return True


async def watch(app):
    """The second copy stops when it is no longer wanted (see the module's last paragraph)."""
    state = app.state
    idle, misses = 0.0, 0
    while True:
        await asyncio.sleep(TICK)
        idle = 0.0 if state.touched else idle + TICK
        state.touched = False
        misses = 0 if worlds.main_running(state.database) else misses + 1
        if not wanted(state, idle, misses):
            if world_locks.EXIT[0]:
                world_locks.EXIT[0]()
            return
