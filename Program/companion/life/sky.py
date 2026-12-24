"""One sky over the two of you (v1.7.0): the weather where a companion and the user are, the same for everything that
says or shows it.

The day's weather is recorded on the companion's agenda (companion/life/agenda.py `day_on`): the simulated sky
(companion/world/skies.py), or the real one where weather lookups are on (companion/mcp/weather.py), and the other
city's on a day away. The chat has always told that one. The moments when you're out (companion/life/out_moments.py),
an outing's scene (companion/life/outings.py) and the weather at the edges of the chat read it here too, so none of
them can say rain on a day another says is sunny.

`shown` is what the chat draws while they are together in person: the sky, whether they are indoors (it is outside the
window then, so it shows fainter and still) and whether it is evening. Indoors comes from the place's own entry in the
city, never from the words of the chat.
"""
from datetime import date, datetime, timedelta

from companion.almanac import sky as almanac
from companion.clock import stamp, zone
from companion.database import decode, optional
from companion.world import catalog, changes, custom, destinations, generators, skies

# Kinds of place under the open sky, where the city does not say (a place's `setting`), or says it is both.
OUTDOOR_KINDS = {'park', 'garden', 'trail', 'beach', 'square', 'docks', 'market', 'landmark', 'stadium', 'waterfront',
                 'viewpoint', 'street'}
ON_FOOT = {'way', 'outside'}  # Where the chat has them between places (companion/life/scene_now.py); a bus has a roof.
EVENING = range(17, 21)  # Where the sun's times are not known, or it does not set that day.
DUSK = timedelta(hours=1)  # Else an hour either side of sunset.
ZONE_SLACK = 3.5  # Hours a city's clock may stray from its own sun (all of China is on one zone; summer time adds one).


def worked_out(connection, data: dict | None, day: date) -> dict | None:
    """A city's weather on a day nothing is recorded for: looked up for a real city when a lookup was made, else
    simulated. None aboard a ship or without a climate."""
    from companion.mcp import weather
    if not data:
        return None
    typical = generators.conditions(data, day, skies.level_of(connection))
    found = weather.observed_for(connection, data['id'], day.isoformat()) if data.get('setting') == 'real' else None
    return {'season': (typical or {}).get('season'), **found} if found else typical


def over(connection, companion: dict, day: date) -> dict | None:
    """The weather over a companion on one of their days, in the city they are in: as their agenda has it, else worked
    out."""
    from companion.life import agenda, outings
    found = agenda.day_on(connection, companion['active_timeline_id'], day.isoformat())['weather']
    if found:
        return found
    trip = trip_on(connection, companion, day)
    data = city(connection, trip['city_id']) if trip else outings.city_data(connection, companion['version']['definition'])
    return worked_out(connection, data, day)


def trip_on(connection, companion: dict, day: date) -> dict | None:
    from companion.life import trips
    return trips.by_date(connection, companion['active_timeline_id'], day.isoformat()).get(day.isoformat())


def city(connection, city_id: str) -> dict | None:
    if destinations.is_stand_in(city_id):
        return destinations.city(city_id)
    return changes.resolve(city_id, custom.all_cities(connection))


# --- What the chat shows -----------------------------------------------------------------------------------------

def indoors(place: dict | None, data: dict | None = None) -> bool:
    """Whether a place has a roof: as its city says, else (nothing said, or a bit of both) by its kind. A home, or
    nowhere in particular, is indoors."""
    if not place:
        return True
    known = (catalog.find(data, place['id']) if data and place.get('id') else None) or place
    if known.get('setting') in ('indoor', 'outdoor'):
        return known['setting'] == 'indoor'
    return known.get('kind') not in OUTDOOR_KINDS


def evening(data: dict | None, local: datetime) -> bool:
    """Whether the light is an evening's in this city: around its sunset, or from 5 to 9 PM where it has none (an
    enclosed city, one without coordinates, or one whose map is a world away from the clock it runs on, as when a
    companion in a made-up city keeps the user's time)."""
    data = data or {}
    if data.get('enclosed') or 'lat' not in data or 'lon' not in data or not own_clock(data['lon'], local):
        return local.hour in EVENING
    sunset = almanac.sun(local.date(), data['lat'], data['lon'])[1]
    return abs(local - sunset) <= DUSK if sunset else local.hour in EVENING


def own_clock(lon: float, local: datetime) -> bool:
    """Whether noon on this clock is somewhere near noon by the sun at this longitude."""
    apart = (local.utcoffset() or timedelta()).total_seconds() / 3600 - lon / 15
    return abs((apart + 12) % 24 - 12) <= ZONE_SLACK


def seen(conditions: dict | None, inside: bool, local: datetime, data: dict | None) -> dict | None:
    """The weather as the chat draws it. A day from a lookup that named no sky says only wet or dry."""
    sky = (conditions or {}).get('sky') or ('rain' if (conditions or {}).get('rain') else None)
    return {'sky': sky, 'indoors': inside, 'evening': evening(data, local)} if sky else None


def shown(connection, companion: dict, found: dict, now: datetime) -> dict | None:
    """The weather around the two of them, for where they are (`found`, companion/life/together.py `state`), or None
    while they are apart, on a call, or somewhere with no weather."""
    if found['state'] != 'together':
        return None
    local = now.astimezone(zone(companion['version']['timezone']))
    from companion.life import long_distance, outings
    trip = long_distance.visiting(connection, companion, now)
    if trip:
        away = city(connection, trip['city_id'])
        inside = indoors(place_now(connection, companion, now), away)
        there = now.astimezone(long_distance.visit_zone(companion, trip))
        return seen(over(connection, companion, local.date()), inside, there, away)
    data = outings.city_data(connection, companion['version']['definition'])
    outing = found.get('outing')
    if not outing:
        inside = True  # Home together.
    elif outing.get('scene') and outing['place'].get('kind') == 'scene':
        inside = outing['scene']['kind'] not in ON_FOOT
    else:
        inside = indoors(outing['place'], data)
    return seen(over(connection, companion, local.date()), inside, local, data)


def place_now(connection, companion: dict, now: datetime) -> dict | None:
    """The place their agenda has them at this minute, on days away together."""
    row = optional(connection, "SELECT json_extract(entry, '$.place') AS place FROM life_agenda WHERE timeline_id=? "
                   "AND subject='companion' AND starts_at<=? AND ends_at>? ORDER BY starts_at DESC LIMIT 1",
                   (companion['active_timeline_id'], stamp(now), stamp(now)))
    return decode(row['place']) if row and row['place'] else None
