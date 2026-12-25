"""What the user tells a companion in a Story scene, read by the memory model (1.7.2), as their texts are.

The rules (companion/story_said.py `remember`) keep a fact said in a scene, and miss most of what a person says: on the
primary tester's world they found nothing in 30 lines to one companion. The background model that reads texts for what
the rules miss (companion/memory/suggest.py) now reads the words said out loud in a scene too, with the same prompt, the
same checks on its answers and the same settings: automatic memory, model memory, and Story scenes count.

A line waits in `story_reads` with its words, so clearing the pages loses nothing. A scene has no message to offer a
suggestion from, so what a text would only suggest (a sensitive fact while sensitive memory is off, another home city)
is not kept. A memory found this way remembers its line, as the rules' do (story_said.link).
"""
import re
from datetime import timedelta

from companion import prompt_library
from companion.characters import by_id
from companion.clock import stamp
from companion.database import decode, encode, many, settings
from companion.memory import addressed, corrections, formation
from companion.memory import suggest as texts
from companion.text_models import config_for

ACTIVE = True
# What is done rather than said, for those who write it between asterisks and their words plain.
DONE = re.compile(r'\*[^*\n]+\*')
# A line is still the story's latest and may be said differently for a while (companion/story_again.py).
SETTLE = timedelta(minutes=2)


def speech(text: str) -> str:
    """The words said out loud in a line: the quoted ones, else what is not between asterisks."""
    from companion.life.steps import SPOKEN, out_loud
    return ' '.join((out_loud(text) if SPOKEN.search(text) else DONE.sub(' ', text)).split())


def queue(connection, companion: dict, user: dict, written: list[dict]) -> None:
    """One line of the user's to one companion; said differently, it is read as it now stands."""
    connection.execute('DELETE FROM story_reads WHERE story_message_id=? AND companion_id=?', (user['id'], companion['id']))
    row, said = settings(connection), speech(user['text'])
    if ACTIVE and row['automatic_memory'] and companion.get('active_timeline_id') and texts.eligible({'text': said}):
        connection.execute(
            'INSERT INTO story_reads (story_message_id, companion_id, timeline_id, said, saved, created_at, '
            'permission_revision) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (user['id'], companion['id'], companion['active_timeline_id'], said,
             encode([f"{memory['subject']}: {memory['value']}" for memory in written]), user['created_at'],
             row['permission_revision']))


def pending(connection, now) -> list[dict]:
    """The oldest lines not read yet, as suggest.ask and suggest.candidate take them."""
    rows = many(connection, 'SELECT * FROM story_reads WHERE status IS NULL AND created_at<=? ORDER BY created_at LIMIT ?',
                (stamp(now - SETTLE), texts.BATCH))
    found = []
    for row in rows:
        companion = by_id(connection, row['companion_id'])
        if companion:
            found.append({**row, 'id': row['story_message_id'], 'text': row['said'], 'saved': decode(row['saved']),
                          'known': corrections.relevant(connection, companion['id'], row['said'], stamp(now)),
                          'names': texts.names(connection, companion['id']), 'to': addressed.first_name(companion),
                          'pronoun': addressed.pronoun_of(companion)})
    return found


def mark(connection, batch: list[dict], status: str) -> None:
    connection.executemany('UPDATE story_reads SET status=? WHERE story_message_id=? AND companion_id=?',
                           [(status, row['id'], row['companion_id']) for row in batch])


def allowed(connection) -> bool:
    from companion import story_visits
    row = settings(connection)
    return bool(ACTIVE and row['automatic_memory'] and row['model_memory_suggestions']) and story_visits.counts(connection)


async def suggest(database, provider, scheduler, vault_key) -> int:
    """One batch. Returns how many lines were read (0 when there is nothing to do)."""
    with database.connect() as connection:
        config = config_for(connection, 'memory')
        batch = pending(connection, database.clock.now()) if config and allowed(connection) else []
        revision = settings(connection)['permission_revision']
        rules = prompt_library.text(connection, 'memory-suggestions')
    if not batch:
        return 0
    try:
        items = await texts.ask(provider, scheduler, config, vault_key(config), batch, rules)
    except texts.SuggestionsInvalid:
        with database.connect(write=True) as connection:
            mark(connection, batch, 'failed')
        return len(batch)
    record(database, batch, items, revision)
    return len(batch)


def record(database, batch: list[dict], items: list[dict], revision: int) -> int:
    """Save what holds up, unless permissions changed while the model read."""
    with database.connect(write=True) as connection:
        if not allowed(connection) or settings(connection)['permission_revision'] != revision:
            mark(connection, batch, 'stale')
            return 0
        added = 0
        for found in filter(None, (texts.candidate(item, batch) for item in items)):
            added += store(connection, *found, database.now())
        mark(connection, batch, 'done')
        return added


def store(connection, line: dict, found, corrected: dict | None, timestamp: str) -> int:
    from companion import story_said  # Imported here: the Story reads the memory modules.
    companion = by_id(connection, line['companion_id'])
    if companion is None or line['timeline_id'] != companion['active_timeline_id'] or not still_said(connection, line):
        return 0
    if target := texts.correction(connection, companion, found, corrected, timestamp):
        return correct(connection, target, found, line, timestamp)
    if texts.duplicate(connection, companion, found) or texts.replaces_core(connection, companion, found, timestamp) \
            or story_said.declined(connection, companion, formation.fingerprint(found)):
        return 0
    row = settings(connection)
    fields = formation.proposal(texts.dated(found, line, row['user_timezone']), line)
    if formation.hold_reason(fields, allowed_sensitive=bool(row['sensitive_memory'])):
        return 0
    memory, outcome = formation.commit(connection, companion, fields, [], timestamp, 'automatic')
    formation.log(connection, timestamp, outcome, memory_id=memory and memory['id'], detail='story')
    if memory is None or outcome != 'committed':
        return 0
    story_said.link(connection, memory, companion, {'id': line['id'], 'text': line['said'], 'created_at': line['created_at']})
    return 1


def still_said(connection, line: dict) -> bool:
    """The line was not said differently while the model read it."""
    return bool(many(connection, 'SELECT 1 FROM story_reads WHERE story_message_id=? AND companion_id=? AND said=?',
                     (line['id'], line['companion_id'], line['said'])))


def correct(connection, target: dict, found, line: dict, timestamp: str) -> int:
    """A memory the line says is wrong, reworded or ended as from a text; never one of the user's own core facts."""
    if texts.core(target):
        return 0
    fields = corrections.fields_for(target, found.value, line, found.excerpt,
                                    ending=corrections.ends(target, found.value, line['text']),
                                    retracting=corrections.retracts(target, found.value, line['text']))
    memory, outcome = corrections.apply(connection, fields, None, timestamp)
    formation.log(connection, timestamp, outcome, memory_id=memory and memory['id'], detail='story')
    return int(memory is not None)
