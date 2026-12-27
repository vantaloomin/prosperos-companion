"""The town's residents as last worked out, so asking again who is around costs almost nothing.

Nobody in town is stored: a person is rebuilt from their key (companion/world/townsfolk.py). That is exact but slow,
and one look at who is around a place goes through a few hundred residents. So what was worked out for a city is kept
while everything it was worked out from is still the same: the whole city as the caller holds it (its places, the
companion's town, who is kept, the user's own changes), the year, the townsfolk mix and the turnover levels. Those are
compared, not trusted: any difference starts afresh.
"""
import threading

from companion.world import decades, mix, turnover

# How many cities (or states of one) are kept: the ones asked for last.
MOST = 6
_held: list[tuple[dict, tuple, dict]] = []
_lock = threading.Lock()


def _standing(data: dict) -> tuple:
    """What a person is drawn from besides the city itself."""
    return (decades.years_back(), decades.offered_year(data), mix.fingerprint(), turnover.ACTIVE, turnover.history())


def of(data: dict) -> dict:
    """What is kept for this city as it stands now: a dict for the caller to look in and fill. The comparison is
    quick, since the parts of a city that did not change are the very same objects."""
    standing = _standing(data)
    with _lock:
        for place, (city, drawn_from, kept) in enumerate(_held):
            if drawn_from == standing and city == data:
                if place:
                    _held.insert(0, _held.pop(place))
                return kept
        kept = {}
        _held.insert(0, (dict(data), standing, kept))
        del _held[MOST:]
        return kept


def forget():
    with _lock:
        _held.clear()
