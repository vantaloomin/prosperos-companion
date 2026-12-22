"""A companion's own people in the Story (1.6.4, docs/story.md "A companion's people").

The people in a companion's circle (companion/life/circle.py) have a week of their own in the city, and the Story knew
nothing of them: the primary tester went looking for Sett's mother at the market, the narrator played her with nothing
to go on, and afterwards she was neither someone the user had met nor anyone they could find again (2026-12-22).

- **Where they are** is their own day: the agenda the life sim keeps for them. Out at a place the city has, they are in
  the scene there, by the name and tie the user knows them by ("Lestara, Sett's mom"). At work, at home or asleep they
  are nowhere the story can go. Only grown people who live in the city; someone who became a companion is one there
  (companion/story_cast.py).
- **Called by name:** the user can also write someone in. When their own lines name one of these people, or one of the
  city's well-known people (its notables), who is not there, and the narrator then has that person do or say something,
  it is them: they have met the user, and they are in the scene for as long as the narrator goes on having them in it.
  Being talked about is not being there. Rules read it; nothing is asked of a model.

They are kept in `story_people` like anyone else met, under their person key (`circle:<timeline>:<n>`).
"""
import re
from datetime import datetime, timedelta

from companion import story_people
from companion.characters import by_id
from companion.clock import parse, stamp, zone
from companion.database import decode, many, optional
from companion.life import ages, circle, knows_you
from companion.world import catalog, lifespans, perception, townsfolk

PREFIX = 'circle:'
OUT, WITH_YOU = 'here on their own time', 'here with the user'
# The user's lines read for a name, and the narrator's replies someone stays in the scene for after the last one that
# has them do something.
LINES_READ, REPLIES_KEPT = 60, 3
# A scene nobody has added to for this long is over, as a chapter and a visit are.
QUIET = timedelta(hours=2)
SPEECH = re.compile(r'"[^"]*"|“[^”]*”|«[^»]*»')
# Narration about someone that does not have them there: "Karma is a long way off", "Lestara lives in the Pits".
NOT_THERE = ('is', 'was', 'has', 'as', 'lives', 'works', 'this', 'its', 'his', 'always', 'sometimes', 'perhaps')
# What the last line about someone says when they go.
GOES = ('leaves', 'departs', 'vanishes', 'disappears')


# Who they are -------------------------------------------------------------------------------------

def is_theirs(key: str) -> bool:
    return key.startswith(PREFIX)


def rows(connection, data: dict) -> list[tuple[dict, dict]]:
    """(companion, their person) for everyone in a companion's circle who lives in this city, the main character's
    first. Someone who is a companion in their own right is left out: their own day has them (story_cast.py)."""
    from companion import group_guests, story_cast
    from companion.world import newcomers
    taken = {row['townsfolk_key'] for row in many(connection, 'SELECT townsfolk_key FROM companions '
                                                  'WHERE townsfolk_key IS NOT NULL')}
    found = []
    for companion, _main in story_cast.everyone(connection):
        if newcomers.city_for(connection, companion['version']['definition'])['id'] != data['id']:
            continue
        # Without the pair's own grown children while the adult side is on, as in a group chat.
        found += [(companion, row) for row in group_guests.circle_people(connection, companion)
                  if row['seed'] not in taken and in_town(circle.details_of(row), data)]
    return found


def in_town(details: dict, data: dict) -> bool:
    """Whether they live in this city, are alive, and are grown: nobody younger is in the Story."""
    age = ages.stored_age(details)
    if details.get('late') or not details.get('local') or details.get('city') not in (data['name'], None, '') or not age:
        return False
    life = lifespans.life_age(age, lifespans.lifespan_of(details.get('own_kind') or details.get('folk'), data,
                                                         details.get('lifespan')))
    return life is None or life >= lifespans.ADULT


def sheet_of(data: dict, companion: dict, row: dict) -> dict:
    """Someone in a companion's circle in the shape a townsperson's sheet has, as far as the Story reads one."""
    from companion import group_guests
    details = circle.details_of(row)
    role = circle.era_word(circle.relation(row['role'], details.get('pronouns', '')), circle.voice(data))
    whose = companion['version']['definition']['name'].split()[0]
    kind = details.get('own_kind') or details.get('folk')
    lines = perception.seeded_lines(row['seed'], townsfolk.modern(data))
    return {'key': row['seed'], 'seed': row['seed'], 'name': row['name'].split()[0],
            'full': group_guests.full_name(row, details), 'pronouns': details.get('pronouns') or '',
            'age': details['age'], 'kind': 'circle', 'staff': False, 'role': f"{whose}'s {role}",
            'occupation': (details.get('career') or '').lower(), 'about': (details.get('note') or lines['public']).strip(),
            # Nothing here is seeded about who they love: that is their own page's (companion/life/circle_love.py).
            'love_life': False, 'person_id': row['id'], 'timeline_id': row['timeline_id'], 'host': companion['id'],
            'whose': whose} | ({'folk': kind} if kind and kind != lifespans.HUMAN else {})


def find(connection, data: dict, key: str) -> dict | None:
    """The sheet of the person a `circle:` key names, while they live in this city."""
    return next((sheet_of(data, companion, row) for companion, row in rows(connection, data) if row['seed'] == key), None)


def everyone(connection, data: dict) -> list[dict]:
    return [sheet_of(data, companion, row) for companion, row in rows(connection, data)]


# Where they are -----------------------------------------------------------------------------------

def whereabouts(connection, sheet: dict, data: dict, now: datetime) -> dict:
    """{place, doing} by their own day right now: the place their free time has them, or None at work, at home or
    asleep."""
    row = optional(connection, 'SELECT block, entry FROM life_agenda WHERE timeline_id=? AND subject=? AND starts_at<=? '
                   'AND ends_at>? ORDER BY starts_at DESC LIMIT 1',
                   (sheet['timeline_id'], sheet['person_id'], stamp(now), stamp(now)))
    block = decode(row['block']) if row else {}
    if block.get('kind') == 'sleep':
        return {'place': None, 'doing': 'asleep'}
    if block.get('kind') in ('work', 'study'):
        return {'place': None, 'doing': 'at work'}
    named = (decode(row['entry']) or {}).get('place') if row and row['entry'] else None
    place = catalog.find(data, named.get('id') or '') if isinstance(named, dict) else None
    if place and place in data['places']:
        return {'place': townsfolk.view(place), 'doing': OUT}
    return {'place': None, 'doing': 'at home'}


def here(connection, data: dict, place_id: str, now: datetime, people: list[dict]) -> list[dict]:
    """Everyone from a companion's circle whose own day has them at the place, and whoever the user wrote in there
    (`written_in`), in the shape the Story's other people have. `people` are the townsfolk there already."""
    found, sheets = [], everyone(connection, data)
    for sheet in sheets:
        at = whereabouts(connection, sheet, data, now)
        if at['place'] and at['place']['id'] == place_id:
            found.append({'sheet': sheet, 'mood': '', 'knows': knows(connection, sheet, now), **at})
    there = {person['sheet']['key'] for person in people + found}
    day = now.astimezone(zone(data['timezone'])).date()
    for sheet in written_in(connection, callable_by_name(connection, sheets + notables(data), people), now):
        if sheet['key'] not in there:
            town = not is_theirs(sheet['key'])
            found.append({'sheet': {**sheet, 'age': ages.town_age(connection, sheet, day)} if town else sheet,
                          'place': None, 'doing': WITH_YOU, 'knows': '' if town else knows(connection, sheet, now),
                          'mood': townsfolk.mood_for(sheet, townsfolk.story(sheet, data, day)) if town else ''})
    return found


# What the narrator is told ------------------------------------------------------------------------

def line(person: dict, data: dict, known: dict | None) -> str:
    """Someone from a companion's circle in the narrator's list of who is here."""
    sheet = person['sheet']
    facts = [f"{sheet['role']}: {sheet['full']}", sheet['pronouns'], str(sheet['age']),
             townsfolk.folk_label(data, sheet), person['doing'], sheet['occupation']]
    return (f"- {', '.join(fact for fact in facts if fact)}. {sheet['about'].rstrip('.')}.{'' if known else person['knows']}"
            f"{story_people.remembered(known)}{person.get('note', '')}")


def knows(connection, sheet: dict, now: datetime) -> str:
    """Whether they know the user from elsewhere (companion/life/knows_you.py): Sett has told his mom about them."""
    companion = by_id(connection, sheet['host'])
    how = (knows_you.for_circle(connection, companion, now).get(sheet['person_id']) or {}).get('how')
    return {knows_you.KNOWS: ' Knows the user already.',
            knows_you.KNOWS_OF: f" Knows of the user from {sheet['whose']}."}.get(how, '')


def seen(sheet: dict, reader: str | None = None) -> str:
    """'Lestara, Sett's mom', or 'Lestara, your mom' for Sett (`reader`)."""
    role = sheet['role']
    if reader == sheet['host']:
        role = 'your' + role.removeprefix(f"{sheet['whose']}'s")
    return f"{sheet['name']}, {role}"


# Written in by the user ---------------------------------------------------------------------------

def notables(data: dict) -> list[dict]:
    """The city's well-known people, as townsfolk."""
    you = data.get('you')
    return [sheet for key in townsfolk.notable_keys(data).values() if key != you and (sheet := townsfolk.find(data, key))]


def verbs(sheet: dict, told: str) -> list[str]:
    """The word after each time their name opens or carries a sentence: "Lestara turns", "Lestara, at the stove, says"."""
    return [verb for name in (sheet['full'], sheet['name'])
            for verb in re.findall(rf'(?<![\w-]){re.escape(name)}(?:, [^.!?"]{{1,80}},)? ([a-z]+)\b', told)]


def acts(sheet: dict, text: str) -> bool:
    """Whether the narrator has them do or say something ("Lestara turns.", '"Well," says Lestara'): their name with a
    verb of its own outside of what anyone says out loud."""
    told = SPEECH.sub('""', text)
    said = any(re.search(rf'""\s*[a-z]+s {re.escape(name)}(?![\w-])', told) for name in (sheet['full'], sheet['name']))
    return said or any(verb.endswith('s') and verb not in NOT_THERE for verb in verbs(sheet, told))


def callable_by_name(connection, sheets: list[dict], people: list[dict]) -> list[dict]:
    """The ones a first name can only mean: not someone who shares it with a companion, with someone in the scene, or
    with someone else the user knows in the Story."""
    from companion import story_cast
    firsts = [sheet['name'] for sheet in sheets] + \
        [companion['version']['definition']['name'].split()[0] for companion, _main in story_cast.everyone(connection)]
    keys = {sheet['key'] for sheet in sheets}
    firsts += [person['sheet']['name'] for person in people if person['sheet']['key'] not in keys]
    firsts += [row['name'].split()[0] for key, row in story_people.known(connection).items() if key not in keys]
    return [sheet for sheet in sheets if firsts.count(sheet['name']) == 1]


def written_in(connection, sheets: list[dict], now: datetime) -> list[dict]:
    """Those of these people the user's own lines have named and the narrator has had do something, at the place the
    story is at, in one of its last few replies there."""
    lines = many(connection, "SELECT role, text, created_at FROM story_messages WHERE status='complete' ORDER BY seq DESC "
                 'LIMIT ?', (LINES_READ,))
    if not lines or now - parse(lines[0]['created_at']) > QUIET:
        return []
    said = ' '.join(row['text'] for row in lines if row['role'] == 'user')
    replies = []
    for row in lines:
        if row['role'] == 'scene' or len(replies) == REPLIES_KEPT:
            break
        replies += [row['text']] if row['role'] == 'narrator' else []
    return [sheet for sheet in sheets if story_people.named(sheet, said) and stays(sheet, replies)]


def stays(sheet: dict, replies: list[str]) -> bool:
    """Whether the newest of these replies (newest first) that has them do something leaves them there."""
    last = next((text for text in replies if acts(sheet, text)), None)
    return last is not None and not set(verbs(sheet, SPEECH.sub('""', last))) & set(GOES)


def candidates(connection, view: dict) -> list[dict]:
    """The people the user may write into this scene: known by name to the user, and not in it already."""
    there = {person['sheet']['key'] for person in view['people']}
    return callable_by_name(connection, [sheet for sheet in everyone(connection, view['data']) + notables(view['data'])
                                         if sheet['key'] not in there], view['people'])


def note(connection, sheets: list[dict], city_id: str, reply: str, now: str, day) -> None:
    """After the narrator's reply to the user's line: whoever the user has named and the reply has there has met the
    user. `sheets` are this scene's `candidates`."""
    said = ' '.join(row['text'] for row in many(
        connection, "SELECT text FROM story_messages WHERE role='user' ORDER BY seq DESC LIMIT ?", (LINES_READ // 2,)))
    meet(connection, sheets, city_id, said, reply, now, day)


def meet(connection, sheets: list[dict], city_id: str, said: str, reply: str, now: str, day) -> None:
    for sheet in sheets:
        if story_people.named(sheet, said) and acts(sheet, reply):
            story_people.meet(connection, sheet, city_id, now, day, story_people.about(sheet, reply))


def catch_up(database) -> None:
    """`look_back`, once for each world."""
    with database.connect() as connection:
        row = optional(connection, 'SELECT looked_back FROM story_scene WHERE id=1')
    if row and not row['looked_back']:
        with database.connect(write=True) as connection:
            look_back(connection)


def look_back(connection) -> None:
    """Whoever the story's pages already have the user meeting this way is met, as of then. Before 1.6.4 nothing kept
    them."""
    from companion import story
    connection.execute('UPDATE story_scene SET looked_back=1 WHERE id=1')
    forgotten = {item['key'] for item in many(connection, 'SELECT key FROM story_forgotten')}
    said, cities = [], {}
    for item in many(connection, "SELECT role, text, city_id, created_at FROM story_messages WHERE status='complete' AND "
                     "role IN ('user', 'narrator') ORDER BY seq"):
        if item['role'] == 'user':
            said = [*said, item['text']][-LINES_READ // 2:]
            continue
        if item['city_id'] not in cities:
            data = story.city_or_none(connection, item['city_id'])
            sheets = callable_by_name(connection, everyone(connection, data) + notables(data), []) if data else []
            cities[item['city_id']] = data, [sheet for sheet in sheets if sheet['key'] not in forgotten]
        data, sheets = cities[item['city_id']]
        if sheets:
            day = parse(item['created_at']).astimezone(zone(data['timezone'])).date()
            meet(connection, sheets, data['id'], ' '.join(said), item['text'], item['created_at'], day)
