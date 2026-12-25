"""Who knows who (Hit List #44): everyone in the world the user has met or heard about, and how they are tied.

Nothing here is stored or asked of a model. The web is read from what the app already keeps: the companions
and their ties to each other (companion/memory/pairs.py), each companion's circle and how its members know
each other (companion/life/circle.py), someone one companion's circle shares with another
(companion/life/shared_people.py), someone met who is part of a companion's life
(companion/life/known_people.py), people met through them (companion/life/network.py), townsfolk met
around town (companion/life/encounters.py), the people the user has told a companion about
(companion/memory/people.py), who in a circle knows the user (companion/life/knows_you.py), Matchlight matches
(companion/dating.py) and people the user met in Story mode, who have met a companion who was in the scene too
(companion/story_people.py). Secrets, closeness and moods are left out, so the web shows only who knows who.

`start` on a node is the first name of someone the user can start talking to (companion/cast.py `candidate`): a match,
someone the companion whose chat is open has met around town, or someone met in the Story, while they are still here.
`same_as` is a companion made apart from them who may be them (companion/same_person.py): {id, name}.

A node is {id, name, kind, detail, hood, companion_id?, main?, start?, same_as?}; a link is {source, target, label, kind}.
Townsfolk and network people keep their keys as ids, so someone two companions met is one node.
"""
from companion import same_person, story_people
from companion.characters import main_id
from companion.clock import zone
from companion.database import many
from companion.errors import DomainError
from companion.life import circle, encounters, known_people, knows_you, network, shared_people
from companion.memory import pairs
from companion.world import townsfolk, turnover

YOU = 'you'
# How a relation word reads as a kind of tie, for the web's line styles and filters.
KINDS = {'family': {'mom', 'dad', 'parent', 'sister', 'brother', 'sibling', 'cousin', 'family', 'married', 'partners',
                    'divorced', 'separated', 'aunt', 'uncle', 'grandma', 'grandpa', 'son', 'daughter', 'mum', 'father', 'mother'},
         'partner': {'partner', 'girlfriend', 'boyfriend', 'husband', 'wife', 'spouse', 'match'},
         'work': {'coworker', 'coworkers', 'boss', 'colleague'},
         'neighbor': {'neighbor', 'roommate', 'roommate from years ago'},
         'ex': {'ex'}}


def kind_of(label: str) -> str:
    words = label.lower().replace('-', ' ')
    for kind, names in KINDS.items():
        if words in names or any(word in names for word in words.split()):
            return kind
    return 'friend' if 'friend' in words or 'buddy' in words else 'met'


class Web:
    """Nodes by id and links by unordered pair; a second link between the same two people is dropped.
    `became`: the companion's node for each person who became one, so they are one person here too. `apart`: the
    companions who are nobody from town (companion/same_person.py)."""

    def __init__(self, became: dict[str, str] | None = None, apart: list[dict] | None = None):
        self.became, self.apart = became or {}, apart or []
        self.nodes: dict[str, dict] = {}
        self.links: dict[tuple[str, str], dict] = {}

    def add(self, node_id: str, name: str, kind: str, detail: str = '', hood: str = '', **extra):
        if self.became.get(node_id, node_id) not in self.nodes:
            self.nodes[node_id] = {'id': node_id, 'name': name, 'kind': kind, 'detail': detail, 'hood': hood, **extra}

    def start(self, sheet: dict, data: dict):
        node_id, first = sheet['key'], sheet['name']
        if node_id in self.nodes:
            same_as = same_person.offered(data, sheet, self.apart)
            self.nodes[node_id] |= {'start': first} | ({'same_as': same_as} if same_as else {})

    def link(self, a: str, b: str, label: str, kind: str | None = None):
        a, b = self.became.get(a, a), self.became.get(b, b)
        pair = tuple(sorted((a, b)))
        if a != b and a in self.nodes and b in self.nodes and pair not in self.links:
            self.links[pair] = {'source': a, 'target': b, 'label': label, 'kind': kind or kind_of(label)}

    def view(self) -> dict:
        return {'nodes': list(self.nodes.values()), 'links': list(self.links.values())}


def companions(connection) -> list[dict]:
    from companion.characters import by_id
    rows = many(connection, 'SELECT id FROM companions WHERE active_version_id IS NOT NULL '
                'ORDER BY slot IS NULL, stepped_back_at DESC')
    return [found for row in rows if (found := by_id(connection, row['id']))]


def build(connection, now) -> dict:
    cast, main = companions(connection), main_id(connection)
    web = Web({companion['townsfolk_key']: pairs.companion_key(companion['id']) for companion in cast
               if companion['townsfolk_key']}, same_person.apart(connection))
    persona = connection.execute('SELECT name FROM persona WHERE id=1').fetchone()
    web.add(YOU, (persona and persona['name']) or 'You', 'you')
    for companion in cast:
        key = pairs.companion_key(companion['id'])
        web.add(key, companion['version']['name'], 'companion', '', companion_id=companion['id'],
                main=companion['id'] == main)
        web.link(YOU, key, 'your companion', 'you')
    for companion in cast:  # First, so that "brother" stands where the two have also met around town.
        for person in known_people.in_life(connection, companion, now):
            web.add(person['key'], person['full_name'], 'townsperson' if person['key'].startswith('town:') else 'acquaintance',
                    person['career'] or '', person['neighborhood'] or '')
            web.link(pairs.companion_key(companion['id']), person['key'], person['role'])
    for companion in cast:
        add_companion(connection, web, companion, now)
    for companion in cast:  # Someone from another companion's circle they know too (companion/life/shared_people.py).
        for person in shared_people.shared_with(connection, companion, now):
            web.link(pairs.companion_key(companion['id']), person['key'], person['role'])
    add_yours(connection, web, cast, now)
    for companion in cast:  # Who in their circle knows the user, or has heard of them (companion/life/knows_you.py).
        add_knows_you(web, knows_you.for_circle(connection, companion, now).values())
    for key in knows_you.chatted(connection):  # Townsfolk who were in a group chat with the user.
        if web.nodes.get(key, {}).get('kind') == 'townsperson':
            web.link(key, YOU, 'in a group chat together', 'you')
    return web.view()


def add_knows_you(web: Web, people) -> None:
    """A link from each person to the user: solid when they know the user, dotted when they only know of them."""
    for found in people:
        if found['how']:
            web.link(found['key'], YOU, knows_you.label(found), 'you' if found['how'] == knows_you.KNOWS else 'met')


def add_companion(connection, web: Web, companion: dict, now):
    key = pairs.companion_key(companion['id'])
    for tie in pairs.ties(connection, companion, now):
        web.link(key, pairs.companion_key(tie['companion_id']), tie['how'] or 'know each other', 'friend')
    timeline_id = companion['active_timeline_id']
    add_circle(web, key, circle.people(connection, timeline_id), circle.voice_of(connection, timeline_id),
               circle.city_of_timeline(connection, timeline_id))
    met = network.acquaintances(connection, timeline_id, now)
    # Everyone first, then the ties: newest come first, so a friend of a friend can be listed before the friend.
    for person in met:
        web.add(person['key'], person['full'], 'acquaintance', person.get('occupation') or '', '')
    for person in met:
        web.link(person['key'], person['key'].rsplit('/', 1)[0], person['relation'])
        web.link(key, person['key'], f"met at {person['occasion']}", 'met')
    known = encounters.known(connection, companion, now)
    add_townsfolk(web, key, known)
    for person in known:
        if companion['slot'] == 1 and not person['key'].startswith('cast:') and not person.get('left'):
            web.start(person, network.city(connection, companion))


def add_circle(web: Web, key: str, rows: list[dict], said: bool | str = False, city: dict | None = None):
    for row in rows:
        person = circle.view(row)
        role = circle.era_word(person['role'], said)  # 'mother' in 1895, 'mum' in London (circle.voice).
        web.add(person['key'], person.get('full_name') or person['name'], 'circle', role)
        found = circle.knowing(row)  # Only one knows the other: the link starts at the one who does.
        if found == 'both':
            web.link(key, person['key'], role)
        else:
            web.link(*((person['key'], key) if found == 'they' else (key, person['key'])), f'{role}, knows of')
    by_id = {row['id']: row['seed'] for row in rows}
    for person_id, known in circle.ties(rows, said in (True, 'older'), city).items():
        for other in known:  # A one-sided tie is linked from the one who knows of the other.
            if other['how'] != 'known by':
                web.link(by_id[person_id], by_id[other['id']], other['how'])


def add_townsfolk(web: Web, key: str, people: list[dict]):
    for person in people:
        if person['key'].startswith('cast:'):
            web.link(key, pairs.normal(person['key']), f"met at {person['place']['name']}", 'met')
            continue
        role = f"{person['role']} at {person['place']['name']}" if person['staff'] else person['role']
        if person.get('left'):  # As far as the companion knows (companion/world/turnover.py).
            role = f"{'formerly ' if person['staff'] else ''}{role}; {turnover.gone_text(person['left']['why'], '')}"
        web.add(person['key'], person['full'], 'townsperson', role, person['neighborhood'])
        web.link(key, person['key'], f"met at {person['first_place']}" if person.get('first_place') else 'met', 'met')
    staff = {}
    for person in people:
        if person['staff'] and not person['key'].startswith('cast:') and not person.get('left'):
            staff.setdefault(person['place']['id'], []).append(person)
    for together in staff.values():
        for index, first in enumerate(together):
            for second in together[index + 1:]:
                web.link(first['key'], second['key'], f"work at {first['place']['name']}", 'work')


def add_yours(connection, web: Web, cast: list[dict], now):
    """The user's own people: those told to a companion, matches, and people met in Story mode."""
    seen = {}
    for companion in cast:
        for person in many(connection, 'SELECT * FROM user_people WHERE companion_id=? ORDER BY created_at, id',
                           (companion['id'],)):
            label = person['name'] or (person['relation'] or 'someone').capitalize()
            node_id = seen.setdefault((label.lower(), (person['relation'] or '').lower()), f"yours:{person['id']}")
            web.add(node_id, label, 'yours', person['relation'] or '')
            web.link(YOU, node_id, person['relation'] or 'someone you know')
    from companion import dating
    for row in many(connection, 'SELECT person_key, town FROM dating_swipes WHERE matched=1'):
        if companion_for(connection, row['person_key']):
            continue  # The match became a companion, who is already in the web.
        try:
            sheet, data = dating.person(connection, row['person_key'], row['town'])
        except DomainError:
            continue  # Their city or place has gone.
        web.add(row['person_key'], sheet['full'], 'match', sheet.get('occupation') or sheet['role'])
        web.link(YOU, row['person_key'], 'match', 'partner')
        if not dating.left(sheet, data):
            web.start(sheet, data)
    add_story_people(connection, web, cast, now)


def add_story_people(connection, web: Web, cast: list[dict], now):
    """The people the user met in Story mode. A companion who was in the scene with the user then has met them too
    (story_people.along): the diners around a date knew the user and not the companion sitting with them. Someone who
    became a companion is in the web as one."""
    from companion import story  # Imported here: it reads this package.
    known = story_people.known(connection)
    for person in known.values():
        web.add(person['key'], person['name'], 'townsperson', 'Met in your story')
        web.link(YOU, person['key'], 'met in your story', 'met')
    for row, sheet, data in story.met(connection, {'known': known}):
        if not townsfolk.gone(sheet, data, now.astimezone(zone(data['timezone'])).date()):
            web.start({**sheet, 'full': row['name']}, data)
    for companion in cast:
        for key, place in story_people.along(connection, companion).items():
            web.link(pairs.companion_key(companion['id']), key, f'met at {place}', 'met')


def companion_for(connection, key: str) -> str | None:
    row = connection.execute('SELECT id FROM companions WHERE townsfolk_key=?', (key,)).fetchone()
    return row and row['id']
