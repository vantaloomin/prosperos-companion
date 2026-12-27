"""Who is on Matchlight (companion/dating.py pool) is kept between looks, but never past what it was worked out from:
one world's town is not shown in another's, whatever their sliders were."""
from datetime import UTC, datetime, time, timedelta

import pytest
from test_cast import ok

from companion import dating
from companion.world import turnover


@pytest.fixture(autouse=True)
def a_small_town_that_changes_hands(monkeypatch):
    monkeypatch.setattr(turnover, 'ACTIVE', True)
    monkeypatch.setattr(dating.townsfolk, 'APP_MEMBERS', 0)
    dating._POOLS.clear()
    yield
    dating._POOLS.clear()


def on_the_app(app) -> list[str]:
    with app.state.database.connect() as connection:
        return [sheet['key'] for sheet, _found in dating.pool(dating.looking_in(connection, None))]


def test_each_world_shows_its_own_town(client, app, clock):
    """Both worlds are in the same city, and only the first had Life's big turns at its most for two years."""
    clock.instant = datetime.combine(turnover.START + timedelta(days=7), time(12), UTC)
    ok(client.put('/api/life/settings', json={'life_turns': 3}))
    clock.instant += timedelta(days=2 * 365)
    first = on_the_app(app)
    made = ok(client.post('/api/worlds', json={}))
    ok(client.post(f"/api/worlds/{made['id']}/switch"))
    shown = on_the_app(app)
    dating._POOLS.clear()
    assert shown == on_the_app(app) != first


def test_a_slider_changes_nobody_there_today(client, app, clock):
    """A change moves the town on from the week after it (companion/world/turnover.py), on Matchlight as elsewhere."""
    clock.instant = datetime.combine(turnover.START + timedelta(days=2 * 365), time(12), UTC)
    before = on_the_app(app)
    ok(client.put('/api/life/settings', json={'life_turns': 3, 'people_pass_away': True, 'loss': 3}))
    assert on_the_app(app) == before
    clock.instant += timedelta(days=2 * 365)
    shown = on_the_app(app)
    dating._POOLS.clear()
    assert shown == on_the_app(app) != before
