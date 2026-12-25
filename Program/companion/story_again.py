"""Telling it again in the Story (docs/story.md, "Another reply and changing your line").

The story has one course: there are no timelines here, as a chat has. So the replies to the user's latest line can
be told again (Another reply), and the line itself can be said differently and answered anew (Edit), only while
nothing has come after them. What the replies told before had done is taken back where rules did it:

- nobody in the scene learned anything from them (companion/story_secrets.py `unsay`);
- the people met in them are as they were before: someone first named there is a stranger again, and the
  sentences kept about anyone are gone (`met_before` on the narrator's reply holds how they were);
- someone who said yes in them has not said it: their rules answer again, the same way;
- what a companion said about themselves in them is not on record (companion/self_facts.py).

How a companion felt about the old words stays felt, and so does a relationship step they settled: those were
theirs, not the telling's.

Every telling of the latest reply is kept until the next line is sent, so that a few can be tried and the favourite
kept (the pager under the reply, `choose`): the ones not in the story are held on the user's line with what they
had done (`told_before`), and the one paged to comes back in place of the one that was there. Only one of them is
ever in the story, and only it has done anything. The story goes on from the one showing when the next line is sent,
and the others go.

A reply's own wording can also be changed in place (Edit on the narrator's reply or a companion's line), at any
point of the story: the story goes on from the new words, as every later reply reads them. What the old wording
left behind follows it: the sentences kept about the people met, what a companion said about themselves and, for a
line of the latest exchange, what it let the others in the scene learn.
"""
from companion import (
    story_cast,
    story_chapters,
    story_forget,
    story_people,
    story_private,
    story_said,
    story_secrets,
    story_visits,
)
from companion.database import decode, encode, many, optional

PEOPLE = ('city_id', 'name', 'first_met_at', 'last_met_at', 'last_day', 'meetings', 'notes')
HELD = ('self_facts', 'news_holders', 'dating_swipes')  # Rows the replies left, kept whole with their telling.
MOVED_ON = 'The story has gone on since then.'
NO_VERSION = 'That reply is no longer kept.'
LATEST_ONLY = 'Only your latest line can be changed, and only until the story goes on.'


def latest(connection) -> dict | None:
    """The user's latest line, the one still being answered."""
    return optional(connection, "SELECT * FROM story_messages WHERE role='user' ORDER BY seq DESC LIMIT 1")


def at_the_end(connection, user: dict) -> bool:
    """Whether nothing has come after the line but its own replies. Going somewhere else puts the story past it."""
    last = optional(connection, 'SELECT id, reply_to FROM story_messages ORDER BY seq DESC LIMIT 1')
    return last is not None and user['id'] in (last['id'], last['reply_to'])


# The people met ---------------------------------------------------------------------------------------

def met(connection, keys) -> dict[str, dict | None]:
    """{key: their story_people row, or None for someone not met} for the people in the scene."""
    keys = list(keys)
    marks = ', '.join('?' for _ in keys)
    rows = {row['key']: row for row in many(connection, f'SELECT * FROM story_people WHERE key IN ({marks})', keys)} \
        if keys else {}
    return {key: rows.get(key) for key in keys}


def keep(connection, told: dict, before: dict[str, dict | None]) -> None:
    """After the narrator's reply is saved: how the people it changed were before it, kept on the reply for a
    retelling. Only the latest reply can be told again, so only it holds any."""
    now = met(connection, before)
    changed = {key: row for key, row in before.items() if now[key] != row}
    # And who was in it, for good (companion/story_recall.py).
    connection.execute('UPDATE story_messages SET met=? WHERE id=?', (encode(sorted(changed)), told['id']))
    connection.execute('UPDATE story_messages SET met_before=NULL WHERE met_before IS NOT NULL')
    if changed:
        connection.execute('UPDATE story_messages SET met_before=? WHERE id=?', (encode(changed), told['id']))


def restore(connection, before: dict[str, dict | None]) -> None:
    # Someone the user has forgotten since stays forgotten (companion/story_forget.py).
    for key, row in story_forget.still_met(connection, before).items():
        connection.execute('DELETE FROM story_people WHERE key=?', (key,))
        if row:
            connection.execute(f"INSERT INTO story_people (key, {', '.join(PEOPLE)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                               (key, *(row[field] for field in PEOPLE)))


# Taking the replies back ----------------------------------------------------------------------------------

def take_back(connection, user: dict, timestamp: str) -> dict | None:
    """The replies to the line go, and with them what they had done (the module's own notes say what). Returns
    what was taken, as `put_back` reads it, or None when there were no replies."""
    rows = many(connection, 'SELECT * FROM story_messages WHERE reply_to=? ORDER BY seq', (user['id'],))
    if not rows:
        return None
    ids = [row['id'] for row in rows]
    marks = ', '.join('?' for _ in ids)
    taken = {'at': timestamp, 'rows': rows, 'people': met(connection, touched(rows)),
             'self_facts': many(connection, f'SELECT * FROM self_facts WHERE story_message_id IN ({marks})', ids),
             'news_holders': many(connection, f'SELECT * FROM news_holders WHERE message_id IN ({marks})', ids),
             'dating_swipes': []}
    story_secrets.unsay(connection, ids, timestamp)
    for row in rows:
        if row['met_before']:
            restore(connection, decode(row['met_before']))
        if row['role'] == 'cast' and row['speaker'] is None:
            # How asking someone out went (companion/story_pursuit.py `settle`): a yes was saved at the same moment.
            said_yes = "source='story' AND matched=1 AND created_at=?"
            taken['dating_swipes'] += many(connection, f'SELECT * FROM dating_swipes WHERE {said_yes}',
                                           (row['created_at'],))
            connection.execute(f'DELETE FROM dating_swipes WHERE {said_yes}', (row['created_at'],))
    connection.execute(f'DELETE FROM self_facts WHERE story_message_id IN ({marks})', ids)
    connection.execute('DELETE FROM story_messages WHERE reply_to=?', (user['id'],))
    story_chapters.keep_waiting(connection)
    return taken


def touched(rows: list[dict]) -> list[str]:
    """The people the replies changed: the ones whose earlier selves they hold."""
    return sorted({key for row in rows if row['met_before'] for key in decode(row['met_before'])})


# Every telling of the latest reply ------------------------------------------------------------------------

def tellings(user: dict) -> tuple[list[dict | None], int]:
    """The tellings of the replies to the line, in the order they were told, and the place of the one in the story
    now. That one's place holds None: its rows are the story's; the others are kept as `take_back` gave them."""
    held = decode(user['told_before']) if user.get('told_before') else None
    if not held:
        return [None], 0
    if 'rows' in held:  # Kept before 1.5.4, when one reply was held for Undo: it was told first.
        return [held, None], 1
    return held['tellings'], held['now']


def save(connection, user: dict, found: list[dict | None], now: int) -> None:
    kept = encode({'tellings': found, 'now': now}) if len(found) > 1 else None
    connection.execute('UPDATE story_messages SET told_before=? WHERE id=?', (kept, user['id']))


def whole(taken: dict | None) -> bool:
    """Whether a telling taken back is one to keep: something of it was written."""
    return bool(taken) and any(row['status'] == 'complete' for row in taken['rows'])


def tell_again(connection, user: dict, timestamp: str) -> None:
    """Another reply: the replies in the story are taken back and kept, and a new telling takes the last place. One
    of which nothing was written is not kept: its place is told again."""
    found, now = tellings(user)
    taken = take_back(connection, user, timestamp)
    if whole(taken):
        found[now] = taken
        found.append(None)
        now = len(found) - 1
    save(connection, user, found, now)


def let_go(connection) -> None:
    """The story goes on (a new line, or the latest one said differently) from the telling in it: the others go."""
    connection.execute('UPDATE story_messages SET told_before=NULL WHERE told_before IS NOT NULL')


def choose(connection, user: dict, place: int, timestamp: str) -> None:
    """The pager: the telling at `place` is back in the story as it was, with what it had done (the people met in
    it, a yes, what a companion said about themselves, what it let the others in the scene learn), and the one that
    was there is taken back as on a retelling and kept in its own place. Nothing is written. A telling that failed
    is not kept once it is paged away from."""
    found, now = tellings(user)
    if place == now:
        return
    taken = take_back(connection, user, timestamp)
    held, found[place] = found[place], None
    if whole(taken):
        found[now] = taken
    else:
        del found[now]
        place -= place > now
    put_back(connection, held)
    save(connection, user, found, place)


def put_back(connection, held: dict) -> None:
    seq = optional(connection, 'SELECT COALESCE(MAX(seq), 0) AS seq FROM story_messages')['seq']
    for place, row in enumerate(held['rows'], start=1):
        insert(connection, 'story_messages', {**row, 'seq': seq + place})
    restore(connection, held['people'])
    for table in HELD:
        for row in held[table]:
            insert(connection, table, row)
    ids = [row['id'] for row in held['rows']]
    marks = ', '.join('?' for _ in ids)
    connection.execute(f'UPDATE knowledge_holders SET ended_at=NULL WHERE ended_at=? AND message_id IN ({marks})',
                       (held['at'], *ids))


def insert(connection, table: str, row: dict) -> None:
    fields = list(row)
    connection.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' for _ in fields)})",
                       [row[field] for field in fields])


# Saying the line differently ------------------------------------------------------------------------------

def reword(connection, user: dict, text: str, view: dict, now, timestamp: str) -> dict:
    """The user's line with new words, read as a new line is: what the old words gave away is taken back, and the
    companions in the scene hear the new ones (companion/story_visits.py `said_again`). The other tellings kept
    answered the old words, and go."""
    story_secrets.unsay(connection, [user['id']], timestamp)
    let_go(connection)
    connection.execute('UPDATE story_messages SET text=? WHERE id=?', (text, user['id']))
    said = {**user, 'text': text, 'told_before': None}
    story_private.mark(connection, said, view)
    story_visits.said_again(connection, said, user['text'], view, now)
    story_secrets.sync(connection, view, now)
    story_secrets.heard(connection, said, view)
    return said


# A reply's wording, changed in place --------------------------------------------------------------------

def editable(row: dict) -> bool:
    return row['role'] in ('narrator', story_cast.ROLE) and row['status'] == 'complete'


def reword_reply(connection, row: dict, text: str, view: dict, met: list[tuple[dict, dict]], timestamp: str) -> dict:
    """The narrator's reply or a companion's line with the user's wording. `met` is (their `known` row, their sheet)
    for everyone the user has met."""
    # In the user's wording it is whole, whatever the service cut short before (companion/story_cut.py).
    connection.execute('UPDATE story_messages SET text=?, cut=0 WHERE id=?', (text, row['id']))
    changed = {**row, 'text': text, 'cut': 0}
    if row['role'] == 'narrator':
        for known, sheet in met:
            story_people.reworded(connection, known, sheet, row['text'], text)
    else:
        respoken(connection, changed, view, timestamp)
    return changed


def respoken(connection, line: dict, view: dict, timestamp: str) -> None:
    """A companion's line as the user reworded it: what they said about themselves is noted again from the new
    words. While it is part of the latest exchange, the scene is still the one it was said in, so what it lets the
    others there learn is read again too, and a slip that is no longer in it was never made."""
    connection.execute('DELETE FROM self_facts WHERE story_message_id=?', (line['id'],))
    user = latest(connection)
    if user and line['reply_to'] == user['id'] and at_the_end(connection, user):
        story_secrets.unsay(connection, [line['id']], timestamp)
        if not story_secrets.heard(connection, line, view):
            connection.execute('DELETE FROM story_messages WHERE role=? AND reply_to=? AND speaker=?',
                               (story_cast.NOTE, line['reply_to'], line['speaker']))
    companion = story_visits.by_id(connection, line['speaker'])
    if companion and story_visits.counts(connection):
        story_said.noted(connection, companion, line)


def shown(row: dict) -> dict:
    """A story line as the API gives it: without what is kept for a retelling, and on the user's line with how many
    tellings its replies have had (`versions`) and which one is in the story, from 0 (`version`)."""
    found, now = tellings(row)
    return {**{key: value for key, value in row.items() if key not in ('met_before', 'told_before', 'met')},
            'versions': len(found), 'version': now, 'cut': bool(row.get('cut'))}
