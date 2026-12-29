"""The dating app: the user's profile, the swipe deck of townsfolk, matches, and new companions (docs/dating.md).

Who is on the app, what they are like and whether they like the user back are townsfolk rules
(companion/world/dating.py); this module keeps what the user did: their own profile and the city they are
looking in, who they swiped on, and any dates played out in Story mode. A match can become a companion
through the same path as switching to a townsperson (companion/cast.py), and is then chatted with like any
companion. No companion prompt reads the app itself: a companion never knows who else the user swiped on.

Modern and future cities have a dating app. Older eras have the same thing in period form: a personal
column in the paper (Victorian, steampunk, frontier, the 1920s) or the town matchmaker (medieval and fantasy).
"""
import threading

from companion import observer, same_person, story, story_people
from companion.characters import current
from companion.database import decode, encode, identifier, many, optional, settings
from companion.errors import DomainError, require
from companion.images import backends
from companion.life import ages, encounters, where
from companion.world import catalog, dating, decades, remembered, townsfolk, turnover

# The app's name in modern and future cities: made up, so it is nobody's real app.
APP_NAME = 'Matchlight'
PAUSED = "Matchlight waits while you're just watching. Step in to use it."
DECK_SIZE = 5
# After this many likes in a row that were not returned, the app shows someone who would like the user back next,
# as real apps put likelier matches first. Each person's own yes or no stays theirs (dating.says_yes).
DRY_SPELL = 3
# No two people this close together in the deck have the same distinguishing detail ("striking eyebrows").
APART = 6
DATE_KINDS = ('cafe', 'restaurant', 'bar', 'tavern', 'nightlife', 'park', 'garden', 'museum', 'venue', 'beach',
              'market', 'landmark', 'attraction', 'square', 'trail', 'inn')
COLUMN_ERAS = ('victorian', 'steampunk', 'frontier', 'jazz-age')
# What the user sees, by the kind of matchmaking the city's era has.
SURFACES = {
    'app': {'title': APP_NAME, 'noun': 'a dating app', 'like': 'Like', 'pass': 'Pass',
            'matched': "It's a match", 'missed': 'No match with {name} this time.',
            'empty': 'Nobody new around here right now. Try another city.',
            'tagline': 'Meet people around town.', 'get': 'Get', 'getting': 'Installing…',
            'unseen': 'Your companions never see who you swipe on.'},
    'column': {'title': 'Personal column', 'noun': 'the personal column in the paper', 'like': 'Write to them',
               'pass': 'Turn the page', 'matched': 'A letter came back', 'missed': 'Your last letter went unanswered.',
               'empty': 'No new notices in the paper. Try another city.',
               'tagline': 'Lonely hearts, answered in confidence.', 'get': 'Buy the paper',
               'getting': 'Fetching the paper…', 'unseen': 'Your companions never see who you pass on.'},
    'matchmaker': {'title': 'The matchmaker', 'noun': 'the town matchmaker', 'like': 'Ask for an introduction',
                   'pass': 'Not this one', 'matched': 'They agreed to meet you',
                   'missed': '{name} declined the introduction.',
                   'empty': 'The matchmaker knows nobody else for you here. Try another city.',
                   'tagline': 'She knows everyone worth knowing.', 'get': 'Call on the matchmaker',
                   'getting': 'Knocking at her door…', 'unseen': 'Your companions never see who you pass on.'},
}


# Before dating apps (a modern city's world in a past year, decades.py) Matchlight is a dating website.
APPS_FROM = 2012
SITE = {'noun': 'a dating site', 'get': 'Sign up', 'getting': 'Signing up…',
        'unseen': 'Your companions never see who you pass on.'}
# In the 1990s it is the personals, as the nav already calls it (era_words.json decades).
PERSONALS_UNTIL = 1999
PERSONALS = SITE | {'noun': 'the personals'}


def surface(data: dict) -> str:
    if townsfolk.modern(data):
        return 'app'
    return 'column' if data.get('era') in COLUMN_ERAS else 'matchmaker'


def words(data: dict) -> dict:
    """What the user sees for the city's kind of matchmaking, in its year; `app` when it is a phone app to install
    (the Download glyph, Iris 2026-10-29), not a website, the paper or the matchmaker."""
    kind, year = surface(data), decades.year_of(data)
    if kind != 'app' or not year or year >= APPS_FROM:
        return SURFACES[kind] | {'app': kind == 'app'}
    return SURFACES[kind] | (PERSONALS if year <= PERSONALS_UNTIL else SITE) | {'app': False}


# The user's profile ------------------------------------------------------------------------------------

def profile(connection) -> dict | None:
    row = optional(connection, 'SELECT * FROM dating_profile WHERE id=1')
    return row and {**row, 'interested_in': decode(row['interested_in'])}


def persona(connection) -> dict | None:
    """Who the user is in this world (companion/worlds.py), so the profile starts filled in. The age is in human
    terms, as matching reads it: an elf of 312 starts the profile at 49."""
    row = optional(connection, 'SELECT name, gender, age, about, kind, lifespan FROM persona WHERE id=1')
    if row is None:
        return None
    return {'name': row['name'], 'gender': row['gender'], 'about': row['about'],
            'age': ages.persona_life_age(connection, row) if row['age'] else row['age']}


def default_city(connection) -> str:
    """Where the user lives in this world (companion/life/where.py), else the companion's city, else Baltimore."""
    found = where.your_home(connection)
    return found[0]['id'] if found else story.default_city(connection)


def follow_home(connection, before: str, after: str):
    """Matchlight looks where the user lives until they look somewhere else, so a move takes it along."""
    if before and after and before != after:
        connection.execute("UPDATE dating_profile SET city_id=?, last_answer='' WHERE id=1 AND city_id=?",
                           (after, before))


def looking_in(connection, mine: dict | None) -> dict:
    """The city the user is looking in: the one on their profile, else their own, else the companion's, else
    Baltimore."""
    city_id = (mine or {}).get('city_id') or default_city(connection)
    try:
        return story.city_data(connection, city_id)
    except DomainError:
        return story.city_data(connection, default_city(connection))


def save_profile(database, body: dict) -> dict:
    require(body['age'] >= 18, 'The dating app is for adults: your age must be 18 or more.', 422)
    require(18 <= body['age_min'] <= body['age_max'], 'The ages you are looking for start at 18 at the youngest.', 422)
    with database.connect(write=True) as connection:
        old = profile(connection)
        connection.execute(
            'INSERT INTO dating_profile (id, name, age, gender, interested_in, looking_for, age_min, age_max, bio, '
            'city_id, seed, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET '
            'name=excluded.name, age=excluded.age, gender=excluded.gender, interested_in=excluded.interested_in, '
            'looking_for=excluded.looking_for, age_min=excluded.age_min, age_max=excluded.age_max, bio=excluded.bio, '
            'updated_at=excluded.updated_at',
            (body['name'], body['age'], body['gender'], encode(sorted(set(body['interested_in']))),
             body['looking_for'], body['age_min'], body['age_max'], body['bio'],
             old['city_id'] if old else default_city(connection), old['seed'] if old else identifier(),
             database.now()))
    return state(database)


def installed(database) -> dict:
    """Whether the user has set the app up yet, for the sidebar's badge, and whether it is a phone app there."""
    with database.connect() as connection:
        return {'installed': profile(connection) is not None, 'name': APP_NAME,
                'app': words(looking_in(connection, profile(connection)))['app']}


def uninstall(database) -> dict:
    """Delete the user's profile and every swipe; companions made from matches stay companions."""
    with database.connect(write=True) as connection:
        # Someone who said yes in the user's own story was never the app's to forget (companion/story_pursuit.py).
        connection.execute("DELETE FROM dating_swipes WHERE source='app'")
        connection.execute('DELETE FROM dating_profile')
    return state(database)


def look_in(database, city_id: str) -> dict:
    """Look for people in another city."""
    with database.connect(write=True) as connection:
        require(profile(connection) is not None, 'Set up your profile first.', 409)
        story.city_data(connection, city_id)  # 404 for an unknown city.
        connection.execute("UPDATE dating_profile SET city_id=?, last_answer='', updated_at=? WHERE id=1",
                           (city_id, database.now()))
    return state(database)


# Who is on the app ---------------------------------------------------------------------------------------

_POOLS: dict[tuple, list[tuple[dict, dict]]] = {}
_WORKING = threading.Lock()  # One pool at a time: setup starts it early, and Start looking waits for that one.


def pool(data: dict) -> list[tuple[dict, dict]]:
    """Everyone in the city who is on the app, with their dating details: people at its places, its residents and
    the neighbors who only turn up on the app (townsfolk.APP_MEMBERS). Several thousand people, so it is worked
    out once per city and town; only those looking are named."""
    # Who is in town changes week by week (companion/world/turnover.py), and so do the town's couples
    # (companion/world/couples.py): someone newly single may join, someone newly paired leaves (Hit List #102).
    # Another world in the same city has had other sliders, so its own people (remembered.standing).
    day = turnover.today(data)
    week = townsfolk.week_of(day)
    key = (data['id'], data.get('town', ''), data.get('you', ''), tuple(data.get('kin', ())), tuple(place['id'] for place in data['places']),
           tuple(hood['id'] for hood in data['neighborhoods']), remembered.standing(data), tuple(data.get('kept', ())), week)
    with _WORKING:
        if key not in _POOLS:
            if len(_POOLS) > 16:
                _POOLS.clear()
            _POOLS[key] = work_out(data, day)
        return _POOLS[key]


def work_out(data: dict, day) -> list[tuple[dict, dict]]:
    found = [sheet for place in data['places'] for sheet in townsfolk.at_place(data, place['id'], day)
             if dating.on_app(sheet, data, day)]
    for hood in data['neighborhoods']:
        where = townsfolk.area(data, hood['id'])
        members = range(townsfolk.resident_count(data, hood['id']), townsfolk.resident_count(data, hood['id']) +
                        townsfolk.APP_MEMBERS)
        numbers = [*townsfolk.living(data, hood['id'], day), *members]
        looking = [index for index in numbers
                   if dating.on_app(townsfolk.glimpse(data, hood['id'], index), data, day)]
        found += townsfolk.not_you(data, [townsfolk.resident(data, hood['id'], index, where) for index in looking])
    return [(sheet, dating.details(sheet, data, day)) for sheet in found]


def look_around(database) -> dict:
    """Work out who is on the app in the user's city while they are still setting up their profile, so the deck is
    there when they ask for it."""
    with database.connect() as connection:
        data = looking_in(connection, profile(connection))
        return {'people': len(pool(data))}


def people(connection, data: dict) -> list[tuple[dict, dict]]:
    """Who is on the app in this city, never a companion."""
    companion = current(connection)
    cast = encounters.town_cast(connection, companion, data) if companion else encounters.NO_CAST
    skip = set(cast['aliases']) | set(cast['own'])
    return [(aged(connection, sheet, data), found) for sheet, found in pool(data) if sheet['key'] not in skip]


def aged(connection, sheet: dict, data: dict) -> dict:
    """Their sheet at the age they are now, as Around town shows it (companion/life/ages.py). Who they are drawn to
    and the rest of their dating details stay as their seeded sheet gives them."""
    return {**sheet, 'age': ages.town_age(connection, sheet, turnover.today(data))}


def deck(connection, data: dict, mine: dict) -> tuple[list[dict], int]:
    """The next few people for the user to swipe on, in an order fixed for this user, and how many are left."""
    swiped = {row['person_key'] for row in many(connection, 'SELECT person_key FROM dating_swipes')}
    suited = [(sheet, found) for sheet, found in people(connection, data) if dating.suits(sheet, found, mine)]
    suited.sort(key=lambda item: townsfolk.generators.unit(item[0]['key'], 'deck', mine['seed']))
    # Those who want what the user asked for; the rest come only once there is nobody else.
    asked = [item for item in suited if item[1]['looking'] == mine['looking_for']]
    others = [item for item in suited if item[1]['looking'] != mine['looking_for']]
    # Spread out before the answered ones are left out, so an answer never moves who comes next.
    candidates = [item for item in spread(asked) if item[0]['key'] not in swiped] or \
        [item for item in spread(others) if item[0]['key'] not in swiped]
    if dry_spell(connection) >= DRY_SPELL:
        keen = next((item for item in candidates if dating.says_yes(*item, mine)), None)
        if keen:
            candidates = [keen, *(item for item in candidates if item is not keen)]
    return candidates[:DECK_SIZE], len(candidates)


def spread(found: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    """The same order, but someone whose distinguishing detail one of the last few had waits their turn."""
    waiting, result = list(found), []
    while waiting:
        lately = {item[1]['looks']['detail'] for item in result[-(APART - 1):]}
        at = next((n for n, item in enumerate(waiting) if item[1]['looks']['detail'] not in lately), 0)
        result.append(waiting.pop(at))
    return result


def dry_spell(connection) -> int:
    """How many likes in a row, latest first, were not returned. Passes neither count nor end it."""
    misses = 0
    for row in many(connection, "SELECT matched FROM dating_swipes WHERE liked=1 AND source='app' ORDER BY created_at DESC, rowid DESC"):
        if row['matched']:
            break
        misses += 1
    return misses


def city_for(connection, city_id: str, town: str) -> dict:
    """The city as the story has it, with the town the person was met in: a different main character's town
    would make a different person of the same key."""
    from companion.life import network
    data = story.city_data(connection, city_id)
    return data if data.get('town', '') == town else \
        data | {'town': town, 'you': network.you(connection, town), 'kept': network.kept(connection, town),
                'called': network.called(connection, town)}


def person(connection, key: str, town: str) -> tuple[dict, dict]:
    parts = key.split(':')
    require(len(parts) == 4 and parts[0] == 'town', 'No such person.', 404)
    data = city_for(connection, parts[1], town)
    sheet = townsfolk.find(data, key)
    require(sheet is not None, 'No such person.', 404)
    if optional(connection, 'SELECT 1 FROM dating_swipes WHERE person_key=? AND first_details=1', (key,)):
        sheet = {**sheet, 'first_details': True}  # Matched before 1.7.1: they keep the face on their card.
    return aged(connection, sheet, data), data


# Swipes and matches --------------------------------------------------------------------------------------

def swipe(database, key: str, like: bool) -> dict:
    """Pass or like someone in the deck. A like is a match only if their rules like the user back (or always, with
    Settings > Data > 100% Matchlight matches). The answer comes at once: the screen says when a like was not
    returned, and after a dry spell (DRY_SPELL) the deck puts someone who would say yes next."""
    with database.connect(write=True) as connection:
        require(not observer.watching(connection), PAUSED, 409)
        mine = profile(connection)
        require(mine is not None, 'Set up your profile first.', 409)
        require(optional(connection, 'SELECT 1 FROM dating_swipes WHERE person_key=?', (key,)) is None,
                'You already answered this one.', 409)
        town = story.city_data(connection, key.split(':')[1] if key.count(':') == 3 else '').get('town', '')
        sheet, data = person(connection, key, town)
        found = dating.details(sheet, data, turnover.today(data))
        require(dating.suits(sheet, found, mine), 'This person is not in your deck.', 409)
        matched = like and (bool(settings(connection).get('debug_all_matches')) or dating.says_yes(sheet, found, mine))
        connection.execute(
            'INSERT INTO dating_swipes (person_key, city_id, town, liked, matched, created_at) VALUES (?, ?, ?, ?, ?, ?)',
            (key, data['id'], town, int(like), int(matched), database.now()))
        connection.execute('UPDATE dating_profile SET last_answer=? WHERE id=1', (key,))
    return state(database) | {'matched': card(sheet, data, database) if matched else None}


def undo(database, key: str) -> dict:
    """Take back the user's last answer, so the person is back on top of the deck. Only the answer just given, once:
    seeing passed people again, an unmatch or another city starts afresh, and not once a match became a companion
    or was met on a date."""
    with database.connect(write=True) as connection:
        mine = profile(connection)
        require(mine is not None and mine['last_answer'] == key, 'Only your last answer can be undone.', 409)
        require(optional(connection, 'SELECT 1 FROM companions WHERE townsfolk_key=?', (key,)) is None,
                'They are already a companion.', 409)
        require(optional(connection, 'SELECT 1 FROM dating_dates WHERE person_key=?', (key,)) is None,
                'You already met them on a date.', 409)
        connection.execute('DELETE FROM dating_swipes WHERE person_key=?', (key,))
        connection.execute("UPDATE dating_profile SET last_answer='' WHERE id=1")
    return state(database)


def see_passed_again(database) -> dict:
    with database.connect(write=True) as connection:
        connection.execute('DELETE FROM dating_swipes WHERE liked=0')
        connection.execute("UPDATE dating_profile SET last_answer='' WHERE id=1")
    return state(database)


def unmatch(database, key: str) -> dict:
    with database.connect(write=True) as connection:
        connection.execute('DELETE FROM dating_swipes WHERE person_key=? AND matched=1', (key,))
        connection.execute("UPDATE dating_profile SET last_answer='' WHERE id=1")
    return state(database)


def card(sheet: dict, data: dict, database) -> dict:
    """A match's card, as they were when the user matched with them: a match never changes (Hit List #102)."""
    return dating.card(sheet, data, database.clock.now().date(), dating.details(sheet, data, matched=True))


def matches(connection, database) -> list[dict]:
    found, apart = [], same_person.apart(connection)
    for row in many(connection, 'SELECT * FROM dating_swipes WHERE matched=1 ORDER BY created_at DESC'):
        try:
            sheet, data = person(connection, row['person_key'], row['town'])
        except DomainError:
            continue  # Their city or place has gone.
        companion = optional(connection, 'SELECT id FROM companions WHERE townsfolk_key=?', (row['person_key'],))
        found.append(card(sheet, data, database) | {'city': {'id': data['id'], 'name': data['name']},
                                                     'in_story': row['source'] == 'story',
                                                     'companion_id': companion and companion['id'],
                                                     'same_as': None if companion else same_person.offered(data, sheet, apart),
                                                     'places': date_places(data, sheet),
                                                     'left': None if companion else left(sheet, data)})
    return found


def left(sheet: dict, data: dict) -> dict | None:
    """Whether a match has since moved away or passed away (companion/world/turnover.py): {why, day, text}."""
    return townsfolk.gone(sheet, data, turnover.today(data))


def date_places(data: dict, sheet: dict) -> list[dict]:
    """Where a date can be in their city: their usual spot first, then the rest by neighborhood."""
    places = [place for place in data['places'] if place['kind'] in DATE_KINDS]
    places.sort(key=lambda place: (place['id'] != sheet['place']['id'],
                                   townsfolk.neighborhood_name(data, place['neighborhood']), place['name']))
    return [{'id': place['id'], 'name': place['name'], 'kind': place['kind'],
             'neighborhood': townsfolk.neighborhood_name(data, place['neighborhood']),
             'theirs': place['id'] == sheet['place']['id']} for place in places]


def match(connection, key: str) -> dict | None:
    """The user's match with this person (companion/cast.py makes a match a companion), or None."""
    row = optional(connection, 'SELECT * FROM dating_swipes WHERE person_key=? AND matched=1', (key,))
    if row is None:
        return None
    sheet, data = person(connection, key, row['town'])
    in_story = row['source'] == 'story'
    return {'sheet': sheet, 'data': data, 'town': row['town'], 'details': dating.details(sheet, data, matched=True),
            'noun': words(data)['noun'], 'met': IN_STORY if in_story else met_on(data), 'in_story': in_story}


# How the profile of someone who said yes in the user's own story says they met (companion/story_pursuit.py).
IN_STORY = 'Met the user in person around town, and said yes when the user asked to see them again'


def met_on(data: dict) -> str:
    """How a match's profile says they met: "Matched on Matchlight", or through the paper's personal column."""
    found = words(data)
    return f"Matched on {found['title']}" if surface(data) == 'app' else f"Matched through {found['noun']}"


# Dates in Story mode -------------------------------------------------------------------------------------------------

def active(connection) -> dict | None:
    """The date going on now: one that was not ended, while the story is still where it began (the latest
    scene line is its arrival; going somewhere else or clearing the story's pages ends it)."""
    row = optional(connection, 'SELECT * FROM dating_dates WHERE ended_at IS NULL ORDER BY started_at DESC LIMIT 1')
    if row is None:
        return None
    latest = optional(connection, "SELECT id FROM story_messages WHERE role='scene' ORDER BY seq DESC LIMIT 1")
    return row if latest and latest['id'] == row['arrival_id'] else None


def go_on_date(database, key: str, place_id: str) -> dict:
    """Meet a match at a place in their city: the story moves there and they are in the scene."""
    with database.connect() as connection:
        row = optional(connection, 'SELECT * FROM dating_swipes WHERE person_key=? AND matched=1', (key,))
        require(row is not None, 'You can only ask out someone you matched with.', 409)
        require(not observer.watching(connection), PAUSED, 409)
        sheet, data = person(connection, key, row['town'])
        gone = left(sheet, data)
        if gone:
            raise DomainError(f"{townsfolk.gone_line(sheet, data, gone)}, so you can't meet them on a date.", 409,
                              'left_town')
        place = catalog.find(data, place_id)
        require(place is not None and place['kind'] in DATE_KINDS and place in data['places'],
                'Pick somewhere in their city to meet.', 404)
    story.move(database, data['id'], place['id'])
    with database.connect(write=True) as connection:
        connection.execute('UPDATE dating_dates SET ended_at=? WHERE ended_at IS NULL', (database.now(),))
        where = {'city_id': data['id'], 'place_id': place['id']}
        arrival = story.add(connection, database.now(), 'scene',
                            f"You meet {sheet['name']} at {place['name']} for your date.", where)
        # A date counts as meeting them in the story, so they join the user's people-met list.
        day = story.local_moment(data, database.clock.now()).date()
        story_people.meet(connection, sheet, data['id'], database.now(), day,
                          (f"Went on a date at {place['name']} after matching on {words(data)['noun']}.",))
        connection.execute('INSERT INTO dating_dates (id, person_key, town, city_id, place_id, arrival_id, '
                           'started_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                           (identifier(), key, row['town'], data['id'], place['id'], arrival['id'], database.now()))
    return story.story(database)


def end_date(database) -> dict:
    with database.connect(write=True) as connection:
        row = active(connection)
        require(row is not None, 'There is no date going on.', 409)
        sheet, _data = person(connection, row['person_key'], row['town'])
        connection.execute('UPDATE dating_dates SET ended_at=? WHERE id=?', (database.now(), row['id']))
        story.add(connection, database.now(), 'scene', f"Your date with {sheet['name']} is over.",
                  {'city_id': row['city_id'], 'place_id': row['place_id']})
    return story.story(database)


def with_date(connection, data: dict, place_id: str, moment, present: list[dict]) -> list[dict]:
    """Story's people at a place, with the user's date among them while one is going on there
    (the entry point story.present calls)."""
    row = active(connection)
    if row is None or row['city_id'] != data['id'] or row['place_id'] != place_id:
        return present
    try:
        sheet, _data = person(connection, row['person_key'], row['town'])
    except DomainError:
        return present
    found = dating.details(sheet, data, matched=True)
    mine = profile(connection) or {}
    noun = words(data)['noun']
    looks = dating.looks_text(found['looks'], data)
    you = f"the user ({mine['name']})" if mine.get('name') else 'the user'
    note = (f" On a date with {you}: they matched through {noun} and know each other's first names, nothing more "
            f"yet. {sheet['name']} is looking for {dating.LOOKING_TEXT.get(found['looking'], 'company')}. "
            f"Looks: {looks}.")
    mood = townsfolk.whereabouts(sheet, data, moment)['mood']
    date = {'sheet': sheet, 'place': None, 'at_place': True, 'doing': 'here on a date with the user', 'mood': mood,
            'note': note, 'shown': f"your date, {sheet['name']}"}
    return [item for item in present if item['sheet']['key'] != sheet['key']] + [date]


# The screen ----------------------------------------------------------------------------------------------

def state(database) -> dict:
    """The dating screen: the user's profile, the deck for the city they are looking in, matches and any date."""
    with database.connect() as connection:
        mine = profile(connection)
        data = looking_in(connection, mine)
        kind = surface(data)
        shown, left = deck(connection, data, mine) if mine else ([], 0)
        row = active(connection)
        date = None
        if row:
            sheet, _data = person(connection, row['person_key'], row['town'])
            date = {'key': row['person_key'], 'name': sheet['name'], 'place_id': row['place_id']}
        return {'surface': kind, 'words': words(data), 'city': {'id': data['id'], 'name': data['name']},
                'profile': mine and {key: mine[key] for key in ('name', 'age', 'gender', 'interested_in', 'looking_for',
                                                                 'age_min', 'age_max', 'bio')},
                'persona': persona(connection), 'photos': bool(backends.ordered(connection, enabled_only=True)),
                'deck': [dating.card(sheet, data, database.clock.now().date(), found) for sheet, found in shown],
                'remaining': left, 'matches': matches(connection, database), 'date': date,
                'undo': (mine or {}).get('last_answer') or None,
                'all_matches': bool(settings(connection).get('debug_all_matches')),
                # Just watching (companion/observer.py): Matchlight waits until the user steps back in.
                'watching': observer.watching(connection)}
