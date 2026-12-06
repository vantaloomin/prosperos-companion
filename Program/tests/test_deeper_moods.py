"""Deeper moods (Hit List #92): big things linger a night or two, a background mood with a cause sits under the mood
of the moment, and Settings > Realism > In chat > Their moods scales it (companion/moods.py,
companion/life/lingering.py, companion/life/background_mood.py)."""
import json
import sqlite3
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from conftest import send, set_life, show
from test_moods import key, mood_of, set_mood

from companion import moods
from companion.clock import stamp
from companion.database import identifier
from companion.life import background_mood, lingering, today, work

DAY = timedelta(days=1)


def write(client):
    return client.app.state.database.connect(write=True)


def today_of(client, clock) -> date:
    """The main companion's local day."""
    with client.app.state.database.connect() as connection:
        found = connection.execute('SELECT id FROM companions WHERE slot=1').fetchone()[0]
        return date.fromisoformat(moods.local_day(connection, key(found), clock.now()))


def shown(client, companion_id) -> tuple[str, int] | None:
    found = mood_of(client, companion_id)
    return (found['feeling'], found['intensity']) if found else None


def found_out(client, companion_id, about):
    """`companion_id` finds out a secret about `about` that was kept from them."""
    database = client.app.state.database
    secret = {'subjects': [{'key': key(about)}], 'statement': 'Billy kissed someone else.'}
    with write(client) as connection:
        moods.found_out(connection, secret, key(companion_id), database.clock.now())


# The slider --------------------------------------------------------------------------------------------------------

def test_a_new_world_starts_on_true_to_life_and_the_slider_saves(client, companion):
    assert client.get('/api/life/settings').json()['moods_realism'] == 2
    assert set_life(client, moods_realism=3)['moods_realism'] == 3
    assert client.put('/api/life/settings', json={'moods_realism': 4}).status_code == 422


@pytest.mark.parametrize(('drama', 'expected'), [(0, 1), (1, 2), (2, 2), (3, 3)])
def test_an_older_world_gets_its_moods_by_its_preset(tmp_path, drama, expected):
    """An easy life keeps the light moods it had, a dramatic one feels them deeply, every other moves to true to life."""
    from companion.database import add_columns, initialize
    connection = sqlite3.connect(tmp_path / 'old.sqlite3')
    initialize(connection, '2026-10-01T00:00:00Z')
    connection.execute('ALTER TABLE life_settings DROP COLUMN moods_realism')
    connection.execute('ALTER TABLE moods DROP COLUMN since')
    connection.execute('UPDATE life_settings SET drama=?', (drama,))
    add_columns(connection)
    assert connection.execute('SELECT moods_realism FROM life_settings').fetchone()[0] == expected
    connection.close()


def test_off_keeps_them_always_even(client, companion, connected, provider, clock, monkeypatch):
    set_mood(client, companion['id'], 'sad', 2)
    assert shown(client, companion['id']) == ('sad', 2)
    set_life(client, moods_realism=0)
    assert mood_of(client, companion['id']) is None
    set_mood(client, companion['id'], 'annoyed', 2)  # Nothing is kept while it is off.
    with write(client) as connection:
        assert not moods.from_user(connection, key(companion['id']), 'You are so annoying.', clock.now())
        work.record(connection, companion['active_timeline_id'], 'test', 'laid-off', today_of(client, clock),
                    'laid off', 1, 0, clock.now())
    assert mood_of(client, companion['id']) is None
    send(client, 'Hey, how are you?', 'moods-off-1')
    assert '## How you feel right now' not in provider.requests[-1]['prompt']
    set_life(client, moods_realism=2)
    assert shown(client, companion['id']) == ('sad', 2)  # Back on: the mood they had is there again.
    clock.advance(moods.FADE * 2)
    assert shown(client, companion['id']) == ('sad', 3)  # And once it fades, what their life holds counts again.


# Big things linger -------------------------------------------------------------------------------------------------

def test_a_secret_coming_out_lingers_two_nights_and_drops_a_step_each_morning(client, companion, clock):
    other = identifier()
    found_out(client, companion['id'], other)
    assert shown(client, companion['id']) == ('hurt', 2)
    clock.advance(timedelta(hours=9))  # It holds through the day: no fading by the hour.
    assert shown(client, companion['id']) == ('hurt', 2)
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('hurt', 1)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_on_light_a_secret_coming_out_clears_overnight_as_before(client, companion, clock):
    set_life(client, moods_realism=1)
    found_out(client, companion['id'], identifier())
    assert shown(client, companion['id']) == ('hurt', 2)
    clock.advance(moods.FADE)
    assert shown(client, companion['id']) == ('hurt', 1)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_deeply_felt_holds_the_first_morning(client, companion, clock):
    set_life(client, moods_realism=3)
    found_out(client, companion['id'], identifier())
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('hurt', 2)
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('hurt', 1)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_an_everyday_mood_still_clears_overnight(client, companion, clock):
    set_mood(client, companion['id'], 'sad', 3)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def laid_off(client, companion, clock, kind='laid-off', text='laid off'):
    with write(client) as connection:
        work.record(connection, companion['active_timeline_id'], f'test:{kind}', kind, today_of(client, clock), text,
                    1, 0, clock.now())


def test_losing_a_job_weighs_for_days(client, companion, clock):
    laid_off(client, companion, clock)
    found = mood_of(client, companion['id'])
    assert (found['feeling'], found['intensity'], found['reason']) == ('sad', 3, 'Mira was laid off')
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('sad', 2)
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('sad', 1)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_a_promotion_carries_over_one_night_and_light_has_none_of_it(client, companion, clock):
    laid_off(client, companion, clock, 'promotion', 'promoted at work')
    assert shown(client, companion['id']) == ('happy', 2)
    clock.advance(DAY)
    found = mood_of(client, companion['id'])
    assert (found['feeling'], found['intensity'], found['reason']) == ('happy', 1, 'Mira was promoted at work')
    set_life(client, moods_realism=1)
    assert mood_of(client, companion['id']) is None
    set_life(client, moods_realism=2)
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_a_breakup_and_a_split_linger_and_getting_back_together_ends_it(client, companion, clock):
    timeline_id = companion['active_timeline_id']
    with write(client) as connection:
        connection.execute("INSERT INTO breakups (id, timeline_id, companion_id, ladder, ended_by, ended_at, created_at) "
                           "VALUES ('b1', ?, ?, 'romance', 'them', ?, ?)",
                           (timeline_id, companion['id'], stamp(clock.now()), stamp(clock.now())))
    found = mood_of(client, companion['id'])
    assert (found['feeling'], found['intensity'], found['reason']) == ('sad', 3, 'the breakup')
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('sad', 2)
    with write(client) as connection:
        connection.execute('UPDATE breakups SET together_at=?', (stamp(clock.now()),))
        connection.execute("INSERT INTO love_partners (id, timeline_id, companion_id, name, met_on, ended_on, ended_how, "
                           "created_at) VALUES ('p1', ?, ?, 'Tom Reyes', '2026-08-01', ?, 'split', '')",
                           (timeline_id, companion['id'], today_of(client, clock).isoformat()))
        connection.execute("INSERT INTO love_partners (id, timeline_id, companion_id, name, secret, met_on, ended_on, "
                           "ended_how, created_at) VALUES ('p2', ?, ?, 'Ana Cruz', 1, '2026-08-01', ?, 'split', '')",
                           (timeline_id, companion['id'], today_of(client, clock).isoformat()))
    found = mood_of(client, companion['id'])
    assert (found['feeling'], found['intensity'], found['reason']) == ('sad', 2, 'Mira and Tom split up')


def test_a_hard_turn_in_a_dramatic_storyline_is_still_there_the_next_day(client, companion, clock, monkeypatch):
    yesterday = (today_of(client, clock) - DAY).isoformat()

    def visible(*_args, **_kwargs):
        beat = {'on': yesterday, 'tone': 'bad', 'text': "Mira's sister stopped speaking to her."}
        return [{'story': 'family_rift', 'level': 'dramatic', 'beats': [beat]},
                {'story': 'work_praise', 'level': 'quiet', 'beats': [{**beat, 'text': 'A quiet one.'}]},
                {'story': 'family_secret', 'level': 'soap opera', 'beats': [{**beat, 'text': 'A secret one.'}]}]
    monkeypatch.setattr(lingering, 'storylines', SimpleNamespace(
        local_today=lingering.storylines.local_today, visible=visible))
    found = mood_of(client, companion['id'])
    assert (found['feeling'], found['intensity'], found['reason'], found['since']) == (
        'sad', 1, "Mira's sister stopped speaking to her", yesterday)


def test_kind_words_ease_a_lingering_mood_a_step_and_it_keeps_lingering(client, companion, clock):
    laid_off(client, companion, clock)
    with write(client) as connection:
        assert moods.from_user(connection, key(companion['id']), "I'm so sorry. I'm here for you.", clock.now())
    assert shown(client, companion['id']) == ('sad', 2)
    clock.advance(timedelta(hours=9))
    assert shown(client, companion['id']) == ('sad', 2)  # Still something big: it does not fade by the hour.
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('sad', 1)


@pytest.mark.parametrize(('reason', 'shown'), [
    ('Mira was laid off', 'they were laid off'), ('Mira and Tom split up', 'they and Tom split up'),
    ("Mira's cat Bo died", 'their cat Bo died'), ('Mira got home late', 'they got home late'),
    ('Mira misses her sister', 'Mira misses her sister'), ('the breakup', 'the breakup'),
    ('A row with Mira at work', 'A row with Mira at work'), (None, None)])
def test_on_their_own_card_a_cause_names_them_once(reason, shown):
    assert today.named_once(reason, 'Mira') == shown


def test_today_says_since_when_only_from_the_next_day(client, companion, clock):
    show(client, show_moods=True)
    laid_off(client, companion, clock)
    began = today_of(client, clock).isoformat()
    feeling = client.get('/api/today').json()['feeling']
    assert (feeling['text'], feeling['reason'], feeling['since']) == ('Seems really sad', 'they were laid off', None)
    clock.advance(DAY)
    feeling = client.get('/api/today').json()['feeling']
    assert (feeling['text'], feeling['since']) == ('Seems sad', began)


def test_the_mood_reaches_the_chat_in_the_words_it_always_had(client, companion, connected, provider, clock):
    """No new wording here: a lingering mood is told the way any mood is."""
    laid_off(client, companion, clock)
    clock.advance(DAY)
    send(client, 'Hey, what are you up to?', 'lingering-1')
    assert ("- You're subdued and a bit sullen: shorter, quieter replies, less joking, though you still answer and "
            'still care (why: Mira was laid off). Let it show in how you write (shorter, blunter, messier, whatever '
            'fits you), not just in what you say. Never explain it unless asked.') in provider.requests[-1]['prompt']
    assert 'Under that' not in provider.requests[-1]['prompt']  # The background mood is not told in chat yet.


# The background mood ---------------------------------------------------------------------------------------------

@pytest.fixture
def background(monkeypatch):
    monkeypatch.setattr(background_mood, 'ACTIVE', True)
    # No job and no money unless a test gives them one.
    monkeypatch.setattr(background_mood, 'week', lambda *_args: None)
    monkeypatch.setattr(background_mood, 'money', SimpleNamespace(
        household=lambda *_args: None, snapshot=lambda *_args: {'available': False}))


def days(client, companion, clock, *blocks):
    """Their last days as the agenda holds them, today first: each a block's `body` state and `weather`."""
    today = today_of(client, clock)
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
        for offset, block in enumerate(blocks):
            day = (today - timedelta(days=offset)).isoformat()
            connection.execute(
                "INSERT INTO life_agenda (id, timeline_id, subject, slot_key, starts_at, ends_at, local_date, block, "
                "basis, created_at) VALUES (?, ?, 'companion', ?, ?, ?, ?, ?, 'test', '')",
                (identifier(), companion['active_timeline_id'], f'morning@{day}', f'{day}T08:00:00Z',
                 f'{day}T12:00:00Z', day, json.dumps({'kind': 'leisure', 'label': 'Free time', 'start': '08:00',
                                                       'end': '12:00', **block})))


def under(client, companion, clock) -> tuple[str, str] | None:
    database = client.app.state.database
    with database.connect() as connection:
        from companion.characters import by_id
        found = background_mood.current(connection, by_id(connection, companion['id']), clock.now())
    return (found['label'], found['cause']) if found else None


def body(state):
    return {'body': {'state': state, 'because': 'testing'}}


def sky(name, high=70):
    return {'weather': {'sky': name, 'rain': name in ('rain', 'storm'), 'high_f': high, 'low_f': high - 15}}


def test_nothing_going_on_means_no_background_mood(client, companion, clock, background):
    days(client, companion, clock, sky('cloudy'), sky('clear'), sky('rain'))
    assert under(client, companion, clock) is None


def test_a_cold_that_hangs_on(client, companion, clock, background):
    days(client, companion, clock, body('sick'))
    assert under(client, companion, clock) is None  # The first day of it is just a cold.
    days(client, companion, clock, body('sick'), body('sick'))
    assert under(client, companion, clock) == ('drained', 'a cold that has hung on')
    days(client, companion, clock, {}, body('sick'), body('sick'))
    assert under(client, companion, clock) is None
    set_life(client, moods_realism=3)
    assert under(client, companion, clock) == ('drained', 'still getting over a cold')


def test_late_nights_catch_up(client, companion, clock, background):
    days(client, companion, clock, body('tired'), {}, {}, body('hungover'))
    assert under(client, companion, clock) is None
    days(client, companion, clock, body('tired'), {}, body('hungover'))
    assert under(client, companion, clock) == ('run down', 'late nights catching up')
    days(client, companion, clock, body('worn out'), body('worn out'))
    assert under(client, companion, clock) == ('run down', 'a run of hard days')
    days(client, companion, clock, body('sore'), body('sunburnt'))
    assert under(client, companion, clock) is None


def at_work(monkeypatch, kind, studying=False):
    monkeypatch.setattr(background_mood, 'week', REAL_WEEK)
    monkeypatch.setattr('companion.life.work.works', lambda _definition: True)
    monkeypatch.setattr('companion.life.work.week_of', lambda *_args: kind)
    monkeypatch.setattr(background_mood, 'studying', lambda *_args: studying)


REAL_WEEK = background_mood.week


def test_a_slammed_week_wears_them_down_from_midweek(client, companion, clock, background, monkeypatch):
    at_work(monkeypatch, 'slammed')
    assert today_of(client, clock).weekday() == 0
    assert under(client, companion, clock) is None  # Monday: too soon to tell on them.
    clock.advance(DAY)
    assert under(client, companion, clock) is None
    clock.advance(DAY)
    assert under(client, companion, clock) == ('worn down', 'a slammed week at work')
    at_work(monkeypatch, 'slammed', studying=True)
    assert under(client, companion, clock) == ('worn down', 'a slammed week of classes')
    at_work(monkeypatch, 'normal')
    assert under(client, companion, clock) is None
    at_work(monkeypatch, 'slow')
    assert under(client, companion, clock) == ('in a good stretch', 'an easy week at work')


def test_deeply_felt_sets_in_a_day_sooner(client, companion, clock, background, monkeypatch):
    at_work(monkeypatch, 'slammed')
    clock.advance(DAY)
    assert under(client, companion, clock) is None
    set_life(client, moods_realism=3)
    assert under(client, companion, clock) == ('worn down', 'a slammed week at work')


def budget(monkeypatch, today: date, tight_from: date | None = None, last: date | None = None, cycle=14, **more):
    """A budget: tight from `tight_from` on, paid last on `last`."""
    last = last or today - timedelta(days=8)

    def snapshot(_definition, local_date, _home=None):
        day = date.fromisoformat(local_date)
        return {'available': True, 'tight': bool(tight_from) and day >= tight_from, 'flush': not tight_from,
                'surprise': None, 'between_jobs': False,
                'payday': {'last': last.isoformat(), 'next': (last + timedelta(days=cycle)).isoformat(),
                           'cycle_days': cycle}, **more}
    monkeypatch.setattr(background_mood, 'money', SimpleNamespace(household=lambda *_args: None, snapshot=snapshot))


def test_money_tight_for_days_with_payday_far_off(client, companion, clock, background, monkeypatch):
    today = today_of(client, clock)
    budget(monkeypatch, today, tight_from=today - DAY)
    assert under(client, companion, clock) is None  # Only since yesterday.
    budget(monkeypatch, today, tight_from=today - 2 * DAY)
    assert under(client, companion, clock) == ('low and tight on money', 'money is tight, and payday is six days off')
    budget(monkeypatch, today, tight_from=today - 2 * DAY, last=today - 12 * DAY)
    assert under(client, companion, clock) is None  # Payday is the day after tomorrow.
    budget(monkeypatch, today, tight_from=today - 2 * DAY, between_jobs=True)
    assert under(client, companion, clock) == ('low and tight on money', 'between jobs, and money is tight')


def test_payday_is_a_good_stretch_for_fortnightly_pay(client, companion, clock, background, monkeypatch):
    today = today_of(client, clock)
    budget(monkeypatch, today, last=today - DAY)
    assert under(client, companion, clock) == ('in a good stretch', 'payday just came')
    budget(monkeypatch, today, last=today - 2 * DAY)
    assert under(client, companion, clock) is None
    budget(monkeypatch, today, last=today - DAY, cycle=7)
    assert under(client, companion, clock) is None  # Weekly pay is no event.
    budget(monkeypatch, today, last=today - DAY, surprise={'label': 'a parking ticket'})
    assert under(client, companion, clock) is None


def test_a_grey_run_weighs_and_a_sunny_spell_lifts_until_it_is_just_the_weather(client, companion, clock, background):
    days(client, companion, clock, *[sky('rain')] * 3, sky('clear'))
    assert under(client, companion, clock) is None
    days(client, companion, clock, *[sky('rain')] * 4, sky('clear'))
    assert under(client, companion, clock) == ('a bit flat', 'four days of rain in a row')
    days(client, companion, clock, sky('overcast'), sky('rain'), sky('fog'), sky('rain'), sky('rain'))
    assert under(client, companion, clock) == ('a bit flat', 'five days of grey skies in a row')
    days(client, companion, clock, *[sky('rain')] * 8)
    assert under(client, companion, clock) is None  # A wet city: by now it is just the weather.
    days(client, companion, clock, *[sky('clear')] * 3, sky('rain'))
    assert under(client, companion, clock) == ('in a good stretch', 'a sunny spell, three clear days in a row')
    days(client, companion, clock, *[sky('clear', 99)] * 3)
    assert under(client, companion, clock) is None  # Too hot to be a lift.
    days(client, companion, clock, *[sky('clear')] * 7)
    assert under(client, companion, clock) is None


def test_a_low_one_comes_before_a_good_one(client, companion, clock, background):
    days(client, companion, clock, {**sky('clear'), **body('sick')}, {**sky('clear'), **body('sick')}, sky('clear'))
    assert under(client, companion, clock) == ('drained', 'a cold that has hung on')


def test_light_and_off_have_no_background_mood(client, companion, clock, background):
    days(client, companion, clock, body('sick'), body('sick'))
    for chosen in (0, 1):
        set_life(client, moods_realism=chosen)
        assert under(client, companion, clock) is None


def test_today_shows_it_with_its_cause_only_with_moods_shown(client, companion, clock, background):
    days(client, companion, clock, body('sick'), body('sick'))
    assert client.get('/api/today').json()['feeling'] is None
    show(client, show_moods=True)
    feeling = client.get('/api/today').json()['feeling']
    assert feeling['feeling'] == 'calm'
    assert feeling['background'] == {'key': 'cold', 'label': 'drained', 'tone': 'low',
                                     'reason': 'a cold that has hung on'}


def test_a_real_week_at_work_and_a_real_budget_are_read(client, companion, clock, monkeypatch):
    """Without the stand-ins: the rules run against a real companion's work and money and find nothing amiss."""
    monkeypatch.setattr(background_mood, 'ACTIVE', True)
    clock.advance(2 * DAY)
    assert under(client, companion, clock) is None or under(client, companion, clock)[0]
