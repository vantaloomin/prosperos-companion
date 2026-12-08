"""Moments when you're out, in the Story (Hit List #89, v1.6).

A plan played as a Story scene (companion/story_plans.py) gets the same moments as the chat does
(companion/life/out_moments.py): the band starts up, the kitchen runs out of the special. Rules decide when and which,
by the same pacing and the same bank; each line the user writes in the scene is one exchange. Chat and Story share the
limits for one plan: one moment an hour between them, and nothing dealt lately comes up again.

Nothing new shows on screen. The narrator is told the moment after the user's line and tells it in their own words,
and the companion's own notes for their line say it happened, so they react to it (the 1.6 wording test, arms S2 and
O2: the narrator told it in 40 of 40 replies; without the line in their notes the companion walked past it in 28 of
40, /mnt/project-files/companion-v16-ab/moments/report.md). The mark it leaves comes from this record, never from
what either of them wrote: Today lists it on the plan, and the plan's memory and Feed post can mention it
(companion/life/moment_marks.py).
"""
from datetime import datetime

from companion.clock import parse, stamp
from companion.database import encode, identifier, many, optional
from companion.life import chance, out_moments

# Last thing but one the narrator reads, before the line that a companion answers for themself (story_cast.AFTER).
TELL = ("[Just now: {moment} Tell it once, in a sentence or two, in your own words. It is nobody's doing, and nothing "
        'else new happens.]')
# In the companion's notes for their own line.
SEEN = ('Just now: {moment} The narrator has told it. React to it once, in your own way, and still answer the user. '
        'Nothing else happens: do not add what comes next.')


def dealt(connection, companion_id: str, key: str | None = None) -> list[dict]:
    """The moments dealt in this companion's plans played as Story scenes, oldest first: one plan's, or all."""
    rows = many(connection, 'SELECT * FROM story_moments WHERE companion_id=? ORDER BY created_at', (companion_id,))
    return [out_moments.view(row) for row in rows if key is None or row['scene_key'] == key]


def latest(connection, companion: dict, key: str) -> datetime | None:
    """When the plan's newest moment came, in the chat or in the Story."""
    times = [row['created_at'] for row in dealt(connection, companion['id'], key)
             + out_moments.dealt(connection, companion['active_timeline_id'], key)]
    return parse(max(times)) if times else None


def chance_now(connection, companion: dict, scene: dict, now: datetime, found: int) -> float:
    """The chance that this line brings a moment: the chat's pacing (out_moments.pressure) over the user's lines in
    the scene since the plan began, or since its last moment."""
    last = latest(connection, companion, scene['key'])
    if last and now - last < out_moments.HOUR:
        return 0.0
    rows = many(connection, "SELECT created_at FROM story_messages WHERE role='user' AND hidden=0 AND created_at>=? "
                'ORDER BY seq', (stamp(max(scene['since'], last) if last else scene['since']),))
    return out_moments.pressure([parse(row['created_at']) for row in rows], out_moments.STEP[found])


def note(connection, line: dict, companions: list[dict], now: datetime) -> dict | None:
    """The user's line in the scene was saved: with a companion whose plan is being played, the world may drop a
    moment in after it. Returns the moment, or None."""
    found = out_moments.level(connection)
    item = next((item for item in companions if item.get('plan')), None)
    if not out_moments.ACTIVE or not found or not item or line.get('hidden'):
        return None
    companion = item['companion']
    scene = out_moments.outing_scene(connection, companion, now)
    likely = chance_now(connection, companion, scene, now, found) if scene else 0.0
    draws = chance.Draws(f"out-moment:{(scene or {}).get('key')}:{line['id']}")
    if not likely or draws.die(1000, 'moment', 'happens') > likely * 1000:
        return None
    drawn = out_moments.draw(connection, companion, scene, out_moments.facts(connection, companion, scene, now), now,
                             draws)
    return save(connection, companion, scene, line, drawn, (likely, drawn['share']), stamp(now)) if drawn else None


def save(connection, companion: dict, scene: dict, line: dict, found: dict, odds: tuple[float, float],
         timestamp: str) -> dict:
    item, person = found['item'], found['person']
    stored = {key: value for key, value in (person or {}).items() if key not in ('who', 'told')}
    row = {'id': identifier(), 'companion_id': companion['id'], 'story_message_id': line['id'],
           'scene_key': scene['key'], 'outing_id': scene['outing_id'], 'moment_id': item['id'],
           'family': item['family'], 'tone': item['tone'], 'text': found['text'], 'told': found['told'],
           'person': encode(stored) if person else None, 'chance': round(odds[0], 3),
           'odds': round(odds[0] * odds[1], 4), 'created_at': timestamp}
    connection.execute(
        f"INSERT INTO story_moments ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()))
    return out_moments.view(row)


def after_line(connection, line_id: str) -> dict | None:
    row = optional(connection, 'SELECT * FROM story_moments WHERE story_message_id=?', (line_id,))
    return out_moments.view(row) if row else None


def for_narrator(moment: dict, companions: list[dict]) -> str:
    """The moment as the narrator reads it. Someone who walks in is the companion's by name, not "their": the
    narrator tells the user's story, and "Their close friend Fatima" would have no owner."""
    name = next((item['name'] for item in companions if item['id'] == moment['companion_id']), None)
    text = moment['text']
    return f"{name}'s {text.removeprefix('Their ')}" if name and text.startswith('Their ') else text


def after(connection, chat: list[dict], line: dict, companions: list[dict]) -> list[dict]:
    """The narrator's conversation with the moment after the user's latest line, when one came with it. Telling the
    line again tells the same moment."""
    moment = after_line(connection, line['id'])
    if not moment or not chat or chat[-1]['role'] != 'user':
        return chat
    note_ = TELL.format(moment=for_narrator(moment, companions))
    return [*chat[:-1], {'role': 'user', 'content': f"{chat[-1]['content']}\n\n{note_}"}]


def lines(connection, companion: dict, line: dict) -> list[tuple[str, str]]:
    """For a companion's own line in the scene: the moment that came with the user's line, when it is their plan."""
    moment = after_line(connection, line['id'])
    if not moment or moment['companion_id'] != companion['id']:
        return []
    return [(f"out-moment:{moment['id']}", SEEN.format(moment=moment['told']))]
