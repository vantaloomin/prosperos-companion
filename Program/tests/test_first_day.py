"""A new companion moved to an earlier time zone keeps what they started with (companion/life/first_day.py)."""
from datetime import UTC, datetime, timedelta

import pytest

PANELS = {'home': 'items', 'pets': 'pets', 'wardrobe': 'items', 'hobbies': 'hobbies'}


@pytest.fixture
def made(client, clock):
    """Made on a Paris evening (20:00 UTC) from a town on Tokyo time, where it is already the next day."""
    clock.instant = datetime(2026, 12, 24, 20, 0, tzinfo=UTC)
    response = client.post('/api/companion', json={
        'name': 'Yasuo', 'timezone': 'Asia/Tokyo', 'home_city': 'baltimore', 'interests': ['reading', 'cooking'],
        'identity': '29. A baker with a one-eyed cat named Pickle.'})
    assert response.status_code == 200, response.text
    return response.json()


def have(client) -> dict:
    """What each panel of the Character page lists, by id."""
    return {panel: {item.get('id') or item.get('key') for item in client.get(f'/api/life/{panel}').json()[key]}
            for panel, key in PANELS.items()}


def move(client, made, timezone):
    response = client.post('/api/companion/versions', json={
        'definition': {**made['version']['definition'], 'timezone': timezone}, 'note': '',
        'expected_version_id': made['active_version_id']})
    assert response.status_code == 200, response.text


def test_moving_to_an_earlier_clock_keeps_everything_they_have(client, made, clock):
    before = have(client)
    assert all(before.values())
    move(client, made, 'Europe/Paris')
    assert client.get('/api/life/home').json()['today'] == '2026-12-24'
    assert have(client) == before
    clock.advance(timedelta(hours=4))
    assert have(client) == before


def test_what_the_user_removed_stays_removed(client, made):
    gone = next(item for item in client.get('/api/life/home').json()['items'] if item['kind'] == 'favorite')
    client.post(f"/api/life/home/items/{gone['id']}/remove", json={})
    move(client, made, 'Europe/Paris')
    view = client.get('/api/life/home?include_removed=true').json()
    assert gone['id'] not in {item['id'] for item in view['items']}
    assert gone['id'] in {item['id'] for item in view['removed']}


def test_changes_ahead_keep_their_day(client, made):
    client.get('/api/life/home')
    database = client.app.state.database
    with database.connect(write=True) as connection:
        connection.execute("UPDATE home_items SET since='2026-12-28' WHERE kind='favorite'")
    move(client, made, 'Europe/Paris')
    with database.connect() as connection:
        days = {row['kind']: row['since'] for row in connection.execute('SELECT kind, since FROM home_items').fetchall()}
    assert days['favorite'] == '2026-12-28' and days['home'] == '2026-12-24'
