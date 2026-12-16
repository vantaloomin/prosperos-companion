"""A text they start because it is a habit of theirs (companion/life/flirty_texts.py)."""
from datetime import timedelta

import pytest
from conftest import reconcile, send, set_life
from test_together import mira, says

from companion.characters import current
from companion.life import flirty_texts, openers, steps
from companion.providers.chat import Chunk

HABIT = {'interests': [flirty_texts.HABIT], 'interests_picked': True}


def setup(client, monkeypatch, intimacy=HABIT, adult_side=True, step='exclusive'):
    monkeypatch.setattr(flirty_texts, 'CHANCE', 1.0)
    mira(client, monkeypatch, identity='32, a librarian.', relationship='romance', intimacy=intimacy)
    assert client.put('/api/settings', json={'adult_side': adult_side}).status_code == 200
    if step:
        assert client.put('/api/life/steps', json={'step': step}).status_code == 200


def plan(client, provider, text='come over tonight?'):
    """Monday 12:00: a visit to the user's place at 19:00 the same day."""
    says(provider)
    send(client, text, f'client-flirty-{len(provider.requests)}')
    return client.get('/api/life/outings').json()['outings']


def due(client, clock):
    with client.app.state.database.connect(write=True) as connection:
        return flirty_texts.due(connection, current(connection), clock.now())


@pytest.fixture
def couple(client, monkeypatch, provider):
    setup(client, monkeypatch)
    [visit] = plan(client, provider)
    assert (visit['activity'], visit['local_date'], visit['at_time']) == ('visit-yours', '2026-10-05', '19:00')
    return visit


def test_on_a_day_with_plans_they_send_one(client, couple, clock):
    clock.advance(timedelta(hours=5, minutes=30))  # 17:30, after work, the plan an hour and a half off.
    [trigger] = due(client, clock)
    assert trigger.key == 'flirty-text:2026-10-05' and trigger.kind == 'check_in' and trigger.template is None
    assert trigger.reason.startswith('You are seeing the user tonight, and you have a free minute.')
    assert 'a flirty text during the day about what comes later' in trigger.reason
    assert trigger.sources == (couple['id'],)
    with client.app.state.database.connect(write=True) as connection:
        assert trigger in openers.candidates(connection, current(connection), clock.now())


def test_not_at_work_and_not_once_the_plan_is_close(client, couple, clock):
    clock.advance(timedelta(hours=3))  # 15:00, at work.
    assert due(client, clock) == []
    clock.advance(timedelta(hours=3, minutes=30))  # 18:30, half an hour before.
    assert due(client, clock) == []


def test_a_plan_earlier_in_the_day_is_later_today(client, monkeypatch, provider, clock):
    setup(client, monkeypatch)
    clock.advance(timedelta(days=5, hours=-3))  # Saturday 09:00, a day off.
    [visit] = plan(client, provider, 'come over at 3pm today?')
    assert (visit['local_date'], visit['at_time']) == ('2026-10-10', '15:00')
    assert due(client, clock) == []  # Not before mid-morning.
    # A seeded minute between 10:00 and an hour before the plan, and from then on.
    with client.app.state.database.connect() as connection:
        at = flirty_texts.minute(current(connection), visit, 'flirty-text:2026-10-10')
    assert timedelta(hours=1) <= at - clock.now() <= timedelta(hours=4, minutes=12)
    clock.advance(at - clock.now() - timedelta(minutes=1))
    assert due(client, clock) == []
    clock.advance(timedelta(minutes=1))
    [trigger] = due(client, clock)
    assert trigger.reason.startswith('You are seeing the user later today,')
    clock.advance(clock.now().replace(hour=14, minute=1) - clock.now())  # Less than an hour before.
    assert due(client, clock) == []


@pytest.mark.parametrize('changes', [{'adult_side': False}, {'step': None},
                                     {'intimacy': {'interests': ['late-talks'], 'interests_picked': True}}])
def test_only_a_couple_with_the_habit_and_the_adult_side_on(client, monkeypatch, provider, clock, changes):
    setup(client, monkeypatch, **changes)
    assert len(plan(client, provider)) == 1
    with client.app.state.database.connect(write=True) as connection:
        found = current(connection)
        assert (flirty_texts.into_it(connection, found), steps.exclusive(connection, found, clock.now())) == \
            ('step' in changes, 'step' not in changes)
    clock.advance(timedelta(hours=5, minutes=30))
    assert due(client, clock) == []


def test_not_on_a_day_without_plans_and_only_some_days(client, monkeypatch, provider, clock):
    setup(client, monkeypatch)
    clock.advance(timedelta(hours=5, minutes=30))
    assert due(client, clock) == []
    clock.advance(timedelta(hours=-5, minutes=-30))
    plan(client, provider)
    clock.advance(timedelta(hours=5, minutes=30))
    monkeypatch.setattr(flirty_texts, 'CHANCE', 0.0)
    assert due(client, clock) == []


def test_it_holds_back_like_any_text_they_start(client, couple, clock):
    assert flirty_texts.due in openers.COOLED and flirty_texts.due in openers.PLANS
    # It never takes the day's text from news, an invitation or anything they have to say.
    assert openers.FINDERS.index(flirty_texts.due) > openers.FINDERS.index(openers.little_news)
    assert openers.FINDERS.index(flirty_texts.due) < openers.FINDERS.index(openers.check_in)


def test_the_model_is_asked_for_it_once(client, couple, clock, provider):
    reconcile(client)
    set_life(client, texts_first=True, texts_gap_hours=1)
    clock.advance(timedelta(hours=5, minutes=30))
    provider.replies = [[Chunk('Counting the minutes until seven.'), Chunk('', 'stop')]]
    sent = client.post('/api/life/texts/check').json()
    assert sent['state'] == 'sent', sent
    assert sent['message']['text'] == 'Counting the minutes until seven.'
    asked = '\n'.join(str(message['content']) for message in provider.requests[-1]['messages'])
    assert 'You like sending them a flirty text during the day about what comes later' in asked
    with client.app.state.database.connect() as connection:
        rows = connection.execute("SELECT trigger_key FROM openers WHERE trigger_key LIKE 'flirty-text:%'").fetchall()
    assert [row['trigger_key'] for row in rows] == ['flirty-text:2026-10-05']
    with client.app.state.database.connect(write=True) as connection:
        keys = [trigger.key for trigger in openers.candidates(connection, current(connection), clock.now())]
    assert 'flirty-text:2026-10-05' not in keys
