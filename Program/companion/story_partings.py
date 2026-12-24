"""Coming along and parting ways in the Story (1.6.1, docs/story.md "Coming along and parting ways"; the primary
tester, 2026-12-09: at the end of a scene with a companion she wanted to go home together, or part ways with one of
two and stay with the other).

A companion the user is with comes along when the story goes somewhere else, whether the user writes the move
("we walk back to my place", companion/life/story_moves.py) or picks it (Go home, the place picker, a card on the
map). Rules decide who that is, and the user can change it for a picked move ("Coming with you" under "Go somewhere
else…"):

- Someone the user has said a line with since they were in the scene, someone there on a plan with the user, and
  someone who already came along from the last place, comes.
- Someone at work at this place stays: they are working. So does someone the user has not said a word to, someone
  in bed at their own home, and everyone when the story goes to another city.
- Someone whose own home the story is at stays there: they live here, and the user going home is the user leaving
  (1.6.2, the primary tester: she walked out of an evening at their place, pressed Go home, and the story read "You
  and Sett arrive home."). The user can still take them along: a tick in "Coming with you", or their own words ("we
  walk down to the harbour").
- Whoever the user leaves behind by their own choice gets the story's line "You and Mira part ways."

Someone who came along is in the scene because the user is (`story_cast.along`), not because their day has them
there: they stay while the scene goes on (`ALONG` after its last line, as long as a visit lasts), and through their
night at the user's own home, until their day takes them out in the morning.

The user can also part ways with someone and stay put (their card in People you know): they are out of the scene
at this place (`story_parted`) until the user goes somewhere else, goes to them, or the scene has gone quiet. Rules
only; no model is asked.
"""
import re
from datetime import datetime, timedelta

from companion import story_cast, story_homes, story_plans
from companion.characters import by_id
from companion.clock import parse
from companion.database import many, optional
from companion.errors import require

# How long after the scene's last line someone who came along with the user stays: as long as a visit lasts
# (companion/story_visits.py IDLE) and a chapter runs (companion/story_chapters.py GAP).
ALONG = timedelta(hours=2)
# What someone who came along is doing there, as the narrator is told after their name (story_cast.SPEAKS).
WITH_USER = 'here with the user; the two of them came here together'
OVERNIGHT = "here with the user, staying the night at the user's home"
# Their own note on how they come to be there (story_cast.chance_lines), in place of who came to whom.
CAME_ALONG = 'You and the user came here together.'
# Someone the story's lines had come to the user (companion/story_arrivals.py): `story_cast.along` until the two go on
# somewhere together.
JOINED = 2
CAME_TO_USER = 'here with the user, who was here first'
CAME_JOINED = 'The user was here first, and you have come to be with them.'
# Their day still has them at work or in bed then, and their notes say so.
LEFT_WORK = ' You left work early to come: you are not at work now, whatever your day says.'
GOT_UP = ' You got up to come: you are not in bed now, whatever your day says.'
OWN_OVERNIGHT = "It is your night, and you are staying over at the user's home with them."
# The story's own lines.
PARTED = 'You and {name} part ways.'
BACK_TO_WORK = '{name} goes back to work.'
# The user's own words for going on by themself: nobody comes along, whoever else the line names.
ALONE = re.compile(r"\b(?:alone|by (?:my|her|him|them)sel(?:f|ves)|on (?:my|her|his|their) own)\b", re.IGNORECASE)


# Who came along -----------------------------------------------------------------------------------

def came_along(row: dict | None, place_id: str) -> bool:
    """Whether a companion in the scene came to this place with the user: kept from the last move, or the story's
    own lines have just walked the two of them on from where they were."""
    return bool(row) and bool(row.get('along') or (row.get('place_id') and row['place_id'] != place_id))


def joined(row: dict | None, place_id: str) -> bool:
    """Whether they came to the user at this place, by the story's own lines (companion/story_arrivals.py)."""
    return bool(row) and row.get('along') == JOINED and row.get('place_id') == place_id


def along_here(connection, companion_id: str, place_id: str) -> int:
    """0, 1 for someone who came here with the user, or JOINED for someone who came to them here."""
    row = optional(connection, 'SELECT * FROM story_cast WHERE companion_id=?', (companion_id,))
    return JOINED if joined(row, place_id) else int(came_along(row, place_id))


def keeps(connection, row: dict, place_id: str, quiet: timedelta, now: datetime) -> str | None:
    """What a companion whose own day has them somewhere else is doing in the scene, or None once they have gone:
    `quiet` is how long ago the scene's last line was."""
    from companion import story  # Imported here: it reads this module.
    if not came_along(row, place_id):
        return story_cast.OWN_TIME if quiet <= story_cast.LINGER else None
    companion = by_id(connection, row['companion_id'])
    if companion and place_id == story.HOME and story_homes.resting(connection, companion, now):
        return OVERNIGHT
    return (CAME_TO_USER if joined(row, place_id) else WITH_USER) if quiet <= ALONG else None


def settle(connection, present: list[dict], place_id: str) -> None:
    """Keep where everyone in the scene is with the user, as the cast is brought in line (story_cast.sync): someone
    still in it from another place came along."""
    for item in present:
        row = optional(connection, 'SELECT * FROM story_cast WHERE companion_id=?', (item['id'],))
        if row and row['place_id'] != place_id:
            connection.execute('UPDATE story_cast SET place_id=?, along=? WHERE companion_id=?',
                               (place_id, int(came_along(row, place_id)), item['id']))


def own_lines(connection, item: dict, now: datetime) -> list[tuple[str, str]] | None:
    """How they come to be here, for their own notes, when they came with the user; None for anyone else."""
    if item.get('along'):
        return [('story:came', OWN_OVERNIGHT if item['doing'] == OVERNIGHT else
                 came_joined(connection, item, now) if item['along'] == JOINED else CAME_ALONG)]
    return None


def came_joined(connection, item: dict, now: datetime) -> str:
    from companion.life import coming_over
    if item['doing'] != story_cast.AT_WORK and coming_over.at_work(connection, item['companion'], now):
        return CAME_JOINED + LEFT_WORK
    return CAME_JOINED + (GOT_UP if story_homes.resting(connection, item['companion'], now) else '')


# Who comes on a picked move ---------------------------------------------------------------------------

def talked(connection, companion_id: str) -> bool:
    """Whether the user has said a line in the story since they were in the scene."""
    return optional(connection, "SELECT 1 FROM story_messages m JOIN story_cast c ON c.companion_id=? WHERE "
                    "m.role='user' AND m.seq>c.since_seq LIMIT 1", (companion_id,)) is not None


def with_you(connection, view: dict) -> list[dict]:
    """Everyone the user is with, as "Go somewhere else…" shows them: someone in the scene they have said a line
    with, who is there on a plan with them, or who came here with them. `coming` is the rules' pick, `working`
    someone at work here, who stays whatever is picked, and `home` their own home when the story can go to it from
    here; `host` someone whose own home this is, who stays unless the user takes them along. Someone the user has not
    said a word to is not with them."""
    homes = {home['host']: home for home in view['homes']}
    result = []
    for item in view['companions']:
        if not (item.get('plan') or item.get('along') or talked(connection, item['id'])):
            continue
        working = item['doing'] == story_cast.AT_WORK
        in_bed = item['doing'] in (story_homes.STAYING, story_homes.WOKEN, OVERNIGHT)
        home, host = homes.get(item['id']), view['place'].get('host') == item['id']
        result.append({'id': item['id'], 'name': item['name'], 'coming': not working and not in_bed and not host,
                       'working': working, 'host': host,
                       'home': {'city_id': view['city']['id'], 'place_id': home['id'], 'name': home['name']}
                       if home and home['id'] != view['place']['id'] else None})
    return result


def choice(connection, view: dict, city_id: str, coming: list[str] | None) -> tuple[list[dict], list[dict]]:
    """(who comes along, who the user parts from) for a picked move: the rules' pick, or the user's own (`coming`,
    companion ids). Nobody at work here comes, and nobody comes to another city. Someone left at their own home is
    parted from as someone unticked is: the two were together, and the user is the one who goes."""
    found = [item for item in with_you(connection, view) if not item['working']]
    if city_id != view['city']['id']:
        return [], []
    bring = [item for item in found if (item['coming'] if coming is None else item['id'] in coming)]
    return bring, [item for item in found if (item['coming'] or item['host']) and item not in bring]


def leave(connection, bring: list[dict]) -> None:
    """The user goes somewhere else: whoever comes along stays in the scene with them, reading on from where they
    came in; everyone else is left where they were. Nobody is parted from at the next place."""
    connection.execute('DELETE FROM story_parted')
    keep = [item['id'] for item in bring]
    marks = ', '.join('?' for _id in keep)
    connection.execute(f'DELETE FROM story_cast WHERE companion_id NOT IN ({marks})', keep)
    connection.execute(f'UPDATE story_cast SET along=1 WHERE companion_id IN ({marks})', keep)


def names(bring: list[dict]) -> str:
    """'You and Mira', 'You, Mira and Sett', or 'You'."""
    return story_cast.names_text(['You', *(item['name'] for item in bring)])


# Parting ways and staying put ---------------------------------------------------------------------------

def parted(connection, place_id: str, now: datetime) -> set[str]:
    """The companions the user parted from at this place, while the scene there is still going on."""
    rows = many(connection, 'SELECT companion_id FROM story_parted WHERE place_id=?', (place_id,))
    latest = optional(connection, 'SELECT created_at FROM story_messages ORDER BY seq DESC LIMIT 1') if rows else None
    return {row['companion_id'] for row in rows} if latest and now - parse(latest['created_at']) <= ALONG else set()


def parted_from(connection, companion_id: str, place_id: str) -> bool:
    return optional(connection, 'SELECT 1 FROM story_parted WHERE companion_id=? AND place_id=?',
                    (companion_id, place_id)) is not None


def part(connection, add, view: dict, companion_id: str, where: dict, now: datetime, stamped: str) -> None:
    """Part ways with someone in the scene and stay put: the story says so, their time with the user ends here, and
    they are out of the scene at this place. Someone at work here goes back to it. `add` is the Story's own."""
    from companion import story_visits
    together = {found['id'] for found in with_you(connection, view)}  # Nobody parts from someone they are not with.
    item = next((item for item in view['companions'] if item['id'] == companion_id and item['id'] in together), None)
    require(item is not None, "They aren't here with you.", 409)
    line = BACK_TO_WORK if item['doing'] == story_cast.AT_WORK else PARTED
    add(connection, stamped, story_cast.NOTE, line.format(name=item['name']), where, speaker=item['id'],
        name=item['name'])
    for visit in story_visits.open_visits(connection):
        if visit['companion_id'] == companion_id:
            story_visits.close(connection, visit, now)
    story_plans.end(connection, companion_id, now)  # A plan the two were on is over.
    connection.execute('DELETE FROM story_cast WHERE companion_id=?', (companion_id,))
    connection.execute('INSERT INTO story_parted (companion_id, place_id, parted_at) VALUES (?, ?, ?) ON CONFLICT'
                       '(companion_id) DO UPDATE SET place_id=excluded.place_id, parted_at=excluded.parted_at',
                       (companion_id, view['place']['id'], stamped))


def back(connection, companion_id: str) -> bool:
    """The user goes to someone they parted from: they are in the scene again. Whether there was anything to undo."""
    return connection.execute('DELETE FROM story_parted WHERE companion_id=?', (companion_id,)).rowcount > 0


# Parting in the user's own words ------------------------------------------------------------------------

def left_by(text: str, present: list[dict], host: str | None = None) -> list[dict]:
    """Who a line that walks the user somewhere else leaves behind (companion/life/story_moves.py `parts`). With one
    companion there, them when the line says the two part. With several, the ones the parting names ("I say
    goodnight to Aphelios and walk home with Sett" leaves Aphelios), everyone when it names nobody or the user goes
    alone, and nobody the line takes along by name ("with Sett"). `host` is the companion whose own home the user is
    walking out of: they stay there unless the line takes them along ("we walk down to the harbour", "Sett comes
    with me")."""
    from companion.life import story_moves
    left = parted_by(text, present)
    told = story_moves.SPEECH.sub(' ', text or '')
    if story_moves.TOGETHER.search(told):
        return left
    return left + [item for item in present if item['id'] == host and item not in left and not taken(item, told)]


def parted_by(text: str, present: list[dict]) -> list[dict]:
    """Who the line's own parting leaves, wherever the story is."""
    from companion.life import story_moves
    told = story_moves.SPEECH.sub(' ', text or '')
    if len(present) < 2 or not story_moves.PARTING.search(text or ''):
        return list(present) if story_moves.parts(text) else []
    if not ALONE.search(text):  # A name in the goodbye itself counts: '"Goodnight, Sam." Mira and I walk home.'
        named = [item for item in present if story_cast.named(item, text) and not taken(item, told)]
        if named:
            return named
    return list(present) if story_moves.parts(text) else []


def taken(item: dict, text: str) -> bool:
    """Whether the line takes them along by name: "with Sett", "Sett and I", "Sett comes with me"."""
    who = '|'.join(re.escape(name) for name in (item['full'], item['name']))
    return re.search(rf"\bwith (?:(?:both|just|only) )?(?:{who})\b|\b(?:{who}) and (?:I|me)\b|\b(?:I|me) and (?:{who})\b|"
                     rf"\b(?:{who})(?: \w+){{0,2}} (?:comes?|coming|walks?|goes|heads?) (?:along|with (?:me|us))\b",
                     text) is not None
