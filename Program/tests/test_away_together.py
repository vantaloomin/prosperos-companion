"""Away together (companion/life/away_together.py, Hit List #86): trips the companion and the user take together,
asked in the chat or planned by them, that fit their era and their ship (Vanta, 2026-11-03)."""
from datetime import date, timedelta

import pytest
from conftest import reconcile, send
from test_long_distance import FREE_WEEK, agenda, planned
from test_together import mira, notes, says, where

from companion.characters import current
from companion.life import away_together, long_distance, trips


def test_trip_asks_are_read_from_the_message():
    assert away_together.asked('long weekend in Lisbon this spring?')['place'] == 'Lisbon'
    assert away_together.asked("let's go to Italy this summer")['place'] == 'Italy'
    found = away_together.asked('we need a getaway, somewhere warm')
    assert found['strong'] and found['place'] == ''
    assert away_together.asked('wanna take a trip to the cabin by the lake?')['place'] == 'the cabin by the lake'
    for text in ('I went to Lisbon last year', 'how was work?', "let's not go on vacation", 'I love Italy'):
        assert away_together.asked(text) is None, text


@pytest.fixture
def couple(client, monkeypatch):
    """Mira in Chicago, free every day, and close enough to go away together."""
    mira(client, monkeypatch, home_city='Chicago', timezone='America/Chicago', schedule=FREE_WEEK)
    monkeypatch.setattr(trips, 'ACTIVE', True)
    monkeypatch.setattr(trips, 'CHANCE', 0.0)
    monkeypatch.setattr(trips, 'LONG_CHANCE', 0.0)
    monkeypatch.setattr(away_together, 'SOON', 0)


def together_trips(client):
    return [trip for trip in planned(client) if trip['visit'] == away_together.TOGETHER]


def test_asking_for_a_weekend_away_books_one(client, couple, provider):
    says(provider)
    send(client, 'long weekend in Lisbon? I could use a break with you', 'client-away-1')
    [trip] = together_trips(client)
    assert trip['city_name'] == 'Lisbon' and trip['city_id'].endswith(':b-lisbon')
    assert trip['away']['by'] == 'plane'
    assert 'You agreed to go away together' in notes(provider)


def test_a_place_too_soon_or_out_of_their_world_is_turned_down(client, couple, provider, monkeypatch):
    monkeypatch.setattr(away_together, 'SOON', 9)
    says(provider)
    send(client, 'weekend away in Lisbon?', 'client-away-2')
    assert not together_trips(client)
    assert "you don't know each other well enough yet" in notes(provider)


def test_a_1925_world_cannot_go_to_cancun_but_goes_to_atlantic_city(client, monkeypatch, provider):
    mira(client, monkeypatch, home_city='new-york-1925', timezone='America/New_York', schedule=FREE_WEEK)
    monkeypatch.setattr(away_together, 'SOON', 0)
    says(provider)
    send(client, 'a week in Cancún?', 'client-away-3')
    assert not together_trips(client)
    assert 'no place for a holiday in your day' in notes(provider)
    says(provider)
    send(client, "let's take a trip to Atlantic City", 'client-away-4')
    [trip] = together_trips(client)
    assert trip['city_name'] == 'Atlantic City' and trip['away']['by'] == 'train'
    assert trip['city_id'].startswith('away:interwar:1925:')


def test_a_ship_goes_to_its_own_decks_and_not_to_italy(client, monkeypatch, provider):
    mira(client, monkeypatch, home_city='long-meridian', schedule=FREE_WEEK)
    monkeypatch.setattr(away_together, 'SOON', 0)
    says(provider)
    send(client, 'take me to Italy?', 'client-away-5')
    assert not together_trips(client)
    assert 'Italy is out of reach: you live aboard ship' in notes(provider)
    says(provider)
    send(client, 'we need a weekend away, just us', 'client-away-6')
    [trip] = together_trips(client)
    assert trip['away']['by'] in ('tram', 'lift', 'shuttle') and trip['city_id'].startswith('away:ship:')


def test_a_week_away_takes_vacation_days(client, monkeypatch, provider):
    mira(client, monkeypatch, home_city='Chicago', timezone='America/Chicago')
    monkeypatch.setattr(away_together, 'SOON', 0)
    from companion.life import work
    monkeypatch.setattr(work, 'ACTIVE', True)
    reconcile(client)  # Work life starts.
    says(provider)
    send(client, "let's go to Rome in January", 'client-away-7')
    [trip] = together_trips(client)
    assert trip['start_date'] >= '2027-01-01' and trip['away']['by'] == 'plane'
    days = (date.fromisoformat(trip['end_date']) - date.fromisoformat(trip['start_date'])).days + 1
    assert days == 5
    with client.app.state.database.connect() as connection:
        companion = current(connection)
        off = work.vacation_dates(connection, companion, date.fromisoformat(trip['start_date']),
                                  date.fromisoformat(trip['end_date']))
    weekdays = {day for offset in range(days) if (day := date.fromisoformat(trip['start_date']) +
                                                  timedelta(days=offset)).weekday() < 5}
    assert {day.isoformat() for day in weekdays} <= set(off)


def test_their_own_idea_comes_as_news_and_runs_like_a_visit(client, couple, provider, clock, monkeypatch):
    monkeypatch.setattr(away_together, 'CHANCE', {1: 1.0, 2: 1.0, 3: 1.0})
    monkeypatch.setattr(away_together.together, 'close', lambda *_args: True)
    monkeypatch.setattr(long_distance, 'FIRST_TEXTS', True)
    reconcile(client)
    assert not together_trips(client)  # Not a plan between them until they have told the user.
    with client.app.state.database.connect(write=True) as connection:
        companion = current(connection)
        [trigger] = long_distance.news_due(connection, companion, clock.now())
        tell(connection, companion, trigger, clock.now())
    [trip] = together_trips(client)
    assert trip['company']['name'] == 'you'
    assert trigger.kind == 'visit_news' and 'You just booked a trip away for the two of you' in trigger.reason
    assert trigger.template[0].isupper() and trip['city_name'] in trigger.template
    start = date.fromisoformat(trip['start_date'])
    clock.advance(timedelta(days=(start - clock.now().date()).days, hours=4))  # 16:00 UTC, morning in Chicago.
    reconcile(client)
    found = where(client)
    assert found['state'] == 'together' and found['kind'] == 'away'
    assert found['text'] == f"Away {trip['away']['prep']} {trip['city_name']}"
    blocks = agenda(client, start.isoformat())
    assert any(block.get('trip') == trip['id'] for block, _entry in blocks)
    day = client.get('/api/life/routine').json()['today']  # Today's day strip: the waking day is one block.
    assert [slot['block']['label'] for slot in day if slot['block']['kind'] == 'away'] == \
        [f"Away {trip['away']['prep']} {trip['city_name']}"]
    says(provider)
    send(client, 'this place is amazing', 'client-away-8')
    assert 'You and the user are away together' in notes(provider) and 'day 1 of' in notes(provider)
    end = date.fromisoformat(trip['end_date'])
    clock.advance(timedelta(days=(end - start).days + 1))
    reconcile(client)
    memories = client.get('/api/memories').json()
    found = [memory for memory in (memories if isinstance(memories, list) else memories.get('memories', []))
             if memory['subject'].startswith('Away together')]
    assert found and 'went away together' in found[0]['value']


def tell(connection, companion, trigger, now):
    """The first text with the news goes out."""
    message_id = f'news-{trigger.key}'
    connection.execute("INSERT INTO messages (id, timeline_id, seq, role, text, status, active, character_version_id, "
                       "memory_revision, created_at, completed_at) VALUES (?, ?, 999, 'companion', ?, 'complete', 1, ?, "
                       "0, ?, ?)", (message_id, companion['active_timeline_id'], trigger.template,
                                    companion['active_version_id'], now.isoformat(), now.isoformat()))
    connection.execute("INSERT INTO openers (id, timeline_id, trigger_key, kind, facts, message_id, wording, created_at) "
                       "VALUES (?, ?, ?, ?, '[]', ?, 'template', ?)", (message_id, companion['active_timeline_id'],
                                                                      trigger.key, trigger.kind, message_id,
                                                                      now.isoformat()))


def test_their_own_idea_never_told_quietly_lapses(client, couple, provider, clock, monkeypatch):
    """Tester 2026-11-18: a trip turned up on Today that nobody had said a word about, and the companion covered for
    it ("booked it a while back"). Untold, it stays out of the chat and Today, and lapses with nothing called off."""
    monkeypatch.setattr(away_together, 'CHANCE', {1: 1.0, 2: 1.0, 3: 1.0})
    monkeypatch.setattr(away_together.together, 'close', lambda *_args: True)
    reconcile(client)
    with client.app.state.database.connect() as connection:
        [row] = connection.execute("SELECT * FROM trips WHERE visit='together'").fetchall()
        assert long_distance.untold(connection, dict(row))
    says(provider)
    send(client, 'how was your day?', 'client-away-untold')
    assert 'It is booked' not in notes(provider) and row['city_name'] not in notes(provider)
    clock.advance(long_distance.NEWS_WITHIN + timedelta(hours=1))
    reconcile(client)
    with client.app.state.database.connect() as connection:
        found = dict(connection.execute('SELECT * FROM trips WHERE id=?', (row['id'],)).fetchone())
    assert found['status'] == 'cancelled' and found['removed_at'] and not found['cancelled_at']
    assert not together_trips(client)
    says(provider)
    send(client, 'and today?', 'client-away-untold-2')
    assert 'called off' not in notes(provider)


def branch(client, message_id, text):
    """The user edits one of their messages: the chat goes on in a new timeline."""
    made = client.post('/api/timelines', json={'message_id': message_id, 'text': text})
    assert made.status_code in (200, 201), made.text
    assert client.post(f"/api/timelines/{made.json()['id']}/activate").status_code == 200


def test_a_trip_they_told_you_about_outlives_an_edited_message(client, couple, provider, clock, monkeypatch):
    """Tester 2027-01-02: three days away, told of and looked forward to, were gone from Today once the user edited a
    later message, and never happened."""
    monkeypatch.setattr(away_together, 'CHANCE', {1: 1.0, 2: 1.0, 3: 1.0})
    monkeypatch.setattr(away_together.together, 'close', lambda *_args: True)
    monkeypatch.setattr(long_distance, 'FIRST_TEXTS', True)
    says(provider)
    send(client, 'morning you', 'client-away-branch-1')
    reconcile(client)
    with client.app.state.database.connect(write=True) as connection:
        companion = current(connection)
        [trigger] = long_distance.news_due(connection, companion, clock.now())
        tell(connection, companion, trigger, clock.now())
    [trip] = together_trips(client)
    clock.advance(timedelta(minutes=5))
    later = send(client, 'I suppose you are asleep', 'client-away-branch-2')
    monkeypatch.setattr(away_together, 'CHANCE', {1: 0.0, 2: 0.0, 3: 0.0})
    branch(client, later['message']['id'], 'Are you asleep?')
    clock.advance(long_distance.NEWS_WITHIN + timedelta(hours=1))
    reconcile(client)  # Nor is it taken off as one nobody told them of.
    [kept] = together_trips(client)
    assert kept['id'] != trip['id'] and kept['state'] == 'planned'
    assert (kept['city_name'], kept['start_date'], kept['end_date']) == \
        (trip['city_name'], trip['start_date'], trip['end_date'])
    clock.advance(timedelta(days=(date.fromisoformat(kept['start_date']) - clock.now().date()).days))
    reconcile(client)
    assert where(client)['kind'] == 'away'


def test_a_trip_asked_for_in_an_edited_message_stays_behind(client, couple, provider, clock):
    says(provider)
    send(client, 'morning you', 'client-away-branch-3')
    clock.advance(timedelta(minutes=5))
    says(provider)
    asked = send(client, 'weekend away in Milwaukee?', 'client-away-branch-4')
    clock.advance(timedelta(minutes=5))
    later = send(client, 'cannot wait', 'client-away-branch-5')
    [trip] = together_trips(client)
    branch(client, later['message']['id'], 'so excited')
    [kept] = together_trips(client)
    assert kept['city_name'] == trip['city_name'] and kept['message_id'] not in (None, trip['message_id'])
    with client.app.state.database.connect() as connection:
        copy = connection.execute('SELECT id FROM messages WHERE timeline_id=? AND text=?',
                                  (kept['timeline_id'], 'weekend away in Milwaukee?')).fetchone()['id']
    assert asked['message']['id'] != copy
    branch(client, copy, 'how was your day?')
    assert not together_trips(client)


def test_a_trip_that_happened_and_was_taken_off_comes_back(client, couple, provider):
    """Branches made before 1.7.5 took a past trip off as one never told of (long_distance.restore_taken)."""
    says(provider)
    send(client, 'weekend away in Milwaukee?', 'client-away-restore')
    [trip] = together_trips(client)
    with client.app.state.database.connect(write=True) as connection:
        connection.execute("UPDATE trips SET status='cancelled', removed_at=created_at")
        long_distance.restore_taken(connection)
        found = connection.execute('SELECT status FROM trips WHERE id=?', (trip['id'],)).fetchone()['status']
        assert found == 'cancelled'  # One that never came stays off.
        connection.execute("UPDATE trips SET memory_id='kept'")
        long_distance.restore_taken(connection)
        found = connection.execute('SELECT * FROM trips WHERE id=?', (trip['id'],)).fetchone()
        assert found['status'] == 'planned' and found['removed_at'] is None


def test_a_trip_the_app_got_wrong_is_removed_quietly(client, couple, provider):
    says(provider)
    send(client, 'weekend away in Milwaukee?', 'client-away-remove')
    [trip] = together_trips(client)
    removed = act(client, trip['id'], 'remove')
    assert removed.status_code == 200, removed.text
    [found] = together_trips(client)
    assert found['state'] == 'cancelled' and found['removed'] and found['undo']
    says(provider)
    send(client, 'hey you', 'client-away-remove-2')
    assert 'called off' not in notes(provider) and 'Milwaukee' not in notes(provider)
    assert act(client, trip['id'], 'undo').status_code == 200
    [back] = together_trips(client)
    assert back['state'] == 'planned' and not back['removed']


def test_a_trip_asked_for_a_day_that_does_not_work_is_not_moved_to_another_weekend(client, monkeypatch, provider):
    """Tester 2026-11-18: a trip asked for Monday, which they work, came out as the weekend after at a place the app
    picked. The day said or nothing."""
    mira(client, monkeypatch, home_city='camelot')
    monkeypatch.setattr(away_together, 'SOON', 0)
    monkeypatch.setattr(away_together, 'on_day', lambda *_args: None)
    says(provider)
    send(client, 'what about a little trip by the river on monday?', 'client-away-day')
    assert not together_trips(client)
    assert "the day they named doesn't work for you for a trip away" in notes(provider)


def act(client, trip_id, action):
    return client.post(f'/api/life/trips/{trip_id}/{action}')


def test_somewhere_else_head_home_and_stay_on(client, couple, provider, clock):
    says(provider)
    send(client, 'weekend getaway somewhere by the sea?', 'client-away-9')
    [trip] = together_trips(client)
    moved = act(client, trip['id'], 'elsewhere')
    assert moved.status_code == 200, moved.text
    assert moved.json()['city_name'] != trip['city_name']
    start = date.fromisoformat(trip['start_date'])
    clock.advance(timedelta(days=(start - clock.now().date()).days, hours=4))
    assert act(client, trip['id'], 'elsewhere').status_code == 409
    home = act(client, trip['id'], 'home')
    assert home.status_code == 200, home.text
    assert home.json()['end_date'] == start.isoformat()
    stay = act(client, trip['id'], 'stay')
    assert stay.status_code == 200 and stay.json()['end_date'] == trip['end_date']
    act(client, trip['id'], 'home')
    clock.advance(timedelta(minutes=3))
    assert act(client, trip['id'], 'stay').status_code == 409


def test_cancel_and_undo_a_trip_together(client, couple, provider):
    says(provider)
    send(client, 'weekend away in Milwaukee?', 'client-away-10')
    [trip] = together_trips(client)
    assert act(client, trip['id'], 'cancel').status_code == 200
    assert [found['status'] for found in together_trips(client)] == ['cancelled']
    assert act(client, trip['id'], 'undo').status_code == 200
    assert [found['status'] for found in together_trips(client)] == ['planned']


def test_a_trip_moves_planned_vacation_days_rather_than_adding_more():
    from companion.life import work
    july = [f'2027-07-0{day}' for day in range(5, 10)]
    january = ['2027-01-04', '2027-01-05', '2027-01-06']
    found = work.moved(july, [('2026-10-05', january)])
    assert len(found) == len(july) and set(january) <= set(found)
    assert found[-2:] == july[-2:]
    assert work.moved(july, [('2027-08-01', january)]) == sorted(july + january)  # Booked after July: nothing to move.


# --- A tester's river walk (1.4.1): the place said is kept, the day asked is kept, and the user picks the place ---

def test_a_day_word_is_never_the_place_and_a_walk_is_an_outing():
    found = away_together.asked('what about a little trip by the river on monday?')
    assert found['place'] == '' and found['strong']
    assert away_together.asked('how about a little trip on monday, just a walk by the river?')['day_out']
    assert not away_together.asked('a weekend trip to the river, with walks?')['day_out']


@pytest.fixture
def camelot(client, monkeypatch):
    mira(client, monkeypatch, home_city='camelot', schedule=FREE_WEEK)
    monkeypatch.setattr(trips, 'ACTIVE', True)
    monkeypatch.setattr(trips, 'CHANCE', 0.0)
    monkeypatch.setattr(trips, 'LONG_CHANCE', 0.0)
    monkeypatch.setattr(away_together, 'SOON', 0)


def test_a_trip_by_the_river_goes_to_the_river_valley_on_the_day_asked(client, camelot, provider, clock):
    says(provider)
    send(client, 'what about a little trip by the river on monday?', 'client-away-11')
    [trip] = together_trips(client)
    assert trip['city_name'] == 'the river valley'
    start = date.fromisoformat(trip['start_date'])
    assert start.weekday() == 0 and 0 < (start - clock.now().date()).days <= 7


def test_a_walk_by_the_river_on_monday_is_not_a_trip(client, camelot, provider):
    says(provider)
    send(client, 'we could take a little trip on monday, a walk by the river?', 'client-away-12')
    assert not together_trips(client)


def test_the_place_picker_offers_the_first_place_back_and_moves_there(client, camelot, provider):
    says(provider)
    send(client, "let's take a weekend trip to the river", 'client-away-13')
    [trip] = together_trips(client)
    assert trip['city_name'] == 'the river valley'
    picked = client.get(f"/api/life/trips/{trip['id']}/places").json()
    assert picked and all(item['name'] != 'the river valley' for item in picked)
    other = picked[-1]
    moved = client.post(f"/api/life/trips/{trip['id']}/elsewhere", json={'key': other['key']})
    assert moved.status_code == 200, moved.text
    assert moved.json()['city_name'] == other['name'] and moved.json()['status'] == 'planned'
    offered = client.get(f"/api/life/trips/{trip['id']}/places").json()
    assert offered[0]['name'] == 'the river valley' and offered[0]['first']
    back = client.post(f"/api/life/trips/{trip['id']}/elsewhere", json={'key': offered[0]['key']})
    assert back.json()['city_name'] == 'the river valley'
    assert client.post(f"/api/life/trips/{trip['id']}/elsewhere", json={'key': 'g-nowhere'}).status_code == 409
