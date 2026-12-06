"""The five quieter shades of 1.6 (Hit List #92, companion/life/shades.py): lonely, proud, nervous, content and
wistful, each with a cause by rule; content is never sent to a chat; and the background mood's line under the mood of
the moment (companion/moods.py `chat_lines`), in the words that passed the 1.6 wording test."""
import json
import sqlite3
from datetime import timedelta
from types import SimpleNamespace

import pytest
from conftest import send, set_life, show
from test_deeper_moods import DAY, laid_off, shown, today_of, write
from test_moods import key, mood_of, set_mood

from companion import moods
from companion.database import identifier
from companion.life import background_mood, shades, today

EVENING = timedelta(hours=8)  # The clock starts at noon in Lisbon: this is eight in the evening.
TAIL = ('Let it show in how you write (shorter, blunter, messier, whatever fits you), not just in what you say. '
        'Never explain it unless asked.')


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setattr(shades, 'ACTIVE', True)
    # No job unless a test gives them one.
    monkeypatch.setattr(shades, 'work', SimpleNamespace(state=lambda *_args: None, works=lambda *_args: False))
    monkeypatch.setattr(shades, 'position', SimpleNamespace(companion_position=lambda *_args: ''))


def job(monkeypatch, started_on: str, review_on: str, status='working', held=''):
    found = {'status': status, 'started_on': started_on, 'review_on': review_on}
    monkeypatch.setattr(shades, 'work', SimpleNamespace(state=lambda *_args: found, works=lambda *_args: True))
    monkeypatch.setattr(shades, 'position', SimpleNamespace(companion_position=lambda *_args: held))


def exam(client, companion, day, status='planned', title='Exam'):
    with write(client) as connection:
        connection.execute(
            "INSERT INTO life_admin (id, timeline_id, key, source, kind, title, done_text, local_date, at_time, "
            "first_date, status, created_at, updated_at) VALUES (?, ?, ?, 'school', 'exam', ?, 'sat an exam', ?, "
            "'10:00', ?, ?, '', '')", (identifier(), companion['active_timeline_id'], f'exam:{day}', title,
                                       day.isoformat(), day.isoformat(), status))


def agenda(client, companion, day, kind='work', friend=None, status='happened', **block):
    entry = {'summary': 'A day', 'with': {'id': 'f1', 'name': friend} if friend else None}
    with write(client) as connection:
        connection.execute(
            "INSERT INTO life_agenda (id, timeline_id, subject, slot_key, starts_at, ends_at, local_date, block, "
            "entry, basis, status, created_at) VALUES (?, ?, 'companion', ?, ?, ?, ?, ?, ?, 'test', ?, '')",
            (identifier(), companion['active_timeline_id'], f'{kind}@{day}:{identifier()[:6]}', f'{day}T08:00:00Z',
             f'{day}T12:00:00Z', day.isoformat(), json.dumps({'kind': kind, 'label': 'A block', 'start': '08:00',
                                                               'end': '12:00', **block}), json.dumps(entry), status))


def quiet_days(client, companion, clock, count):
    today_is = today_of(client, clock)
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
    for offset in range(count):
        agenda(client, companion, today_is - timedelta(days=offset))
    return today_is


def found(client, companion):
    mood = mood_of(client, companion['id'])
    return (mood['feeling'], mood['intensity'], mood['reason']) if mood else None


# Nervous -----------------------------------------------------------------------------------------------------------

def test_an_exam_makes_them_a_bit_nervous_the_day_before_and_more_on_the_day(client, companion, clock):
    exam(client, companion, today_of(client, clock) + DAY)
    assert found(client, companion) == ('nervous', 1, 'Mira has an exam tomorrow')
    clock.advance(DAY)
    assert found(client, companion) == ('nervous', 2, 'Mira has an exam today')
    with write(client) as connection:
        connection.execute("UPDATE life_admin SET status='done'")
    assert mood_of(client, companion['id']) is None  # Once it is sat, it is over.


def test_an_exam_next_week_or_in_another_age_s_words(client, companion, clock):
    exam(client, companion, today_of(client, clock) + 5 * DAY)
    assert mood_of(client, companion['id']) is None
    exam(client, companion, today_of(client, clock) + DAY, title='Test of skill')
    assert found(client, companion) == ('nervous', 1, 'Mira has a test of skill tomorrow')


def test_the_yearly_review_makes_them_nervous_until_it_is_on_record(client, companion, clock, monkeypatch):
    today_is = today_of(client, clock)
    job(monkeypatch, '2024-03-01', (today_is + DAY).strftime('%m-%d'))
    assert found(client, companion) == ('nervous', 1, 'Mira has the yearly review at work tomorrow')
    clock.advance(DAY)
    assert found(client, companion) == ('nervous', 2, 'Mira has the yearly review at work today')
    with write(client) as connection:
        connection.execute(
            "INSERT INTO work_events (id, timeline_id, key, kind, local_date, text, created_at) VALUES (?, ?, ?, "
            "'freeze', ?, 'no raise this year', '')", (identifier(), companion['active_timeline_id'],
                                                       f'review:{today_of(client, clock).year}',
                                                       today_of(client, clock).isoformat()))
    assert mood_of(client, companion['id']) is None


@pytest.mark.parametrize(('started', 'status', 'held'), [
    ('2026-09-01', 'working', ''),  # Too new in the job for a review this year.
    ('2024-03-01', 'hunting', ''),  # Between jobs.
    ('2024-03-01', 'working', 'owner'),  # Whoever runs the place sits none.
])
def test_no_review_no_nerves(client, companion, clock, monkeypatch, started, status, held):
    job(monkeypatch, started, (today_of(client, clock) + DAY).strftime('%m-%d'), status, held)
    assert mood_of(client, companion['id']) is None


def test_the_user_meeting_their_people_makes_them_nervous(client, companion, connected, clock):
    send(client, 'Dinner with your family then?', 'meeting-1')
    day = today_of(client, clock) + DAY
    with write(client) as connection:
        message = connection.execute('SELECT id FROM messages ORDER BY seq DESC LIMIT 1').fetchone()[0]
        connection.execute(
            "INSERT INTO outings (id, companion_id, message_id, local_date, at_time, until_time, activity, place, "
            "created_at) VALUES ('o1', ?, ?, ?, '19:00', '21:00', 'dinner', '{}', '')",
            (companion['id'], message, day.isoformat()))
        connection.execute(
            "INSERT INTO people_meetups (id, timeline_id, kind, why, status, due_on, outing_id, created_at) VALUES "
            "('m1', ?, 'family', 'step', 'booked', ?, 'o1', '')", (companion['active_timeline_id'], day.isoformat()))
    assert found(client, companion) == ('nervous', 1, "the user meets Mira's family tomorrow")
    show(client, show_moods=True)
    feeling = client.get('/api/today').json()['feeling']
    assert (feeling['text'], feeling['reason']) == ('Seems a bit nervous', 'you meet their family tomorrow')
    with write(client) as connection:
        connection.execute("UPDATE people_meetups SET why='friends'")
    assert mood_of(client, companion['id']) is None  # A night out with friends they already know is no test.


# Proud -------------------------------------------------------------------------------------------------------------

def test_a_milestone_in_a_pastime_leaves_them_quietly_proud_that_day(client, companion, clock):
    with write(client) as connection:
        connection.execute(
            "INSERT INTO hobby_log (id, timeline_id, hobby_id, local_date, kind, text, created_at) VALUES (?, ?, 'h1', "
            "?, 'milestone', 'ran their first 10k without stopping.', '')",
            (identifier(), companion['active_timeline_id'], today_of(client, clock).isoformat()))
    assert found(client, companion) == ('proud', 1, 'ran their first 10k without stopping')
    clock.advance(DAY)
    assert mood_of(client, companion['id']) is None


def test_a_promotion_leaves_them_proud_for_a_night(client, companion, clock):
    laid_off(client, companion, clock, 'promotion', 'promoted at work')
    assert found(client, companion) == ('proud', 2, 'Mira was promoted at work')
    clock.advance(DAY)
    assert shown(client, companion['id']) == ('proud', 1)


def test_anything_else_can_save_proud_and_it_lingers(client, companion, clock):
    """What they are working toward (#91) saves the mood itself when a stage is reached."""
    with write(client) as connection:
        moods.save(connection, key(companion['id']), 'proud', 2, None, 'Mira finished the first draft', clock.now(),
                   since=True)
    clock.advance(DAY)
    assert found(client, companion) == ('proud', 1, 'Mira finished the first draft')


# Wistful -----------------------------------------------------------------------------------------------------------

def test_the_day_they_started_the_job_comes_round(client, companion, clock, monkeypatch):
    today_is = today_of(client, clock)
    job(monkeypatch, today_is.replace(year=today_is.year - 5).isoformat(), '01-15')
    assert found(client, companion) == ('wistful', 1, '5 years today in this job')
    job(monkeypatch, today_is.isoformat(), '01-15')
    assert mood_of(client, companion['id']) is None  # The first day itself is no anniversary.


def test_the_day_someone_died_comes_round(client, companion, clock, monkeypatch):
    monkeypatch.setattr(shades.loss, 'anniversaries', lambda *_args: [
        {'id': 'p1', 'name': 'Ana', 'role': 'grandmother', 'span': 'a year', 'what': '', 'hint': ''}])
    assert found(client, companion) == ('wistful', 2, "a year today since Mira's grandmother Ana died")
    assert today.named_once("a year today since Mira's grandmother Ana died", 'Mira') == \
        'a year today since their grandmother Ana died'


def test_a_round_birthday_of_their_own(client, companion, clock, monkeypatch):
    monkeypatch.setattr(shades.occasions, 'own_birthday', lambda _companion: today_of(client, clock).strftime('%m-%d'))
    monkeypatch.setattr(shades.occasions, 'own_occasion', lambda *_args: {'turns': 30})
    assert found(client, companion) == ('wistful', 1, 'turning 30 today')
    monkeypatch.setattr(shades.occasions, 'own_occasion', lambda *_args: {})
    assert mood_of(client, companion['id']) is None  # An ordinary birthday is just a birthday.


# Lonely ------------------------------------------------------------------------------------------------------------

def test_five_days_with_nobody_but_work_leave_them_a_little_lonely(client, companion, clock):
    quiet_days(client, companion, clock, 4)
    assert mood_of(client, companion['id']) is None
    quiet_days(client, companion, clock, 5)
    assert found(client, companion) == ('lonely', 1, 'a quiet stretch, with no time with friends in days')


def test_deeply_felt_takes_four_days(client, companion, clock):
    set_life(client, moods_realism=3)
    quiet_days(client, companion, clock, 4)
    assert shown(client, companion['id']) == ('lonely', 1)


def test_a_friend_or_time_out_with_the_user_breaks_the_stretch(client, companion, connected, clock):
    today_is = quiet_days(client, companion, clock, 5)
    agenda(client, companion, today_is - 2 * DAY, 'leisure', friend='Bea')
    assert mood_of(client, companion['id']) is None
    quiet_days(client, companion, clock, 5)
    agenda(client, companion, today_is - 3 * DAY, 'social')
    assert mood_of(client, companion['id']) is None
    quiet_days(client, companion, clock, 5)
    send(client, 'That was a lovely walk.', 'lonely-1')
    with write(client) as connection:
        message = connection.execute('SELECT id FROM messages ORDER BY seq DESC LIMIT 1').fetchone()[0]
        connection.execute(
            "INSERT INTO outings (id, companion_id, message_id, local_date, at_time, until_time, activity, place, "
            "status, created_at) VALUES ('o2', ?, ?, ?, '15:00', '17:00', 'walk', '{}', 'done', '')",
            (companion['id'], message, (today_is - DAY).isoformat()))
    assert mood_of(client, companion['id']) is None


def test_how_long_the_user_has_been_away_never_makes_them_lonely(client, companion, clock):
    """It reads their own days: with nothing on record there is no stretch to be lonely in."""
    clock.advance(30 * DAY)
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
    assert mood_of(client, companion['id']) is None


def test_care_lifts_lonely_like_any_low_mood(client, companion, clock):
    quiet_days(client, companion, clock, 5)
    with write(client) as connection:
        assert moods.from_user(connection, key(companion['id']), 'Thinking of you. How was your day?', clock.now())
    assert shown(client, companion['id']) == ('calm', 1)


# Content -----------------------------------------------------------------------------------------------------------

def test_an_easy_evening_leaves_them_content_and_the_chat_is_told_nothing(client, companion, connected, provider, clock):
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
    agenda(client, companion, today_of(client, clock), 'leisure')
    assert mood_of(client, companion['id']) is None  # Noon: the day is not over.
    clock.advance(EVENING)
    with write(client) as connection:
        connection.execute("DELETE FROM life_agenda WHERE status!='happened' OR basis!='test'")
    assert found(client, companion) == ('content', 1, 'an easy day that went to plan')
    send(client, 'Hey, what are you up to?', 'content-1')
    assert '## How you feel right now' not in provider.requests[-1]['prompt']
    show(client, show_moods=True)
    feeling = client.get('/api/today').json()['feeling']
    assert (feeling['text'], feeling['reason']) == ('Seems content', 'an easy day that went to plan')


@pytest.mark.parametrize('block', [{'shift': {'key': 'late', 'text': 'ran late'}}, {'body': {'state': 'tired'}},
                                   {'body': {'state': 'sick'}}])
def test_a_day_that_went_off_plan_or_a_body_that_is_not_right_is_not_content(client, companion, clock, block):
    clock.advance(EVENING)
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
    agenda(client, companion, today_of(client, clock), 'leisure')
    agenda(client, companion, today_of(client, clock), 'work', **block)
    found_now = mood_of(client, companion['id'])
    assert not found_now or found_now['feeling'] != 'content'


def test_a_day_of_only_work_is_not_content(client, companion, clock):
    clock.advance(EVENING)
    with write(client) as connection:
        connection.execute('DELETE FROM life_agenda')
    agenda(client, companion, today_of(client, clock), 'work')
    assert mood_of(client, companion['id']) is None


# Light and off -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('level', [0, 1])
def test_light_and_off_have_none_of_the_shades(client, companion, clock, level):
    exam(client, companion, today_of(client, clock))
    quiet_days(client, companion, clock, 5)
    set_life(client, moods_realism=level)
    assert mood_of(client, companion['id']) is None


def test_something_stronger_still_wins(client, companion, clock):
    exam(client, companion, today_of(client, clock) + DAY)
    laid_off(client, companion, clock)
    assert shown(client, companion['id']) == ('sad', 3)


# In their chat -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(('feeling', 'intensity', 'words'), [
    ('lonely', 1, 'a little lonely today'),
    ('lonely', 2, 'lonely: glad of the company and slower to let the conversation end'),
    ('proud', 1, 'quietly pleased with yourself'), ('proud', 2, 'proud of yourself: lighter and surer than usual'),
    ('nervous', 1, 'a bit nervous'),
    ('nervous', 2, 'nervous: jumpy and scattered, your mind keeps going back to it'),
    ('wistful', 1, 'a little wistful'),
    ('wistful', 2, 'wistful: softer and slower, half your mind on how things used to be'),
])
def test_the_new_feelings_reach_the_chat_in_the_words_that_passed(client, companion, connected, provider, feeling,
                                                                  intensity, words):
    set_mood(client, companion['id'], feeling, intensity, reason='a reason')
    send(client, 'Hey, what are you up to?', f'{feeling}-{intensity}-chat')
    assert f"- You're {words} (why: a reason). {TAIL}" in provider.requests[-1]['prompt']


def under(monkeypatch, label='worn down', cause='a slammed week at work'):
    monkeypatch.setattr(background_mood, 'current', lambda *_args: {
        'key': 'slammed', 'label': label, 'tone': 'low', 'cause': cause, 'lean': background_mood.LEANS[label],
        'strength': 1})


def test_the_background_mood_is_a_second_line_under_the_mood_of_the_moment(client, companion, connected, provider,
                                                                           monkeypatch):
    under(monkeypatch)
    set_mood(client, companion['id'], 'proud', 2, reason='Mira was promoted at work')
    send(client, 'Hey, what are you up to?', 'two-moods-1')
    prompt = provider.requests[-1]['prompt']
    assert (f"- You're proud of yourself: lighter and surer than usual (why: Mira was promoted at work). {TAIL}\n"
            '- Under that, for a few days now, you have been worn down (why: a slammed week at work). It sits under '
            'whatever else you feel: a little less energy and patience than usual. Leave it unsaid unless it comes '
            'up.') in prompt


@pytest.mark.parametrize('feeling', [None, 'content'])
def test_with_no_mood_to_send_the_background_mood_stands_alone(client, companion, connected, provider, monkeypatch,
                                                               feeling):
    under(monkeypatch, 'in a good stretch', 'a sunny spell, three clear days in a row')
    if feeling:
        set_mood(client, companion['id'], feeling, 1)
    send(client, 'Hey, what are you up to?', f'under-alone-{feeling}')
    prompt = provider.requests[-1]['prompt']
    assert ('- For a few days now you have been in a good stretch (why: a sunny spell, three clear days in a row). '
            'It sits under whatever else you feel: a little more ease and patience than usual. Leave it unsaid unless '
            'it comes up.') in prompt
    assert "- You're" not in prompt.split('## How you feel right now')[1].split('##')[0]


def test_every_background_mood_has_how_it_leans():
    assert {label for label, _tone in background_mood.KINDS.values()} == set(background_mood.LEANS)


def test_content_is_left_out_of_a_story_scene_too(client, companion, clock):
    from companion import story_said
    set_mood(client, companion['id'], 'content', 1)
    with write(client) as connection:
        assert not [line for _identity, line in story_said.feeling_lines(connection, companion, clock.now())
                    if 'content' in line or 'settled' in line]


# Upgrading ---------------------------------------------------------------------------------------------------------

def test_an_older_moods_table_takes_the_new_feelings_and_keeps_what_it_held(tmp_path):
    from companion.database import initialize
    connection = sqlite3.connect(tmp_path / 'old.sqlite3')
    initialize(connection, '2026-10-01T00:00:00Z')
    connection.execute('DROP TABLE moods')
    connection.execute(
        "CREATE TABLE moods (holder TEXT PRIMARY KEY, feeling TEXT NOT NULL CHECK (feeling IN ('calm', 'happy', "
        "'excited', 'annoyed', 'hurt', 'angry', 'anxious', 'sad')), intensity INTEGER NOT NULL CHECK (intensity "
        'BETWEEN 1 AND 3), target TEXT, reason TEXT NOT NULL, day TEXT NOT NULL, furious_replies INTEGER NOT NULL '
        'DEFAULT 0, updated_at TEXT NOT NULL, since TEXT)')
    columns = '(holder, feeling, intensity, target, reason, day, furious_replies, updated_at, since)'
    connection.execute(f"INSERT INTO moods {columns} VALUES ('companion:a', 'hurt', 2, 'user', 'found out', "
                       "'2026-10-01', 0, '2026-10-01T00:00:00Z', '2026-10-01')")
    wistful = f"INSERT INTO moods {columns} VALUES ('companion:b', 'wistful', 1, NULL, 'x', '2026-10-01', 0, '', NULL)"
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(wistful)
    initialize(connection, '2026-10-02T00:00:00Z')
    connection.execute(wistful)
    assert connection.execute("SELECT feeling, since FROM moods WHERE holder='companion:a'").fetchone() == (
        'hurt', '2026-10-01')
    connection.close()
