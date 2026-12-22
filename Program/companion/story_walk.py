"""Where the story's own lines have taken the user since the last place was picked (docs/story.md "Going somewhere").

Rules read it from the lines each time (companion/life/story_moves.py). When the latest exchange took the story
somewhere, the story says so in a line of the app's own, right after the narrator's reply: "You arrive at The Great
Pit, The Pits, Ionia.", as it does for a place picked. A tester's header changed by itself with nothing in the story
about it, and she could not tell where the narrator thought she was (1.6.3). The line belongs to the exchange
(`reply_to`): telling the reply again, paging or editing puts it right.

While that line is the story's last, it can be taken back ("Stay at Sett's place", `stay`): the lines so far no longer
move anyone (`story_scene.read_from`), and whoever was with the user there is with them still.
"""
from textwrap import shorten

from companion import in_character, story_again, story_cast, story_homes, story_people, story_visits, story_voice
from companion.clock import stamp
from companion.database import many, optional
from companion.errors import require
from companion.life import story_moves

MARK = '~place'  # Whose line it is: the place's own, never a companion's coming or going (`speaker`).


def read_from(connection) -> int:
    """The last line that moves nobody: the last place picked, or where the user said they stay."""
    picked = optional(connection, "SELECT COALESCE(MAX(seq), 0) AS seq FROM story_messages WHERE role='scene'")['seq']
    stayed = optional(connection, 'SELECT read_from FROM story_scene WHERE id=1')
    return max(picked, stayed['read_from'] if stayed else 0)


def settle(connection, city_id: str, place_id: str, stamped: str, seq: int = 0) -> None:
    """The story is at this place, whatever the lines up to `seq` say. A place picked needs none: its own line says
    from where the lines are read, and the numbers begin again once the pages are cleared."""
    connection.execute('INSERT INTO story_scene (id, city_id, place_id, updated_at, read_from) VALUES (1, ?, ?, ?, ?) '
                       'ON CONFLICT(id) DO UPDATE SET city_id=excluded.city_id, place_id=excluded.place_id, '
                       'updated_at=excluded.updated_at, read_from=excluded.read_from',
                       (city_id, place_id, stamped, seq))


def said_anew(connection, user: dict) -> None:
    """The user's line in new words moves the story by them, also after they stayed on the old ones."""
    connection.execute('UPDATE story_scene SET read_from=MIN(read_from, ?) WHERE id=1', (user['seq'] - 1,))


def lines(connection, before: int | None = None) -> list[dict]:
    """The user's and the narrator's lines that can move the story: all of them, however long ago the place was
    picked. `before` leaves out that line and what came after it. Stepping out of the story ("OOC: …") goes nowhere,
    and neither does the answer to it."""
    rows = many(connection, "SELECT id, seq, role, text, status, reply_to FROM story_messages WHERE role IN ('user', 'narrator') "
                "AND status='complete' AND seq>? AND seq<? ORDER BY seq",
                (read_from(connection), before if before is not None else 1 << 62))
    aside = {row['id'] for row in rows if row['role'] == 'user' and in_character.out_of_character(row['text'])}
    return [row for row in rows if row['id'] not in aside and row['reply_to'] not in aside]


def names(connection) -> tuple[str, ...]:
    """The first names of everyone the user knows: a line that opens on one is about them."""
    return tuple(row['name'].split()[0] for row in story_people.known(connection).values() if row['name']) + \
        tuple(companion['version']['definition']['name'].split()[0] for companion, _main in story_cast.everyone(connection))


def theirs(connection, data: dict) -> dict:
    """The companions' homes a line can walk the story to (companion/story_homes.py), by first name; '' is "your
    place" or "his place" with no name: the home of the one companion who is with the user."""
    homes = {home['host_name']: home for home in story_homes.everyones(connection, data)}
    cast = many(connection, 'SELECT companion_id FROM story_cast')
    with_them = [home for home in homes.values() if len(cast) == 1 and home['host'] == cast[0]['companion_id']]
    return homes | ({'': with_them[0]} if with_them else {})


def place_picked(connection, data: dict) -> dict:
    """The place last picked, or stayed at, before what the lines did since."""
    from companion import story
    return story.place_of(connection, data, story.scene_row(connection)['place_id'])


def walked(connection, data: dict, place: dict, before: int | None = None) -> dict:
    """Where the story's own lines have taken them since `place` was picked: to a place the city has, or a home."""
    from companion import story  # Imported here: it reads this module.
    found = lines(connection, before)
    if not found:
        return place
    return story_moves.place_after(data, place, found, story.home_place(connection, data), names(connection),
                                   theirs(connection, data), story_voice.voice(connection, {}))


# Saying so --------------------------------------------------------------------------------------------------

def marked(connection, user: dict) -> dict | None:
    return optional(connection, 'SELECT * FROM story_messages WHERE reply_to=? AND speaker=?', (user['id'], MARK))


def mark(connection, add, user: dict, now) -> None:
    """The latest exchange's line for where it took the story, brought in line with what is written in it now. `add`
    is the Story's own (companion/story.py)."""
    from companion import story
    row = story.scene_row(connection)
    data = story.city_data(connection, row['city_id'])
    picked = story.place_of(connection, data, row['place_id'])
    was, place = walked(connection, data, picked, user['seq']), walked(connection, data, picked)
    old = marked(connection, user)
    if old and (was['id'] == place['id'] or old['place_id'] != place['id']):
        connection.execute('DELETE FROM story_messages WHERE id=?', (old['id'],))
        old = None
    if old or was['id'] == place['id']:
        return
    cast = {item['companion_id'] for item in many(connection, 'SELECT companion_id FROM story_cast')}
    along = [item for item in story.scene(connection, now)['companions'] if item['id'] in cast]
    add(connection, stamp(now), story_cast.NOTE, story.arrival(data, place, along),
        {'city_id': data['id'], 'place_id': place['id']}, reply_to=user['id'], speaker=MARK)


# Staying ----------------------------------------------------------------------------------------------------

def staying(connection, data: dict) -> dict | None:
    """The place the user can still stay at: where they were before the latest exchange took the story away, while
    nothing has come after it. {'line', 'name', 'home', 'place'}"""
    from companion import story
    user = story_again.latest(connection)
    line = marked(connection, user) if user and story_again.at_the_end(connection, user) else None
    if not line:
        return None
    row = story.scene_row(connection)
    was = walked(connection, data, story.place_of(connection, data, row['place_id']), user['seq'])
    return {'line': line['id'], 'name': was['name'], 'home': bool(was.get('home')), 'place': was, 'user': user}


def stay(connection, add, now) -> None:
    """The user did not go: the story is where it was before the latest exchange, its line about arriving goes, and
    a companion the going had left there is with the user as before, with everything said there."""
    from companion import story
    row = story.scene_row(connection)
    found = staying(connection, story.city_data(connection, row['city_id']))
    require(found is not None, 'The story has gone on since then.', 409)
    place, user = found['place'], found['user']
    connection.execute('DELETE FROM story_messages WHERE id=?', (found['line'],))
    where = {'city_id': row['city_id'], 'place_id': place['id']}
    settle(connection, row['city_id'], place['id'], stamp(now),
           optional(connection, 'SELECT MAX(seq) AS seq FROM story_messages')['seq'])
    rejoin(connection, story.scene(connection, now)['companions'], place, user, stamp(now))
    story_cast.sync(connection, add, story.scene(connection, now)['companions'], stamp(now), where, place['id'])


def rejoin(connection, present: list[dict], place: dict, user: dict, stamped: str) -> None:
    """Whoever the line had left here never left: they are in the scene from where their visit began, not anew."""
    cast = {row['companion_id'] for row in many(connection, 'SELECT companion_id FROM story_cast')}
    for item in present:
        visit = None if item['id'] in cast else optional(
            connection, 'SELECT id, first_seq, along FROM story_visits WHERE companion_id=? AND place_id=? AND '
            'last_seq>=? ORDER BY last_seq DESC LIMIT 1', (item['id'], place['id'], user['seq']))
        if visit:
            connection.execute('INSERT INTO story_cast (companion_id, since_seq, joined_at, place_id, along) VALUES '
                               '(?, ?, ?, ?, ?)', (item['id'], visit['first_seq'] - 1, stamped, place['id'], visit['along']))
            story_visits.reopen(connection, visit['id'])


# Who knows what came before ---------------------------------------------------------------------------------

# The narrator reads the whole story and voices everyone, so someone met at the second place spoke of what was said at
# the first (a tester, 1.6.3). Told only that the rest happened elsewhere, a small model still let it slip; told who is
# new and what they do instead, it did not. The first and last sentences keep the new person from answering what the
# user asks someone who came along (A/B 2026-12-22, project files companion-dove-feedback-v164-story/ab).
ELSEWHERE = ('[Answer as whoever the user is speaking to. If {names} {speaks}: {names} had never met the user before this '
             'place and {knows} only what the user has said and shown here, {since}. Where the user has been, their home, '
             'who is in their life, what they carry and what happened before, {names} {has} no idea of, and would ask, or '
             'speak from their own life. Anyone who came here with the user knows what they were there for.]')
VERBS = {'speaks': 'speak', 'knows': 'know', 'has': 'have'}


def came_here(connection, view: dict, rows: list[dict], latest: dict) -> tuple[int, str] | None:
    """(where in `rows` the story came to this place, how the narrator is told it), or None: it began here. A move in
    the user's own words is from those words on: whoever is met there may have answered them already."""
    picked = place_picked(connection, view['data'])
    if walked(connection, view['data'], picked, latest['seq'])['id'] != view['place']['id']:
        return next((index for index, row in enumerate(rows) if row['id'] == latest['id']), 0), 'in the message above'
    for index in range(len(rows) - 1, -1, -1):
        row = rows[index]
        if row['role'] == 'scene':
            return index, f'since "[{row["text"]}]"'
        if row['speaker'] == MARK:
            at = next((at for at, said in enumerate(rows) if said['id'] == row['reply_to']), None)
            return None if at is None else (at, f'since the user wrote "{shorten(rows[at]["text"], 70, placeholder="…")}"')
    return None


def newly_met(view: dict, came: dict) -> list[str]:
    """The names of the people here the user had not met before `came`, the line they came here with. A companion's
    own people (their sheet's kind is 'circle') are left out: they have heard of the user from the companion."""
    met = {key: person['first_met_at'] for key, person in view['known'].items()}
    return [person['sheet']['full'] for person in view['people'] if person['sheet'].get('kind') != 'circle'
            and met.get(person['sheet']['key'], '9') >= came['created_at']]


def after(connection, chat: list[dict], view: dict, rows: list[dict], latest: dict) -> list[dict]:
    """The narrator's conversation with who is new to the user here, after the user's latest line. Nothing is said
    when everyone here is known from before, or nothing was told before this place."""
    found = came_here(connection, view, rows, latest)
    if not found or not any(row['role'] == 'narrator' for row in rows[:found[0]]) or not chat or chat[-1]['role'] != 'user':
        return chat
    new = newly_met(view, rows[found[0]])
    if not new:
        return chat
    verbs = {one: one if len(new) == 1 else more for one, more in VERBS.items()}
    note = ELSEWHERE.format(names=story_cast.names_text(new), since=found[1], **verbs)
    return [*chat[:-1], {'role': 'user', 'content': f"{chat[-1]['content']}\n\n{note}"}]
