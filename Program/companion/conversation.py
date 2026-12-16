"""Saved conversation with idempotent sends, visible incomplete replies and alternatives (PRD C2, C4, M9).

A reply only becomes the active response when it completed against the memory revision and
character version it was built from. Otherwise it is kept as `withheld` so a correction made
while it was generating can never be contradicted by the stale reply.

A reply can be awaited in the sending request, or the request can return as soon as the attempt
is saved and the client follows its text with `events()`. Generation belongs to the app, not to
the request or the stream: closing a stream never stops a reply, only Stop does.
"""
import asyncio
import logging
from dataclasses import dataclass, field

from companion import (
    another_way,
    authors_note,
    in_character,
    logs,
    model_calls,
    moods,
    observer,
    pictures,
    prompt_library,
    reply_versions,
    safety,
    self_checks,
    self_facts,
    texting,
    troubleshoot,
)
from companion.characters import by_id, for_timeline, require_current
from companion.clock import parse
from companion.database import encode, identifier, many, one, optional, settings
from companion.errors import DomainError, require
from companion.images import photos
from companion.life import (
    big_days,
    breakups,
    calls,
    first_text_reason,
    firsts,
    moving_in,
    occasions,
    openers,
    out_moments,
    outings,
    own_family,
    own_plans,
    pacing,
    reading,
    recommendations,
    rough_patches,
    steps,
    together,
    wedding,
)
from companion.memory import context, earlier, formation, look_back, own_words
from companion.memory.budget import counting, token_estimate
from companion.providers.chat import INCOMPLETE, ChatProvider
from companion.providers.embeddings import QUERY_TIMEOUT, EmbeddingProvider, as_query, vector_model
from companion.providers.scheduling import CONVERSATION, RequestScheduler
from companion.text_models import CHAT, config_for, default_name, key_for, profile_config, reply_config
from companion.voice import notes as voice_notes

LOG = logging.getLogger(__name__)


def next_seq(connection, timeline_id) -> int:
    return one(connection, 'SELECT COALESCE(MAX(seq), 0) + 1 AS seq FROM messages WHERE timeline_id=?',
               (timeline_id,))['seq']


def record_user(database, body) -> dict:
    """Saving the user's text comes first and is idempotent on client_id (no duplicate on retry).

    With automatic memory on, the same write queues the message for extraction after the reply.
    """
    with database.connect(write=True) as connection:
        existing = optional(connection, 'SELECT * FROM messages WHERE client_id=?', (body.client_id,))
        if existing:
            return existing
        companion = in_focus(connection, body.companion_id, database.now())
        timeline_id, message_id = companion['active_timeline_id'], identifier()
        connection.execute(
            'INSERT INTO messages (id, timeline_id, seq, role, text, client_id, status, character_version_id, '
            "created_at, completed_at) VALUES (?, ?, ?, 'user', ?, ?, 'complete', ?, ?, ?)",
            (message_id, timeline_id, next_seq(connection, timeline_id), body.text, body.client_id,
             companion['active_version_id'], database.now(), database.now()))
        pictures.attach(connection, message_id, body.picture_ids)
        observer.step_in(connection, database.now())  # Writing to them ends just watching (companion/observer.py).
        # Sending on a timeline made by a historical edit uses up its waiting draft (C4).
        connection.execute('UPDATE timelines SET draft=NULL WHERE id=?', (timeline_id,))
        message = one(connection, 'SELECT * FROM messages WHERE id=?', (message_id,))
        formation.enqueue(connection, message, database.now())
        recommendations.note(connection, message, database.now())
        occasions.note(connection, message, database.now())
        # Asked out, the companion settles where and when before the reply is written (companion/life/outings.py).
        outings.note(connection, message, companion, database.now())
        # Still talking as a meetup winds down: it runs on an hour (companion/life/outings.py).
        outings.keep_going(connection, companion, message, parse(database.now()))
        # Together in person, the world may drop a small moment in after it (companion/life/out_moments.py).
        out_moments.note(connection, message, companion, database.clock.now())
        # Answering a ring, hanging up, or asking to call (companion/life/calls.py), likewise before the reply.
        calls.note(connection, message, companion, database.now())
        # A first kiss while they are together in person is kept as a memory (companion/life/firsts.py).
        firsts.note(connection, message, companion, database.clock.now())
        # An answer to a next step they brought up, or one the user brings up (companion/life/steps.py), likewise.
        steps.note(connection, message, companion, database.now())
        # A no to a big day they asked the user along to (companion/life/big_days.py): fine, and remembered.
        big_days.note(connection, message, companion, database.now())
        # A yes or no to babysitting their child for an evening (companion/life/own_family.py).
        own_family.note(connection, message, companion, database.now())
        # A move-in step just reached settles where (companion/life/moving_in.py); "I'm out" or "I'm home" at home.
        moving_in.note(connection, message, companion, database.now())
        self_checks.heed(connection, message, database.now())
        moods.from_user(connection, f"companion:{companion['id']}", body.text, database.clock.now())
        # Rough patches (companion/life/rough_patches.py): words that sting, a promise, an apology or making up.
        rough_patches.note(connection, message, companion, database.clock.now())
        # Breaks and breakups (companion/life/breakups.py): ending it, a break, asking to try again.
        breakups.note(connection, message, companion, database.clock.now())
        return message


def in_focus(connection, companion_id: str | None, timestamp: str) -> dict:
    """The companion a new message is for. A window still showing another companion's chat (focus moved in a
    second window or on a phone) brings that companion back into focus, so the message lands in the chat on screen
    and never in someone else's."""
    companion = require_current(connection)
    if companion_id and companion_id != companion['id']:
        require(by_id(connection, companion_id) is not None,
                'That companion is no longer in this workspace, so the message was not sent. Pick a chat in Chats.',
                404)
        from companion.cast import step_back
        step_back(connection, timestamp, companion_id)
        companion = require_current(connection)
    return companion


def active_reply(connection, user_message_id) -> dict | None:
    return optional(connection, "SELECT * FROM messages WHERE reply_to=? AND active=1 AND status='complete'",
                    (user_message_id,))


def latest_user_message(connection, timeline_id) -> dict | None:
    return optional(connection, "SELECT * FROM messages WHERE timeline_id=? AND role='user' "
                    'ORDER BY seq DESC LIMIT 1', (timeline_id,))


def history(database, before_seq=None, limit=100) -> dict:
    with database.connect() as connection:
        companion = require_current(connection)
        rows = many(connection, 'SELECT * FROM messages WHERE timeline_id=? AND seq<? AND superseded_at IS NULL '
                    'ORDER BY seq DESC LIMIT ?',
                    (companion['active_timeline_id'], before_seq or 2 ** 62, limit))
        shown = out_moments.decorate(connection, companion['active_timeline_id'],
                                     [message_view(row) for row in reversed(rows)])
        return {'timeline_id': companion['active_timeline_id'],
                'messages': reply_versions.mark_first_texts(connection, voice_notes.decorate(
                    connection, pictures.decorate(connection, photos.decorate(connection, shown))))}


SEARCH_LIMIT = 50
# A call reply waits this long for its voice before it stays a text, so Stop and memory work aren't held up.
CALL_VOICE_SECONDS = 15


def search(database, query: str, limit=SEARCH_LIMIT) -> dict:
    """Newest-first matches in the active timeline, compared case-insensitively in Python so any script folds."""
    needle = query.strip().casefold()
    require(len(needle) >= 2, 'Search for at least two characters.', 422)
    with database.connect() as connection:
        companion = require_current(connection)
        # A reply to a deleted message usually repeats it, so search leaves it out with it (M12).
        rows = connection.execute(
            "SELECT message.id, message.seq, message.role, message.text, message.status, message.reply_to, "
            "message.created_at FROM messages message LEFT JOIN messages parent ON parent.id=message.reply_to "
            "WHERE message.timeline_id=? AND message.redacted_at IS NULL AND message.text<>'' "
            "AND message.superseded_at IS NULL "
            "AND parent.redacted_at IS NULL ORDER BY message.seq DESC", (companion['active_timeline_id'],))
        moments = out_moments.shown_with(connection, companion['active_timeline_id'])
        results = []
        for row in rows:
            # A moment while they were out is part of the transcript: found under the message it followed
            # (`role` 'moment'), ahead of that message since it came after it.
            moment = moments.get(row['id'])
            if moment and needle in moment['text'].casefold():
                results.append({**dict(row), 'role': 'moment', 'text': moment['text']})
            if needle in row['text'].casefold():
                results.append(dict(row))
            if len(results) >= limit:
                break
        results = results[:limit]
        return {'query': query.strip(), 'results': results, 'more': len(results) == limit}


def message_view(row: dict) -> dict:
    """A message for the interface. A user's message that sounds like self-harm carries `crisis_help`, so the chat
    shows the app's note with places to get help under it (companion/safety.py)."""
    return {key: value for key, value in row.items() if key not in {'receipt', 'client_id'}} | {
        'active': bool(row['active']), 'redacted': row['redacted_at'] is not None,
        'crisis_help': row['role'] == 'user' and row['redacted_at'] is None and safety.crisis(row['text'])}


def recover(database):
    """A reply interrupted by a crash stays visibly incomplete; it never becomes the active response."""
    with database.connect(write=True) as connection:
        connection.execute("UPDATE messages SET status='incomplete', active=0, error=COALESCE(error, ?), "
                           "completed_at=COALESCE(completed_at, ?) WHERE status='streaming'",
                           ('The app closed before this reply finished.', database.now()))


# What the app is doing for a reply before its text arrives, so the chat can always say (never the companion's presence).
PHASES = ('preparing', 'looking', 'waiting', 'remembering', 'writing')
# Seconds of quiet before an open reply stream says it is still there (events).
KEEP_ALIVE_SECONDS = 15


@dataclass
class LiveReply:
    """Text streamed so far for one attempt and what the app is doing for it, fanned out to every open event stream."""
    task: asyncio.Task | None = None
    text: list[str] = field(default_factory=list)
    listeners: set[asyncio.Queue] = field(default_factory=set)
    phase: str = 'preparing'

    def publish(self, text: str):
        if text:
            self.text.append(text)
            for queue in self.listeners:
                queue.put_nowait(('delta', {'text': text}))

    def step(self, phase: str):
        if phase != self.phase:
            self.phase = phase
            for queue in self.listeners:
                queue.put_nowait(('phase', {'phase': phase}))


# Failures that come from the model service, which Settings > Models can test.
MODEL_FAILURES = {'provider', 'timeout', 'connection'}


def model_failure(config: dict, failure: DomainError) -> str:
    """A model service's failure names the profile that made the call and where to test it."""
    if failure.code not in MODEL_FAILURES:
        return failure.message
    name = config.get('profile_name') or default_name(config)
    return f'{name}: {failure.message} Test connection in Settings > Models checks this profile.'


class Conversation:
    def __init__(self, database, vault, provider=None, scheduler=None, after_turn=lambda: None, embedder=None,
                 lookups=None):
        self.database = database
        self.vault = vault
        # Every chat model call goes through here, written down in full while Record model calls is on.
        self.provider = model_calls.Recording(provider or ChatProvider(), database)
        self.embedder = embedder or EmbeddingProvider()
        self.scheduler = scheduler or RequestScheduler()
        # Current-context lookups the user enabled (PRD X1-X3); the app, not the model, decides when they run.
        self.lookups = lookups
        # Photos in chat (companion/images/photos.py); the app, not the model, decides when one is sent.
        self.photos = None
        # Pictures the user sends, described once before the reply (companion/pictures.py).
        self.seer = pictures.Seer(database, vault, self.provider, self.scheduler)
        self.running: dict[str, LiveReply] = {}
        # Replies waiting to be read while the companion is free ({timeline_id, held_until, since}), which the model has
        # not started; another text drops them and the reply to it answers everything (companion/life/reading.py).
        self.unread: dict[str, dict] = {}
        # Called once a turn needs nothing more from the model, so memory work never runs ahead of a reply.
        self.after_turn = after_turn
        # Voice notes (companion/voice/notes.py), set by the app: on a call, replies are read aloud with them.
        self.voice = None

    def user_view(self, user) -> dict:
        with self.database.connect() as connection:
            [view] = pictures.decorate(connection, out_moments.decorate(
                connection, user['timeline_id'], [message_view(user)]))
            return view

    async def send(self, body, wait: bool = True) -> dict:
        user = record_user(self.database, body)
        with self.database.connect() as connection:
            reply = active_reply(connection, user['id']) or self.in_progress(connection, user['id'])
        if reply:
            return {'message': self.user_view(user), 'reply': message_view(reply), 'connection': 'ready'}
        return await self.respond(user, wait, read_later=True)

    def in_progress(self, connection, user_message_id) -> dict | None:
        """A retried send while its reply is still being written follows that reply instead of starting another."""
        rows = many(connection, "SELECT * FROM messages WHERE reply_to=? AND status='streaming'", (user_message_id,))
        return next((row for row in rows if row['id'] in self.running), None)

    async def alternative(self, message_id, wait: bool = True, profile_id: str | None = None) -> dict:
        """Another reply to the latest message, or another version of the full reply sent after a holding text
        (`message_id` is then that reply). `profile_id` writes this one reply with that profile ("Try with …" while
        the Mix is on), leaving the Conversation profile and the Mix as they are.

        Another reply is another take on the same moment, not a new text reaching them, so it is never paced: a
        companion who has got busy since writes it now, never "can't talk yet" (companion/reply_versions.py)."""
        with self.database.connect() as connection:
            message = one(connection, 'SELECT * FROM messages WHERE id=?', (message_id,))
            first = reply_versions.first_text(connection, message)
        if first is not None:
            return await self.first_text_again(first, wait, profile_id)
        with self.database.connect() as connection:
            follow_up = self.follow_up(connection, message)
            user = message if follow_up is None else latest_user_message(connection, message['timeline_id'])
            require(user is not None and user['role'] == 'user', 'Only a reply to your message has other versions.', 409)
            latest = latest_user_message(connection, user['timeline_id'])
            require(latest['id'] == user['id'], 'Alternatives are available for the latest message only.', 409)
            # An old chat brought in (companion/imports/chats.py) is history; it is never answered again.
            require(user['import_id'] is None, 'This message came in from an old chat.', 409)
        return await self.respond(user, wait, profile_id=profile_id, again=True, follow_up=follow_up)

    @staticmethod
    def follow_up(connection, message) -> dict | None:
        """The first version of the full reply sent after a holding text, when `message` is one of its versions."""
        if message['role'] != 'companion':
            return None
        require(message['reply_to'] is None and message['held_line'], 'Ask for another reply under your message.', 409)
        return one(connection, 'SELECT * FROM messages WHERE id=?', (message['version_of'] or message['id'],))

    def stop(self, attempt_id) -> bool:
        live = self.running.get(attempt_id)
        if live is None:
            return False
        live.task.cancel()
        return True

    async def query_vector(self, user) -> dict | None:
        """Embed the message being answered for semantic recall; any failure means keyword recall only."""
        with self.database.connect() as connection:
            config = config_for(connection, 'recall')
        if not config or not config.get('embedding_model'):
            return None
        try:
            key = key_for(self.vault, config)
            async with self.scheduler.reserve(config, CONVERSATION):
                [vector] = await self.embedder.embed(config, key, [as_query(config, user['text'])], QUERY_TIMEOUT)
        except Exception:  # noqa: BLE001 - semantic recall is optional; the reply goes ahead without it.
            return None
        return {'model': vector_model(config), 'vector': vector}

    async def outside(self, user) -> list[dict]:
        """Lookups the message asks for; a failure of the lookup machinery never blocks the reply."""
        if self.lookups is None:
            return []
        with self.database.connect() as connection:
            if config_for(connection, CHAT) is None:
                return []  # No reply will be written, so nothing is sent out.
        try:
            return await self.lookups.for_message(user)
        except Exception:  # noqa: BLE001 - the companion continues without tools (X3).
            return []

    async def respond(self, user, wait: bool = True, read_later: bool = False, profile_id: str | None = None,
                      again: bool = False, follow_up: dict | None = None) -> dict:
        """The attempt is saved before anything waits on a model service, so `wait=false` returns at once;
        recall and lookups for the reply happen in its own task (PRD responsiveness target). A new text may wait
        to be read (`read_later`, companion/life/reading.py); asking for another reply (`again`, of the full reply
        after a holding text with `follow_up`) never does, and is never held."""
        prepared = self.prepare(user, read_later, profile_id, again, follow_up)
        if prepared['connection'] != 'ready':
            self.after_turn()
            return {'message': self.user_view(user), 'reply': None, 'connection': prepared['connection']}
        for dropped in prepared['dropped']:
            # Dropped unseen, often before the model started on it: the reply to this text answers both.
            if dropped in self.running:
                self.running[dropped].task.cancel()
        live = self.start(prepared)
        if wait:
            try:
                await asyncio.shield(live.task)
            except asyncio.CancelledError:
                if not live.task.done():
                    raise
        reply = self.reply(prepared['attempt_id'])
        if prepared['note'] is None:
            return {'message': self.user_view(user), 'reply': reply, 'connection': 'ready',
                    'dropped': prepared['dropped']}
        # A holding text answers the message now; the full reply follows as a message of its own.
        return {'message': self.user_view(user), 'reply': self.reply(prepared['note']), 'follow_up': reply,
                'connection': 'ready', 'dropped': prepared['dropped']}

    async def first_text_again(self, first: dict, wait: bool, profile_id: str | None) -> dict:
        """Another version of a message the companion sent first, written from its reason (`first`,
        reply_versions.first_text) as that stands now and from the chat as it was before it. Like Another reply it
        is never paced."""
        root = first['message']
        with self.database.connect(write=True) as connection:
            config = profile_config(connection, profile_id, CHAT) if profile_id else reply_config(connection, CHAT)
            if config is None:
                return {'message': None, 'reply': None, 'connection': 'not_configured'}
            companion = chat_owner(connection, root['timeline_id'])
            attempt_id, seq = identifier(), next_seq(connection, root['timeline_id'])
            connection.execute(
                'INSERT INTO messages (id, timeline_id, seq, role, text, reply_to, status, active, '
                'character_version_id, memory_revision, created_at, version_of) '
                "VALUES (?, ?, ?, 'companion', '', NULL, 'streaming', 0, ?, ?, ?, ?)",
                (attempt_id, root['timeline_id'], seq,
                 companion['active_version_id'], settings(connection)['memory_revision'], self.database.now(),
                 root['id']))
            # Why they wrote, as it stands now: what the user ended or corrected since is not told again, and only
            # the versions written from this reason are quoted (companion/life/first_text_reason.py).
            reason = first_text_reason.reason(connection, companion, first['opener'], self.database.clock.now())
            since = first_text_reason.standing(connection, first['opener'], reason, seq)
            earlier = another_way.versions(connection, root['id'], companion['active_version_id'], since)
        prepared = {'attempt_id': attempt_id, 'config': config, 'root': root, 'reason': reason,
                    'definition': companion['version']['definition'],
                    'another_way': another_way.chat(earlier, 'take on this text you sent them')}
        live = self.start(prepared, self.write_first_text)
        if wait:
            try:
                await asyncio.shield(live.task)
            except asyncio.CancelledError:
                if not live.task.done():
                    raise
        return {'message': None, 'reply': self.reply(attempt_id), 'connection': 'ready', 'dropped': []}

    async def write_first_text(self, prepared, publish=lambda _text: None, step=lambda _phase: None):
        text, status, error = [], 'complete', None
        try:
            key = key_for(self.vault, prepared['config'])
            with self.scheduler.foreground_work():
                step('preparing')
                packet = await asyncio.to_thread(self.first_text_packet, prepared)
                active = in_character.applies('', prepared['definition'])
                status, error, _dropped, _query = await self.write(prepared, key, packet, text, publish, active, step)
        except asyncio.CancelledError:
            status, error = 'cancelled', 'Stopped.'
        except DomainError as failure:
            status, error = ('incomplete' if ''.join(text) else 'failed'), model_failure(prepared['config'], failure)
        except Exception as failure:  # noqa: BLE001 - an unexpected failure must still leave a visible state.
            LOG.exception('Another version of a first text failed unexpectedly.')
            status = 'incomplete' if ''.join(text) else 'failed'
            error = troubleshoot.describe("Couldn't finish", 'the message', failure, str(logs.file_path()))
        written = texting.unquoted(''.join(text))
        if status == 'complete' and not written:
            status, error = 'failed', error or 'The model returned no text.'
        self.finish(prepared['attempt_id'], written if status == 'complete' else ''.join(text), status, error)

    def first_text_packet(self, prepared) -> dict:
        """The chat up to just before their first version, and the reason they texted (companion/life/openers.py)."""
        root = prepared['root']
        with self.database.connect() as connection:
            companion = chat_owner(connection, root['timeline_id'])
            ask = prompt_library.text(connection, 'first-texts', reason=prepared['reason'])
            if prepared.get('another_way'):  # How the earlier versions went (companion/another_way.py).
                ask = f"{ask}\n\n{prepared['another_way']}"
            with counting(connection, prepared['config']):  # The ask is sent too, so it has its room first.
                room, aside = prepared['config']['context_tokens'] - prepared['config']['max_output_tokens'], \
                    token_estimate(ask)
                packet = context.set_aside(context.build(connection, companion, self.database.clock.now(),
                                                         room - aside, root['seq'] - 1), aside)
            revision = settings(connection)['memory_revision']
        with self.database.connect(write=True) as connection:
            connection.execute('UPDATE messages SET memory_revision=?, character_version_id=?, receipt=? WHERE id=?',
                               (revision, companion['active_version_id'], encode(packet['receipt']),
                                prepared['attempt_id']))
        return {**packet, 'messages': openers.asking(packet['messages'], ask)}

    def start(self, prepared, work=None) -> LiveReply:
        attempt_id, live = prepared['attempt_id'], LiveReply()
        live.task = asyncio.create_task((work or self.generate)(prepared, live.publish, live.step))
        self.running[attempt_id] = live
        live.task.add_done_callback(lambda _task: self.close(attempt_id))
        return live

    def close(self, attempt_id):
        """The attempt is saved in its final state before its streams are told it ended."""
        self.unread.pop(attempt_id, None)
        live = self.running.pop(attempt_id, None)
        for queue in live.listeners if live else ():
            queue.put_nowait(None)
        self.after_turn()

    def reply(self, attempt_id) -> dict:
        with self.database.connect() as connection:
            [view] = voice_notes.decorate(connection, photos.decorate(connection, [message_view(one(
                connection, "SELECT * FROM messages WHERE id=? AND role='companion'", (attempt_id,)))]))
            return view

    async def events(self, attempt_id):
        """Yield (event, data): a snapshot of the text so far, each new piece of text, then the saved reply."""
        live = self.running.get(attempt_id)
        if live is not None:
            queue = asyncio.Queue()
            live.listeners.add(queue)
            try:
                yield 'snapshot', {'id': attempt_id, 'text': ''.join(live.text), 'phase': live.phase}
                while True:
                    try:
                        item = await asyncio.wait_for(queue.get(), KEEP_ALIVE_SECONDS)
                    except TimeoutError:
                        # A model thinking for minutes sends nothing; a quiet stream can be cut by whatever sits
                        # between the browser and the app, so it says it's still there.
                        yield 'ping', {'id': attempt_id}
                        continue
                    if item is None:
                        break
                    yield item[0], {'id': attempt_id, **item[1]}
            finally:
                live.listeners.discard(queue)
        yield 'done', self.reply(attempt_id)

    def prepare(self, user, read_later: bool = False, profile_id: str | None = None, again: bool = False,
                follow_up: dict | None = None) -> dict:
        with self.database.connect(write=True) as connection:
            config = profile_config(connection, profile_id, CHAT) if profile_id else reply_config(connection, CHAT)
            if config is None:
                return {'connection': 'not_configured'}
            companion = chat_owner(connection, user['timeline_id'])
            attempt_id, now = identifier(), self.database.now()
            held, dropped = self.pace(connection, companion, user, attempt_id, again, follow_up)
            held, unread = self.read_later(connection, companion, user, attempt_id, held) if read_later and \
                held == pacing.NOT_HELD else (held, [])
            held = pacing.join(connection, user['timeline_id'], held, now)
            # Another reply is told how the earlier versions went, to take a different turn (companion/another_way.py).
            another = another_way.chat(another_way.replies(connection, user, follow_up,
                                                           companion['active_version_id'])) \
                if again and not in_character.out_of_character(user['text']) else None
            note = None
            if held['held_line']:
                # Busy: a holding text now, which stays, and the full reply later as a message of its own.
                note = identifier()
                connection.execute(
                    'INSERT INTO messages (id, timeline_id, seq, role, text, reply_to, status, active, '
                    'character_version_id, memory_revision, created_at, completed_at) '
                    "VALUES (?, ?, ?, 'companion', ?, ?, 'complete', 1, ?, ?, ?, ?)",
                    (note, user['timeline_id'], next_seq(connection, user['timeline_id']), held['held_line'],
                     user['id'], companion['active_version_id'], settings(connection)['memory_revision'], now, now))
            connection.execute(
                'INSERT INTO messages (id, timeline_id, seq, role, text, reply_to, status, active, '
                'character_version_id, memory_revision, created_at, held_until, held_line, version_of) '
                "VALUES (?, ?, ?, 'companion', '', ?, 'streaming', 0, ?, ?, ?, ?, ?, ?)",
                (attempt_id, user['timeline_id'], next_seq(connection, user['timeline_id']),
                 None if note or follow_up else user['id'], companion['active_version_id'],
                 settings(connection)['memory_revision'], now, held['held_until'],
                 follow_up['held_line'] if follow_up else held['held_line'], follow_up and follow_up['id']))
        return {'connection': 'ready', 'attempt_id': attempt_id, 'config': config, 'user': user,
                'instruction': held['instruction'], 'another_way': another, 'note': note, 'dropped': [*dropped, *unread], 'unread': unread,
                'read_at': held['held_until'] if attempt_id in self.unread else None,
                'definition': companion['version']['definition']}

    def pace(self, connection, companion, user, attempt_id, again: bool, follow_up: dict | None) -> tuple[dict, list]:
        """Whether the reply is held, and the replies it drops (companion/life/pacing.py). Another reply is never
        held, and still drops a full reply promised after a holding text: it answers the same message."""
        timeline_id, now = user['timeline_id'], self.database.now()
        if again:
            _held, dropped = pacing.take_over(connection, timeline_id, dict(pacing.NOT_HELD), now, self.unread)
            instruction = pacing.FOLLOW_UP.format(line=follow_up['held_line']) if follow_up else None
            return {**pacing.NOT_HELD, 'instruction': instruction}, dropped
        found = pacing.hold(connection, companion, self.database.clock.now(), attempt_id, user['text'])
        # Free, replies still waiting to be read are dropped by the reading wait (read_later); busy, by this.
        held, dropped = pacing.take_over(connection, timeline_id, found, now,
                                         self.unread if pacing.free(found) else ())
        return held, [*dropped, *held.pop('dropped', ())]  # A reply waiting for morning, when this woke them.

    def read_later(self, connection, companion, user, attempt_id, held) -> tuple[dict, list[str]]:
        """Free, the reply waits a little before it is read (companion/life/reading.py); replies still waiting to be
        read in this chat are dropped unseen. In person, on the phone or out of character it starts at once."""
        now = self.database.clock.now()
        if not reading.reads_later(connection, companion) or in_character.out_of_character(user['text']) or \
                calls.on_call(connection, companion, now) or \
                together.in_person(connection, companion, now):
            return held, []
        unread = [key for key, item in self.unread.items() if item['timeline_id'] == user['timeline_id']]
        found = reading.wait(connection, companion, now, attempt_id, [self.unread[key] for key in unread])
        if found is None:
            return held, []
        for key in unread:
            del self.unread[key]
            # Never started, so it ends here: its task may be cancelled before it runs at all.
            connection.execute("UPDATE messages SET superseded_at=?, active=0, held_until=NULL, status='cancelled', "
                               "error='Stopped.', completed_at=? WHERE id=?",
                               (self.database.now(), self.database.now(), key))
        self.unread[attempt_id] = {'timeline_id': user['timeline_id'], 'held_until': found['held_until'],
                                   'since': found['since']}
        return {**held, 'held_until': found['held_until'], 'instruction': found['instruction']}, unread

    async def read(self, until: str | None):
        """Wait, without the model, until the reply is read (if it waits); app time, so debug time moves it along."""
        while until and self.database.clock.now() < parse(until):
            await asyncio.sleep(reading.POLL_SECONDS)

    async def assemble(self, prepared, step=lambda _phase: None) -> dict:
        """Build the reply's inputs and record the memory revision and character version they reflect,
        so a change made after this point withholds the reply (M9)."""
        user = prepared['user']
        photo = self.photos.for_message(user, prepared['attempt_id']) if self.photos else None
        shown = await self.seer.look(user, lambda: step('looking'))
        step('preparing')
        # Recall also looks for what the pictures show; lookups answer only what the user wrote.
        seen = {**user, 'text': pictures.with_pictures(user['text'], shown)} if shown else user
        semantic, outside = await asyncio.gather(self.query_vector(seen), self.outside(user))
        return await asyncio.to_thread(self.build_packet, prepared, semantic, outside, photo)

    def build_packet(self, prepared, semantic, outside, photo=None) -> dict:
        """Runs off the event loop: at 10,000 messages the build takes a few hundred milliseconds and
        would otherwise hold every other request. The read is one snapshot, so the recorded revision
        is the one the packet reflects; a change committed after it withholds the reply."""
        user, config = prepared['user'], prepared['config']
        with self.database.connect() as connection:
            companion = chat_owner(connection, user['timeline_id'])
            # The user's author's note is sent with the reply, so it has its room before the context is filled.
            steer = '' if in_character.out_of_character(user['text']) else \
                authors_note.prompt_text(connection, f"companion:{companion['id']}")
            with counting(connection, config):  # By the model's own token count (companion/memory/budget.py).
                room, aside = config['context_tokens'] - config['max_output_tokens'], token_estimate(steer)
                packet = context.set_aside(context.build(connection, companion, self.database.clock.now(),
                                                         room - aside, user['seq'], semantic, outside, photo), aside)
            packet = context.steer(packet, steer)
            revision = settings(connection)['memory_revision']
        with self.database.connect(write=True) as connection:
            connection.execute('UPDATE messages SET memory_revision=?, character_version_id=?, receipt=? WHERE id=?',
                               (revision, companion['active_version_id'], encode(packet['receipt']),
                                prepared['attempt_id']))
        return packet

    async def generate(self, prepared, publish=lambda _text: None, step=lambda _phase: None):
        text, status, error = [], 'complete', None
        definition = prepared.get('definition') or {}
        active = in_character.applies(prepared['user']['text'], definition)
        try:
            await self.read(prepared.get('read_at'))
            key = key_for(self.vault, prepared['config'])
            with self.scheduler.foreground_work():
                packet = await self.assemble(prepared, step)
                # Busy: a quick note now, or the full reply after a holding text (companion/life/pacing.py); then,
                # on Another reply, how the earlier versions went (companion/another_way.py).
                for note in filter(None, (prepared.get('instruction'), prepared.get('another_way'))):
                    packet = context.add_note(packet, note)
                if in_character.out_of_character(prepared['user']['text']):
                    note = in_character.OUT_OF_CHARACTER_NOTE.format(
                        name=definition.get('name', 'the character'), model=default_name(prepared['config']))
                    what_if = self.what_if(prepared['user']['timeline_id'])
                    packet = context.add_note(packet, '\n\n'.join(filter(None, (note, what_if))))
                status, error, dropped, packet = await self.compose(prepared, key, packet, text, publish, active,
                                                                    step)
                if dropped and not ''.join(text).strip():
                    # The reply only stepped out of character: written once more with a reminder.
                    reminder = in_character.REMINDER.format(name=definition.get('name', 'yourself'))
                    status, error, dropped, _asked = await self.write(
                        prepared, key, context.add_note(packet, reminder), text, publish, active, step)
                    if dropped and not ''.join(text).strip():
                        error = 'Every line of the reply stepped out of character, so it was hidden.'
        except asyncio.CancelledError:
            status, error = 'cancelled', 'Stopped.'
        except DomainError as failure:
            status, error = ('incomplete' if ''.join(text) else 'failed'), model_failure(prepared['config'], failure)
        except Exception as failure:  # noqa: BLE001 - an unexpected failure must still leave a visible state.
            LOG.exception('A reply failed unexpectedly.')
            status = 'incomplete' if ''.join(text) else 'failed'
            error = troubleshoot.describe("Couldn't finish", 'the reply', failure, str(logs.file_path()))
        if status == 'complete' and not ''.join(text).strip():
            status, error = 'failed', error or 'The model returned no reply text.'
        await self.done(prepared['attempt_id'], ''.join(text), status, error)

    async def done(self, attempt_id, text, status, error):
        """Save the reply, make its picture from what it says it shows (companion/images/photos.py), and read it
        aloud on a call."""
        spoken = self.finish(attempt_id, text, status, error)
        if self.photos:
            await asyncio.to_thread(self.photos.settle, attempt_id, text)
        if spoken:
            await self.read_aloud(attempt_id)

    async def read_aloud(self, attempt_id):
        """On a call, a reply is also heard in their voice when one is set up for voice notes (companion/voice/notes.py,
        companion/life/calls.py). The text is already shown; if reading it fails it stays a text."""
        engine = self.voice.for_call() if self.voice else None
        if engine is None:
            return
        with self.database.connect() as connection:
            message = one(connection, 'SELECT * FROM messages WHERE id=?', (attempt_id,))
            companion = for_timeline(connection, message['timeline_id'])
        try:
            note = await asyncio.wait_for(self.voice.record(companion, engine, message['text'],
                                                            voice_notes.CALL_CHARACTERS), CALL_VOICE_SECONDS)
        except TimeoutError:
            LOG.warning('A call reply took too long to read aloud, so it stays a text.')
            return
        except Exception:  # noqa: BLE001 - a voice that fails leaves the reply as text.
            LOG.exception('A call reply could not be read aloud.')
            return
        if note is None:
            return
        with self.database.connect(write=True) as connection:
            kept = optional(connection, "SELECT id FROM messages WHERE id=? AND status='complete' AND active=1",
                            (attempt_id,))
            if kept:
                self.voice.attach(connection, attempt_id, note, self.database.now())
        if not kept:
            self.voice.discard(note)

    async def compose(self, prepared, key, packet, text, publish, active, step) -> tuple[str, str | None, int, dict]:
        """The reply, with one chance to ask to remember more first (companion/memory/look_back.py): returns the
        status, error, dropped sentences and the packet the reply was written from."""
        if not self.may_look_back(prepared):
            return (*(await self.write(prepared, key, packet, text, publish, active, step))[:3], packet)
        asking = context.add_note(packet, look_back.ASK)
        status, error, dropped, query = await self.write(prepared, key, asking, text, publish, active, step,
                                                         look_back.Lookout())
        look_back.RATES.count(model_of(prepared), query is not None)
        if query is None:
            return status, error, dropped, asking
        # "Checking older memories…" only once the second look has taken a second, until the reply starts.
        later = asyncio.get_running_loop().call_later(look_back.SHOW_AFTER, step, 'remembering')
        lines = await asyncio.to_thread(self.look_back, prepared, query, packet)
        packet = context.add_note(packet, look_back.found_note(query, lines))
        try:
            status, error, dropped, _query = await self.write(prepared, key, packet, text, publish, active,
                                                              lambda phase: later.cancelled() and step(phase),
                                                              started=lambda: later.cancel() or step('writing'))
        finally:
            later.cancel()
        return status, error, dropped, packet

    def may_look_back(self, prepared) -> bool:
        user_text = prepared['user']['text']
        if in_character.out_of_character(user_text) or not look_back.RATES.allowed(model_of(prepared)):
            return False
        with self.database.connect() as connection:
            if not settings(connection)['recall_more']:
                return False
            # The wider gate needs the names the app knows (companion/memory/earlier.py); only for a 1:1 chat.
            companion = for_timeline(connection, prepared['user']['timeline_id'])
            known = earlier.known_names(connection, companion) if companion else None
            return look_back.points_back(user_text, known)

    def look_back(self, prepared, query: str, packet: dict) -> list[str]:
        user = prepared['user']
        with self.database.connect() as connection:
            companion = chat_owner(connection, user['timeline_id'])
            return context.looked_back(connection, companion, self.database.clock.now(), query, user['seq'],
                                       frozenset(packet['receipt']['included'].get('recalled', ())),
                                       packet.get('family', False))

    async def write(self, prepared, key, packet, text, publish, active, step=lambda _phase: None, lookout=None,
                    started=lambda: None) -> tuple[str, str | None, int, str | None]:
        """One pass at the reply. Sentences that say the companion is an AI or not real are dropped before
        they are shown (companion/in_character.py); a reply that asks to remember more is held back and cut short
        (`lookout`, companion/memory/look_back.py; otherwise such a request is only dropped). Returns the status, error, how many sentences were dropped and
        what it asked to remember, if it did. Waiting for the model is capped at the reply's time limit, so a reply
        never waits unseen forever."""
        status, error, guard = 'complete', None, in_character.Guard(active)
        lookout = lookout or look_back.Lookout(strip=True)
        # Their own words (companion/memory/own_words.py): the user's swaps, and a habit past two nudges taken out.
        asked = (prepared.get('user') or {}).get('text', '')  # A first text answers nothing.
        tidy = own_words.Tidy(packet.get('tidy'), not in_character.out_of_character(asked))
        text.clear()

        def keep(piece):
            if piece:
                if not text:
                    started()
                text.append(piece)
                publish(piece)

        step('waiting')
        try:
            async with self.scheduler.reserve(prepared['config'], CONVERSATION, prepared['config']['timeout_seconds']):
                step('writing')
                async for chunk in self.provider.stream(prepared['config'], key, packet['system'],
                                                        packet['messages']):
                    keep(tidy.feed(guard.feed(lookout.feed(chunk.text))))
                    if lookout.query:
                        break
                    if chunk.finish_reason in INCOMPLETE:
                        status, error = 'incomplete', INCOMPLETE[chunk.finish_reason]
        finally:
            keep(tidy.feed(guard.feed(lookout.flush())))
            keep(tidy.feed(guard.flush()))  # A stopped or failed reply keeps the text it had, still checked.
            keep(tidy.flush())
        return status, error, guard.dropped, lookout.query

    def what_if(self, timeline_id) -> str:
        """The odds the consequence engine sees for what could happen, for an out-of-character answer."""
        from companion.life import reactions
        with self.database.connect() as connection:
            return reactions.what_if_note(connection, chat_owner(connection, timeline_id), self.database.clock.now())

    def finish(self, attempt_id, text, status, error) -> bool:
        """Save the reply in its final state; True when it is a complete reply said on the phone."""
        with self.database.connect(write=True) as connection:
            attempt = one(connection, 'SELECT * FROM messages WHERE id=?', (attempt_id,))
            # The companion whose chat this is: switching to another chat meanwhile doesn't withhold the reply.
            companion = for_timeline(connection, attempt['timeline_id']) or require_current(connection)
            if attempt['superseded_at']:
                # The user wrote again first and a newer reply took its place (companion/life/pacing.py).
                connection.execute('UPDATE messages SET text=?, status=?, error=?, completed_at=? WHERE id=?',
                                   (text, status, error, self.database.now(), attempt_id))
                return False
            if status == 'complete' and not still_current(connection, attempt, companion):
                status, error = 'withheld', 'Memories or the character changed while this reply was written.'
            now = self.database.clock.now()
            spoken = calls.speaking(connection, companion, now, attempt['reply_to'])
            if status == 'complete' and not together.in_person(connection, companion, now) and not spoken:
                # Texting habits (typos, lowercase) stop while they are together in person (companion/life/together.py)
                # or on the phone (companion/life/calls.py).
                text = texting.restyle(text, companion['version']['definition'], attempt_id)
            elif status == 'complete' and texting.out_loud(companion['version']['definition']):
                text = texting.spoken(text)
            connection.execute('UPDATE messages SET text=?, status=?, error=?, completed_at=? WHERE id=?',
                               (text, status, error, self.database.now(), attempt_id))
            if status == 'complete':
                reply_versions.activate(connection, attempt)
                finished = one(connection, 'SELECT * FROM messages WHERE id=?', (attempt_id,))
                self_facts.note(connection, finished, self.database.now())
                own_plans.note(connection, finished, companion, self.database.now())
                outings.note(connection, finished, companion, self.database.now())
                wedding.after_reply(connection, finished, companion, self.database.clock.now())
                firsts.note(connection, finished, companion, self.database.clock.now())  # Their line may be the kiss.
                # Talking it through: their reply saying it's alright now clears being upset with the user.
                moods.from_reply(connection, f"companion:{companion['id']}", text, self.database.clock.now())
            return status == 'complete' and spoken


def model_of(prepared) -> str:
    return str(prepared['config'].get('model') or '')


def chat_owner(connection, timeline_id) -> dict:
    """The companion a reply is for. The reply keeps being written when the user opens another chat meanwhile,
    but not once its chat moved to another timeline (an edit or a branch)."""
    companion = for_timeline(connection, timeline_id)
    require(companion is not None and timeline_id == companion['active_timeline_id'],
            'This message is on an inactive timeline.', 409)
    return companion


def still_current(connection, attempt, companion) -> bool:
    return (attempt['memory_revision'] == settings(connection)['memory_revision']
            and attempt['character_version_id'] == companion['active_version_id']
            and attempt['timeline_id'] == companion['active_timeline_id'])


def context_preview(database) -> dict:
    """What the next reply would be built from, for the memory details view."""
    with database.connect() as connection:
        config = config_for(connection, CHAT)
        budget = (config['context_tokens'] - config['max_output_tokens']) if config else 16000
        with counting(connection, config):
            packet = context.build(connection, require_current(connection), database.clock.now(), budget)
    # `prompt` is everything the reply is told besides the conversation: the system prompt and this reply's notes.
    return {**packet, 'prompt': f"{packet['system']}\n\n{packet['note']}"}
