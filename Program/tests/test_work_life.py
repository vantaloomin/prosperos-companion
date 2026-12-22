"""Work life: slammed, ordinary and slow weeks, a running project, a yearly raise, vacation days by country and era, and
late nights that clash with plans the way an appointment does."""
import re
from datetime import date, timedelta

import pytest
from conftest import reconcile, send, set_life

from companion.characters import require_current
from companion.database import decode
from companion.life import admin, body, composer, outings, work
from companion.providers.chat import Chunk
from companion.world import catalog, wording

WEEKDAYS = [{'key': 'work', 'label': 'Work', 'kind': 'work', 'start': '09:00', 'end': '17:00', 'days': [0, 1, 2, 3, 4]},
            {'key': 'evening', 'label': 'Evening', 'kind': 'leisure', 'start': '17:00', 'end': '23:00'},
            {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '23:00', 'end': '07:00'}]


def test_the_project_banks_are_big_specific_and_era_tagged():
    banks = work.data()['projects']
    assert set(banks) == {*work.KINDS, 'general', 'adult', 'study'}
    titles = [item['title'] for bank in banks.values() for item in bank]
    assert len(titles) == len(set(titles))
    for kind, bank in banks.items():
        assert len(bank) >= 100, kind
        groups = ('modern',) if kind == 'adult' else ('modern', 'jazz-age', 'industrial', 'old')
        for group in groups:
            assert len([item for item in bank if group in item['eras']]) >= 20, (kind, group)
        assert all(12 <= len(item['title']) <= 70 and not item['title'].endswith('.') for item in bank), kind


def test_kinds_of_work_and_rules_follow_the_career_and_country():
    careers = catalog.careers()
    assert work.kind_of(careers['registered-nurse']) == 'care'
    assert work.kind_of(careers['software-engineer']) == 'tech'
    assert work.kind_of(careers['barista']) == 'service'
    assert work.kind_of(careers['cam-model']) == 'adult'
    assert work.kind_of(None) == 'general'
    assert work.rules(catalog.city('baltimore'))['vacation'] == 11
    assert work.rules(catalog.city('london'))['vacation'] == 25
    assert work.rules(catalog.city('osaka'))['review_month'] == 4
    assert work.rules(catalog.city('london-1895'))['vacation'] == 0
    assert work.rules(catalog.city('camelot'))['vacation'] == 0


def test_vacation_days_are_workdays_and_seeded():
    plan = work.vacation_plan('seed', 2027, 11, frozenset(range(5)), (6, 7, 8), frozenset({'2027-07-05'}), '2020-01-01')
    assert plan == work.vacation_plan('seed', 2027, 11, frozenset(range(5)), (6, 7, 8), frozenset({'2027-07-05'}),
                                      '2020-01-01')
    assert 8 <= len(plan) <= 11 and len(set(plan)) == len(plan)
    assert all(date.fromisoformat(day).weekday() < 5 for day in plan) and '2027-07-05' not in plan
    # A week off in the summer.
    assert sum(day[5:7] in ('06', '07', '08', '09') for day in plan) >= 5
    assert work.vacation_plan('seed', 2027, 0, frozenset(range(5)), (), frozenset(), '2020-01-01') == ()


def test_the_week_the_project_is_due_is_slammed_and_off_means_ordinary():
    found = {'timeline_id': 't', 'status': 'working', 'project': {'due': '2026-10-15'}}
    assert work.workload(found, date(2026, 10, 12), 2) == 'slammed'
    assert work.workload(found, date(2026, 10, 12), 0) == 'normal'
    weeks = [work.workload(found, date(2026, 11, 2) + timedelta(weeks=week), 2) for week in range(200)]
    assert 20 <= weeks.count('slammed') <= 60 and 15 <= weeks.count('slow') <= 50
    assert work.workload({**found, 'status': 'hunting'}, date(2026, 10, 12), 3) == 'normal'


def test_steady_has_fewer_slammed_weeks_than_true_to_life():
    def slammed(chosen):
        return sum(work.workload({'timeline_id': f't{index}', 'status': 'working', 'project': {'due': '2026-10-15'}},
                                 date(2026, 10, 12) + timedelta(weeks=week), chosen) == 'slammed'
                   for index in range(40) for week in range(10))
    assert slammed(1) < slammed(2) / 2


def test_projects_fit_the_career_and_stay_in_their_world():
    careers, bank = catalog.careers(), work.data()['projects']
    fits = {item['title']: set(item.get('fits') or ()) for items in bank.values() for item in items}
    engineer = work.projects('tech', 'modern', work.trades_of(careers['software-engineer']))
    assert len(engineer) >= work.MIN_OPTIONS and all(not fits[title] or 'software' in fits[title] for title in engineer)
    worlds = {item['title']: item for items in bank.values() for item in items}
    for city_id in ('camelot', 'grandport', 'emerald-city', 'london-1895'):
        city = catalog.city(city_id)
        for career in catalog.careers_for(city).values():
            found = work.projects(work.kind_of(career), work.era_group(city), work.trades_of(career), city)
            assert len(found) >= work.MIN_OPTIONS, (city_id, career['id'])
            assert all(work.in_world(worlds[title], city) for title in found), (city_id, career['id'])
    assert not any('Emerald' in title or 'Grandport' in title for title in
                   work.projects('public', 'old', frozenset({'police'}), catalog.city('camelot')))
    assert not any(worlds[title].get('monarchy') for title in
                   work.projects('service', 'old', frozenset({'food'}), catalog.city('grandport')))
    # In a US city the titles are in American spelling.
    baltimore = catalog.city('baltimore')
    titles = {work.new_project('seed', index, careers['office-clerk'], baltimore, date(2026, 10, 5), [])['title']
              for index in range(80)}
    assert not any(word in title for title in titles for word in ('catalogue', 'organis', ' rota', 'lorry'))


def test_a_project_tied_to_a_time_of_year_is_only_picked_when_it_is_due_then():
    """No midsummer festival rush due at the end of October, no Christmas window in May."""
    bank = {item['title']: item for items in work.data()['projects'].values() for item in items}
    assert bank['the midsummer festival rush']['months'] == [5, 6, 7]
    assert all(set(item.get('months', [])) <= set(range(1, 13)) for item in bank.values())
    camelot = catalog.city('camelot')
    for start in (date(2026, 10, 12), date(2027, 5, 3)):
        for career in (None, *catalog.careers_for(camelot).values()):
            for index in range(12):
                project = work.new_project('seed', index, career, camelot, start, [])
                months = bank.get(project['title'], {}).get('months')
                assert not months or date.fromisoformat(project['due']).month in months, project
    assert 'the midsummer festival rush' in work.projects('general', 'old', month=6)
    assert 'the midsummer festival rush' not in work.projects('general', 'old', month=10)


def test_a_pit_boss_the_city_has_no_career_for_runs_fight_projects():
    """Sett runs the fighting pits: the words of who he is give him bouts and challengers, not guild orders."""
    camelot = catalog.city('camelot')
    sett = {'identity': 'Sett is the Boss: the man who runs the underground fighting pits of Navori.'}
    career = work.job_of(sett, camelot)
    assert career and career['id'] == '' and work.kind_of(career) == 'service'
    ring = {item['title'] for item in work.data()['projects']['service'] if 'ring' in (item.get('fits') or ())}
    found = work.titles(career, camelot, '', 10)
    assert len(found) >= work.MIN_OPTIONS and set(found) <= ring
    assert work.job_of({'identity': 'A night owl who loves boxing on TV.'}, camelot) is None
    for era in ('modern', 'jazz-age', 'industrial', 'old'):
        assert len(work.projects('service', era, frozenset({'ring'}), month=10)) >= work.MIN_OPTIONS, era


def test_a_job_the_user_wrote_in_is_read_for_its_kind_of_work():
    """A "Pitt Boss" of the fighting pits was handed a clerk's work: a copy of the castle's charter (Dove, 2026-12-21)."""
    city = {**catalog.city('camelot'), 'id': 'ionia'}
    boss = {'name': 'Sett', 'identity': 'A formidable pit fighter who owns the most prominent fighting venue in town.',
            'money': {'career': 'own', 'job': 'Pitt Boss', 'pay': 1000.0}}
    career = work.job_of(boss, city)
    assert (career['id'], career['name'], work.kind_of(career)) == ('own', 'Pitt Boss', 'service')
    assert work.trades_of(career) == {'ring'}
    # Nothing in the words: office work, as before. A career its words name keeps that career's kind.
    assert work.kind_of(work.job_of({**boss, 'identity': 'Quiet and tidy.'}, city)) == 'office'
    baker = work.job_of({**boss, 'money': {'career': 'own', 'job': 'Teacher'}}, catalog.city('baltimore'))
    assert work.trades_of(baker) != {'ring'}


def test_a_deadline_or_an_inbox_is_posted_only_where_it_fits():
    modern, old = catalog.city('baltimore'), catalog.city('camelot')
    assert set(work.slammed_posts(modern, True)) == set(work.SLAMMED_POSTS)
    assert work.DEADLINE_POST not in work.slammed_posts(modern, False)
    assert work.slammed_posts(old, False) == ('Long day. Longer week.',)


def test_no_late_night_after_a_side_task(client, nell):
    """A slammed week never keeps them late after three hours of bookkeeping, and one planned before comes off."""
    reconcile(client)
    count = {'key': 'books', 'label': 'Counting the take', 'kind': 'work', 'start': '10:30', 'end': '13:30', 'days': [5]}
    make_slammed(client, nell)
    with connect(client) as connection:
        companion = require_current(connection)
        now = client.app.state.database.clock.now()
        today = work.local_today(companion, now)
        saturday = work.monday_of(today) + timedelta(days=5)
        definition = companion['version']['definition']
        definition['schedule'] = [*definition['schedule'], count]
        assert composer.side_task(definition, count)
        admin.add(connection, companion, key=f'work:late:{work.monday_of(today).isoformat()}:9', source='work',
                  kind='late-night', title=work.LATE_TITLE, done='stayed late at work', day=saturday, at='14:00',
                  minutes=90, fixed=True, deadline=saturday, out=False, now=now)
        work.plan_late_nights(connection, companion, work.state(connection, companion['active_timeline_id']), today, 2,
                              now)
        kept = [row['local_date'] for row in connection.execute(
            "SELECT local_date FROM life_admin WHERE source='work' AND status='planned'")]
    assert kept and all(date.fromisoformat(day).weekday() < 5 for day in kept)


def test_a_day_ahead_written_around_a_replaced_project_is_written_again(client, nell):
    from companion.life import agenda
    reconcile(client)
    with connect(client) as connection:
        companion = require_current(connection)
        now, timeline_id = client.app.state.database.clock.now(), companion['active_timeline_id']
        found = work.state(connection, timeline_id)
        old, day = found['project']['title'], work.local_today(companion, now) + timedelta(days=1)
        assert not work.names_replaced(connection, companion, f'Nell worked on {old}.', day)
        row = connection.execute("SELECT id FROM life_agenda WHERE timeline_id=? AND subject='companion' AND starts_at>? "
                                 "AND json_extract(block, '$.kind')='work' AND entry IS NOT NULL ORDER BY starts_at",
                                 (timeline_id, now.isoformat())).fetchone()
        connection.execute("UPDATE life_agenda SET entry=json_set(entry, '$.summary', ?, '$.activity', 'steady-shift', "
                           "'$.composer_version', ?) WHERE id=?",
                           (f'Nell worked on {old}.', composer.COMPOSER_VERSION, row['id']))
        work.set_project(connection, companion, 'a quilt for the fair', now)
        assert work.names_replaced(connection, companion, f'Nell worked on {old}.', day)
        assert agenda.named_again(connection, timeline_id, now, companion) >= 1
        assert not connection.execute('SELECT id FROM life_agenda WHERE id=?', (row['id'],)).fetchone()


def test_a_running_project_out_of_season_is_replaced_unless_the_user_set_its_date(client, nell):
    reconcile(client)
    view = client.get('/api/life/work').json()['work']
    due = date.fromisoformat(view['project']['due'])
    bank = {item['title']: item for items in work.data()['projects'].values() for item in items}
    with connect(client, write=False) as connection:
        definition = require_current(connection)['version']['definition']
        city = outings.city_data(connection, definition)
        career = work.job_of(definition, city)
        stale = next(title for month in range(1, 13) for title in work.titles(career, city, '', month)
                     if due.month not in bank.get(title, {}).get('months', [due.month]))
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET project=json_set(project, '$.title', ?) WHERE timeline_id=?",
                           (stale, nell['active_timeline_id']))
    fresh = client.get('/api/life/work').json()['work']['project']
    assert fresh['title'] != stale
    assert work.in_season(bank.get(fresh['title'], {}), date.fromisoformat(fresh['due']).month)
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET project=json_set(project, '$.title', ?, '$.own_due', json('true')) "
                           'WHERE timeline_id=?', (stale, nell['active_timeline_id']))
    assert client.get('/api/life/work').json()['work']['project']['title'] == stale


def test_a_late_night_follows_the_work_day_and_skips_days_without_free_time():
    day = date(2026, 10, 7)
    plain = {'schedule': WEEKDAYS}
    assert work.after_work(plain, day, work.work_block(plain, day)) == '17:00'
    studies = {'schedule': [{**WEEKDAYS[0], 'end': '16:30'},
                            {'key': 'class', 'label': 'Night class', 'kind': 'study', 'start': '16:30', 'end': '17:30'},
                            {**WEEKDAYS[1], 'start': '17:30'}, WEEKDAYS[2]]}
    assert work.after_work(studies, day, work.work_block(studies, day)) == '17:30'
    long_shift = {'schedule': [{**WEEKDAYS[0], 'start': '07:00', 'end': '19:00'},
                               {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '19:00', 'end': '07:00'}]}
    assert work.after_work(long_shift, day, work.work_block(long_shift, day)) is None


def test_no_late_night_on_a_public_holiday(client, nell, monkeypatch):
    reconcile(client)
    make_slammed(client, nell)
    database = client.app.state.database
    monkeypatch.setattr(work.generators, 'holidays', lambda _city, start, end: [
        {'date': (start + timedelta(days=offset)).isoformat(), 'kind': 'public'} for offset in range((end - start).days + 1)])
    with connect(client) as connection:
        connection.execute("DELETE FROM life_admin WHERE source='work'")
        companion = require_current(connection)
        work.plan_ahead(connection, companion, None, database.clock.now())
        assert not [item for item in admin.upcoming(connection, nell['active_timeline_id'], '2026-10-05')
                    if item['source'] == 'work']


def test_a_job_named_for_its_hours_is_still_the_shift():
    assert composer.span({'label': 'Night-shift nurse', 'kind': 'work'}) == 'shift'
    assert composer.span({'label': 'Night shift', 'kind': 'work'}) == 'night shift'


def test_a_storyline_promotion_within_a_year_of_another_adds_no_pay(client, nell):
    reconcile(client)
    database = client.app.state.database
    stages = '[{"on": "%s", "text": "Nell got the promotion.", "tone": "good"}]'
    with connect(client) as connection:
        for story, day in (('s1', '2026-03-01'), ('s2', '2026-10-04')):
            connection.execute(
                "INSERT INTO storylines (id, timeline_id, story, level, cast_ids, stages, started_on, status, created_at) "
                "VALUES (?, ?, 'promotion_chance', 0, '[]', ?, ?, 'ended', ?)",
                (story, nell['active_timeline_id'], stages % day, day, day))
        connection.execute("UPDATE work_life SET started_on='2025-01-01' WHERE timeline_id=?",
                           (nell['active_timeline_id'],))
        companion = require_current(connection)
        found = work.advance(connection, companion, database.clock.now())
    assert 1.07 < found['pay'] <= 1.15


def test_where_there_is_no_money_a_review_never_changes_pay(client, nell):
    reconcile(client)
    database = client.app.state.database
    with connect(client) as connection:
        companion = require_current(connection)
        found = work.state(connection, nell['active_timeline_id'])
        for year in range(2027, 2047):
            assert work.review(connection, companion, found, date(year, 6, 1), 3, {'paid': False},
                               database.clock.now()) == found['pay']
    kinds = {event['kind'] for event in client.get('/api/life/work').json()['work']['events']}
    assert kinds <= {'promotion', 'project'}


def test_a_review_months_away_is_still_held(client, nell, clock):
    reconcile(client)
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET review_on='03-10', started_on='2020-01-01', checked_through='2026-02-01' "
                           "WHERE timeline_id=?", (nell['active_timeline_id'],))
    clock.advance(timedelta(days=1))
    reconcile(client)
    events = client.get('/api/life/work').json()['work']['events']
    assert any(event['kind'] in ('raise', 'promotion', 'freeze') and event['local_date'] == '2026-03-10'
               for event in events)


@pytest.fixture
def nell(client, monkeypatch, provider):
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    monkeypatch.setattr(composer, 'QUIET_SHARE', 0)
    monkeypatch.setattr(work, 'ACTIVE', True)
    response = client.post('/api/companion', json={
        'name': 'Nell', 'timezone': 'UTC', 'schedule': WEEKDAYS, 'home_city': 'Baltimore',
        'identity': 'Nell is a registered nurse in Baltimore.', 'personality': 'Steady and kind'})
    assert response.status_code == 200, response.text
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    set_life(client, automatic_events=True, phrase_with_model=False, catch_up_max_events=6,
             catch_up_lookback_hours=168)
    return response.json()


def connect(client, write=True):
    return client.app.state.database.connect(write=write)


def test_work_life_starts_with_a_project_and_shows_on_the_character_page(client, nell):
    reconcile(client)
    view = client.get('/api/life/work').json()['work']
    assert view['status'] == 'working' and view['project']['title']
    titles = [wording.americanize(item['title']) for item in work.data()['projects']['care']]
    assert wording.americanize(view['project']['title']) in titles
    assert view['workload'] in ('slammed', 'normal', 'slow') and view['meter'] is None
    assert view['state'][0] in ('Slammed this week.', 'An ordinary week at work.', 'A slow week at work.')
    client.put('/api/settings', json={'show_home_meters': True})
    meter = client.get('/api/life/work').json()['work']['meter']
    assert meter['allowance'] == 11 and meter['pay_percent'] == 100


def make_slammed(client, nell, due='2026-10-08'):
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET project=json_set(project, '$.due', ?) WHERE timeline_id=?",
                           (due, nell['active_timeline_id']))


def test_a_slammed_week_puts_late_nights_on_the_calendar_that_hold_against_dinner(client, nell, provider):
    reconcile(client)
    make_slammed(client, nell)
    reconcile(client)
    late = [item for item in client.get('/api/life/admin').json()['upcoming'] if item['source'] == 'work']
    assert 1 <= len([item for item in late if item['local_date'] <= '2026-10-11']) <= 2
    first = late[0]
    assert first['title'] == 'Staying late at work' and first['detail'] and first['at_time'] == '17:00' and first['fixed']
    # Dinner asked for that evening goes to another day, and the reply names the late night.
    provider.replies.append([Chunk("I'm stuck at work then, how about another night?"), Chunk('', 'stop')])
    day = 'tonight' if first['local_date'] == '2026-10-05' else date.fromisoformat(first['local_date']).strftime('%A')
    send(client, f'Dinner {day} at 7?', 'client-work-01')
    outings = client.get('/api/life/outings').json()['outings']
    assert outings and outings[0]['local_date'] != first['local_date']
    assert f"something is already booked then ({first['title']})" in provider.requests[-1]['prompt']
    # The work slot's account is the long day.
    with connect(client, write=False) as connection:
        row = connection.execute("SELECT entry FROM life_agenda WHERE subject='companion' AND slot_key=?",
                                 (f"work@{first['local_date']}",)).fetchone()
    assert row and 'Nell' in decode(row['entry'])['summary']


def test_a_late_night_planned_before_its_project_changed_names_the_new_one(client, nell, clock):
    """A save from before the season fix: "stayed late at work on the midsummer festival rush" is rewritten."""
    reconcile(client)
    make_slammed(client, nell)
    reconcile(client)
    with connect(client) as connection:
        connection.execute("UPDATE life_admin SET done_text='stayed late at work on the midsummer festival rush' "
                           "WHERE source='work' AND status='planned'")
    clock.advance(timedelta(hours=1))
    reconcile(client)
    late = [item for item in client.get('/api/life/admin').json()['upcoming'] if item['source'] == 'work']
    assert late and not any('midsummer' in (item['detail'] or '').lower() for item in late)
    with connect(client, write=False) as connection:
        texts = [row['done_text'] for row in connection.execute(
            "SELECT done_text FROM life_admin WHERE source='work' AND status='planned'")]
    assert texts and not any('midsummer' in text for text in texts)


def test_a_late_night_that_cannot_move_before_its_deadline_says_so(client, nell):
    from companion.life import admin
    with connect(client) as connection:
        companion = require_current(connection)
        now = client.app.state.database.clock.now()
        entry = admin.add(connection, companion, key='work:late:test', source='work', kind='late-night',
                          title='Staying late at work', done='stayed late at work on the ledger', day=now.date(),
                          at='17:00', minutes=120, fixed=True, deadline=now.date(), out=False, now=now)
    response = client.post(f"/api/life/admin/{entry['id']}/move")
    assert response.status_code == 409, response.text
    day = date.fromisoformat(entry['local_date'])
    assert response.json()['detail'] == (f"Couldn't move the late night on {day:%a}, {day:%b} {day.day}, 5:00 PM to "
                                         '7:00 PM. It has to happen today, and Nell has no other free time before then.')


def test_on_light_a_late_night_moves_for_dinner_and_off_takes_them_away(client, nell, provider):
    set_life(client, work_realism=1)
    reconcile(client)
    make_slammed(client, nell)
    database = client.app.state.database
    with connect(client) as connection:
        companion = require_current(connection)
        work.plan_ahead(connection, companion, None, database.clock.now())
        late = [item for item in admin.upcoming(connection, nell['active_timeline_id'], '2026-10-05')
                if item['source'] == 'work']
        assert all(not item['fixed'] for item in late)
        assert all(not admin.stands(item, 3) for item in late)
    set_life(client, work_realism=0)
    with connect(client) as connection:
        companion = require_current(connection)
        work.plan_ahead(connection, companion, None, database.clock.now())
        assert not [item for item in admin.upcoming(connection, nell['active_timeline_id'], '2026-10-05')
                    if item['source'] == 'work']
        assert work.context_lines(connection, companion, database.clock.now()) == []
    # Back on, the late nights come back.
    set_life(client, work_realism=1)
    with connect(client) as connection:
        companion = require_current(connection)
        work.plan_ahead(connection, companion, None, database.clock.now())
        again = [item for item in admin.upcoming(connection, nell['active_timeline_id'], '2026-10-05')
                 if item['source'] == 'work']
    assert [item['key'] for item in again] == [item['key'] for item in late]


def test_a_yearly_review_raises_pay_and_the_budget_follows(client, nell, clock):
    reconcile(client)
    before = client.get('/api/today/money').json()
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET review_on='10-06', started_on='2023-01-01' WHERE timeline_id=?",
                           (nell['active_timeline_id'],))
    clock.advance(timedelta(days=1))
    reconcile(client)
    events = client.get('/api/life/work').json()['work']['events']
    [review] = [event for event in events if event['kind'] in ('raise', 'promotion', 'freeze')]
    after = client.get('/api/today/money').json()
    if review['kind'] == 'freeze':
        assert after['budget']['income'] == pytest.approx(before['budget']['income'])
    else:
        assert after['budget']['income'] > before['budget']['income']
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        lines = [text for _key, text in work.context_lines(connection, companion, client.app.state.database.clock.now())]
    assert any('October 6' in line for line in lines)
    if review['kind'] == 'raise':
        assert any(re.fullmatch(r'- On (Tuesday, )?October 6 you got your yearly raise at work, about \d+(\.\d)?%\.', line)
                   for line in lines)
    assert any(line.startswith('- At work you are in the middle of ') for line in lines)
    # Reconciling again records nothing new.
    reconcile(client)
    assert len(client.get('/api/life/work').json()['work']['events']) == len(events)


def test_a_day_after_the_due_date_names_the_project_that_follows(client, nell, clock):
    reconcile(client)
    make_slammed(client, nell, '2026-10-06')
    with connect(client) as connection:
        companion = require_current(connection)
        found = work.state(connection, nell['active_timeline_id'])
        assert work.project_on(connection, companion, found, date(2026, 10, 6)) == found['project']
        following = work.project_on(connection, companion, found, date(2026, 10, 8))
    clock.advance(timedelta(days=2))
    reconcile(client)
    assert client.get('/api/life/work').json()['work']['project']['title'] == following['title']


def test_a_finished_project_is_recorded_and_the_next_starts(client, nell, clock):
    reconcile(client)
    first = client.get('/api/life/work').json()['work']['project']
    make_slammed(client, nell, '2026-10-06')
    clock.advance(timedelta(days=2))
    reconcile(client)
    view = client.get('/api/life/work').json()['work']
    assert view['project']['title'] != first['title'] or view['project']['index'] == first['index'] + 1
    assert any(event['kind'] == 'project' and event['text'].startswith('wrapped up ') for event in view['events'])


def test_between_jobs_the_week_is_job_hunting_and_money_is_tighter(client, nell, clock):
    reconcile(client)
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET status='hunting', hunt_since='2026-10-05', hunt_until='2026-10-20', "
                           "hunt_reason='laid-off' WHERE timeline_id=?", (nell['active_timeline_id'],))
        connection.execute("DELETE FROM life_agenda WHERE status='upcoming'")
        connection.execute('DELETE FROM agenda_cursors')
    reconcile(client)
    with connect(client, write=False) as connection:
        row = connection.execute("SELECT block, entry FROM life_agenda WHERE subject='companion' AND "
                                 "slot_key='work@2026-10-07'").fetchone()
        companion = require_current(connection)
        lines = [text for _key, text in work.context_lines(connection, companion, client.app.state.database.clock.now())]
    assert decode(row['block'])['label'] == 'Job hunting' and decode(row['entry'])['activity'] == 'job-hunting'
    assert lines[0] == '- You are between jobs and looking for work; nothing is lined up yet.'
    money = client.get('/api/today/money').json()
    assert money['between_jobs']
    clock.advance(timedelta(days=16))
    reconcile(client)
    view = client.get('/api/life/work').json()['work']
    assert view['status'] == 'working' and view['events'][0]['kind'] == 'new-job'


def test_vacation_days_are_days_off_in_the_agenda(client, nell, monkeypatch):
    monkeypatch.setattr(work, 'vacation_days', lambda *_args: ['2026-10-07'])
    reconcile(client)
    with connect(client, write=False) as connection:
        row = connection.execute("SELECT block FROM life_agenda WHERE subject='companion' AND "
                                 "slot_key='work@2026-10-07'").fetchone()
        companion = require_current(connection)
        lines = [text for _key, text in work.context_lines(connection, companion, client.app.state.database.clock.now())]
    assert decode(row['block'])['label'] == 'Vacation day' and decode(row['block'])['kind'] == 'leisure'
    assert '- You have Wednesday, October 7 off work (a vacation day).' in lines


def test_the_level_setting_is_saved(client, nell):
    assert client.get('/api/life/settings').json()['work_realism'] == 2
    assert set_life(client, work_realism=3)['work_realism'] == 3
    assert client.put('/api/life/settings', json={'work_realism': 4}).status_code == 422


def test_a_storyline_promotion_raises_pay(client, nell):
    reconcile(client)
    database = client.app.state.database
    with connect(client) as connection:
        connection.execute(
            "INSERT INTO storylines (id, timeline_id, story, level, cast_ids, stages, started_on, status, created_at) "
            "VALUES ('s1', ?, 'promotion_chance', 0, '[]', ?, '2026-10-01', 'ended', '2026-10-01')",
            (nell['active_timeline_id'], '[{"on": "2026-10-04", "text": "Nell got the promotion.", "tone": "good"}]'))
        connection.execute("UPDATE work_life SET started_on='2025-01-01' WHERE timeline_id=?",
                           (nell['active_timeline_id'],))
        companion = require_current(connection)
        found = work.advance(connection, companion, database.clock.now())
    assert found['pay'] > 1.07


def test_a_new_job_at_an_employer_ending_in_a_full_stop_ends_its_line_once(client, nell, clock):
    reconcile(client)
    with connect(client) as connection:
        companion = require_current(connection)
        today = clock.now().date()
        work.record(connection, nell['active_timeline_id'], 'job:test', 'new-job', today,
                    'started a new job at Coutts and Co.', 1000, 5, clock.now())
        lines = [text for _key, text in work.context_lines(connection, companion, clock.now())]
    [line] = [text for text in lines if 'Coutts' in text]
    assert line.endswith('you started a new job at Coutts and Co.'), line


def student(client, monkeypatch, identity):
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    monkeypatch.setattr(work, 'ACTIVE', True)
    response = client.post('/api/companion', json={'name': 'Dana', 'timezone': 'UTC', 'schedule': WEEKDAYS,
                                                    'home_city': 'Baltimore', 'identity': identity})
    assert response.status_code == 200, response.text
    reconcile(client)
    return response.json()


def test_a_student_works_on_coursework_in_what_they_study(client, monkeypatch):
    """A photography major gets a photography portfolio, never a teacher's syllabus for Intro to Chemistry."""
    dana = student(client, monkeypatch, 'Dana is 21, a college student majoring in photography.')
    view = client.get('/api/life/work').json()['work']
    assert view['studying'] and view['field'] == 'photography'
    teaching = {item['title'] for item in work.data()['projects']['teaching']}
    assert view['project']['title'] not in teaching
    study = {item['title'].replace('{field}', 'photography') for item in work.data()['projects']['study']}
    assert view['project']['title'] in study
    with connect(client, write=False) as connection:
        companion = require_current(connection)
        lines = [line for _key, line in work.context_lines(connection, companion,
                                                           client.app.state.database.clock.now())]
    assert any(line.startswith('- For your classes you are in the middle of') for line in lines)
    assert any('studying photography.' in line and 'year of college' in line for line in lines)
    assert not any('At work' in line for line in lines)
    assert dana['id']


def test_job_words_find_what_a_student_studies():
    from companion.life import job_words
    found = {text: job_words.field_of_study({'identity': text}) for text in (
        'A college student majoring in photography.', 'She studies nursing at Hopkins.', 'A photography major at MICA.',
        'An art student who loves jazz.', 'A degree in marine biology.', 'A college student at Towson.',
        'A senior studying computer science and economics.')}
    assert list(found.values()) == ['photography', 'nursing', 'photography', 'art', 'marine biology', '',
                                    'computer science']
    assert job_words.field_of_study({'identity': 'A photography major.', 'money': {'field': 'film'}}) == 'film'


def test_a_student_on_an_old_teachers_project_gets_coursework_and_the_user_can_write_their_own(client, monkeypatch):
    dana = student(client, monkeypatch, 'Dana is 21, a college student majoring in photography.')
    with connect(client) as connection:
        connection.execute("UPDATE work_life SET kind='teaching', project=json_set(project, '$.title', "
                           "'the fall syllabus for Intro to Chemistry', '$.field', '') WHERE timeline_id=?",
                           (dana['active_timeline_id'],))
    view = client.get('/api/life/work').json()['work']
    assert view['project']['title'] != 'the fall syllabus for Intro to Chemistry' and view['field'] == 'photography'
    response = client.put('/api/life/work/project', json={'title': 'a darkroom series of the harbor at night'})
    assert response.status_code == 200, response.text
    view = response.json()['work']
    assert view['project']['title'] == 'a darkroom series of the harbor at night' and view['own_project']
    assert client.get('/api/life/work').json()['work']['project']['title'] == 'a darkroom series of the harbor at night'
    view = client.put('/api/life/work/project', json={'title': ''}).json()['work']
    assert not view['own_project'] and view['project']['title'] != 'a darkroom series of the harbor at night'


def test_a_students_days_off_and_own_project_read_as_a_students():
    today = date(2026, 10, 26)
    assert work.vacation_line(['2026-11-06'], today, studying=True) == 'You have no classes Friday, November 6.'
    assert work.vacation_line(['2026-10-26', '2026-10-27'], today, studying=True) == \
        'You have no classes from today through Tuesday, October 27.'
    assert work.phrased({'title': 'Reading list for upper-level photography', 'own': True}) == \
        'the reading list for upper-level photography'
    assert work.phrased({'title': 'a darkroom series', 'own': True}) == 'a darkroom series'
    assert work.phrased({'title': 'the fall show'}) == 'the fall show'


def test_the_user_can_move_the_due_date_and_give_it_back_to_the_app(client, nell):
    reconcile(client)
    view = client.get('/api/life/work').json()['work']
    title, today = view['project']['title'], date.fromisoformat(view['today'])
    later = (today + timedelta(days=40)).isoformat()
    moved = client.put('/api/life/work/project', json={'due': later}).json()['work']
    assert moved['project']['due'] == later and moved['own_due'] and not moved['own_project']
    assert moved['project']['title'] == title
    for wrong in ((today - timedelta(days=1)).isoformat(), (today + timedelta(days=400)).isoformat()):
        response = client.put('/api/life/work/project', json={'due': wrong})
        assert response.status_code == 422 and 'a year from now' in response.text
    both = client.put('/api/life/work/project', json={'title': 'a quilt for the fair', 'due': later}).json()['work']
    assert both['project']['title'] == 'a quilt for the fair' and both['own_project'] and both['project']['due'] == later
    back = client.put('/api/life/work/project', json={'title': ''}).json()['work']
    assert not back['own_project'] and not back['own_due'] and back['project']['due'] >= today.isoformat()


@pytest.mark.parametrize(('week', 'activity', 'place'), [('ordinary', 'lunch-out', 'Hillside Noodle House'),
                                                         ('slow', 'lunch-out', 'Hillside Noodle House'),
                                                         ('slammed', 'busy-shift', None)])
def test_a_lunch_out_is_never_worded_as_the_project(monkeypatch, week, activity, place):
    # The work week's lines once replaced a lunch out's summary and kept its noodle house and "Worth stepping out
    # for.", so a post read "I made steady progress on the festival rush" under a lunch caption.
    monkeypatch.setattr(work, 'ACTIVE', True)
    monkeypatch.setattr(work, 'week_of', lambda *_: week)
    monkeypatch.setattr(work, 'state', lambda *_: {'status': 'working', 'project': {'due': '2026-07-02'}})
    monkeypatch.setattr(work.outings, 'city_data', lambda *_: catalog.city('baltimore'))
    monkeypatch.setattr(work, 'project_on', lambda *_: {'title': 'the midsummer festival rush'})
    monkeypatch.setattr(work.shifts, 'setup', lambda *_: None)
    companion = {'active_timeline_id': 't', 'version': {'definition': {'name': 'Sett'}}}
    entry = {'summary': 'Sett took a proper lunch break at Hillside Noodle House during the lunch hour.',
             'post': 'Worth stepping out for.', 'activity': 'lunch-out', 'place': {'name': 'Hillside Noodle House'}}
    for seed in range(20):
        touched = work.touch(None, companion, entry, {'kind': 'work', 'key': 'work', 'label': 'Work'}, date(2026, 7, 1),
                             str(seed))
        assert touched['activity'] == activity and (touched['place'] or {}).get('name') == place
        if week == 'slammed':
            assert 'lunch' not in touched['summary'] and touched['post'] in work.SLAMMED_POSTS
        else:
            assert touched == entry


def test_a_late_night_that_cannot_move_names_tomorrow_or_the_date_it_has_to_happen_by():
    from datetime import datetime, timezone

    from companion.life import admin
    companion = {'version': {'timezone': 'UTC', 'definition': {'name': 'Sett'}}}
    now = datetime(2026, 10, 30, 12, tzinfo=timezone.utc)
    item = {'kind': 'late-night', 'title': 'Staying late at work', 'local_date': '2026-11-01', 'at_time': '14:00',
            'minutes': 180, 'deadline': '2026-10-31'}
    assert admin.stuck_text(companion, item, now) == ("Couldn't move the late night on Sun, Nov 1, 2:00 PM to 5:00 PM. "
                                                      'It has to happen by tomorrow, and Sett has no other free time '
                                                      'before then.')
    assert 'by Tuesday, November 3, and Sett' in admin.stuck_text(companion, {**item, 'deadline': '2026-11-03'}, now)
    assert admin.stuck_text(companion, {**item, 'deadline': None}, now) == \
        'There is no free time for it in the next two weeks.'


def time_off(client):
    client.put('/api/settings', json={'show_home_meters': True})
    meter = client.get('/api/life/work').json()['work']['meter']
    with connect(client, write=False) as connection:
        spare = work.spare_vacation(connection, require_current(connection), 2026, date(2026, 10, 5))
    return meter['allowance'], meter.get('own_time'), spare


def test_whoever_runs_the_place_is_never_short_of_a_day_off(client, monkeypatch, provider):
    # A tester (1.6.0): her pit boss, in a city with no paid vacation, read "2 of 2 days used this year" after a
    # weekend away with her ("2 days vacation per YEAR? he runs the place").
    monkeypatch.setattr(work, 'ACTIVE', True)
    response = client.post('/api/companion', json={
        'name': 'Osric', 'timezone': 'UTC', 'schedule': WEEKDAYS, 'home_city': 'Camelot',
        'identity': 'Osric keeps the accounts at a tavern in Camelot.', 'personality': 'Steady',
        'money': {'position': 'staff'}})
    assert response.status_code == 200, response.text
    reconcile(client)
    assert time_off(client) == (0, False, 0)

    def revise(**money):
        current = client.get('/api/companion').json()['companion']
        definition = current['version']['definition']
        changed = client.post('/api/companion/versions', json={
            'definition': {**definition, 'money': {**definition['money'], **money}}, 'note': '',
            'expected_version_id': current['active_version_id']})
        assert changed.status_code == 200, changed.text

    revise(position='owner')
    assert time_off(client) == (0, True, 365)
    # The user's own number comes first, for whoever it is: then it is an allowance like any other.
    revise(vacation=20)
    allowance, own, spare = time_off(client)
    assert (allowance, own) == (20, False) and 0 < spare <= 20
    with connect(client, write=False) as connection:
        days = work.vacation_days(connection, require_current(connection), 2027)
    assert 15 <= len(days) <= 20
    revise(vacation=0, position='staff')
    assert time_off(client) == (0, False, 0)


def test_the_form_shows_the_days_off_the_app_picked(client):
    # The Vacation days picker's "Picked for them: 10 days a year": the app's pick, whatever number the user set, and
    # it follows the position set on the form.
    def asked(identity, money=None, city='baltimore'):
        body = {'name': 'Sett', 'identity': identity, 'money': money or {}}
        return client.post(f'/api/world/cities/{city}/vacation', json=body).json()
    usual = asked('Theo tends bar downtown.')
    assert usual == {'days': work.rules(catalog.city('baltimore'))['vacation'], 'own_time': False}
    assert asked('Theo tends bar downtown.', {'vacation': 40}) == usual
    assert asked('Sett is the Boss: the man who runs the underground fighting pits.')['own_time'] is True
    assert asked('Theo tends bar downtown.', {'position': 'owner'})['own_time'] is True
    assert asked('Sett is the Boss: the man who runs the pits.', {'position': 'staff'})['own_time'] is False
