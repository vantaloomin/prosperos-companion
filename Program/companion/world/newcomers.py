"""Ordinary names the companion can give someone new in conversation (a new coworker, a neighbor), so the
chat model picks from the world data instead of inventing a name. One short context section."""
from companion.world import added_places, changes, custom, generators, naming

# Ages spread across adulthood, so a name fits whoever the companion mentions.
AGES = (24, 29, 34, 41, 48, 57, 66)
SUFFIXES = {'jr', 'sr', 'ii', 'iii', 'iv'}
# The parts of a character sheet that name people (companion/life/named.py reads the same ones).
SHEET = ('identity', 'background', 'routine', 'personality', 'location')


def city_for(connection, definition: dict) -> dict:
    for text in (definition.get('home_city'), definition.get('location')):
        if text and (data := changes.resolve(text, custom.all_cities(connection))):
            return added_places.merge(connection, data)
    return naming.DEFAULT_CITY


def surname(full: str) -> str:
    """The last word of a full name ("Freeman" for Mya Freeman), or '' for a single name."""
    words = [word for word in full.split() if word.casefold().rstrip('.') not in SUFFIXES]
    return words[-1] if len(words) > 1 else ''


def context_line(connection, version: dict, timeline_id: str, known=(), seen: str = '') -> tuple[str, str]:
    """Names for someone new, none of them a name the story has (naming.Taken): the companion's own, the people
    `known` to them, and anyone their sheet or the conversation so far (`seen`) names. A newcomer called Maria beside
    their sister Maria, or Marla, would read as her."""
    data, definition = city_for(connection, version['definition']), version['definition']
    sheet = ' '.join(str(definition.get(key) or '') for key in SHEET)
    taken = naming.Taken([definition.get('name', ''), *known], f'{sheet}\n{seen}')
    names = [generators.name(data, seed=f'newcomer:{timeline_id}:{index}', age=age,
                             avoid=[surname(definition.get('name', ''))], taken=taken)
             for index, age in enumerate(AGES)]
    return 'newcomers', '- ' + ', '.join(f"{item['full']} (about {age})" for item, age in zip(names, AGES))
