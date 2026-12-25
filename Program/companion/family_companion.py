"""A companion's own person becomes a companion too (docs/story.md "A companion's people").

The primary tester met Sett's mother in her story and had no way to chat with her privately (2026-12-22): only
townsfolk and matches could be talked to on their own. Someone from a companion's circle whom the user has met in the
Story now can, through the same draft and switch as a townsperson (companion/cast.py).

Their page in the circle says who they are, and stays right: name, age, kind, job, hours, home, and the note on them,
which is who they are wherever there is one. What the page doesn't say is drawn from their person key by the town's
rules, as they already came across in group chats. The two of them start as close as they are in the circle, and the
one who knows them keeps them there: only the Story and the group guests see one person, the companion.
"""
from companion import story, story_family
from companion.database import decode, optional
from companion.errors import require
from companion.life import circle
from companion.memory import pairs
from companion.world import lifespans, perception, profile_bank, townsfolk

SEEN = 400  # The most their "Others see" line holds (companion/models.py).
CLOSEST = 3  # The stage meetings alone can reach (companion/cast.py starting_closeness).
NOT_MET = "You haven't met them in your story yet."


def candidate(connection, key: str, now, city_id: str = '') -> dict:
    """What companion/cast.py `candidate` gives, with `family`: whose person they are, and their circle row. With
    `city_id`, someone living there whom the user has not met (companion/imports/known.py)."""
    met = optional(connection, 'SELECT * FROM story_people WHERE key=?', (key,))
    require(met is not None or city_id, NOT_MET, 404)
    data = story.city_data(connection, met['city_id'] if met else city_id)
    found = next(((host, row) for host, row in story_family.rows(connection, data) if row['seed'] == key), None)
    require(found is not None, NOT_MET, 404)
    host, row = found
    person = story_family.sheet_of(data, host, row)
    level = (pairs.pair(connection, pairs.companion_key(host['id']), key, now) or {}).get('start')
    return {'data': data, 'sheet': sheet(data, person, row), 'meetings': [], 'match': None, 'in_story': met,
            'family': {'host': host, 'row': row, 'role': person['role'], 'level': level}}


def sheet(data: dict, person: dict, row: dict) -> dict:
    """Their townsperson's sheet: what their page says over what the town's rules draw for their key."""
    details = circle.details_of(row)
    hood = next((item['id'] for item in data['neighborhoods'] if item['name'] == details.get('neighborhood')),
                data['neighborhoods'][0]['id'])
    drawn = townsfolk.resident(data, hood, 0, named=False, key=row['seed'])
    haunt = next((place for name in details.get('haunts') or () for place in data['places'] if place['name'] == name), None)
    picks = perception.complete({}, row['seed'])
    found = drawn | {key: person[key] for key in ('name', 'full', 'pronouns', 'age', 'occupation')} | {
        'role': person['occupation'] or 'local', 'love_life': False,
        'perception': perception.seeded_lines(row['seed'], townsfolk.modern(data)),
        **{facet: picks[facet] for facet in ('temperament', 'flaw', 'desire')}}
    if haunt:
        found['place'] = townsfolk.view(haunt)
    found.pop('folk', None)
    if person.get('folk') and person['folk'] in lifespans.kinds(data):
        found['folk'] = person['folk']
    found['goals'] = townsfolk.fitting(found, data)
    return found


def told(definition: dict, found: dict) -> dict:
    """The drafted profile with who they are to the companion they come from, their own week, and the note on their
    page in place of what was drawn about them."""
    family, sheet_ = found['family'], found['sheet']
    details = circle.details_of(family['row'])
    who, note = family['role'], (details.get('note') or '').strip()
    met = found['in_story']['meetings'] if found['in_story'] else 0
    host = family['host']['version']['definition']['name']
    definition |= {'identity': f"{definition['identity']} {who[:1].upper()}{who[1:]}.",
                   'history_together': met_text(met, host, f"{sheet_['name']} is {who}."),
                   # One step past what the meetings alone would give: they are family to someone the user is close to.
                   'starting_closeness': min(definition['starting_closeness'] + 1, CLOSEST) if met else 1}
    if week := decode(family['row']['schedule']):
        definition |= {'schedule': week, 'routine': ''}  # Their hours say it.
    if note:
        definition |= {'personality': note, 'background': f"{sheet_['name']} is {who}.", 'flaws': [],
                       'voice': ' '.join(profile_bank.speech(sheet_)), 'seen_as': note if len(note) <= SEEN else '',
                       'sees_self': '', 'skills': profile_bank.job_skills(found['data'], sheet_), 'interests': [],
                       'personality_sliders': None}
    return definition


def met_text(count: int, host: str, who: str) -> str:
    """How they and the user know each other. "You" holds from both sides: the user reads it on the form, and they read
    it in chat under "How you and the user know each other"."""
    if not count:
        return f'You have not met in person yet. {who}'
    times = {1: 'once', 2: 'twice'}.get(count, f'{count} times')
    return f'You have met in person {times}, and know each other through {host}. {who}'


def with_tie(found: dict, ties: list[dict]) -> list[dict]:
    """The new companion's ties, with how the two of them know each other told where the user left it out: as close as
    they are in the circle (companion/memory/pairs.py)."""
    family = found.get('family')
    if not family:
        return ties
    host, how = family['host']['id'], f"{found['sheet']['name']} is {family['role']}"
    mine = next((item for item in ties if item['companion_id'] == host), {'companion_id': host})
    return [item for item in ties if item['companion_id'] != host] + [
        {**mine, 'level': mine.get('level') or family['level'], 'how': mine.get('how') or how}]
