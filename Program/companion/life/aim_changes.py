"""What the player changes about what they are working toward (the Character page; the engine is
companion/life/aims.py): put it in their own words, ask for another, set how far along it is, clear it, and undo the
last of those. The app decides first; this is the override, and it is never needed for their life to go on.

A change by hand is kept on the aim's log with `by: user` in its details, which is never news: no first text, no
Feed post and no entry in Our year so far come from it (`aims.REAL` is how the readers leave those rows out)."""
import re
from datetime import date

from companion.clock import stamp
from companion.database import encode, many, optional
from companion.errors import require
from companion.life import aims, storylines

CLEARED = 'cleared'
MOST_WORDS = 120
# Nothing in their life moves it on its own: it stands where the player sets it. A life chapter is the one source
# that brings nothing by itself and never ends an aim.
INERT = ['turn']
OWN_PRONOUNS = r"\b(?:her|his|my|its|herself|himself|myself|she|he|I)\b"
OPENERS = {'a', 'an', 'the', 'their', 'they', 'some', 'one', 'more', 'no', 'every', 'all', 'enough'}


def cleaned(text: str) -> str:
    """The player's words as an aim's words: one line that reads after "working toward", about them as "their"."""
    text = ' '.join(text.split()).rstrip('.!')
    if re.match(r'to\s', text, re.IGNORECASE):
        text = aims.gerund(text[3:].strip())
    text = re.sub(OWN_PRONOUNS, lambda word: aims.THEIRS[word.group(0).lower()], text)
    first = text.split(' ', 1)[0]
    # "Making partner", "A place of their own": a sentence's capital goes; a name's ("Paris", "NASA") stays.
    plain = first.lower() in OPENERS or first.lower().endswith('ing') and first[1:].islower()
    return text[:1].lower() + text[1:] if plain else text


def own_entry(who: aims.Who, text: str, kind: str | None) -> dict:
    """The player's words read the way the card's are: the first usual way there that fits their life, else
    whatever in their life can move it, else nothing moves it but the player."""
    kinds = []
    for found, words, sources, serves, done, needs in aims.WRITTEN:
        if not re.search(words, text, re.IGNORECASE):
            continue
        kinds.append(found)
        entry = aims.written_entry(who, text, found, sources, serves, done, needs, '')
        if aims.fits(entry, who):
            return {**entry, 'id': 'user', 'source': 'user'}
    entry = aims.written_entry(who, text, (kinds or [kind or 'people'])[0], aims.ANY_SOURCE, (), (), {}, '')
    return {**entry, 'id': 'user', 'source': 'user', 'by': aims.usable(entry, who) or INERT}


def store(walk: aims.Walk, aim: dict) -> None:
    """Every column a rewording can change."""
    keys = ('aim', 'kind', 'text', 'source', 'status', 'stage', 'steps', 'per_stage', 'stage_on', 'ended_on', 'hold_until')
    walk.connection.execute(f"UPDATE aims SET {', '.join(f'{key}=?' for key in keys)}, details=?, updated_at=? "
                            'WHERE id=?', (*(aim[key] for key in keys), encode(aim['details']), stamp(walk.now),
                                           aim['id']))


def reword(walk: aims.Walk, aim: dict | None, text: str, today: date) -> None:
    """Their aim in the player's words. It keeps how far along it is and since when; what moves it is read from the
    new words, and the steps so far stay with the old ones. With no aim, this is the new one, from the beginning."""
    text = cleaned(text)
    require(len(text) >= 4, 'Say what they are working toward in a few words.', 422)
    who = walk.who(today)
    entry = own_entry(who, text, aim['kind'] if aim else None)
    if aim is None:
        walk.quiet_until = None
        aims.begin(walk, who, entry, today, first=False)
        return
    if text == aim['text']:
        return
    # What moved it so far was said of the old words, and stays with them.
    walk.connection.execute("UPDATE aim_log SET details=json_set(details, '$.words', ?) WHERE aim_id=? AND "
                            f"{aims.AS_WORDED.format('')}", (aim['text'], aim['id']))
    draft = aims.drafted(walk, who, entry, today, first=False)
    kept = ('id', 'status', 'stage', 'since', 'picked_on', 'stage_on', 'ended_on', 'hold_until', 'created_at')
    store(walk, {**draft, **{key: aim[key] for key in kept}, 'steps': 0})


def by_hand(walk: aims.Walk, aim: dict, today: date, status: str) -> None:
    """Ended by the player: cleared, or set to achieved. How it stood is kept, so it can be undone."""
    aim['details']['by_hand'] = {'stage': aim['stage'], 'steps': aim['steps'], 'stage_on': aim['stage_on'],
                                 'hold_until': aim['hold_until'], 'quiet_until': walk.quiet_until}
    aim.update(status=status, ended_on=today.isoformat(), hold_until=None, steps=0)
    if status == 'achieved':
        aim.update(stage=aims.LAST, stage_on=today.isoformat())
    aims.log(walk.connection, aim, today, status, aims.STAGES[aims.LAST] if status == 'achieved' else CLEARED,
             walk.now, aims.BY_USER)
    aims.save(walk.connection, aim, walk.now)


def another(walk: aims.Walk, aim: dict | None, today: date) -> None:
    """Something else from the bank, picked the way the first one was, with the same head start."""
    who = walk.who(today)
    used = aims.used_before(walk.connection, walk.timeline_id)
    entry = aims.seeded(who, f'{walk.seed}:another:{len(used)}', today, used)
    require(entry is not None, 'Nothing else fits their life right now.', 409)
    if aim:
        by_hand(walk, aim, today, CLEARED)
    new = aims.begin(walk, who, entry, today, first=True)
    new['details']['replaces'] = aim['id'] if aim else None
    aims.save(walk.connection, new, walk.now)
    walk.quiet_until = None


def set_stage(walk: aims.Walk, aim: dict | None, stage: int, today: date) -> None:
    require(aim is not None, 'They are not working toward anything right now.', 409)
    require(0 <= stage <= aims.LAST, 'There is no such stage.', 422)
    if stage == aim['stage']:
        return
    if stage == aims.LAST:
        by_hand(walk, aim, today, 'achieved')
        walk.quiet(today, aims.QUIET_DAYS)
        return
    aim.update(stage=stage, steps=0, stage_on=today.isoformat(), hold_until=None)
    aim['details']['moved_on'] = today.isoformat()
    aims.log(walk.connection, aim, today, 'stage', aims.STAGES[stage], walk.now, aims.BY_USER)
    aims.save(walk.connection, aim, walk.now)


def clear(walk: aims.Walk, aim: dict | None, today: date) -> None:
    """They let it go because the player says so. Something new follows after a quiet spell, as after any ending."""
    require(aim is not None, 'They are not working toward anything right now.', 409)
    by_hand(walk, aim, today, CLEARED)
    walk.quiet(today, aims.QUIET_AFTER_GIVING_UP)


def restore(walk: aims.Walk, aim: dict | None, aim_id: str) -> None:
    """Undo: the aim the player ended is theirs again as it stood, and the one picked in its place is gone."""
    found = aims.read(optional(walk.connection, 'SELECT * FROM aims WHERE id=? AND timeline_id=?',
                               (aim_id, walk.timeline_id)))
    before = (found or {}).get('details', {}).get('by_hand')
    require(found is not None and found['status'] != 'active' and before is not None, 'That cannot be undone.', 409)
    if aim:
        require(aim['details'].get('replaces') == aim_id, 'They are working toward something else now.', 409)
        walk.connection.execute('DELETE FROM aim_log WHERE aim_id=?', (aim['id'],))
        walk.connection.execute('DELETE FROM aims WHERE id=?', (aim['id'],))
    walk.connection.execute("DELETE FROM aim_log WHERE aim_id=? AND kind IN ('achieved', 'cleared') AND "
                            "json_extract(details, '$.by')='user' AND local_date=?", (aim_id, found['ended_on']))
    del found['details']['by_hand']
    found.update(status='active', ended_on=None, stage=before['stage'], steps=before['steps'],
                 stage_on=before['stage_on'], hold_until=before['hold_until'])
    aims.save(walk.connection, found, walk.now)
    walk.quiet_until = before['quiet_until']


def change(connection, companion: dict, now, text: str | None = None, stage: int | None = None,
           another_one: bool = False, cleared: bool = False, restored: str | None = None) -> dict:
    """One change by the player, then the view the screens read."""
    require(aims.ACTIVE and aims.level(connection) > 0, 'What they are working toward is off in Settings > Realism.', 409)
    require(sum(value not in (None, False) for value in (text, stage, another_one, cleared, restored)) == 1,
            'Send one change at a time.', 422)
    aims.advance(connection, companion, None, now)
    today = storylines.local_today(companion, now)
    walk = aims.Walk(connection, companion, now, aims.level(connection))
    aim = walk.aim
    if text is not None:
        reword(walk, aim, text, today)
    elif stage is not None:
        set_stage(walk, aim, stage, today)
    elif another_one:
        another(walk, aim, today)
    elif cleared:
        clear(walk, aim, today)
    else:
        restore(walk, aim, restored)
    connection.execute('UPDATE aim_days SET quiet_until=?, updated_at=? WHERE timeline_id=?',
                       (walk.quiet_until, stamp(now), walk.timeline_id))
    return shown(connection, walk.timeline_id, today)


def shown(connection, timeline_id: str, today: date) -> dict:
    """The view the Character page reads: the aim, and the one the player just ended, to undo."""
    return {**aims.view(connection, timeline_id, today), 'undo': undoable(connection, timeline_id, today)}


def undoable(connection, timeline_id: str, today: date) -> str | None:
    """The aim the player ended today, while undoing it still makes sense: the one that today's aim was picked in
    place of, or with nothing on their mind the last one the player ended."""
    rows = [aims.read(row) for row in many(
        connection, "SELECT * FROM aims WHERE timeline_id=? AND status!='active' AND ended_on=? ORDER BY rowid DESC",
        (timeline_id, today.isoformat()))]
    ended = [row for row in rows if row['details'].get('by_hand')]
    current = aims.current(connection, timeline_id, today)
    if current:
        replaced = current['details'].get('replaces')
        return replaced if any(row['id'] == replaced for row in ended) else None
    # One that another was picked in place of comes back only after that other one has.
    passed = {row['details'].get('replaces') for row in ended}
    return next((row['id'] for row in ended if row['id'] not in passed), None)
