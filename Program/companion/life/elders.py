"""Grandparents, aunts and uncles old enough to be one (1.7.1).

The grandparent the app adds is drawn old (companion/life/circle.py `grandparent`), but one the character sheet names,
or the user adds by hand, was drawn as a parent is: a 36-year-old's grandfather was 62, still a line cook, and his
daughter 58 (1.7.0 review). `fitted` puts a grandparent whose age nobody gave at least a generation above every parent
in the circle, and retires them unless someone gave them a job. An aunt or uncle was drawn as a cousin is, so could be
younger than the companion; one who is gets an age in their parents' generation the same way. New circles pass through it as they are built, and
`mend` does the same once for a circle assembled before. Rules only, in human terms (companion/world/lifespans.py).
"""
from companion.clock import stamp, zone
from companion.database import decode, encode, many
from companion.life import named
from companion.world import generators, lifespans

# The usual ages the app draws, and the least a generation is.
AGES = (75, 95)
GENERATION = 18
AUNTS = ('aunt', 'uncle')
# The least a grandparent is older than the companion, and the oldest the app makes anyone.
ABOVE_THEM, OLDEST = 42, 102


def draw(seed: str, age: int, parents: list[int]) -> int:
    """A seeded age for the grandparent of someone this old, a generation above the oldest of these parents."""
    low = max(AGES[0], age + ABOVE_THEM)
    found = low + round((generators.unit(seed, 'age-a') + generators.unit(seed, 'age-b')) / 2 * max(AGES[1] - low, 0))
    return min(max(found, max(parents, default=0) + GENERATION), max(OLDEST, low))


def draw_aunt(seed: str, age: int) -> int:
    """A seeded age for the aunt or uncle of someone this old, about their parents' age."""
    low, high = generators.ROLES['aunt-or-uncle'][1]
    found = age + low + round((generators.unit(seed, 'age-a') + generators.unit(seed, 'age-b')) / 2 * (high - low))
    return max(age, min(found, OLDEST))


def life(details: dict, data: dict | None) -> int | None:
    return lifespans.life_age(details.get('age'), span(details, data))


def span(details: dict, data: dict | None) -> int | None:
    return lifespans.lifespan_of(details.get('own_kind') or details.get('folk'), data, details.get('lifespan'))


def is_grandparent(person: dict) -> bool:
    from companion.life import circle
    return circle.role_kind(person['role']) in circle.GRANDPARENTS


def is_aunt(person: dict) -> bool:
    return person['role'] in AUNTS


def is_elder(person: dict) -> bool:
    return is_grandparent(person) or is_aunt(person)


def parent_ages(people: list[dict], data: dict | None) -> list[int]:
    """The ages of the companion's own parents, in human terms (a stepparent's own parents are nobody here)."""
    from companion.life import circle
    found = [life(person['details'], data) for person in people if circle.role_kind(person['role']) == 'parent'
             and not person['role'].startswith('step')]
    return [age for age in found if age]


def fit(person: dict, age: int, parents: list[int], data: dict | None, seed: str, said: dict) -> dict | None:
    """Them at an age that works, a grandparent retired, or None when they are fine as they are. `said` is what the
    sheet or the user gave them ({age, job}), which stays."""
    details = person['details']
    now, aunt = life(details, data), is_aunt(person)
    youngest = age if aunt else max(age + 2 * GENERATION, max(parents, default=0) + GENERATION)
    if said.get('age') or now is None or details.get('late') or now >= youngest:
        return None
    drawn = draw_aunt(seed, age) if aunt else draw(seed, age, parents)
    details = {**details, 'age': lifespans.real_age(drawn, span(details, data))}
    if said.get('job') or aunt and drawn < generators.RETIRED_AT:
        return {**person, 'details': details}
    return {**person, 'career': '', 'details': {**details, 'career': 'Retired', 'employer': ''},
            'schedule': generators.RETIRED_SCHEDULE if details.get('local', True) else []}


def given(definition: dict) -> dict[str, dict]:
    """What the sheet says of each grandparent, aunt and uncle it names, by first name."""
    return {person['name'].split()[0]: person for person in named.in_circle(definition)
            if person['kind'] in ('grandparent', *AUNTS)}


def fitted(people: list[dict], definition: dict, data: dict | None, age: int | None, seed: str) -> list[dict]:
    """A circle as it is built, its grandparents, aunts and uncles at ages that work."""
    if age is None or not any(is_elder(person) for person in people):
        return people
    parents, said = parent_ages(people, data), given(definition)
    return [is_elder(person) and fit(person, age, parents, data, f"{seed}:elder:{person['name']}",
                                           said.get(person['name'].split()[0], {})) or person for person in people]


def opened(rows: list[dict]) -> list[dict]:
    return [{**row, 'details': decode(row['details']) or {}} for row in rows]


def mend(connection, companion: dict, world, rows: list[dict], now) -> bool:
    """A circle assembled earlier: a grandparent, aunt or uncle too young for it gets an age that works, and a week to match from now
    on. What the user gave them stays. True when anyone changed."""
    from companion.life import ages, circle
    if not any(is_elder(row) for row in rows):
        return False
    definition, today = companion['version']['definition'], now.astimezone(zone(companion['version']['timezone'])).date()
    age = ages.companion_life_age(connection, companion['id'], definition, today)
    if age is None:
        return False
    people, data = opened(rows), circle.city_data(definition, world)
    parents, sheet, changed = parent_ages(people, data), given(definition), False
    for person in [item for item in people if is_elder(item)]:
        edited = person['details'].get('edited') or ()
        said = sheet.get(person['name'].split()[0], {})
        said = {'age': 'age' in edited or said.get('age'),
                'job': {'job', 'employer'} & set(edited) or said.get('job')}
        found = fit(person, age, parents, data, person['seed'], said)
        if not found:
            continue
        changed = True
        schedule = person['schedule'] if said['job'] else encode(found['schedule'])
        connection.execute('UPDATE circle_people SET career=?, details=?, schedule=?, revision=revision+1, updated_at=? '
                           'WHERE id=?', (found['career'], encode(found['details']), schedule, stamp(now), person['id']))
        # Their birth date is worked out again (companion/life/ages.py `sync_circle`), and the days ahead of them.
        connection.execute("DELETE FROM birth_dates WHERE kind='circle' AND person_key=?", (person['id'],))
        for row in many(connection, "SELECT id FROM life_agenda WHERE timeline_id=? AND subject=? AND status='upcoming'",
                        (person['timeline_id'], person['id'])):
            connection.execute('DELETE FROM life_agenda WHERE id=?', (row['id'],))
        connection.execute('UPDATE agenda_cursors SET through=MIN(through, ?) WHERE timeline_id=? AND subject=?',
                           (stamp(now), person['timeline_id'], person['id']))
    return changed
