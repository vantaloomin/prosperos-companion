"""Who is where right now, for finding people in the Story (1.6.4, docs/story.md "Finding people").

The user can go anywhere at once, so having to go everywhere to see whether anyone is there was only a chore (the
primary tester, 2026-12-22, who read the city's file to learn where its well-known people should be and still found
nobody). So the place picker says who is at each place before the user goes, and People you know lists the people
worth looking for: the city's well-known people and the companions' own, with where they are now or when they usually
are there. Someone else at a place is only counted: who they are is found out by going.

It is asked for when the user opens either, never with every line of the story. Rules only: the same ones that decide
who is in the scene (companion/story.py `present`), read once for the whole city.
"""
from datetime import datetime

from companion import story, story_family, story_people
from companion.life import encounters
from companion.world import catalog, townsfolk


def around(database) -> dict:
    """{places: {place id: {names, others}}, find: [who the user could look for]} for the city the story is in."""
    now = database.clock.now()
    with database.connect() as connection:
        data = story.city_data(connection, story.scene_row(connection)['city_id'])
        known, cast = story_people.known(connection), story.town_cast(connection, data)
        out = everywhere(connection, data, now, known, cast)
        view = story.scene(connection, now)
        in_scene(out, view)
        places = {place_id: said(sheets, known) for place_id, sheets in out.items()}
        for item in story.companions(connection, view):  # The companions out in this city, by name and first.
            at = item['place']
            if at and at['city_id'] == data['id']:
                there = places.setdefault(at['id'], {'names': [], 'others': 0})
                there['names'].insert(0, item['name'])
        return {'places': places,
                'find': to_find(connection, view)}


def everywhere(connection, data: dict, now: datetime, known: dict, cast: dict) -> dict[str, list[dict]]:
    """{place id: the sheets of everyone there now}: what the scene would have place by place (`story.around`), with
    each of the city's residents looked at once."""
    moment, found = story.local_moment(data, now), {place['id']: {} for place in data['places']}
    skip = cast['own'] | set(cast['aliases'])
    for sheet, at in (*regulars(data, moment), *locals_(data, moment), *looked_for(data, moment, known, cast)):
        if sheet['key'] not in skip and at in found:  # Not at a bus stop, or anywhere else the story can't go.
            found[at].setdefault(sheet['key'], sheet)
    for sheet in story_family.everyone(connection, data):
        at = story_family.whereabouts(connection, sheet, data, now)['place']
        if at:
            found[at['id']].setdefault(sheet['key'], sheet)
    return {place_id: list(sheets.values()) for place_id, sheets in found.items() if sheets}


def spot(sheet: dict, data: dict, moment: datetime) -> str | None:
    place = townsfolk.whereabouts(sheet, data, moment)['place']
    return place and place['id']


def regulars(data: dict, moment: datetime):
    """(sheet, place id) for whoever works at a place or usually comes there, while they are at it."""
    for place in data['places']:
        for sheet in townsfolk.at_place(data, place['id'], moment.date()):
            if spot(sheet, data, moment) == place['id']:
                yield sheet, place['id']


def locals_(data: dict, moment: datetime):
    """(sheet, place id) for the residents out at a place near where they live (townsfolk.reaching)."""
    hoods = {place['id']: place['neighborhood'] for place in data['places']}
    near = {hood['id']: {hood['id'], *(item['id'] for item in catalog.nearby(data, hood['id'], 3))}
            for hood in data['neighborhoods']}
    for hood in data['neighborhoods']:
        for sheet in townsfolk.residents(data, hood['id'], False, moment.date()):
            at = spot(sheet, data, moment)
            if at in hoods and hood['id'] in near.get(hoods[at], ()):
                yield sheet, at


def looked_for(data: dict, moment: datetime, known: dict, cast: dict):
    """(sheet, place id) for the people looked for wherever their day takes them (`story.wanted`)."""
    for key in story.wanted(data, known):
        sheet = encounters.resolve(data, key, cast)
        if sheet and sheet['key'] == key and not townsfolk.gone(sheet, data, moment.date()):
            yield sheet, spot(sheet, data, moment)


def in_scene(out: dict[str, list[dict]], view: dict) -> None:
    """Whoever is with the user is where the story is, whatever their own day had them do (a date, or someone the user
    wrote in)."""
    there = [person['sheet'] for person in view['people']]
    keys = {sheet['key'] for sheet in there}
    for place_id, sheets in out.items():
        out[place_id] = [sheet for sheet in sheets if sheet['key'] not in keys]
    if there:
        out[view['place']['id']] = there


def said(sheets: list[dict], known: dict) -> dict:
    """Who is at a place as the picker says it: by name whoever the user knows, or knows of; anyone else counted."""
    names = [known[sheet['key']]['name'] if sheet['key'] in known else sheet['full'] for sheet in sheets
             if sheet['key'] in known or by_name(sheet)]
    return {'names': sorted(names), 'others': len(sheets) - len(names)}


def by_name(sheet: dict) -> bool:
    """Whether someone the user has not met is known by name: a companion's own people, and the city's well-known."""
    return bool(sheet.get('notable')) or story_family.is_theirs(sheet['key'])


def findable(connection, view: dict) -> list[dict]:
    """The well-known people and the companions' own whom the user has not met in the Story, by their sheets."""
    cast = story.town_cast(connection, view['data'])
    skip = cast['own'] | set(cast['aliases']) | {person['sheet']['key'] for person in view['people']} | set(view['known'])
    return [sheet for sheet in story_family.notables(view['data']) + story_family.everyone(connection, view['data'])
            if sheet['key'] not in skip]


def to_find(connection, view: dict) -> list[dict]:
    """Who the user could look for (`findable`): out somewhere now first, then by name."""
    data, now = view['data'], view['now']
    moment = story.local_moment(data, now)
    found = [person(data, sheet, story_family.whereabouts(connection, sheet, data, now)
                    if story_family.is_theirs(sheet['key']) else townsfolk.whereabouts(sheet, data, moment))
             for sheet in findable(connection, view)]
    return sorted(found, key=lambda item: (item['place'] is None, item['name']))


def person(data: dict, sheet: dict, now: dict) -> dict:
    place = now['place'] if now['place'] and not now['place']['id'].startswith('~') else None
    return {'key': sheet['key'], 'name': sheet['full'], 'first': sheet['name'], 'role': sheet['role'],
            'place': place and {'id': place['id'], 'name': place['name'], 'city_id': data['id']},
            'doing': now['doing'], 'usual': townsfolk.usual(sheet)}
