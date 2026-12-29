"""Scenes count (1.5, docs/story.md): time the user spends with a companion in the Story is part of their life together.

A visit is one stretch of the story with a companion in the scene (`story_visits`): it opens with the user's first
line while they are there and ends when the user moves on, clears the pages, the companion's day takes them
away, or nothing has been said for a while. Rules only, no model:

- A day the user talked with them in person counts as a day talked, as a day of texting does
  (companion/memory/closeness.py), so closeness grows the same way and no faster.
- A visit with a real exchange leaves one shared moment (a memory, as an outing does), at most one a day for each
  companion and one for each place. It shows on Memories, in the scrapbook and in "Our history".
- What the user says to them is read by the relationship step rules chat uses (companion/life/steps.py): the user
  can bring a step up or answer one face to face, and the companion's own line answers it.
- What the user tells them there is remembered, and moves how they feel, as a text would (companion/story_said.py).
- Afterward their chat knows it happened: a line in the 'where' section says when and where, and how it ended in
  the words that were said, for a day or so (memory/context.py). Every visit of that time is told, not only the
  last: a tester walked out of a scene, came back for a short one, and their chat then knew nothing of the first.

Settings > Realism > "Story scenes count" turns all of it off (life_settings.story_counts): the story is then apart
from the companion's life again, as it was before 1.5.
"""
import re
from datetime import datetime, timedelta

from companion import in_character, story_cast, story_partings, story_private, story_said
from companion.characters import by_id
from companion.clock import parse, stamp, zone
from companion.database import decode, encode, identifier, many, optional

ACTIVE = True
# No line for this long ends a visit, whoever is still standing there.
IDLE = timedelta(hours=2)
# A line's own time and the visit it opens are set moments apart, and a reply takes a while to write.
SLACK = timedelta(minutes=5)
# How long before the two are together a reply that was still waiting reached the user (`texts_first`).
JUST_BEFORE = timedelta(minutes=1)
# A shared moment takes a real exchange: this many of the user's lines to them, and a line of their own.
MEMORY_SAID = 2
# How long their chat is told about a visit after it ends.
TOLD_FOR = timedelta(hours=36)
EXCERPT_LINES = 8
LINE_CHARS = 300
# The visits before the latest that their chat is still told of, and how much of each.
EARLIER = 2
EARLIER_LINES = 4
# What is said out loud in a line: all that is kept of one too long to keep whole.
SPOKEN = re.compile(r'"[^"]{2,}"|“[^”]{2,}”')

CAME = {'user': 'the user came by {place} while you were {doing}',
        'them': 'you came by {place} and found the user there'}
DOING = {story_cast.AT_WORK: 'at work there'}
# The user's own home (companion/story.py HOME) as a visit keeps it: the user reads "your place" on Memories, and the
# companion is told "the user's place" (memory/records.py as_told).
AT_YOURS = 'your place'
CAME_HOME = "you were at the user's place with them"
# A companion's own home (companion/story_homes.py): the user came over, however the two got there.
CAME_THEIRS = 'the user was over at your place with you'
NOW_THEIRS = '- Right now the user is over at your place with you, in person. {talk}'
TOLD = ('- {when}, {came}, and the two of you spent time together in person. It really happened, and you remember '
        'it. You are apart again now, texting.')
# A plan played in the Story (companion/story_plans.py): the 'together' section already says what and where, and
# while it is still going on they are not apart.
TOLD_PLAN = ('- {when}, at {place}, the two of you talked face to face, on the plan you had made. It really '
             'happened, and you remember it.')
# A visit before the latest one, or any that is over while another goes on: where the two are now is not its to say.
APART = ' You are apart again now, texting.'
ENDED = ' How it ended, in the words that were said:'
SAID = ' The latest of what was said:'
# A visit still going on (`going`): they are with the user right now, so their chat is face to face, as on an outing
# (companion/life/outings.py IN_PERSON). A/B in project files companion-story-together/ab: of 100 replies each, the
# chat treated the two as together in 33 told "apart again now" and in 99 told this; a sentence more ("the same
# moment, not a new meeting") bought nothing.
NOW = '- Right now you are with the user at {place}, in person. {came} {talk}'
NOW_HOME = "- Right now you are at the user's place with them, in person. {talk}"
NOW_CAME = {'user': 'They came by while you were {doing}.', 'them': 'You came by and found them there.'}
# The two of them went there together (companion/story_partings.py), in place of who came to whom.
CAME_ALONG = 'you and the user went to {place} together'
NOW_ALONG = 'The two of you came here together.'
# They came to the user there, by the story's own lines (companion/story_arrivals.py).
CAME_JOINED = 'you came to {place} to be with the user'
NOW_JOINED = 'They were there first, and you came to be with them.'


def counts(connection) -> bool:
    """Whether scenes count at all (Settings > Realism > Story scenes count)."""
    row = optional(connection, 'SELECT story_counts FROM life_settings WHERE id=1')
    return ACTIVE and (bool(row['story_counts']) if row else True)


def open_visits(connection) -> list[dict]:
    return many(connection, 'SELECT * FROM story_visits WHERE ended_at IS NULL ORDER BY started_at')


def going(connection, companion: dict, now: datetime) -> dict | None:
    """A companion's visit that is going on right now, for their chat ("With you at Club Charles, in Story"): open,
    with them still in the scene and something said lately. One that has gone quiet is over, whether or not `settle`
    has closed it yet."""
    if not counts(connection):
        return None
    visit = optional(connection, 'SELECT v.* FROM story_visits v JOIN story_cast c ON c.companion_id=v.companion_id '
                     'WHERE v.companion_id=? AND v.timeline_id=? AND v.ended_at IS NULL ORDER BY v.started_at DESC '
                     'LIMIT 1', (companion['id'], companion['active_timeline_id']))
    return visit if visit and now - parse(visit['last_at']) <= IDLE else None


def beside(connection, companion: dict, now: datetime) -> bool:
    """Whether they are in the scene with the user, also before a word is said to them ("Sett is here."): nobody
    texts someone standing next to them (companion/life/openers.py). A scene that has gone quiet is over."""
    if not counts(connection):
        return False
    if going(connection, companion, now):
        return True
    there = optional(connection, 'SELECT 1 FROM story_cast WHERE companion_id=?', (companion['id'],))
    latest = there and optional(connection, 'SELECT created_at FROM story_messages ORDER BY seq DESC LIMIT 1')
    return bool(latest) and now - parse(latest['created_at']) <= IDLE


def texts_first(connection, companion_id: str, now: datetime) -> None:
    """They are in the scene with the user from now on: a reply to an earlier text that was waiting for them to be free
    (companion/life/pacing.py) reached the user just before, so that it never lands while they are side by side. The
    tester's had one six minutes into the scene (2026-12-28). It makes no notification of its own."""
    companion = by_id(connection, companion_id) if counts(connection) else None
    if companion:
        connection.execute("UPDATE messages SET held_until=MAX(created_at, ?), held_notified=? WHERE timeline_id=? AND "
                           "role='companion' AND held_until>? AND superseded_at IS NULL",
                           (stamp(now - JUST_BEFORE), stamp(now), companion['active_timeline_id'], stamp(now)))


def header(visit: dict) -> str:
    """The line in their chat's header while a visit goes on, worded as an outing's is (companion/life/status.py):
    'Together at Club Charles', 'At your place'."""
    from companion.life.together import TOGETHER_AT
    if at_theirs(visit):
        return f"At {visit['place_name']}"  # "At Sett's place", as a visit asked for in the chat reads.
    return 'At your place' if visit['place_name'] == AT_YOURS else f"{TOGETHER_AT}{visit['place_name']}"


def at_theirs(visit: dict) -> bool:
    """Whether a visit was at the companion's own home (companion/story_homes.py)."""
    from companion import story_homes
    return bool(visit.get('place_id')) and story_homes.host_id(visit['place_id']) == visit.get('companion_id')


# While the scene goes on ----------------------------------------------------------------------------

def start(connection, item: dict, user: dict, view: dict, now: datetime) -> dict:
    companion, visit_id = item['companion'], identifier()
    stay = optional(connection, 'SELECT since_seq FROM story_cast WHERE companion_id=?', (item['id'],))
    came = 'user' if story_cast.here_first(connection, stay['since_seq'] if stay else 0) else 'them'
    along = int(item.get('along') or 0)  # They came here with the user, or to them (companion/story_partings.py).
    day = now.astimezone(zone(companion['version']['timezone'])).date().isoformat()
    connection.execute(
        'INSERT INTO story_visits (id, companion_id, timeline_id, city_id, place_id, place_name, doing, came, '
        'local_date, first_seq, last_seq, started_at, last_at, outing_id, along) VALUES '
        '(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (visit_id, item['id'], companion['active_timeline_id'], view['city']['id'], view['place']['id'],
         AT_YOURS if view['place'].get('home') else view['place']['name'], item['doing'], came, day, user['seq'],
         user['seq'], stamp(now), stamp(now),
         item['plan']['id'] if item.get('plan') else None, along))
    texts_first(connection, item['id'], now)
    return optional(connection, 'SELECT * FROM story_visits WHERE id=?', (visit_id,))


def arrived(connection, line: dict, view: dict, came: set[str], now: datetime) -> None:
    """The user picked somewhere else to go and these companions came along (companion/story_partings.py): their
    time together goes on at the new place from the story's own line for it, so their chat knows where the two are
    before anything more is said."""
    if counts(connection):
        for item in view['companions']:
            if item['id'] in came:
                start(connection, item, line, view, now)


def said(connection, user: dict, view: dict, now: datetime) -> None:
    """The user's line was just saved with these companions in the scene: each one's visit opens or goes on, and
    a line meant for one of them is read for a relationship step before anyone answers it."""
    if not counts(connection):
        return
    settle(connection, now, keep={item['id'] for item in view['companions']})
    if in_character.out_of_character(user['text']):
        return
    going = {visit['companion_id']: visit for visit in open_visits(connection)}
    spoken_to = {item['id'] for item in story_cast.speakers(view['companions'], view['people'], user['text'])}
    for item in view['companions']:
        visit = going.get(item['id'])
        if visit and (visit['place_id'] != view['place']['id'] or
                      visit['timeline_id'] != item['companion']['active_timeline_id']):
            close(connection, visit, now)
            visit = None
        visit = visit or start(connection, item, user, view, now)
        connection.execute('UPDATE story_visits SET last_seq=?, last_at=?, said=said+? WHERE id=?',
                           (user['seq'], stamp(now), int(item['id'] in spoken_to), visit['id']))
    target = meant_for(view['companions'], spoken_to, user['text'])
    if target:
        from companion.life import steps
        first_kiss(connection, target['companion'], user['text'], now)
        steps.said_in_person(connection, target['companion'], user, last_line(connection, target['id'], user['seq']))
    # What it tells them is remembered, and the one it is meant for feels it (companion/story_said.py).
    story_said.user_line(connection, user, [item for item in view['companions'] if item['id'] in spoken_to], target, now)


def said_again(connection, user: dict, old_text: str, view: dict, now: datetime) -> None:
    """The user's latest line was changed (companion/story_again.py): whoever the old words were said to no longer
    counts them, and the new words are read as a new line is. A relationship step the old words settled stays
    settled (steps.said_in_person reads a line once), and what they told a companion stays remembered until the new
    words correct it."""
    if counts(connection) and not in_character.out_of_character(old_text):
        for item in story_cast.speakers(view['companions'], view['people'], old_text):
            connection.execute('UPDATE story_visits SET said=MAX(said - 1, 0) WHERE companion_id=? AND ended_at IS NULL '
                               'AND last_seq>=?', (item['id'], user['seq']))
    said(connection, user, view, now)


def meant_for(present: list[dict], spoken_to: set[str], text: str) -> dict | None:
    """The one companion a line is said to: the only one there, or the only one it names."""
    found = [item for item in present if item['id'] in spoken_to]
    if len(found) > 1:
        found = [item for item in found if story_cast.named(item, text)]
    return found[0] if len(found) == 1 else None


def last_line(connection, companion_id: str, before_seq: int) -> str:
    """Their latest own line in the scene before this one, or ''."""
    row = optional(connection, "SELECT text FROM story_messages WHERE role=? AND speaker=? AND status='complete' AND "
                   'seq<? ORDER BY seq DESC LIMIT 1', (story_cast.ROLE, companion_id, before_seq))
    return row['text'] if row else ''


def heard(connection, line: dict, now: datetime) -> None:
    """A companion's own line was just saved: their visit runs up to it, and what they said can make up."""
    if line['status'] == 'complete':
        connection.execute('UPDATE story_visits SET last_seq=MAX(last_seq, ?), last_at=? WHERE companion_id=? AND '
                           'ended_at IS NULL', (line['seq'], stamp(now), line['speaker']))
        if counts(connection) and (companion := by_id(connection, line['speaker'])):
            story_said.their_line(connection, companion, line, now)
            first_kiss(connection, companion, line['text'], now)


def first_kiss(connection, companion: dict, text: str, now: datetime) -> None:
    """A line of either of them while the companion is in the scene with the user: a first kiss in it is kept as a
    shared memory, with where it was (companion/life/firsts.py)."""
    from companion.life import firsts
    visit = optional(connection, 'SELECT place_name FROM story_visits WHERE companion_id=? AND ended_at IS NULL',
                     (companion['id'],))
    if visit:
        firsts.first_kiss(connection, companion, text, visit['place_name'], now)


def fresh_lines(connection, companion: dict, user: dict, now: datetime) -> list[tuple[str, str]]:
    """For their own line in the scene: a step the user's line just settled (companion/life/steps.py)."""
    if not counts(connection):
        return []
    from companion.life import steps
    return [(identity, text.removeprefix('- ')) for identity, text in
            steps.fresh_lines(connection, companion, now, {user['id']})]


# Whose moment a line is -----------------------------------------------------------------------------

def there(connection, rows: list[dict]) -> dict[str, list[str]]:
    """{reply id: the companions who were there for it}, for "Keep as a shared moment": whoever was in the scene for
    the user's line it answers, by their visit, by being here since, or by having answered it. A line said to one of
    them alone (companion/story_private.py), and its replies, are that one's only."""
    lines = {row['id']: row for row in many(
        connection, "SELECT id, seq, created_at, private_for FROM story_messages WHERE role='user'")}
    visits, cast = many(connection, 'SELECT * FROM story_visits'), many(connection, 'SELECT * FROM story_cast')
    replies = [row for row in rows if row['role'] in ('narrator', story_cast.ROLE) and row['status'] == 'complete']
    answered = {}
    for row in replies:
        if row['speaker']:
            answered.setdefault(row['reply_to'], []).append(row['speaker'])
    found = {}
    for row in replies:
        line = lines.get(row['reply_to'])
        here = answered.get(row['reply_to'], [])
        if line and line['private_for'] in (None, story_private.UNKNOWN):
            here = [*here, *(visit['companion_id'] for visit in visits if during(visit, line)),
                    *(stay['companion_id'] for stay in cast if stay['since_seq'] < line['seq'])]
        elif line and row['role'] == 'narrator':
            kind, _, who = line['private_for'].partition(':')
            here = [who] if kind == 'companion' else []
        found[row['id']] = list(dict.fromkeys([row['speaker'], *here] if row['speaker'] else here))
    return found


def during(visit: dict, line: dict) -> bool:
    """Whether a line of the user's was said during a visit: by its number and its time, since the numbers start again
    once the pages are cleared."""
    return visit['first_seq'] <= line['seq'] <= visit['last_seq'] and \
        parse(visit['started_at']) - SLACK <= parse(line['created_at']) <= parse(visit['last_at'])


# When it ends ---------------------------------------------------------------------------------------

def lines_of(connection, visit: dict) -> list[dict]:
    """What the two of them said during the visit: the user's lines and the companion's own, in order. A line the
    user meant for someone else alone (companion/story_private.py) is not theirs to be told: their chat had "you
    backed the other guy" from a bet whispered to the stagehand. One the rules can't place is theirs only when they
    answered it."""
    theirs = story_private.kept({'who': {'kind': 'companion', 'id': visit['companion_id']}})
    own = (story_cast.ROLE, visit['companion_id'])
    return many(connection, "SELECT id, role, text, created_at FROM story_messages line WHERE seq>=? AND seq<=? AND status='complete' AND "
                "hidden=0 AND ((role=? AND speaker=?) OR (role='user' AND (private_for IS NULL OR private_for=? OR "
                "(private_for=? AND EXISTS (SELECT 1 FROM story_messages answer WHERE answer.reply_to=line.id AND "
                "answer.role=? AND answer.speaker=? AND answer.status='complete'))))) ORDER BY seq",
                (visit['first_seq'], visit['last_seq'], *own, theirs, story_private.UNKNOWN, *own))


def excerpt(lines: list[dict]) -> list[dict]:
    kept = [line for line in lines if not in_character.out_of_character(line['text'])][-EXCERPT_LINES:]
    return [{'who': 'user' if line['role'] == 'user' else 'you', 'text': clipped(line['text'])} for line in kept]


def clipped(text: str, spoken: bool = True, length: int = LINE_CHARS) -> str:
    """A line short enough to tell. One too long keeps what was said out loud: a paragraph of what someone did used
    to be cut before the words that mattered ("you know it is hard for me to meet strangers"). A text is not a
    scene's line (spoken False): a word in quotes there is no more what was said than the rest."""
    text = ' '.join(text.split())
    if len(text) <= length:
        return text
    if spoken:
        text = ' … '.join(found.group(0) for found in SPOKEN.finditer(text)) or text
    return text if len(text) <= length else text[:length - 1].rstrip() + '…'


def close(connection, visit: dict, now: datetime) -> None:
    """The visit is over: what was said at the end is kept for their chat, and a real exchange is remembered."""
    lines = lines_of(connection, visit)
    spoke = sum(line['role'] != 'user' for line in lines)
    ended = min(stamp(now), stamp(parse(visit['last_at']) + IDLE))
    # A plan leaves its own memory when it ends (companion/life/outings.py): the visit adds none.
    memory_id = remember(connection, visit) if visit['said'] >= MEMORY_SAID and spoke and not visit['outing_id'] else None
    connection.execute('UPDATE story_visits SET ended_at=?, heard=?, excerpt=?, memory_id=? WHERE id=?',
                       (ended, spoke, encode(excerpt(lines)), memory_id, visit['id']))


def reopen(connection, visit_id: str) -> None:
    """The user stayed after all (companion/story_walk.py `stay`): the visit that ended with their going goes on. A
    moment it left stays, and is the same one when it ends again (`remember`: one a day)."""
    connection.execute("UPDATE story_visits SET ended_at=NULL, excerpt='[]' WHERE id=?", (visit_id,))


def remember(connection, visit: dict) -> str | None:
    """The shared moment a visit leaves, one a day for each companion: a second visit that day is part of it."""
    from companion.memory import records
    companion = by_id(connection, visit['companion_id'])
    if companion is None or companion['active_timeline_id'] != visit['timeline_id']:
        return None
    earlier = optional(connection, 'SELECT memory_id FROM story_visits WHERE companion_id=? AND timeline_id=? AND '
                       'local_date=? AND memory_id IS NOT NULL LIMIT 1',
                       (visit['companion_id'], visit['timeline_id'], visit['local_date']))
    if earlier:
        return earlier['memory_id']
    fields = {**memory_text(visit, companion['version']['definition']['name'].split()[0]), 'layer': 'shared_experience',
              'stated_at': visit['last_at'], 'applies_from': None, 'applies_until': None}
    memory, _created = records.insert(connection, companion, fields, now=visit['last_at'], origin='automatic')
    return memory['id']


def memory_text(visit: dict, name: str) -> dict:
    """{subject, value} as the user reads it on Memories and the scrapbook: "you" is the user and the companion
    goes by their first name; the companion reads it the other way round (memory/records.py as_told). Plain, with
    no date (Iris: the card's own line says "In Story" and when), so time at the same place again is the same
    moment (records.find_duplicate): one for each place they have been together."""
    if visit['place_name'] == AT_YOURS:  # Named in the subject too, so it turns round whole for the companion.
        return {'subject': f'In person with {name} at {AT_YOURS}',
                'value': f'{name} and you spent time together at {AT_YOURS}.'}
    return {'subject': f"In person at {visit['place_name']}",
            'value': f"{name} and you spent time together at {visit['place_name']}."}


def settle(connection, now: datetime, keep: set[str] | None = None) -> int:
    """Close the visits that are over: the companion is no longer in the scene (`keep` is who is, when the caller
    knows; else `story_cast` says), or nothing has been said for a while. Returns how many closed."""
    if keep is None:
        keep = {row['companion_id'] for row in many(connection, 'SELECT companion_id FROM story_cast')}
    done = [visit for visit in open_visits(connection)
            if visit['companion_id'] not in keep or now - parse(visit['last_at']) > IDLE]
    for visit in done:
        close(connection, visit, now)
    return len(done)


def close_all(connection, now: datetime) -> None:
    """The user went somewhere else or cleared the pages: every visit ends here, before the lines can go."""
    for visit in open_visits(connection):
        close(connection, visit, now)


# What counts ----------------------------------------------------------------------------------------

def talk_days(connection, timeline_id: str, since: str | None, timezone) -> set[str]:
    """The local dates the user talked with them in person, for closeness (companion/memory/closeness.py)."""
    if not counts(connection):
        return set()
    rows = many(connection, 'SELECT started_at FROM story_visits WHERE timeline_id=? AND said>0 AND started_at>=?',
                (timeline_id, since or ''))
    return {parse(row['started_at']).astimezone(timezone).date().isoformat() for row in rows}


# What their chat is told ------------------------------------------------------------------------------

def when_text(ended: datetime, now: datetime, timezone) -> str:
    then, today = ended.astimezone(timezone), now.astimezone(timezone).date()
    days = (today - then.date()).days
    day = 'Earlier today' if days == 0 else 'Yesterday' if days == 1 else f'On {then:%A}'
    return f'{day}, around {then:%H:%M}'


def told_text(visit: dict, lines: list[dict], now: datetime, timezone, apart: bool = True) -> str:
    when = when_text(parse(visit['ended_at'] or visit['last_at']), now, timezone)
    if visit['outing_id']:
        text = TOLD_PLAN.format(when=when, place=visit['place_name'])
    else:
        came = CAME_THEIRS if at_theirs(visit) else CAME_HOME if visit['place_name'] == AT_YOURS else came_text(visit)
        text = TOLD.format(when=when, came=came)
        text = text if apart else text.removesuffix(APART)
    if not lines:
        return text
    said_lines = '\n'.join(f"  {'The user' if line['who'] == 'user' else 'You'}: {line['text']}" for line in lines)
    return f"{text}{ENDED if visit['ended_at'] or not visit['outing_id'] else SAID}\n{said_lines}"


def came_text(visit: dict) -> str:
    """Who came to whom at a place in town, or that the two went there together."""
    if visit.get('along'):
        return (CAME_JOINED if visit['along'] == story_partings.JOINED else CAME_ALONG).format(place=visit['place_name'])
    return CAME[visit['came']].format(place=visit['place_name'], doing=DOING.get(visit['doing'], 'there on your own time'))


def now_text(visit: dict, lines: list[dict]) -> str:
    """What their chat is told while the visit is going on: where the two of them are right now, in person, and the
    latest of what was said there."""
    from companion.life.outings import IN_PERSON
    if at_theirs(visit):
        text = NOW_THEIRS.format(talk=IN_PERSON)
    elif visit['place_name'] == AT_YOURS:
        text = NOW_HOME.format(talk=IN_PERSON)
    else:
        came = NOW_JOINED if visit.get('along') == story_partings.JOINED else NOW_ALONG if visit.get('along') else \
            NOW_CAME[visit['came']].format(doing=DOING.get(visit['doing'], 'there on your own time'))
        text = NOW.format(place=visit['place_name'], came=came, talk=IN_PERSON)
    if not lines:
        return text
    said_lines = '\n'.join(f"  {'The user' if line['who'] == 'user' else 'You'}: {line['text']}" for line in lines)
    return f'{text}{SAID}\n{said_lines}'


def context_lines(connection, companion: dict, now: datetime) -> list[tuple[str, str]]:
    """(identity, line) for the 'where' section of their 1:1 chat: the visits of the last day or so, oldest first,
    then the one going on right now. A plan played in the Story keeps its own line: its 'together' section says the
    rest."""
    if not counts(connection):
        return []
    here = going(connection, companion, now)
    current = []
    if here and not here['outing_id']:
        lines = excerpt(lines_of(connection, here))
        current = [(f"story-now:{here['id']}:{len(lines)}", now_text(here, lines))]
    visits = many(connection, 'SELECT * FROM story_visits WHERE companion_id=? AND timeline_id=? AND said>0 '
                  'ORDER BY last_at DESC LIMIT ?', (companion['id'], companion['active_timeline_id'], EARLIER + 2))
    timezone, told = zone(companion['version']['timezone']), []
    for visit in visits:
        if current and visit['id'] == here['id']:
            continue
        if now - parse(visit['ended_at'] or visit['last_at']) > TOLD_FOR or len(told) > EARLIER - len(current):
            break
        told += told_line(connection, visit, now, timezone, latest=not told and not current)
    return told[::-1] + current


def scene_lines(connection, companion: dict, now: datetime) -> list[tuple[str, str]]:
    """For their own line in a scene: the visits of the last day or so that were over before they came into it. A later
    scene used to be told nothing of the one before."""
    stay = optional(connection, 'SELECT joined_at FROM story_cast WHERE companion_id=?', (companion['id'],))
    if not counts(connection) or stay is None:
        return []
    visits = many(connection, 'SELECT * FROM story_visits WHERE companion_id=? AND timeline_id=? AND said>0 AND ended_at '
                  'IS NOT NULL AND last_at<? AND last_at>=? ORDER BY last_at DESC LIMIT ?',
                  (companion['id'], companion['active_timeline_id'], stay['joined_at'], stamp(now - TOLD_FOR), EARLIER))
    timezone, told = zone(companion['version']['timezone']), []
    for visit in visits:
        told += told_line(connection, visit, now, timezone, latest=not told)
    return [(identity, text.replace(APART, '').removeprefix('- ')) for identity, text in told[::-1]]


def told_line(connection, visit: dict, now: datetime, timezone, latest: bool) -> list[tuple[str, str]]:
    """What their chat is told of one visit: the latest one whole, an earlier one by its last lines."""
    lines = decode(visit['excerpt']) if visit['ended_at'] else excerpt(lines_of(connection, visit))
    if not visit['ended_at'] and not any(line['who'] == 'you' for line in lines):
        return []  # Still going on and they have not said a word yet: nothing to remember.
    if visit['ended_at'] and not visit['heard']:
        return []
    lines = lines if latest else lines[-EARLIER_LINES:]
    return [(f"story-visit:{visit['id']}:{len(lines)}", told_text(visit, lines, now, timezone, apart=latest))]


# In their chat ---------------------------------------------------------------------------------------

CHAT_LINES = 60
SAME_LINE = timedelta(minutes=1)


def chat_lines(connection, companion: dict) -> list[dict]:
    """The visits that are over, for one line each in their 1:1 chat at the point it happened: "In Story at Club
    Charles · 2:06 to 2:31 PM · Read it" (docs/story.md, "Scenes count"). Only a visit with something said to them, and
    only while scenes count. `from` and `until` are the moments it began and the last thing was said: the chat shows
    them on the clock its own stamps are on (Iris). `at` is the same last moment, for placing it. `chapter` is the Story chapter it can be read in
    (companion/story_chapters.py), or None once its lines are cleared or further back than the Story shows."""
    if not counts(connection):
        return []
    from companion import story, story_chapters
    rows = many(connection, 'SELECT * FROM story_visits WHERE companion_id=? AND timeline_id=? AND said>0 AND '
                'ended_at IS NOT NULL ORDER BY last_at DESC LIMIT ?', (companion['id'], companion['active_timeline_id'], CHAT_LINES))
    if not rows:
        return []
    starts = story_chapters.marks(connection, parse(rows[0]['last_at']))[0]
    shown = many(connection, 'SELECT seq, created_at FROM story_messages ORDER BY seq DESC LIMIT ?', (story.HISTORY_LIMIT,))
    written = {row['seq']: parse(row['created_at']) for row in shown}

    def chapter(visit: dict) -> int | None:
        # The same line, not one that took its number after the pages were cleared.
        line = written.get(visit['first_seq'])
        same = line is not None and abs(line - parse(visit['started_at'])) <= SAME_LINE
        return story_chapters.number(starts, visit['first_seq']) if same else None

    return [{'id': visit['id'], 'at': visit['last_at'], 'place': visit['place_name'], 'from': visit['started_at'],
             'until': visit['last_at'], 'chapter': chapter(visit)} for visit in reversed(rows)]
