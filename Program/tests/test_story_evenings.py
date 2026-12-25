"""One evening is one meeting (tester, 2026-12-24): people met around 22:00 and stayed with until 1:00 read "Met twice"."""
from datetime import date, timedelta

import pytest

from companion import story_people
from companion.clock import parse, stamp
from companion.database import optional

THEM = {'key': 'town:1', 'full': 'Dana Reed', 'name': 'Dana'}
EVENING = parse('2026-12-23T22:00:00+00:00')


@pytest.fixture
def connection(client):
    with client.app.state.database.connect(write=True) as connection:
        yield connection


def meet(connection, *hours):
    """They come up this many hours after 22:00. Returns their row."""
    for after in hours:
        moment = EVENING + timedelta(hours=after)
        story_people.meet(connection, THEM, 'baltimore', stamp(moment), moment.date())
    return row(connection)


def row(connection):
    return optional(connection, 'SELECT * FROM story_people WHERE key=?', (THEM['key'],))


def test_an_evening_past_midnight_is_one_meeting(connection):
    found = meet(connection, 0, 1.5, 2.5, 3)
    assert (found['meetings'], found['last_day']) == (1, '2026-12-23')
    assert found['last_met_at'] == stamp(EVENING + timedelta(hours=3))


def test_the_day_after_that_evening_has_its_own_meeting(connection):
    assert meet(connection, 0, 3, 22)['meetings'] == 2  # 20:00 the next evening.
    assert meet(connection, 23, 27)['meetings'] == 2  # Which runs past midnight too.


def test_two_days_are_still_two_meetings(connection):
    assert meet(connection, 0, 11)['meetings'] == 2  # 9:00 the next morning.


def test_an_evening_never_runs_on_for_days(connection):
    assert meet(connection, *range(0, 30, 4))['meetings'] == 2


def counted(connection, times, last_after, last_day):
    """A row as versions before 1.7.1 left it."""
    connection.execute('DELETE FROM story_people')
    meet(connection, 0)
    connection.execute('UPDATE story_people SET meetings=?, last_met_at=?, last_day=?',
                       (times, stamp(EVENING + timedelta(hours=last_after)), last_day.isoformat()))


def test_evenings_counted_twice_before_are_mended(connection):
    counted(connection, 2, 3, date(2026, 12, 24))
    for _ in range(2):  # Every start runs it.
        story_people.mend_evenings(connection)
        assert (row(connection)['meetings'], row(connection)['last_day']) == (1, '2026-12-23')
    assert meet(connection, 22)['meetings'] == 2


@pytest.mark.parametrize('times, last_after, last_day', (
    (2, 21, date(2026, 12, 24)), (3, 48, date(2026, 12, 25)), (1, 1, date(2026, 12, 23))))
def test_other_counts_are_left_alone(connection, times, last_after, last_day):
    counted(connection, times, last_after, last_day)
    before = row(connection)
    story_people.mend_evenings(connection)
    assert row(connection) == before
