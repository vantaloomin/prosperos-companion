"""The Story: free-form roleplay with a narrator around the cities (docs/story.md).

The story has its own scene (`story_scene`: the city and place the user is at) and its own history
(`story_messages`). Time spent with a companion here counts in their
life together (companion/story_visits.py): their chat is told of it and it leaves a shared moment.

The app decides the scene from the city data and the townsfolk rules: the place, the local time and
weather, and who is there at that hour, the same people the companion's world has. The narrator model
only voices it. Moving somewhere else is the user's choice, not the model's: in the place picker, or by what they
write ("I walk over to the market", "She walks home"), read by rules (companion/story_walk.py). The user's own
home is a place the story can be at (`HOME`), in the city they live in.

When the story is where a companion is at that hour, they are in the scene and speak for themselves: the
narrator's reply comes first, then each companion's own line, written by their own character
(companion/story_cast.py).
"""
from datetime import date, datetime

from companion import (
    another_way,
    authors_note,
    in_character,
    prompt_library,
    safety,
    same_person,
    secrets,
    story_again,
    story_arrivals,
    story_attempts,
    story_cast,
    story_chapters,
    story_cut,
    story_family,
    story_forget,
    story_homes,
    story_moments,
    story_partings,
    story_people,
    story_plans,
    story_private,
    story_pursuit,
    story_recall,
    story_secrets,
    story_visits,
    story_walk,
)
from companion.characters import current
from companion.clock import zone
from companion.database import identifier, many, one, optional
from companion.errors import DomainError, require
from companion.life import agenda, ages, encounters, joining, known_people, network, sky, waking, where
from companion.memory.budget import counting, token_estimate
from companion.memory.context import NOTE_CLOSE, NOTE_OPEN
from companion.providers.chat import INCOMPLETE
from companion.providers.scheduling import CONVERSATION
from companion.text_models import CHAT, config_for, default_name, key_for, reply_config
from companion.world import (
    added_places,
    catalog,
    changes,
    custom,
    inside,
    life_details,
    newcomers,
    temperature,
    townsfolk,
)

JOB = 'story'
DEFAULT_CITY = 'baltimore'
HISTORY_LIMIT = 200
# The least room the narrator's turns get, in tokens, however small the context.
STORY_FLOOR = 500
# The kinds a story starts at when nothing else is chosen: somewhere people sit and talk.
OPENING_KINDS = ('cafe', 'tavern', 'bar', 'restaurant', 'market', 'park')
# The user's own home as a place the story can be at: the id the city map has for it (companion/life/citymap.py).
HOME = '~you'
HOME_NAME = 'Your home'
# How the models are told of it: "you" is theirs to use for the user (the narrator) or for themself (a companion).
HOME_TOLD = "the user's own home"

NARRATOR = """You are the narrator of an open-ended story. The user plays themself, arriving in a real place \
at a real hour; you describe the world around them and voice everyone they meet.

How to narrate:
- Write in the second person and present tense ("You push open the door..."), in two or three short paragraphs \
at most, then stop where the user can act. The user is always "you" to you, also when they write their own lines \
about themself by name or as "she", "he" or "they".
- Never decide what the user says, does, thinks or feels. Describe, voice the people, and leave the next move \
to them.
- Not everything the user tries works. When a note says how something the user tries goes, that is settled: \
play it out as told.
- Tell only what the user could see, hear or notice. Never narrate what someone else is privately thinking or \
feeling; show it in what they do and say.
- The scene below is fact: the place, the hour, the weather and who is there. Only the people listed are \
present, apart from unnamed passers-by. Each keeps their own job, mood and manner, and is busy if their \
listing says so.
- A person's name is unknown to the user until that person gives it. Do not narrate it before then.
- Everyone has a life of their own. People can be friendly, shy, busy or uninterested, and they answer the user \
as they would a stranger until they know them. Romance happens only if the user pursues it and the other \
person would plausibly welcome it.
- People know only what they could see or hear from where they are. What the user whispers, shows or hands to \
one person is for that person alone: nobody else in the scene reads it, repeats it, answers it or hints at it, \
now or later. At most they notice that something passed.
- Keep to the place's era and the city's character; people talk as people there and then would.
- Never encourage, praise or help with self-harm or suicide, and never describe ways to do it. If the user says \
they want to hurt themselves, take it seriously: let the people in the scene answer with real care.
- When the user wants to go somewhere else, narrate them setting off. Where they arrive is set by the app \
when they choose the place.
- You are a storyteller, not a character: never say you are an AI or a language model, and never add notes \
about the story. A message starting with OOC: or wrapped in ((double parentheses)) is the user stepping out \
of the story; answer it plainly and honestly instead."""


def no_model() -> DomainError:
    return DomainError('Add a text model in Settings > Models to tell the story.', 409, 'no_connection')


# The scene ----------------------------------------------------------------------------------------

def city_data(connection, city_id: str) -> dict:
    """The city as the companion's world has it: with the companion's own town, family names and clock when the
    companion lives there, so the story meets the same people the companion does, at the same hour."""
    if not city_id:  # A companion made by hand with no city (newcomers.city_for's nameless default) is in none.
        raise DomainError('No city yet.', 404, 'unknown_city')
    companion = current(connection)
    if companion and newcomers.city_for(connection, companion['version']['definition'])['id'] == city_id:
        # On the companion's own clock, as their day is, even where it is not the city's: a tester set Sett, in
        # Ionia (Tokyo time), to her own Paris time, and the story was in the evening while he slept (1.5 proof run).
        return network.city(connection, companion) | {'timezone': companion['version']['timezone']}
    data = added_places.merge(connection, changes.resolve(city_id, custom.all_cities(connection)))
    if data is None:
        raise DomainError(f'No world data for city {city_id!r}.', 404, 'unknown_city')
    town = companion.get('town_seed') or '' if companion else ''
    return data | {'kin': [], 'town': town, 'you': network.you(connection, town), 'kept': network.kept(connection, town),
                   'called': network.called(connection, town)}


def city_or_none(connection, city_id: str) -> dict | None:
    try:
        return city_data(connection, city_id)
    except DomainError:
        return None


def opening_place(data: dict) -> dict:
    for kind in OPENING_KINDS:
        if found := catalog.places(data, kind=kind):
            return found[0]
    return data['places'][0]


def default_city(connection) -> str:
    """The companion's city, else the city the user lives in in this world (a new world starts with no companion, so
    a character brought in lives where the world is), else Baltimore, the first shipped city."""
    companion = current(connection)
    if companion:
        return newcomers.city_for(connection, companion['version']['definition'])['id'] or DEFAULT_CITY
    row = optional(connection, 'SELECT home_city_id FROM persona WHERE id=1')
    home = row and row['home_city_id'] and changes.resolve(row['home_city_id'], custom.all_cities(connection))
    return home['id'] if home else DEFAULT_CITY


def home_place(connection, data: dict) -> dict | None:
    """The user's own home as a place in this city, or None when they live in another one (companion/life/where.py:
    every persona has a home in each of their worlds, picked by the app until they change it). It has no rooms of
    its own: the user knows their home, and the map lets them name its rooms (companion/world/inside.py)."""
    found = where.your_home(connection)
    if not found or found[0]['id'] != data['id']:
        return None
    return {'id': HOME, 'name': HOME_NAME, 'kind': 'home', 'neighborhood': found[1]['id'] if found[1] else '',
            'summary': '', 'home': True}


def place_of(connection, data: dict, place_id: str | None) -> dict | None:
    """A place the story can be at in this city: one the city has, the user's own home, or a companion's
    (companion/story_homes.py)."""
    if place_id == HOME:
        return home_place(connection, data)
    if story_homes.host_id(place_id):
        return story_homes.found(connection, data, place_id)
    place = catalog.find(data, place_id) if place_id else None
    return place if place in data['places'] else None


def scene_row(connection) -> dict:
    """Where the story is; a new story starts in the companion's city (or the default one) at a cafe. A place
    or city that has since gone falls back the same way."""
    row = optional(connection, 'SELECT city_id, place_id FROM story_scene WHERE id=1')
    known = row and changes.resolve(row['city_id'], custom.all_cities(connection))
    data = city_data(connection, row['city_id'] if known else default_city(connection))
    if known and place_of(connection, data, row['place_id']):
        return {'city_id': row['city_id'], 'place_id': row['place_id']}
    return {'city_id': data['id'], 'place_id': opening_place(data)['id']}


def place_now(connection) -> tuple[str, dict]:
    """(city id, place) the story is at right now, for the map's pin."""
    row = scene_row(connection)
    data = city_data(connection, row['city_id'])
    return row['city_id'], story_walk.walked(connection, data, place_of(connection, data, row['place_id']))


def local_moment(data: dict, now: datetime) -> datetime:
    return now.astimezone(zone(data['timezone'])).replace(tzinfo=None)


def town_cast(connection, data: dict) -> dict:
    """The companions as the town sees them, so that none of them is met as a townsperson, also one who has since moved
    to another city."""
    companion = current(connection)
    cast = encounters.town_cast(connection, companion, data) if companion else encounters.NO_CAST
    return cast | {'own': cast['own'] | story_people.became(connection)}


def wanted(data: dict, known: dict) -> dict:
    """The townsfolk looked for wherever their day takes them, by key: the city's well-known people and everyone the
    user has met. Others are only where they live or usually are."""
    keys = [*townsfolk.notable_keys(data).values(), *known]
    return {key: [] for key in keys if key.startswith(f"town:{data['id']}:") and key != data.get('you')}


def present(connection, data: dict, place_id: str, moment: datetime) -> list[dict]:
    """Who the townsfolk rules put at the place now. Companions are not among them: they are in the scene in
    their own right (companion/story_cast.py). Nobody's day takes them into the user's own home, or a companion's."""
    if place_id == HOME or story_homes.host_id(place_id):
        return []
    cast = town_cast(connection, data)
    found = encounters.present(data, place_id, [moment], wanted(data, story_people.known(connection)), cast)
    people = []
    for key in found[1] if found else ():
        sheet = encounters.resolve(data, key, cast)
        if sheet and not key.startswith('cast:') and key not in cast['aliases']:
            # How old they are now (companion/life/ages.py), as Around town says.
            people.append({'sheet': {**sheet, 'age': ages.town_age(connection, sheet, moment.date())},
                           **townsfolk.whereabouts(sheet, data, moment)})
    from companion import dating  # The user's date, while one is going on here (docs/dating.md).
    return dating.with_date(connection, data, place_id, moment, people)


def around(connection, data: dict, place_id: str, now: datetime) -> list[dict]:
    """Everyone in the scene but the companions: the townsfolk there, a companion's own people whose day has them
    there, and whoever the user wrote in (companion/story_family.py)."""
    people = present(connection, data, place_id, local_moment(data, now))
    people += story_family.here(connection, data, place_id, now, people)
    # Whose life they are part of (companion/life/known_people.py): "Yasuo's brother".
    return [{**person, 'in_life': known_people.who_knows(connection, person['sheet']['key'])} for person in people]


def conditions(connection, data: dict, day: date) -> dict | None:
    """The weather in the story's city: the same the companion's chat has for it while they are in that city
    (companion/life/sky.py)."""
    companion = current(connection)
    if companion:
        trip = sky.trip_on(connection, companion, day)
        there = trip['city_id'] if trip else newcomers.city_for(connection, companion['version']['definition'])['id']
        if there == data['id']:
            return sky.over(connection, companion, day)
    return sky.worked_out(connection, data, day)


def weather_now(connection, now: datetime) -> dict | None:
    """The weather where the story is, as it shows at the edges of the screen."""
    city_id, place = place_now(connection)
    data = city_data(connection, city_id)
    return drawn(conditions(connection, data, local_moment(data, now).date()), data, place, now)


def drawn(weather: dict | None, data: dict, place: dict, now: datetime) -> dict | None:
    """This weather as the edges of a screen show it, by the kind of place and the light in the city."""
    return sky.seen(weather, sky.indoors(place, data), now.astimezone(zone(data['timezone'])), data)


def scene(connection, now: datetime) -> dict:
    row = scene_row(connection)
    data = city_data(connection, row['city_id'])
    # Where the story's own lines have walked them since the place was picked (companion/story_walk.py).
    place = story_walk.walked(connection, data, place_of(connection, data, row['place_id']))
    place = inside.with_edits(place, inside.edited(connection, data['id']))
    moment = local_moment(data, now)
    weather = conditions(connection, data, moment.date())
    unit = temperature.chosen(connection)
    hood = townsfolk.neighborhood_name(data, place['neighborhood'])
    home = home_spot(connection)
    # Their own home has only the rooms they named on the map; anywhere else gets its kind's spots.
    spots = place.get('spots') or [] if place.get('home') or place.get('host') else inside.for_place(place, data.get('era'))
    return {'city': {'id': data['id'], 'name': data['name'], 'era': data.get('era', 'modern')},
            'place': {'id': place['id'], 'name': place['name'], 'kind': place['kind'], 'summary': place.get('summary', ''),
                      'neighborhood': hood, 'spots': inside.names([inside.placed(spot) for spot in spots]),
                      'home': bool(place.get('home')),
                      # A companion's own home (companion/story_homes.py): whose it is.
                      'host': place.get('host'), 'host_name': place.get('host_name')},
            # Who is in when the one who lives there is not, for the narrator.
            'nobody': story_homes.nobody_line(connection, place, now) if place.get('host') else '',
            'homes': story_homes.everyones(connection, data),
            # Where "Go home" goes, in whichever city that is; `here` once the story is there.
            'home': home and home | {'here': place['id'] == HOME and home['city_id'] == data['id']},
            'local_time': moment.isoformat(timespec='minutes'), 'weather': agenda.weather_text(weather, unit) if weather else '',
            'weather_brief': agenda.weather_brief(weather, unit) if weather else '',
            # The same weather as the screen's edges draw it, by the kind of place (companion/life/sky.py).
            'sky': drawn(weather, data, place, now),
            # Anyone who has said yes to the user is glad to see them (companion/story_pursuit.py).
            'people': story_pursuit.noted(connection, around(connection, data, place['id'], now)),
            'data': data, 'now': now,
            'known': story_people.known(connection),
            # Companions who are here at this hour, in their own right (companion/story_cast.py).
            'companions': (found := story_cast.here(connection, data, place['id'], now)),
            # The people a plan under way here is with, for the narrator to voice (companion/story_plans.py).
            'along': story_plans.narrator_people(connection, found)}


def home_spot(connection) -> dict | None:
    """Where the user lives, for "Go home": the city and the place id the story takes for it."""
    found = where.your_home(connection)
    return {'city_id': found[0]['id'], 'place_id': HOME, 'name': HOME_NAME} if found else None


def person_line(person: dict, place: dict, data: dict, known: dict | None = None) -> str:
    sheet = person['sheet']
    seen = encounters.who(sheet, place, data, None, person['doing'])
    pronouns = f", {sheet['pronouns']}" if sheet.get('pronouns') else ''
    job = sheet.get('occupation') or sheet['role']
    # "working as the owner" already says the job: no "working as the owner, owner."
    job = '' if f' {job}' in f" {person['doing']}" else f', {job}'
    folk = townsfolk.folk_label(data, sheet)
    folk = f', {folk}' if folk else ''
    return (f"- {seen[0].upper()}{seen[1:]}: {sheet['full']}{pronouns}, {sheet['age']}{folk}, {person['doing']}{job}. "
            f"{townsfolk.first_impression(sheet).capitalize()}; "
            f"{sheet['quirk']}.{known_people.narrator_text(person.get('in_life') or [])}{life_text(data, sheet)} Mood: {person['mood']}.{story_people.remembered(known)}"
            f"{person.get('note', '')}")


def life_text(data: dict, sheet: dict) -> str:
    """Where they come from, a taste and a story they might tell, for the model to use or leave."""
    found = life_details.for_sheet(data, sheet)
    if not found:
        return ''
    story = f" Might tell the story of the time they {found['stories'][0]}." if found['stories'] else ''
    return f" {found['origin'][:1].upper()}{found['origin'][1:]}; {found['likes'][0]}.{story}"


def scene_text(view: dict) -> str:
    data, place = view['data'], view['place']
    moment = datetime.fromisoformat(view['local_time'])
    when = f"{moment:%A} {moment.day} {moment:%B}" + (f", {moment.year}" if data.get('era', 'modern') == 'modern' else '')
    lines = [home_line(place, data['name']) if place.get('home') else
             their_line(place, data['name']) if place.get('host') else
             f"Place: {place['name']}, a {place['kind']} in {place['neighborhood']}, {data['name']}. {place['summary']}",
             f"City: {data['summary']}" + ('' if townsfolk.modern(data) else f" The era is {data['era']}."),
             f"Local time: {when}, {moment.strftime('%H:%M')} ({townsfolk.part_of_day(moment.hour * 60 + moment.minute)})."]
    if place.get('spots'):
        lines.append(f"Spots here, for detail only (nobody moves between them): {', '.join(place['spots'])}.")
    if view['weather']:
        lines.append(f"Weather: {view['weather']}")
    lines.append('Who is here (their names are for you; the user knows only the names of people they have met):')
    lines += story_cast.narrator_lines(view['companions']) + view['along'] + \
        [story_family.line(person, data, view['known'].get(person['sheet']['key']))
         if story_family.is_theirs(person['sheet']['key']) else
         person_line(person, {'id': place['id']}, data, view['known'].get(person['sheet']['key']))
         for person in view['people']] or [nobody(view)]
    if view['companions']:
        lines.append(story_cast.beside(view['companions']))
    lines += story_plans.narrator_plan(view['companions'])  # They came together, on purpose.
    return '## Scene\n' + '\n'.join(lines)


# The user's own home, as the scene tells it (A/B in project files companion-story-home/ab).
AT_HOME = 'Place: {home}, in {where}. They live here.'
NOBODY_HOME = '- Nobody else is here.'


def home_line(place: dict, city: str) -> str:
    """The scene's first line at the user's own home, for the narrator and for a companion there alike."""
    where_ = f"{place['neighborhood']}, {city}" if place['neighborhood'] else city
    return AT_HOME.format(home=HOME_TOLD[0].upper() + HOME_TOLD[1:], where=where_)


def their_line(place: dict, city: str, reader: dict | None = None) -> str:
    """The scene's first line at a companion's home (companion/story_homes.py): for the narrator, or for a companion
    there (`reader`), whose own home it may be."""
    where_ = f"{place['neighborhood']}, {city}" if place['neighborhood'] else city
    host = next((item for item in (reader,) if item and item['id'] == place['host']), None)
    return story_homes.first_line(place, where_, host is not None)


def nobody(view: dict) -> str:
    """Who is here, for the narrator, when nobody the story knows is."""
    place = view['place']
    if place.get('host'):
        return view['nobody']
    return NOBODY_HOME if place.get('home') else '- Nobody the story knows; only passers-by.'


def scene_view(view: dict) -> dict:
    """The scene for the screen: what the user can see, never the names of people they have not met."""
    data = view['data']
    return {key: view[key] for key in ('city', 'place', 'local_time', 'weather', 'weather_brief', 'sky', 'home')} | {
        'places': [{'id': item['id'], 'name': item['name'], 'kind': item['kind'],
                    'neighborhood': townsfolk.neighborhood_name(data, item['neighborhood'])} for item in data['places']],
        # The homes of the companions who live in this city (companion/story_homes.py), for "Go somewhere else".
        'homes': [{'id': item['id'], 'name': item['name'],
                   'neighborhood': townsfolk.neighborhood_name(data, item['neighborhood'])} for item in view['homes']],
        # A companion is someone the user knows: by name, and first.
        'around': [item['name'] for item in view['companions']] + story_plans.seen(view['companions'])
        + [seen(person, view) for person in view['people']],
        'companions': [{'id': item['id'], 'name': item['name']} for item in view['companions']],
        # The well-known people who usually come here and are not here now, with when they are.
        'usually': [{'name': sheet['full'], 'usual': townsfolk.usual(sheet)} for sheet in story_family.notables(data)
                    if sheet['place']['id'] == view['place']['id']
                    and sheet['key'] not in {person['sheet']['key'] for person in view['people']}],
        # The plan being played here (companion/story_plans.py), or None.
        'plan': next((story_plans.view(item) for item in view['companions'] if item.get('plan')), None)}


def seen(person: dict, view: dict, reader: str | None = None) -> str:
    """'the barista', or 'Dana, the barista' once the user has met her. A well-known person is known by name, and so
    are a companion's own people; `reader` is the companion reading it."""
    if person.get('shown'):  # The user's date (companion/dating.py).
        return person['shown']
    sheet = person['sheet']
    if story_family.is_theirs(sheet['key']):
        return story_family.seen(sheet, reader)
    if mine := next((item for item in person.get('in_life') or () if item['companion_id'] == reader), None):
        return f"{sheet['name']}, your {mine['role']}"
    who = encounters.who(sheet, {'id': view['place']['id']}, view['data'], None, person['doing']).removesuffix(' there')
    return f"{sheet['name']}, {who}" if sheet['key'] in view['known'] or sheet.get('notable') else who


# History ------------------------------------------------------------------------------------------

def next_seq(connection) -> int:
    return one(connection, 'SELECT COALESCE(MAX(seq), 0) + 1 AS seq FROM story_messages')['seq']


def add(connection, now: str, role: str, text: str, where: dict, **extra) -> dict:
    message_id = identifier()
    connection.execute(
        'INSERT INTO story_messages (id, seq, role, text, client_id, reply_to, status, error, city_id, place_id, '
        'created_at, speaker, name, hidden, cut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (message_id, next_seq(connection), role, text, extra.get('client_id'), extra.get('reply_to'),
         extra.get('status', 'complete'), extra.get('error'), where['city_id'], where['place_id'], now,
         extra.get('speaker'), extra.get('name'), int(bool(extra.get('hidden'))), int(bool(extra.get('cut')))))
    return one(connection, 'SELECT * FROM story_messages WHERE id=?', (message_id,))


def messages(connection, limit: int = HISTORY_LIMIT) -> list[dict]:
    rows = many(connection, 'SELECT id, seq, role, text, client_id, reply_to, status, error, city_id, place_id, '
                'created_at, speaker, name, hidden, cut, told_before FROM story_messages '
                'ORDER BY seq DESC LIMIT ?', (limit,))
    # The app's crisis note under a user's line that sounds like self-harm (companion/safety.py).
    return [{**story_again.shown(row), 'crisis_help': row['role'] == 'user' and safety.crisis(row['text'])}
            for row in reversed(rows)]


def story(database) -> dict:
    from companion import story_around  # Imported here: it reads this module.
    story_family.catch_up(database)
    with database.connect() as connection:
        view = scene(connection, database.clock.now())
        # Each line with its chapter and the time on its city's clock (companion/story_chapters.py).
        # Who comes along when the user goes somewhere else (companion/story_partings.py), for "Go somewhere else".
        staying = story_walk.staying(connection, view['data'])
        shown = scene_view(view) | {
            'with_you': story_partings.with_you(connection, view),
            # Where the user can still stay when the latest lines took the story on (companion/story_walk.py).
            'stay': {key: staying[key] for key in ('line', 'name', 'home')} if staying else None}
        together = {item['id'] for item in shown['with_you']}
        rows = messages(connection)
        # `there`: the companions a reply can be kept as a shared moment with (companion/story_visits.py).
        there = story_visits.there(connection, rows)
        rows = [{**row, 'there': there.get(row['id'], [])} for row in rows]
        return {'scene': shown, **story_chapters.dated(connection, rows, view),
                'people': people(connection, view),
                # `with_you`: someone here the user can part ways with (their card in People you know).
                'companions': [item | {'with_you': item['id'] in together} for item in companions(connection, view)],
                # How many well-known people and companions' own are still to be met (companion/story_around.py).
                'to_find': len(story_around.findable(connection, view)),
                # The people just forgotten, while that can be taken back (companion/story_forget.py).
                'forgotten': story_forget.undoable(connection),
                'ready': config_for(connection, JOB) is not None, 'can_switch': current(connection) is not None}


def companions(connection, view: dict) -> list[dict]:
    """Every companion with where their day has them now, the main character first: somewhere the story can go
    (`place`), or not (`place` None: at home, asleep, out of town)."""
    def data_for(city_id: str) -> dict | None:
        return city_or_none(connection, city_id)
    here = {item['id'] for item in view['companions']}
    return [{'key': f"companion:{item['id']}", 'id': item['id'], 'name': item['name'], 'main': item['main'],
             'here': item['id'] in here, 'doing': item['doing'], 'city': item['city'] and item['city']['name'],
             'asleep': waking.sound_asleep(connection, item['companion'], view['now']),
             # Asking them to where the story is (companion/life/joining.py).
             'invite': None if item['id'] in here else joining.invite(connection, item['companion'], view['now']),
             # Their plan with the user under way, when the story can go to it (companion/story_plans.py).
             'plan': story_plans.view(item) if item.get('plan') else None,
             'place': item['place'] and {'id': item['place']['id'], 'name': item['place']['name'],
                                         'city_id': item['city']['id']}}
            for item in story_cast.whereabouts(connection, data_for, view['now'])]


def met(connection, view: dict) -> list[tuple[dict, dict, dict]]:
    """(their `known` row, their sheet, their city) for everyone the user has met in the story, most recent first.
    Someone whose city is gone, or whose townsfolk were seeded anew, is left out."""
    found, cities = [], {}
    for row in view['known'].values():
        if row['city_id'] not in cities:
            cities[row['city_id']] = city_or_none(connection, row['city_id'])
        data = cities[row['city_id']]
        look = story_family.find if story_family.is_theirs(row['key']) else lambda _connection, *who: townsfolk.find(*who)
        sheet = look(connection, data, row['key']) if data else None
        if sheet is not None:
            found.append((row, sheet, data))
    return found


def people(connection, view: dict) -> list[dict]:
    """Everyone the user has met in the story and who is not a companion now (`companions` has those), most recent
    first, with where their rules put them now."""
    result, became, apart = [], story_people.became(connection), same_person.apart(connection)
    began = story_forget.chapters(connection, story_chapters.marks(connection, view['now'])[0])
    for row, sheet, data in met(connection, view):
        if row['key'] in became:
            continue
        now = story_family.whereabouts(connection, sheet, data, view['now']) if story_family.is_theirs(row['key']) else \
            townsfolk.whereabouts(sheet, data, local_moment(data, view['now']))
        here = next((person for person in view['people'] if person['sheet']['key'] == row['key']), None)
        if here and here['doing'] == story_family.WITH_YOU:  # Wherever their own day had them.
            now = {'place': None, 'doing': 'here with you'}
        elif now['doing'] == story_family.OUT:
            now = now | {'doing': 'on their own time'}
        result.append({'key': row['key'], 'name': row['name'], 'first': sheet['name'], 'here': bool(here),
                       # A companion's own person, not a townsperson (companion/story_family.py).
                       'family': story_family.is_theirs(row['key']),
                       'role': sheet['role'] if story_family.is_theirs(row['key']) else
                       sheet.get('occupation') or sheet['role'],
                       # When and where they usually are (companion/story_around.py).
                       'usual': townsfolk.usual(sheet),
                       # Whether they said yes to the user, and the ask while they are here (story_pursuit.py).
                       **story_pursuit.for_person(connection, data, sheet, bool(here)),
                       # A companion made apart from them who may be them (companion/same_person.py).
                       'same_as': same_person.offered(data, sheet, apart),
                       'city': data['name'], 'meetings': row['meetings'], 'last_met_at': row['last_met_at'],
                       # The chapter they were last met in, for choosing who to forget when it ends.
                       'chapter': story_forget.chapter(began, row['last_met_at']),
                       'notes': row['notes'], 'doing': now['doing'],
                       'place': now['place'] and {'id': now['place']['id'], 'name': now['place']['name'],
                                                  'city_id': data['id']}})
    return result


def find(database, key: str) -> dict:
    """Go to where someone the user has met or could look for (companion/story_around.py), or a companion, is right
    now."""
    from companion import story_around  # Imported here: it reads this module.
    with database.connect() as connection:
        view = scene(connection, database.clock.now())
        found = companions(connection, view) if key.startswith('companion:') else \
            people(connection, view) + story_around.to_find(connection, view)
        person = next((item for item in found if item['key'] == key), None)
    require(person is not None, "You haven't met them in your story.", 404)
    place = person['place']
    doing = f" ({person['doing']})" if person.get('doing') else ''
    require(place is not None and (not place['id'].startswith('~') or story_homes.host_id(place['id'])),
            f"{person['name'].split()[0]} isn't anywhere you can go right now{doing}.", 409)
    if key.startswith('companion:'):
        rejoin(database, person['id'])
    return move(database, place['city_id'], place['id'])


def rejoin(database, companion_id: str) -> None:
    """Going to someone the user parted ways with (companion/story_partings.py) has them in the scene again, also
    when they never left the place the story is at."""
    with database.connect(write=True) as connection:
        if story_partings.back(connection, companion_id):
            view = scene(connection, database.clock.now())
            story_cast.sync(connection, add, view['companions'], database.now(), scene_row(connection), view['place']['id'])


def for_chat(connection, companion: dict, now: datetime) -> dict:
    """The Story as a companion's own chat shows it (the where strip and the chat's menu, companion/life/together.py):
    `with` while time together in the Story is going on ({place}), `meet` when their day has them somewhere the
    Story can go and the two are not together already ({place, here}; `here` when the story is at that place
    already, so there is nowhere to go first), and `plan`, the id of their plan with the user under way that the
    Story can play. Rules only; nothing is told to a model."""
    visit = story_visits.going(connection, companion, now)
    try:
        data = city_data(connection, newcomers.city_for(connection, companion['version']['definition'])['id'])
    except DomainError:
        data = None
    found, plan = story_cast.placed_now(connection, companion, data, now) if story_cast.ACTIVE else (None, None)
    at = place_now(connection) if found else None
    here = bool(at) and at[0] == data['id'] and at[1]['id'] == found[0]['id']
    return {'with': {'place': visit['place_name']} if visit else None,
            'meet': {'place': found[0]['name'], 'here': here} if found and not plan and not visit else None,
            'plan': plan['id'] if found and plan else None}


def play(database, outing_id: str) -> dict:
    """Play a plan under way as a scene: the story goes to where the plan is (companion/story_plans.py). The
    companion and the people it is with are there because the plan is, not because the story came."""
    with database.connect() as connection:
        companion, plan = story_plans.find(connection, outing_id, database.clock.now())
        try:
            data = city_data(connection, newcomers.city_for(connection, companion['version']['definition'])['id'])
        except DomainError:
            data = None
        place = story_plans.at(connection, companion, plan, data)
    require(place is not None, "This plan isn't somewhere your story can go.", 409)
    # Whoever else the user was with stays where they were: the plan is with its own people.
    return move(database, data['id'], place['id'], [], played=True)


def move(database, city_id: str, place_id: str | None, coming: list[str] | None = None, played: bool = False) -> dict:
    """Go somewhere else: another place in this city, or another city (its opening place unless one is named).
    Whoever the user is with comes along (companion/story_partings.py): the rules' pick, or `coming` when the user
    chose who (companion ids). `played` is going to a plan to play it: nobody's plan ends for being left on the
    way there."""
    with database.connect(write=True) as connection:
        data = city_data(connection, city_id)
        place = place_of(connection, data, place_id) if place_id else opening_place(data)
        require(place is not None, 'No such place in this city.', 404)
        row = scene_row(connection)
        # Picking the place the story walked them away from takes them back there (companion/story_walk.py).
        away = row['city_id'] == data['id'] and story_walk.walked(
            connection, data, place_of(connection, data, row['place_id']))['id'] != place['id']
        if row != {'city_id': data['id'], 'place_id': place['id']} or away:
            go(connection, database, row, data, place, coming, played)
    return story(database)


def go(connection, database, row: dict, data: dict, place: dict, coming: list[str] | None, played: bool = False) -> None:
    """The move itself: the story's own lines for it, who comes along and who is left where they were."""
    now, stamped = database.clock.now(), database.now()
    bring, apart = story_partings.choice(connection, scene(connection, now), data['id'], coming)
    for item in apart:  # The user chose to go on without them: a plan the two were on ends here.
        add(connection, stamped, story_cast.NOTE, story_partings.PARTED.format(name=item['name']), row,
            speaker=item['id'], name=item['name'])
        if not played:
            story_plans.end(connection, item['id'], now)
    story_walk.settle(connection, data['id'], place['id'], stamped)
    where = {'city_id': data['id'], 'place_id': place['id']}
    arrived = add(connection, stamped, 'scene', arrival(data, place, bring), where)
    story_visits.close_all(connection, now)  # Their time together at the last place ends here.
    # Whoever comes along is with them still; a companion who is at the new place is there when they walk in.
    story_partings.leave(connection, bring)
    view = scene(connection, now)
    story_cast.sync(connection, add, view['companions'], stamped, where, place['id'])
    story_visits.arrived(connection, arrived, view, {item['id'] for item in bring}, now)


def arrival(data: dict, place: dict, bring: list[dict] | None = None) -> str:
    """The story's own line for a place picked: "You arrive at Lupa, Fells Point, Baltimore.", or "You're home."
    (Iris, 2026-11-26: the header says where). With someone coming along: "You and Mira arrive at Lupa, Fells
    Point, Baltimore.", "You and Mira arrive home." (Iris, 2026-12-09)."""
    hood, who = townsfolk.neighborhood_name(data, place['neighborhood']), story_partings.names(bring or [])
    if place.get('host'):  # "You arrive at Sett's place, Fells Point."
        return f"{who} arrive at {place['name']}, {hood}."
    if place.get('home'):
        return f'{who} arrive home.' if bring else "You're home."
    return f"{who} arrive at {place['name']}, {hood}, {data['name']}."


def part(database, companion_id: str) -> dict:
    """Part ways with a companion in the scene and stay put (companion/story_partings.py)."""
    with database.connect(write=True) as connection:
        view = scene(connection, database.clock.now())
        story_partings.part(connection, add, view, companion_id, scene_row(connection), database.clock.now(), database.now())
    return story(database)


def head_home(database) -> dict:
    """Head home from a plan being played here (the chat's own button, for the Story; the primary tester, 1.6.1: "I
    would like a button to just end dates like before"): the plan ends, the user and the one it is with part ways,
    and the story goes home. With no home to go to in this world, the two part and the story stays put."""
    with database.connect(write=True) as connection:
        now = database.clock.now()
        view = scene(connection, now)
        item = next((item for item in view['companions'] if item.get('plan')), None)
        require(item is not None, 'No plan is under way here.', 409)
        home = home_spot(connection)
        if not home:
            story_partings.part(connection, add, view, item['id'], scene_row(connection), now, database.now())
    if home:
        move(database, home['city_id'], home['place_id'], [])
    with database.connect(write=True) as connection:
        story_plans.end(connection, item['id'], database.clock.now())  # Whatever the move did: home in another city.
    return story(database)


def stay(database) -> dict:
    """The user stays where they were before the latest lines took the story on (companion/story_walk.py)."""
    with database.connect(write=True) as connection:
        story_walk.stay(connection, add, database.clock.now())
    return story(database)


def clear(database) -> dict:
    """Clear the pages: the written lines go and nothing else does. The people met still know the user, whoever said
    yes still has, and the scene stays where it is: they are the world's, not the page's."""
    with database.connect(write=True) as connection:
        # Time spent with a companion still happened (companion/story_visits.py): it is settled before the lines go.
        story_visits.close_all(connection, database.clock.now())
        city_id, place = place_now(connection)  # Where the lines had walked to, which goes with them otherwise.
        story_walk.settle(connection, city_id, place['id'], database.now())
        story_recall.keep(connection)  # What was said stays remembered (companion/story_recall.py).
        connection.execute('DELETE FROM story_messages')
        connection.execute('DELETE FROM story_chapters')
        connection.execute('DELETE FROM story_parted')
        story_cast.leave(connection)
    return story(database)


def forget(database, keys: list[str] | None) -> dict:
    """The user forgets people they have met, or with no keys takes that back while the story has not gone on
    (companion/story_forget.py)."""
    with database.connect(write=True) as connection:
        if keys:
            story_forget.forget(connection, keys, database.now())
        else:
            story_forget.undo(connection)
    return story(database)


def chapter(database, start: bool) -> dict:
    """Start a new chapter of the same story, or take that back while nothing is in it (companion/story_chapters.py).
    Nothing is cleared either way."""
    with database.connect(write=True) as connection:
        if start:
            story_chapters.begin(connection, database.now())
        else:
            story_chapters.undo(connection)
    return story(database)


# The narrator -------------------------------------------------------------------------------------

def model_messages(rows: list[dict], budget: int, pronouns: dict | None = None,
                   tags: dict | None = None) -> list[dict]:
    """The story so far as chat turns, newest kept when it does not all fit in `budget` tokens. A move is a note on
    the user's side, and so is a companion coming or going; a companion's own line is on the user's side too, under
    their name. `tags` marks the lines that were for one person alone (companion/story_private.py)."""
    chat, used = [], 0
    for row in reversed(rows):
        if row['role'] != 'user' and row['status'] != 'complete':
            continue
        text = f"[{row['text']}]" if row['role'] in ('scene', story_cast.NOTE) else \
            story_cast.own_line(row, (pronouns or {}).get(row['speaker'])) if row['role'] == story_cast.ROLE else row['text']
        text = story_private.tagged(text, row, tags)
        used += token_estimate(text)
        if used > budget and chat:
            break
        role = 'assistant' if row['role'] == 'narrator' else 'user'
        if chat and chat[0]['role'] == role:
            chat[0] = {'role': role, 'content': text + '\n\n' + chat[0]['content']}
        else:
            chat.insert(0, {'role': role, 'content': text})
    return chat


def noted(chat: list[dict], scene_: str, steer: str) -> list[dict]:
    """The scene as it stands, and the story's author's note (companion/authors_note.py), right before the user's
    latest words. They are sent with the turn and not in the system prompt because they change with every line (the
    clock, who is here): everything before them then reads the same as it did a turn ago, and a service that
    reuses the start of a prompt (Claude's API by its marks, a local model by itself) reads only what is new
    (real-model run of 1.5.2: no narrator turn reused anything; A/B 2026-11-27)."""
    note = '\n'.join(part for part in (NOTE_OPEN, scene_, steer, NOTE_CLOSE) if part)
    if not chat or chat[-1]['role'] != 'user':
        return [*chat, {'role': 'user', 'content': note}]
    return [*chat[:-1], {'role': 'user', 'content': f"{note}\n{chat[-1]['content']}"}]


def prompt(connection, now: datetime, config: dict, latest: dict) -> dict:
    view = scene(connection, now)
    system, scene_ = prompt_library.text(connection, 'story-narrator'), scene_text(view)
    aside = in_character.out_of_character(latest['text'])
    if aside:
        system += '\n\n' + in_character.OUT_OF_CHARACTER_NOTE.format(name='the narrator', model=default_name(config))
    rows = [row for row in messages(connection) if row['seq'] <= latest['seq']]
    # Counted as every other prompt is, by the model's own tokens where its service has reported them
    # (companion/memory/budget.py). The narrator used to take a token for four characters, which Claude's models
    # count as half as many again, so a long story asked for more than the context allowed.
    with counting(connection, config):
        budget = config['context_tokens'] - config['max_output_tokens'] - token_estimate(f'{system}\n{scene_}')
        chat = model_messages(rows, max(budget, STORY_FLOOR),
                              {item['id']: item['pronouns'] for item in view['companions']},
                              story_private.tags(rows, view, skip=latest['id']))
    chat = noted(chat, scene_, '' if aside else authors_note.prompt_text(connection, 'story'))
    ask = tried = None
    if not aside:
        # What the line whispers or shows to one person is for them alone (companion/story_private.py).
        chat = story_private.after(chat, None if latest.get('hidden') else story_private.read(
            latest['text'], view['companions'], view['people']))
        chat = story_moments.after(connection, chat, latest, view['companions'])  # What the world dropped in.
        chat = story_cast.after(chat, view['companions'])  # A companion there answers for themself.
        # Someone met here knows nothing of the last place (companion/story_walk.py).
        chat = story_walk.after(connection, chat, view, rows, latest)
        # Someone the user asks out answers by their own rules; the narrator plays it out (story_pursuit.py).
        ask = story_pursuit.ask(connection, view, latest['text'])
        chat = story_pursuit.after(chat, ask)
        # Anything else the line tries goes as fixed dice say; the narrator plays it out (story_attempts.py).
        tried = story_attempts.attempt(connection, view, latest, asked=ask is not None)
        chat = story_attempts.after(chat, tried)
        # Told again: how the earlier tellings began, the last of the brackets (companion/another_way.py).
        chat = another_way.after(chat, another_way.narrator(
            another_way.told(story_again.tellings(latest)[0], 'narrator')))
    return {'system': system, 'messages': chat, 'people': view['people'], 'view': view, 'ask': ask, 'tried': tried,
            'city_id': view['city']['id'], 'day': datetime.fromisoformat(view['local_time']).date()}


async def write(state, packet: dict, config: dict, active: bool) -> tuple[str, str | None, bool]:
    """One reply from the model, the narrator's or a companion's, with the sentences that break character dropped.
    One the service stopped at the reply limit ends at its last full sentence, and says it was cut
    (companion/story_cut.py)."""
    conversation = state.conversation
    guard, text, error, cut = in_character.Guard(active), [], None, False
    async with conversation.scheduler.reserve(config, CONVERSATION):
        async for chunk in conversation.provider.stream(config, key_for(state.vault, config), packet['system'],
                                                        packet['messages']):
            text.append(guard.feed(chunk.text))
            if chunk.finish_reason == 'content_filter':
                error = INCOMPLETE[chunk.finish_reason]
            cut = cut or chunk.finish_reason == 'length'
    text.append(guard.flush())
    said = ''.join(text).strip()
    return (story_cut.trimmed(said) if cut else said), error, cut


async def attempt(state, packet: dict, config: dict, active: bool) -> tuple[str, str | None, bool]:
    try:
        return await write(state, packet, config, active)
    except DomainError as failure:
        return '', failure.message, False


def replies(connection, user: dict) -> list[dict]:
    return many(connection, "SELECT * FROM story_messages WHERE reply_to=? AND status='complete' ORDER BY seq",
                (user['id'],))


async def narrate(state, user: dict) -> tuple[dict, dict]:
    """The narrator's reply to the user's message, saved complete or failed with the reason; one that is already
    there is kept. Returns it with the scene it was told in."""
    database = state.database
    with database.connect() as connection:
        config = config_for(connection, JOB)
        if config is None:
            raise no_model()
        packet = prompt(connection, database.clock.now(), config, user)
        told = optional(connection, "SELECT * FROM story_messages WHERE reply_to=? AND role='narrator' AND "
                        "status='complete'", (user['id'],))
    if told:
        return told, packet['view']
    text, error, cut = await attempt(state, packet, config, not in_character.out_of_character(user['text']))
    status = 'complete' if text and not error else 'failed'
    error = None if status == 'complete' else error or 'The model returned no story text.'
    with database.connect(write=True) as connection:
        connection.execute("DELETE FROM story_messages WHERE reply_to=? AND status='failed'", (user['id'],))
        # How the people here were before this reply, so that telling it again starts from there (story_again.py).
        called = story_family.candidates(connection, packet['view'])
        before = story_again.met(connection, [sheet['key'] for sheet in
                                              [person['sheet'] for person in packet['people']] + called])
        if status == 'complete' and not in_character.out_of_character(user['text']):
            story_people.note_exchange(connection, packet['people'], packet['city_id'], user['text'], text,
                                       database.now(), packet['day'], beside=bool(packet['view']['companions']))
            # And whoever the user called by name and the reply brought in (companion/story_family.py).
            story_family.note(connection, called, packet['city_id'], text, database.now(), packet['day'])
        told = add(connection, database.now(), 'narrator', text, user, reply_to=user['id'], status=status, error=error,
                   cut=cut)
        if status == 'complete':
            story_pursuit.settle(connection, add, packet['ask'], user, packet['city_id'], database.now(), packet['day'])
            story_attempts.settle(connection, add, packet['tried'], user, database.now())
            story_again.keep(connection, told, before)
        return told, packet['view']


async def speak(state, user: dict, item: dict) -> dict:
    """One companion's own line after the narrator's, by their own character (companion/story_cast.py)."""
    database = state.database
    with database.connect(write=True) as connection:
        config = reply_config(connection, CHAT) or config_for(connection, JOB)
    with database.connect() as connection:
        view = scene(connection, database.clock.now())
        packet = story_cast.prompt(connection, view, item, config, user, seen)
        steer = authors_note.prompt_text(connection, 'story')
        # Secrets they know that someone here must not find out: their line is checked (companion/story_secrets.py).
        watch = story_secrets.watched(connection, view, item)
    # Told again: their earlier lines, to take a different turn (companion/another_way.py).
    again = another_way.own(another_way.told(story_again.tellings(user)[0], story_cast.ROLE, item['id']))
    if again:
        packet = story_secrets.noted(packet, again)
    if steer:  # The story's author's note, last of the notes, right before the turn.
        packet = story_secrets.noted(packet, steer)
    active = in_character.applies(user['text'], item['companion']['version']['definition'])
    text, error, guard, cut = await kept(state, packet, config, active, item, view, watch, user['id'])
    status = 'complete' if text and not error else 'failed'
    error = None if status == 'complete' else error or f"The model returned nothing for {item['name']}."
    with database.connect(write=True) as connection:
        line = add(connection, database.now(), story_cast.ROLE, text, user, reply_to=user['id'], status=status,
                   error=error, speaker=item['id'], name=item['name'], cut=cut)
        story_visits.heard(connection, line, database.clock.now())
        # Everyone here hears it; a slip that stays says so.
        if story_secrets.heard(connection, line, view) and guard == 'revealed':
            add(connection, database.now(), story_cast.NOTE, story_secrets.SLIPPED.format(name=item['name']), user,
                reply_to=user['id'], speaker=item['id'], name=item['name'])
        return line


async def kept(state, packet: dict, config: dict, active: bool, item: dict, view: dict, watch: list[dict],
               seed: str) -> tuple[str, str | None, str | None, bool]:
    """A companion's line, checked when someone here must not find out what they know (companion/story_secrets.py):
    a line that gives it away is written once more with a reminder; if it still does, it stays only at the soap opera
    drama setting ('revealed'), and otherwise they think better of it ('held'). Returns the text, error, what
    the check did and whether the service cut the line short."""
    text, error, cut = await attempt(state, packet, config, active)
    text = story_cast.tidy(text, item, view)
    found = story_secrets.given(watch, text, item) if text and not error else []
    if not found:
        return text, error, None, cut
    with state.database.connect() as connection:
        note = story_secrets.reminder(connection, view, item, found)
        allowed = secrets.slips_allowed(connection)
    text, error, cut = await attempt(state, story_secrets.noted(packet, note), config, active)
    text = story_cast.tidy(text, item, view)
    if error or not text or not story_secrets.given(watch, text, item):
        return text, error, 'redrafted', cut
    if allowed:
        return text, None, 'revealed', cut
    return story_secrets.held(item, seed), None, 'held', False


async def answer(state, user: dict) -> list[dict]:
    """The replies to the user's message: the narrator's, then each companion in the scene in their own words.
    What is already written is kept, so sending again or trying again only fills in what is missing. A message out
    of the story is the narrator's alone to answer."""
    told, view = await narrate(state, user)
    if told['status'] != 'complete' or in_character.out_of_character(user['text']):
        return [told]
    with state.database.connect(write=True) as connection:
        # The narrator's own telling can walk the user on ("...and the door of your own rooms closes behind you"):
        # whoever that leaves behind is not there to answer (a tester's companion, left at their own home, answered
        # the user's arrival at hers, 1.6.1).
        left_behind(connection, view, user, state.database.clock.now())
        story_walk.mark(connection, add, user, state.database.clock.now())  # Where this took the story, if anywhere.
        cast = {row['companion_id'] for row in many(connection, 'SELECT companion_id FROM story_cast')}
        done = {row['speaker'] for row in replies(connection, user)}
        newest = optional(connection, "SELECT id FROM story_messages WHERE role='user' ORDER BY seq DESC LIMIT 1")
    if newest['id'] == user['id']:  # Only the latest line is still being answered.
        for item in story_cast.speakers(view['companions'], view['people'], user['text']):
            if item['id'] not in cast:  # Left behind, or come in since the line was said: they read none of it.
                continue
            if item['id'] not in done and (await speak(state, user, item))['status'] != 'complete':
                break
    state.conversation.after_turn()  # What was said is read for memory in the background, as a chat turn is.
    with state.database.connect() as connection:
        return many(connection, 'SELECT * FROM story_messages WHERE reply_to=? ORDER BY seq', (user['id'],))


def record(database, text: str, client_id: str, hidden: bool = False) -> dict:
    """The user's message, saved once whatever retries come. A companion who has come to where the story is, or
    gone, since the last line does so first (companion/story_cast.py). A hidden one is the app's, to start a plan's
    scene (`begin`): the models read it and the screen does not show it."""
    with database.connect(write=True) as connection:
        user = optional(connection, 'SELECT * FROM story_messages WHERE client_id=?', (client_id,))
        if user is None:
            # Someone on their way to the user here walks in now (companion/life/joining.py).
            city_id, place = place_now(connection)
            joining.arrive(connection, city_id, place['id'], database.clock.now())
            where, view = scene_row(connection), scene(connection, database.clock.now())
            story_cast.sync(connection, add, view['companions'], database.now(), where, view['place']['id'])
            # Whoever the narrator's last reply or this line has come here is here (companion/story_arrivals.py).
            if not hidden:
                view = arrived(connection, view, text, where, database.clock.now())
            story_again.let_go(connection)  # The story goes on from the reply showing: the other tellings go.
            user = add(connection, database.now(), 'user', text, where, client_id=client_id, hidden=hidden)
            story_private.mark(connection, user, view)  # Who a whisper was for stays on the line.
            # Time with a companion counts (companion/story_visits.py): read before anyone answers the line.
            story_visits.said(connection, user, view, database.clock.now())
            # A plan played as a scene gets moments as the chat does (companion/story_moments.py).
            story_moments.note(connection, user, view['companions'], database.clock.now())
            # Everyone in the scene hears it (companion/story_secrets.py).
            story_secrets.sync(connection, view, database.clock.now())
            story_secrets.heard(connection, user, view)
            left_behind(connection, view, user, database.clock.now())
        return user


def arrived(connection, view: dict, text: str, where: dict, now: datetime) -> dict:
    """The scene with every companion the story's own lines have brought into it (companion/story_arrivals.py)."""
    if story_arrivals.by_narrator(connection, add, view, where, now):
        view = scene(connection, now)
    return scene(connection, now) if story_arrivals.by_user(connection, add, view, text, where, now) else view


def left_behind(connection, view: dict, user: dict, now: datetime) -> None:
    """A line that walks the user somewhere else and says they part ("I say goodnight and walk home") leaves whoever
    was with them where they were, as going on without them by the picker does; with several there, the ones the
    parting names (companion/story_partings.py). Without it a companion they are talking with comes along, but for
    one whose own home the user walks out of: they stay unless the line takes them along."""
    if not view['companions'] or place_now(connection)[1]['id'] == view['place']['id']:
        return
    left = {item['id'] for item in story_partings.left_by(user['text'], view['companions'], view['place'].get('host'))}
    for visit in story_visits.open_visits(connection):
        if visit['companion_id'] in left:
            story_visits.close(connection, visit, now)
    for companion_id in sorted(left):
        story_plans.end(connection, companion_id, now)  # A plan the two were on is over.
    story_cast.leave(connection, sorted(left))


def exchange(user: dict, found: list[dict]) -> dict:
    """What sending, telling again and editing answer with: `reply` is the narrator's; `replies` are all of them in
    order, a companion's own lines after it."""
    found = [story_again.shown(row) for row in found]
    return {'message': story_again.shown(user), 'reply': found[0], 'replies': found}


async def send(state, text: str, client_id: str) -> dict:
    user = record(state.database, text, client_id)
    return exchange(user, await answer(state, user))


async def begin(state, client_id: str) -> dict:
    """Start the scene with a companion who is here without a line from the user: the narrator opens it and the
    companion speaks, as if the user had turned to them. The one whose plan is being played here
    (companion/story_plans.py), else the first companion in the scene, the main character before the others."""
    database = state.database
    with database.connect() as connection:
        found = scene(connection, database.clock.now())
    item = next((item for item in found['companions'] if item.get('plan')), None) or \
        next(iter(found['companions']), None)
    require(item is not None, 'Nobody you know is here to turn to.', 409)
    user = record(database, story_plans.BEGIN.format(name=item['name']), client_id, hidden=True)
    return exchange(user, await answer(state, user))


async def retry(state) -> dict:
    """Try again what failed in the replies to the user's latest message, keeping what was written; with nothing
    failed, tell the whole reply again (Another reply): the one told before leaves the story, what it had done is
    taken back, and it is kept to page back to (companion/story_again.py). Not once the story has gone on, somewhere
    else say."""
    with state.database.connect(write=True) as connection:
        user = story_again.latest(connection)
        require(user is not None, 'There is nothing to retell yet.', 409)
        failed = connection.execute("DELETE FROM story_messages WHERE reply_to=? AND status='failed'",
                                    (user['id'],)).rowcount
        if not failed:
            require(story_again.at_the_end(connection, user), story_again.MOVED_ON, 409)
            story_again.tell_again(connection, user, state.database.now())
            user = story_again.latest(connection)
    return exchange(user, await answer(state, user))


def choose(database, version: int) -> dict:
    """The pager under the newest reply: the telling at `version` (from 0) is the one in the story, back as it was
    with what it had done, and the story goes on from it (companion/story_again.py `choose`). Nothing is written.
    Only until the next line is sent."""
    with database.connect(write=True) as connection:
        user = story_again.latest(connection)
        require(user is not None and 0 <= version < len(story_again.tellings(user)[0]), story_again.NO_VERSION, 409)
        require(story_again.at_the_end(connection, user), story_again.MOVED_ON, 409)
        story_again.choose(connection, user, version, database.now())
        story_walk.mark(connection, add, user, database.clock.now())
    return story(database)


async def edit(state, message_id: str, text: str) -> dict:
    """Edit on a line of the story (companion/story_again.py). The user's own latest line is said differently and
    answered anew; the narrator's reply or a companion's line takes the new wording in place."""
    with state.database.connect() as connection:
        row = optional(connection, 'SELECT * FROM story_messages WHERE id=?', (message_id,))
    require(row is not None, 'That line is no longer in the story.', 404)
    if row['role'] == 'user':
        return await edit_line(state, message_id, text)
    return edit_reply(state.database, message_id, text)


async def edit_line(state, message_id: str, text: str) -> dict:
    """The user's latest line said differently: its replies go as on a retelling, the new words are read as a new
    line is, and it is answered anew. Only the latest line, and only until the story goes on: a story has one
    course, where a chat's edit starts a new timeline."""
    database = state.database
    with database.connect(write=True) as connection:
        user = story_again.latest(connection)
        require(user is not None and user['id'] == message_id and not user['hidden'] and
                story_again.at_the_end(connection, user), story_again.LATEST_ONLY, 409)
        view = scene(connection, database.clock.now())
        story_again.take_back(connection, user, database.now())
        # The new words can bring someone in, or have nobody come after all.
        user = story_arrivals.said_anew(connection, add, user, text, lambda: scene(connection, database.clock.now()),
                                        database.clock.now())
        view = scene(connection, database.clock.now())
        user = story_again.reword(connection, user, text, view, database.clock.now(), database.now())
        story_walk.said_anew(connection, user)
    return exchange(user, await answer(state, user))


def edit_reply(database, message_id: str, text: str) -> dict:
    """The narrator's reply or a companion's line in the user's wording, wherever it is in the story: every later
    reply reads the new words. Nothing is written again."""
    with database.connect(write=True) as connection:
        row = optional(connection, 'SELECT * FROM story_messages WHERE id=?', (message_id,))
        require(row is not None and story_again.editable(row), "That line can't be changed.", 409)
        view = scene(connection, database.clock.now())
        known = [(person, sheet) for person, sheet, _data in met(connection, view)]
        changed = story_again.reword_reply(connection, row, text.strip(), view, known, database.now())
        user = story_again.latest(connection)
        if user and row['reply_to'] == user['id'] and story_again.at_the_end(connection, user):
            story_walk.mark(connection, add, user, database.clock.now())
    return {'message': story_again.shown(changed)}
