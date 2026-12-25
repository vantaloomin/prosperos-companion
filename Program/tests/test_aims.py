"""What they're working toward (companion/life/aims.py): the pick by rule, stages that move only when something
happens, setbacks by the slider, the tilts on chapters, reviews, pastimes and savings, and how an aim ends."""
import json
import re
from datetime import date, timedelta

import pytest
from conftest import reconcile, set_life

from companion import consequences, moods
from companion.characters import require_current
from companion.database import decode, encode, identifier
from companion.life import aims, body, chapters, composer, hobbies, work
from companion.world import catalog

TODAY = date(2026, 10, 5)  # A Monday.
WEEKDAYS = [{'key': 'work', 'label': 'Work', 'kind': 'work', 'start': '09:00', 'end': '17:00', 'days': [0, 1, 2, 3, 4]},
            {'key': 'evening', 'label': 'Evening', 'kind': 'leisure', 'start': '17:00', 'end': '23:00'},
            {'key': 'night', 'label': 'Asleep', 'kind': 'sleep', 'start': '23:00', 'end': '07:00'}]
HOBBY_KINDS = {'music', 'sport', 'dance', 'crafts', 'art', 'games', 'words', 'growing', 'outdoors', 'stage'}
ERAS = {'any', 'modern', 'future', 'jazz-age', 'victorian', 'steampunk', 'frontier', 'medieval', 'fantasy'}


# --- The bank ---

def test_the_bank_has_a_hundred_of_every_kind_and_each_aim_says_what_moves_it():
    bank = aims.bank()
    assert set(bank) == set(aims.KINDS)
    ids = [entry['id'] for entry in aims.entries()]
    texts = [entry['text'] for entry in aims.entries()]
    assert len(ids) == len(set(ids)) and 'own' not in ids and 'underway' not in ids
    assert len(texts) == len(set(texts))
    for kind, found in bank.items():
        assert len(found) >= 100, kind
    for entry in aims.entries():
        assert entry['by'] and set(entry['by']) <= {'work', 'pastime', 'savings', 'turn'}, entry['id']
        assert set(entry['serves']) <= set(chapters.KINDS), entry['id']
        assert set(entry['eras']) <= ERAS and set(entry.get('needs') or {}) <= set(aims.NEEDS), entry['id']
        assert 3 <= entry['months'][0] <= entry['months'][1] <= 120, entry['id']
        assert all(hobby in hobbies.by_id() for hobby in entry.get('hobbies', ())), entry['id']
        assert set(entry.get('hobby_kinds', ())) <= HOBBY_KINDS, entry['id']
        assert ('pastime' in entry['by']) == bool(entry.get('hobbies') or entry.get('hobby_kinds')), entry['id']
        assert ('savings' in entry['by']) == bool(entry.get('saving_for')), entry['id']
        assert '{hobby}' not in entry['text'] or entry['by'][0] == 'pastime', entry['id']
        assert 0 <= entry.get('min_level', 0) <= entry.get('max_level', 4) <= 4, entry['id']
        assert not entry.get('steady') or entry['by'] == ['pastime'], entry['id']
        for done in entry.get('done', ()):
            source, _, rest = done.partition(':')
            assert source in entry['by'] and rest, entry['id']
            assert source != 'turn' or rest.split(':')[0] in chapters.KINDS, entry['id']
        if 'turn' in entry['by']:
            assert aims.turn_kinds({'details': {'serves': entry['serves'], 'done': entry.get('done', [])}}), entry['id']


def test_an_aim_that_is_one_thing_done_says_what_they_did():
    for entry in aims.entries():
        finish = entry.get('finish')
        if finish is None:
            continue
        # Only where enough steps finish it; a promotion or a life chapter says what happened by itself.
        assert not entry.get('done') and not entry.get('steady'), entry['id']
        assert finish[0].islower() and not finish.endswith('.'), entry['id']
        assert not re.search(r'\b(?:she|he|her|his|you|your|user)\b', finish, re.I), entry['id']
        assert '{hobby}' not in finish or entry.get('hobbies') or entry.get('hobby_kinds'), entry['id']


def test_every_career_sector_and_pastime_the_bank_names_exists():
    careers, sectors = set(), set()
    for name in ('careers.json', 'careers-future.json'):
        for career in json.loads((catalog.DATA / name).read_text(encoding='utf-8'))['careers']:
            careers.add(career['id'])
            sectors.add(career['sector'].lower())
    for path in sorted((catalog.DATA / 'cities').glob('*.json')):
        for career in json.loads(path.read_text(encoding='utf-8')).get('careers') or ():
            careers.add(career['id'])
            sectors.add((career.get('sector') or '').lower())
    for entry in aims.entries():
        needs = entry.get('needs') or {}
        assert set(needs.get('careers', ())) <= careers, (entry['id'], set(needs.get('careers', ())) - careers)
        assert set(needs.get('sectors', ())) <= sectors, (entry['id'], set(needs.get('sectors', ())) - sectors)
        assert set(needs.get('pastimes', ())) <= set(hobbies.by_id()), entry['id']
        assert set(needs.get('pastime_kinds', ())) <= HOBBY_KINDS, entry['id']
        assert set(needs.get('employment', ())) <= {'staff', 'rota', 'freelance'}, entry['id']
        assert set(needs.get('tiers', ())) <= {0, 1, 2, 3} and set(needs.get('running', ())) <= set(chapters.KINDS)
        low, high = needs.get('ages', (0, 120))
        assert 14 <= low < high <= 120 or 'ages' not in needs, entry['id']


def could_fit(entry: dict, era: str, ship: bool) -> bool:
    """By the city alone: its era, aboard a ship or not, and a pastime the aim names being one the era has."""
    needs = entry.get('needs') or {}
    there = [hobby for hobby in hobbies.by_id().values() if hobbies.in_era(hobby['eras'], era)
             and not (ship and hobby['id'] in hobbies.EARTHBOUND)]
    ids, kinds = {hobby['id'] for hobby in there}, {hobby['kind'] for hobby in there}
    named = not (entry.get('hobbies') or entry.get('hobby_kinds')) or bool(
        ids & set(entry.get('hobbies', ())) or kinds & set(entry.get('hobby_kinds', ())))
    return hobbies.in_era(entry['eras'], era) and needs.get('ship', ship) == ship and named and \
        ('pastimes' not in needs or bool(ids & set(needs['pastimes'])))


@pytest.mark.parametrize(('era', 'ship'), [('modern', False), ('future', True), ('jazz-age', False),
                                           ('victorian', False), ('steampunk', False), ('frontier', False),
                                           ('medieval', False), ('fantasy', False)])
def test_every_era_and_a_ship_has_plenty_of_every_kind_and_versions_of_its_own(era, ship):
    for kind, found in aims.bank().items():
        fitting = [entry for entry in found if could_fit(entry, era, ship)]
        assert len(fitting) >= 45, (kind, era, len(fitting))
        own = [entry for entry in fitting if 'any' not in entry['eras'] and entry['eras'] != ['modern']
               or (entry.get('needs') or {}).get('ship')]
        assert len(own) >= (1 if era == 'modern' else 3), (kind, era, [entry['id'] for entry in own])


def test_every_aim_about_a_pastime_names_one_some_city_has():
    for entry in aims.entries():
        assert any(could_fit(entry, era, ship) for era, ship in (
            ('modern', False), ('future', True), ('jazz-age', False), ('victorian', False), ('steampunk', False),
            ('frontier', False), ('medieval', False), ('fantasy', False))), entry['id']


def test_nothing_in_the_bank_is_about_the_user_and_it_is_never_called_an_ambition():
    for entry in aims.entries():
        words = f"{entry['text']} {entry.get('saving_for', '')}"
        assert not re.search(r'\b(?:you|your|user|ambitions?|she|he|her|his)\b', words, re.I), entry['id']
        assert not entry['text'].endswith('.') and entry['text'][0].islower() or entry['text'].startswith('{'), entry['id']


# --- Their card's own words ---

def test_a_sentence_on_the_card_that_says_what_they_want_is_read_by_rule():
    def read(text):
        return aims.wanted({'identity': text})

    assert read('Nell is a nurse. She wants to open her own bakery someday.') == [('opening their own bakery', '')]
    assert read('He dreams of becoming head chef, but the hours are long.') == [('becoming head chef', '')]
    assert read('Ash is saving up for a motorcycle.') == [('the money for a motorcycle', 'a motorcycle')]
    assert read('She is training for a marathon and works nights.') == [('a marathon', '')]
    assert read('Her goal is to make partner at the firm.') == [('making partner at the firm', '')]
    assert read('Determined to finish the novel he started in college.')[0][0].startswith('finishing the novel')
    # Never about the user or the relationship, love or family; and not what they have given up on.
    assert read('She wants to make you happy. He hopes to marry someday. They dream of a family of their own.') == []
    assert read('She never wanted to open a shop. He no longer dreams of becoming a pilot.') == []
    assert read('She wants to be left alone.') == []


def test_gerunds():
    assert aims.gerund('run a marathon') == 'running a marathon'
    assert aims.gerund('make partner') == 'making partner'
    assert aims.gerund('see the world') == 'seeing the world'
    assert aims.gerund('tie up the deal') == 'tying up the deal'


# --- A companion with a job, a home and pastimes ---

@pytest.fixture
def nell(client, monkeypatch):
    return make(client, monkeypatch, 'Nell is a registered nurse in Baltimore.')


def make(client, monkeypatch, identity, **more):
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    monkeypatch.setattr(composer, 'QUIET_SHARE', 0)
    monkeypatch.setattr(work, 'ACTIVE', True)
    monkeypatch.setattr(aims, 'ACTIVE', True)
    monkeypatch.setattr(hobbies, 'STALL', (0.0, 0.0, 0.0, 0.0))
    response = client.post('/api/companion', json={
        'name': 'Nell', 'timezone': 'UTC', 'schedule': WEEKDAYS, 'home_city': 'Baltimore', 'identity': identity,
        'personality': 'Steady and kind', 'interests': ['the cello', 'running'], **more})
    assert response.status_code == 200, response.text
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    set_life(client, automatic_events=True, phrase_with_model=False, catch_up_max_events=6,
             catch_up_lookback_hours=168)
    return response.json()


def connect(client, write=True):
    return client.app.state.database.connect(write=write)


def shown(client):
    response = client.get('/api/life/working-toward')
    assert response.status_code == 200, response.text
    return response.json()


def give(client, aim_id, day=TODAY, chosen=2, **changes):
    """Start over with this aim from the bank, picked on `day` from the beginning."""
    with connect(client) as connection:
        companion = require_current(connection)
        connection.execute('DELETE FROM aim_log')
        connection.execute('DELETE FROM aims')
        walk = aims.Walk(connection, companion, client.app.state.database.clock.now(), chosen)
        entry = {**next(entry for entry in aims.entries() if entry['id'] == aim_id), 'source': 'seeded', **changes}
        aim = aims.begin(walk, walk.who(day), entry, day, first=False)
        connection.execute('INSERT INTO aim_days (timeline_id, through, quiet_until, updated_at) VALUES (?, ?, NULL, ?) '
                           'ON CONFLICT(timeline_id) DO UPDATE SET through=excluded.through, quiet_until=NULL',
                           (aim['timeline_id'], day.isoformat(), '2026-01-01T00:00:00Z'))
    return aim


def happen(client, kind, day, text='', key=None):
    with connect(client) as connection:
        companion = require_current(connection)
        work.record(connection, companion['active_timeline_id'], key or f'{kind}:{day}:{text}', kind, day, text, 1, 0,
                    client.app.state.database.clock.now())


def walk_to(client, clock, day):
    """Walk the aim alone up to this day (the rest of their life stays where it is)."""
    now = clock.now()
    clock.advance(timedelta(days=(day - now.date()).days))
    with connect(client) as connection:
        return aims.advance(connection, require_current(connection), None, clock.now())


def logged(client, kind=None):
    with connect(client, write=False) as connection:
        rows = connection.execute('SELECT * FROM aim_log ORDER BY local_date, created_at, rowid').fetchall()
    return [dict(row) for row in rows if kind is None or row['kind'] == kind]


def test_everyone_gets_one_aim_that_fits_them_with_a_head_start(client, nell):
    reconcile(client)
    found = shown(client)
    aim = found['aim']
    assert found['level'] == 2 and aim and aim['kind'] in aims.KINDS and found['past'] == []
    assert aim['stage_text'] == aims.STAGES[aim['stage']] and aim['stage'] <= 3 and not aim['on_hold']
    assert aim['since'] < TODAY.isoformat() and aim['source'] == 'seeded'
    assert '{' not in aim['text'] and 'ambition' not in aim['text']
    [picked] = logged(client)
    assert picked['kind'] == 'picked' and picked['text'] == f"set their mind on {aim['text']}"
    # The same aim however often their life is walked.
    reconcile(client)
    assert shown(client)['aim']['id'] == aim['id'] and len(logged(client)) == 1


def test_the_cards_own_words_come_first(client, monkeypatch):
    make(client, monkeypatch, 'Nell is a registered nurse in Baltimore. She wants to open her own bakery someday.')
    reconcile(client)
    aim = shown(client)['aim']
    assert (aim['text'], aim['source'], aim['kind']) == ('opening their own bakery', 'written', 'work')
    with connect(client, write=False) as connection:
        row = aims.current(connection, require_current(connection)['active_timeline_id'])
    assert row['aim'] == 'own' and row['details']['serves'] == ['business']
    assert row['details']['done'] == ['turn:business:open'] and row['details']['by'][0] == 'savings'
    assert row['details']['saving']['label'] == 'the money to open a place'


def test_an_aim_about_a_rank_waits_for_the_promotion(client, monkeypatch):
    make(client, monkeypatch, 'Nell is a registered nurse in Baltimore. She dreams of becoming head nurse on her ward.')
    reconcile(client)
    with connect(client, write=False) as connection:
        row = aims.current(connection, require_current(connection)['active_timeline_id'])
    assert (row['text'], row['source'], row['kind']) == ('becoming head nurse on their ward', 'written', 'work')
    assert row['details']['by'] == ['work'] and row['details']['done'] == ['work:promotion']


def test_what_the_card_wants_keeps_its_kind_when_their_life_has_no_usual_way_there(client, monkeypatch):
    home = [{'key': 'day', 'label': 'Free time', 'kind': 'leisure', 'start': '07:00', 'end': '23:00'}, WEEKDAYS[2]]
    make(client, monkeypatch, 'Nell cooks. She wants to make sous chef.', schedule=home)
    reconcile(client)
    with connect(client, write=False) as connection:
        row = aims.current(connection, require_current(connection)['active_timeline_id'])
    assert (row['text'], row['source'], row['kind']) == ('making sous chef', 'written', 'work')
    assert row['details']['done'] == [] and 'work' not in row['details']['by']


def test_a_savings_goal_of_their_own_under_way_is_what_they_are_working_toward(client, monkeypatch):
    make(client, monkeypatch, 'Nell is a registered nurse in Baltimore.',
         money={'saving_for': 'a cello of her own', 'goal': 4000, 'goal_since': '2026-07-01'})
    reconcile(client)
    aim = shown(client)['aim']
    assert (aim['text'], aim['source'], aim['kind']) == ('the money for a cello of her own', 'underway', 'money')
    assert aim['since'] == '2026-07-01'
    # The goal stays the user's own.
    goal = client.get('/api/today/money').json()['goal']
    assert goal['custom'] and goal['label'] == 'a cello of her own' and goal['amount'] == 4000


def test_fit_rules_keep_aims_to_who_they_can_be_true_for(client, nell):
    reconcile(client)
    with connect(client, write=False) as connection:
        who = aims.who_of(connection, require_current(connection), TODAY)
    by_id = {entry['id']: entry for entry in aims.entries()}
    assert who.job and who.employer and not who.owner and not who.ship and who.saving > 0
    assert aims.fits(by_id['promotion'], who) and not aims.fits(by_id['business-that-lasts'], who)
    assert not aims.fits(by_id['steady-clients'], who) and not aims.fits(by_id['business-on-its-feet'], who)
    # Nobody retired is chasing a promotion, and nobody aboard a ship is after a house in town.
    retired = aims.Who(**{**who.__dict__, 'job': False, 'employer': False})
    assert not aims.fits(by_id['promotion'], retired) and not aims.fits(by_id['trusted-with-the-big-jobs'], retired)
    assert not aims.fits(by_id['home-of-their-own'], aims.Who(**{**who.__dict__, 'ship': True}))
    # A pastime aim is about a pastime they have, one not too far along.
    cello = aims.pastime_for(by_id['in-front-of-people'], who)
    assert cello and cello['hobby'] == 'cello'
    written = aims.Who(**{**who.__dict__, 'pastimes': [row for row in who.pastimes if row['source'] == 'interest']})
    assert aims.pastime_for(by_id['from-the-ground-up'], written) is None  # Written interests are years along.
    # With Life's big turns off no chapter begins, so nothing that needs one is picked.
    assert not aims.fits(by_id['qualification'], aims.Who(**{**who.__dict__, 'turns_on': False}))
    # An era's own aims stay in their era.
    assert not aims.fits(by_id['long-race'], aims.Who(**{**who.__dict__, 'era': 'medieval'}))


def test_fit_rules_read_the_pastimes_they_keep_how_far_along_they_are_and_a_pet_at_home(client, nell):
    reconcile(client)
    with connect(client, write=False) as connection:
        who = aims.who_of(connection, require_current(connection), TODAY)
    by_id = {entry['id']: entry for entry in aims.entries()}
    assert {'cello', 'running'} <= {row['hobby'] for row in who.pastimes}
    # Only the two from their card: a pastime they take up by themselves is drawn from the life's own random seed, so
    # it could be the piano (a CI run on PR #690 drew one).
    who = aims.Who(**{**who.__dict__, 'pastimes': [row for row in who.pastimes if row['hobby'] in ('cello', 'running')]})
    # Money for something a pastime wants is only for someone who keeps that pastime up.
    assert aims.fits(by_id['instrument-worth-playing'], who) and not aims.fits(by_id['kiln'], who)
    assert not aims.fits(by_id['piano-for-the-front-room'], who)
    # A seat in an orchestra is not for someone who has just picked the cello up.
    assert aims.pastime_for(by_id['seat-in-an-orchestra'], who)['hobby'] == 'cello'
    new_to_it = aims.Who(**{**who.__dict__, 'pastimes': [{**row, 'skill': 0.0} for row in who.pastimes]})
    assert aims.pastime_for(by_id['seat-in-an-orchestra'], new_to_it) is None
    assert aims.pastime_for(by_id['from-the-ground-up'], new_to_it) is not None
    # Nobody with a pet at home is after one.
    assert aims.fits(by_id['animal-to-come-home-to'], aims.Who(**{**who.__dict__, 'pet': False}))
    assert not aims.fits(by_id['animal-to-come-home-to'], aims.Who(**{**who.__dict__, 'pet': True}))


def test_the_seeded_pick_chooses_the_kind_first_and_leans_to_what_is_theirs(client, nell):
    reconcile(client)
    with connect(client, write=False) as connection:
        who = aims.who_of(connection, require_current(connection), TODAY)
    # Only the two from their card, as above: one they took up by themselves would change which aims compete.
    who = aims.Who(**{**who.__dict__, 'pastimes': [row for row in who.pastimes if row['hobby'] in ('cello', 'running')]})
    picks = [aims.seeded(who, f'seed-{index}', TODAY, set()) for index in range(600)]
    assert all(found and aims.fits(found, who) and found['source'] == 'seeded' for found in picks)
    kinds = {kind: sum(found['kind'] == kind for found in picks) for kind in aims.KINDS}
    # Every kind turns up, and work (the kind with the most aims that fit a nurse) does not crowd the rest out.
    assert all(count >= 30 for count in kinds.values()), kinds
    assert kinds['work'] <= 200, kinds
    # Within a kind, an aim that names her own career is likelier than any one aim that anyone could have.
    work_picks = [found['id'] for found in picks if found['kind'] == 'work']
    assert work_picks.count('charge-nurse') > work_picks.count('sent-the-new-starters')
    # A pastime of her own by name over one that only names its kind.
    by_id = {entry['id']: entry for entry in aims.entries()}
    assert min(aims.weight(by_id[name], who) for name in ('marathon', 'year-of-morning-runs')) > \
        max(aims.weight(by_id[name], who) for name in ('wind-for-the-whole-session', 'first-competition'))
    assert any(found['id'] in ('marathon', 'year-of-morning-runs', 'trail-race') for found in picks)


# --- Stages move only when something happens ---

def test_good_projects_are_steps_and_enough_steps_move_a_stage(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    assert aim['stage'] == 0 and aim['per_stage'] == 3
    # Days with nothing happening change nothing.
    walk_to(client, clock, TODAY + timedelta(days=20))
    assert shown(client)['aim']['stage'] == 0 and logged(client, 'step') == []
    day = TODAY + timedelta(days=21)
    for index in range(aim['per_stage']):
        happen(client, 'project', day + timedelta(days=index), f'wrapped up the ward audit {index}; it went well')
    happen(client, 'project', day, 'wrapped up the rota; it went fine')  # Only fine: no step on True to life.
    walk_to(client, clock, day + timedelta(days=aim['per_stage']))
    found = shown(client)['aim']
    assert found['stage'] == 1 and found['stage_text'] == 'gaining ground'
    assert len(logged(client, 'step')) == aim['per_stage'] - 1 and len(logged(client, 'stage')) == 1
    assert found['lately'][0] == {'on': found['stage_on'], 'kind': 'stage', 'stage': 1, 'by_you': False,
                                  'text': f"wrapped up the ward audit {aim['per_stage'] - 1}, and it went well"}


def stage_today(client, clock, aim, start=TODAY):
    """Enough good projects to reach the next stage, the last of them today."""
    last = start + timedelta(days=aim['per_stage'])
    for index in range(aim['per_stage']):
        happen(client, 'project', last - timedelta(days=index), f'wrapped up ward audit {index}; it went well')
    walk_to(client, clock, last)
    return clock.now()


def mood_now(client, now):
    with connect(client, write=False) as connection:
        found = moods.stored(connection, f"companion:{require_current(connection)['id']}", now)
    return (found['feeling'], found['intensity'], found['reason']) if found else None


def test_reaching_a_stage_leaves_them_proud_for_a_night_or_two(client, nell, clock):
    reconcile(client)
    now = stage_today(client, clock, give(client, 'trusted-with-the-big-jobs', months=[30, 30]))
    assert shown(client)['aim']['stage'] == 1
    assert mood_now(client, now) == ('proud', 2, 'Nell wrapped up ward audit 0, and it went well')
    assert mood_now(client, now + timedelta(days=1)) == ('proud', 1, 'Nell wrapped up ward audit 0, and it went well')
    assert mood_now(client, now + timedelta(days=2)) is None


def test_a_step_that_reaches_no_stage_and_a_stage_reached_long_ago_leave_no_mood(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    happen(client, 'project', TODAY + timedelta(days=1), 'wrapped up the rota; it went well')
    walk_to(client, clock, TODAY + timedelta(days=1))
    assert len(logged(client, 'step')) == 1 and mood_now(client, clock.now()) is None
    # Caught up on a week later: the stage is on record, and the pride has passed.
    for index in range(aim['per_stage']):
        happen(client, 'project', TODAY + timedelta(days=2 + index), f'wrapped up ward audit {index}; it went well')
    walk_to(client, clock, TODAY + timedelta(days=12))
    assert shown(client)['aim']['stage'] == 1 and mood_now(client, clock.now()) is None


def test_pride_never_replaces_something_heavier_and_is_not_kept_with_moods_off(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    clock.advance(timedelta(days=aim['per_stage']))
    with connect(client) as connection:
        moods.save(connection, f"companion:{require_current(connection)['id']}", 'sad', 3, None, 'a friend moved away',
                   clock.now(), since=True)
    clock.advance(timedelta(days=-aim['per_stage']))
    now = stage_today(client, clock, aim)
    assert shown(client)['aim']['stage'] == 1 and mood_now(client, now)[0] == 'sad'
    set_life(client, moods_realism=0)
    with connect(client) as connection:
        connection.execute('DELETE FROM moods')
    start = clock.now().date()
    stage_today(client, clock, give(client, 'trusted-with-the-big-jobs', day=start, months=[30, 30]), start)
    with connect(client, write=False) as connection:
        assert connection.execute('SELECT COUNT(*) FROM moods').fetchone()[0] == 0
    assert shown(client)['aim']['stage'] == 1


def test_a_promotion_finishes_the_aim_it_is_about_and_a_new_one_follows_after_a_quiet_spell(client, nell, clock):
    reconcile(client)
    aim = give(client, 'promotion')
    # Without the promotion it waits at nearly there however many good projects go by.
    for index in range(aim['per_stage'] * 5):
        happen(client, 'project', TODAY + timedelta(days=1 + index), f'wrapped up audit {index}; it went well')
    walk_to(client, clock, TODAY + timedelta(days=40))
    assert shown(client)['aim']['stage'] == 3
    happen(client, 'promotion', TODAY + timedelta(days=41), 'promoted at work, with a raise of about 10%')
    walk_to(client, clock, TODAY + timedelta(days=41))
    found = shown(client)
    assert found['aim'] is None
    assert [(row['text'], row['status']) for row in found['past']] == [('a promotion at work', 'achieved')]
    assert logged(client, 'achieved')[0]['text'] == 'was promoted at work'
    # A quiet spell of a few months, then something else.
    walk_to(client, clock, TODAY + timedelta(days=41 + aims.QUIET_DAYS[0] - 1))
    assert shown(client)['aim'] is None
    walk_to(client, clock, TODAY + timedelta(days=41 + aims.QUIET_DAYS[1] + 1))
    following = shown(client)['aim']
    assert following and following['text'] != 'a promotion at work'
    assert logged(client, 'picked')[-1]['stage'] == 0  # No head start the second time.


def test_light_has_no_setbacks_true_to_life_holds_it_and_dramatic_can_cost_a_stage(client, nell, clock):
    reconcile(client)
    outcomes = {}
    for chosen in (1, 2, 3):
        set_life(client, aims_realism=chosen)
        aim = give(client, 'trusted-with-the-big-jobs', chosen=chosen)
        with connect(client) as connection:
            connection.execute('UPDATE aims SET stage=2 WHERE id=?', (aim['id'],))
            companion = require_current(connection)
            for index in range(60):
                walk = aims.Walk(connection, companion, clock.now(), chosen)
                walk.aim.update(stage=2, hold_until=None)
                aims.setback(walk, walk.aim, aims.Event(f'bad:{index}', 'bad', 'had a rough one'), TODAY)
                outcomes.setdefault(chosen, []).append((walk.aim['stage'], bool(walk.aim['hold_until'])))
    assert set(outcomes[1]) == {(2, False)}
    assert set(outcomes[2]) == {(2, False), (2, True)}
    assert {(1, False), (2, True)} <= set(outcomes[3])
    assert sum(held for _stage, held in outcomes[3]) + sum(stage == 1 for stage, _held in outcomes[3]) > \
        sum(held for _stage, held in outcomes[2])


def test_a_held_aim_takes_no_steps_until_the_hold_is_over(client, nell, clock):
    reconcile(client)
    aim = give(client, 'trusted-with-the-big-jobs', months=[30, 30])
    with connect(client) as connection:
        connection.execute('UPDATE aims SET hold_until=? WHERE id=?', ((TODAY + timedelta(days=10)).isoformat(), aim['id']))
    happen(client, 'project', TODAY + timedelta(days=3), 'wrapped up the audit; it went well')
    happen(client, 'project', TODAY + timedelta(days=12), 'wrapped up the rota; it went well')
    walk_to(client, clock, TODAY + timedelta(days=5))
    assert shown(client)['aim']['on_hold'] and logged(client, 'step') == []
    walk_to(client, clock, TODAY + timedelta(days=12))
    assert not shown(client)['aim']['on_hold']
    assert [row['text'] for row in logged(client, 'step')] == ['wrapped up the rota, and it went well']


def chapter(client, kind, day, title, details=None):
    with connect(client) as connection:
        companion = require_current(connection)
        connection.execute(
            'INSERT INTO life_chapters (id, timeline_id, kind, started_on, title, told, share, details, created_at) '
            "VALUES (?, ?, ?, ?, ?, '', '', ?, ?)", (identifier(), companion['active_timeline_id'], kind,
                                                    day.isoformat(), title, encode(details or {}), '2026-10-05T00:00:00Z'))


def test_the_chapter_an_aim_leads_to_moves_it_and_its_last_stage_finishes_it(client, nell, clock):
    reconcile(client)
    give(client, 'qualification')
    day = TODAY + timedelta(days=30)
    chapter(client, 'school', day, 'Nell went back to school for night classes in bookkeeping',
            {'stage': 'enrolled', 'next_on': '2026-12-01', 'course': 'night classes in bookkeeping'})
    walk_to(client, clock, day)
    found = shown(client)['aim']
    assert found['stage'] == 1 and found['lately'][0]['text'] == 'went back to school for night classes in bookkeeping'
    with connect(client) as connection:
        row = dict(connection.execute("SELECT * FROM life_chapters WHERE kind='school'").fetchone())
        details = decode(row['details'])
        before = {'title': row['title'], 'told': '', 'share': '', 'changes': {}, 'undo': {}, 'details': details}
        connection.execute('UPDATE life_chapters SET title=?, details=? WHERE id=?', (
            'Nell finished night classes in bookkeeping and graduated',
            encode({**details, 'stage': 'graduated', 'next_on': None,
                    'stage_on': (day + timedelta(days=200)).isoformat(), 'before': [before]}), row['id']))
    walk_to(client, clock, day + timedelta(days=200))
    assert shown(client)['aim'] is None
    assert logged(client, 'achieved')[0]['text'] == 'finished night classes in bookkeeping and graduated'


def test_a_life_chapter_can_end_it_and_it_is_told_as_a_story(client, nell, clock):
    reconcile(client)
    give(client, 'promotion')
    day = TODAY + timedelta(days=30)
    chapter(client, 'career_change', day, 'Nell decided to change careers and retrain as a florist',
            {'stage': 'enrolled', 'next_on': '2026-12-01'})
    walk_to(client, clock, day)
    found = shown(client)
    assert found['aim'] is None and found['past'][0]['status'] == 'ended'
    [ended] = logged(client, 'ended')
    assert ended['text'] == 'let go of a promotion at work'
    assert decode(ended['details'])['because'] == 'decided to change careers and retrain as a florist'
    # A chapter that takes nothing the aim needs leaves it alone.
    give(client, 'promotion', day=day + timedelta(days=1))
    chapter(client, 'pet', day + timedelta(days=5), 'Nell adopted a cat')
    walk_to(client, clock, day + timedelta(days=6))
    assert shown(client)['aim']['text'] == 'a promotion at work'


def test_a_pastime_aim_moves_by_its_milestones_and_ends_when_the_pastime_is_given_up(client, nell, clock):
    reconcile(client)
    aim = give(client, 'in-front-of-people')
    assert aim['text'] == 'playing the cello in front of people' and aim['details']['hobby']['id'] == 'cello'
    with connect(client) as connection:
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        for index in range(aim['per_stage']):
            hobbies.log(connection, cello, TODAY + timedelta(days=1 + index), 'milestone', clock.now(),
                        text=f'played piece {index} all the way through')
    walk_to(client, clock, TODAY + timedelta(days=aim['per_stage']))
    assert shown(client)['aim']['stage'] == 1
    with connect(client) as connection:
        hobbies.log(connection, cello, TODAY + timedelta(days=20), 'dropped', clock.now(), text='gave up the cello')
    walk_to(client, clock, TODAY + timedelta(days=20))
    assert shown(client)['aim'] is None and logged(client, 'ended')[0]['text'] == f"let go of {aim['text']}"


def test_an_aim_that_is_one_thing_done_is_finished_by_doing_it(client, nell, clock):
    reconcile(client)
    aim = give(client, 'big-piece-all-through', stage=3)
    assert aim['details']['finish'] == 'played one of the great pieces all the way through'
    with connect(client) as connection:
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        for index in range(aim['per_stage']):
            hobbies.log(connection, cello, TODAY + timedelta(days=1 + index), 'milestone', clock.now(),
                        text=f'got through page {index} without a slip')
    walk_to(client, clock, TODAY + timedelta(days=aim['per_stage']))
    found = shown(client)
    assert found['aim'] is None and found['past'][0]['status'] == 'achieved'
    assert logged(client, 'achieved')[0]['text'] == 'played one of the great pieces all the way through'
    # The pastime's own name goes into the line where the bank asks for it.
    spanish = {**next(entry for entry in aims.entries() if entry['id'] == 'language-exam'), 'source': 'seeded',
               'hobbies': ['cello'], 'stage': 3}
    with connect(client) as connection:
        walk = aims.Walk(connection, require_current(connection), clock.now(), 2)
        assert aims.begin(walk, walk.who(TODAY), spanish, TODAY, first=False)['details']['finish'] == \
            'passed a proper exam in the cello'


# --- The tilts ---

def test_the_aim_makes_the_chapter_it_leads_to_likelier_and_the_reason_names_it(client, nell):
    reconcile(client)
    names = {'name': 'Nell', 'a': 'someone', 'b': '', 'aim': ''}
    school = chapters.KINDS.index('school')
    with connect(client) as connection:
        connection.execute('DELETE FROM aim_log')
        connection.execute('DELETE FROM aims')
        companion = require_current(connection)
        facts = {**chapters.facts(connection, companion, TODAY), **{f'can_{kind}': 1 for kind in chapters.KINDS}}
        assert not any(key.startswith('aim_') for key in facts)
        before = consequences.odds(chapters.CHOICE, facts, names)[school]
    give(client, 'qualification')
    with connect(client) as connection:
        companion = require_current(connection)
        timeline_id = companion['active_timeline_id']
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {'aim_school': 2}
        facts = {**chapters.facts(connection, companion, TODAY), **{f'can_{kind}': 1 for kind in chapters.KINDS}}
        names['aim'] = aims.name(connection, timeline_id, TODAY, companion['version']['definition'])
        after = consequences.odds(chapters.CHOICE, facts, names)[school]
        # With pronouns on the card, "their" in the aim is theirs.
        assert aims.name(connection, timeline_id, TODAY, {'name': 'Nell', 'identity': 'She is a nurse.'}) == \
            'a qualification with her name on it'
    assert after['odds'] > before['odds'] * 2.5
    assert 'Nell is working toward a qualification with their name on it, and this is the step it takes' in after['reasons']
    # Waiting on the chapter for months, likelier again.
    with connect(client) as connection:
        timeline_id = require_current(connection)['active_timeline_id']
        later = TODAY + timedelta(days=aims.WAITING_DAYS)
        assert aims.chapter_facts(connection, timeline_id, later - timedelta(days=1)) == {'aim_school': 2}
        assert aims.chapter_facts(connection, timeline_id, later) == {'aim_school': 3}
    # A chapter it leads to without needing it is likelier too, by less.
    give(client, 'home-of-their-own')
    with connect(client) as connection:
        timeline_id = require_current(connection)['active_timeline_id']
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {'aim_buy_place': 2}
        # Nearly there with only the chapter left, likelier again.
        connection.execute('UPDATE aims SET stage=3')
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {'aim_buy_place': 3}
        connection.execute('UPDATE aims SET stage=0')
        connection.execute("UPDATE aims SET details=json_set(details, '$.done', json('[]'))")
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {'aim_buy_place': 1}
        # Held in place, it tilts nothing.
        connection.execute('UPDATE aims SET hold_until=?', ((TODAY + timedelta(days=9)).isoformat(),))
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {}


def test_every_aim_rule_in_the_chapter_table_reads_after_because_and_names_a_real_chapter():
    for kind, option in zip(chapters.KINDS, consequences.tables()[chapters.CHOICE]['options'], strict=True):
        for rule in option['rules']:
            if rule['reader'].startswith('aim_'):
                assert rule['reader'] == f'aim_{kind}' and rule['times'] > 1
                assert rule['why'].startswith('{name} ') and '{aim}' in rule['why']
    served = {kind for entry in aims.entries() for kind in entry['serves']}
    tilted = {kind for kind, option in zip(chapters.KINDS, consequences.tables()[chapters.CHOICE]['options'], strict=True)
              if any(rule['reader'] == f'aim_{kind}' for rule in option['rules'])}
    assert served <= tilted


def test_an_aim_at_work_makes_a_promotion_at_the_review_likelier_and_says_why(client, nell, clock):
    reconcile(client)
    give(client, 'promotion')
    now = clock.now()
    with connect(client) as connection:
        companion = require_current(connection)
        timeline_id = companion['active_timeline_id']
        assert aims.promotion_chance(connection, companion, TODAY, 0.15, 0.2, now) == pytest.approx(0.3)
        kept = consequences.recorded(connection, f'aim:review:{timeline_id}:2026', aims.REVIEW)
        assert kept['picked'] == 0 and kept['options'][0]['odds'] == 0.3
        assert kept['options'][0]['reasons'] == ['Nell is working toward a promotion at work']
        # Nearly there, likelier again.
        connection.execute('UPDATE aims SET stage=3')
        assert aims.promotion_chance(connection, companion, TODAY.replace(year=2027), 0.15, 0.5, now) == \
            pytest.approx(0.45)
        kept = consequences.recorded(connection, f'aim:review:{timeline_id}:2027', aims.REVIEW)
        assert kept['picked'] == 1 and kept['options'][0]['reasons'][1] == 'Nell is nearly there'
        # No promotion where there is none to have (work life on Off), and none for an aim that is not about work.
        assert aims.promotion_chance(connection, companion, TODAY, 0.0, 0.2, now) == 0.0
    give(client, 'cushion')
    with connect(client) as connection:
        assert aims.promotion_chance(connection, require_current(connection), TODAY, 0.15, 0.2, now) == 0.15


def test_the_review_rolls_against_the_tilted_chance(client, nell, clock, monkeypatch):
    reconcile(client)
    give(client, 'promotion')
    monkeypatch.setattr(work.generators, 'unit', lambda seed, *parts: 0.2 if parts == ('review',) else 0.5)
    with connect(client) as connection:
        companion = require_current(connection)
        found = work.state(connection, companion['active_timeline_id'])
        work.review(connection, companion, found, date(2027, 6, 1), 2, {'paid': True}, clock.now())
        kinds = [row['kind'] for row in connection.execute("SELECT kind FROM work_events WHERE key='review:2027'")]
    assert kinds == ['promotion']  # 0.2 is past True to life's 0.15, and inside the aim's 0.3.


def test_keeping_a_pastime_up_all_month_is_a_step_for_an_aim_about_keeping_at_it(client, nell, clock):
    reconcile(client)
    aim = give(client, 'kept-up-all-year')
    assert aim['details']['steady'] and aim['details']['hobby']['id'] == 'running'
    with connect(client) as connection:
        running = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='running'").fetchone())
        for index in range(60):
            if index % 4 == 0:
                hobbies.log(connection, running, TODAY + timedelta(days=1 + index), 'session', clock.now())
    walk_to(client, clock, TODAY + timedelta(days=62))
    texts = [row['text'] for row in logged(client) if row['kind'] in ('step', 'stage')]
    assert texts and set(texts) == {'kept up running all month'}
    # Not for an aim that moves by milestones alone.
    give(client, 'in-front-of-people')
    with connect(client) as connection:
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        for index in range(60):
            hobbies.log(connection, cello, TODAY + timedelta(days=63 + index), 'session', clock.now())
    walk_to(client, clock, TODAY + timedelta(days=125))
    assert [row for row in logged(client) if row['kind'] in ('step', 'stage')] == []


def test_their_aims_pastime_gets_one_more_session_a_week(client, nell):
    reconcile(client)
    give(client, 'in-front-of-people', day=TODAY)
    monday = TODAY + timedelta(days=7)
    with connect(client) as connection:
        timeline_id = require_current(connection)['active_timeline_id']
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        running = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='running'").fetchone())
        assert aims.extra_sessions(connection, timeline_id, cello, monday) == 1
        assert aims.extra_sessions(connection, timeline_id, running, monday) == 0
        # Not in a week from before the pick.
        assert aims.extra_sessions(connection, timeline_id, cello, TODAY - timedelta(days=7)) == 0
        life = hobbies.life_for(connection, timeline_id, require_current(connection)['version']['definition'], None,
                                client.app.state.database.clock.now())
        assert len(life.week_days(cello, monday)) == min(cello['per_week'] + 1, 7)
        assert len(life.week_days(running, monday)) == running['per_week']


def test_an_aim_that_takes_money_names_the_savings_goal_and_puts_more_by(client, nell):
    reconcile(client)
    give(client, 'promotion')
    before = client.get('/api/today/money').json()
    aim = give(client, 'cushion')
    after = client.get('/api/today/money').json()
    assert aim['details']['saving']['label'] == 'a six-month cushion'
    assert after['goal']['label'] == 'a six-month cushion' and not after['goal']['custom']
    assert after['goal']['amount'] == aim['details']['saving']['amount'] > 0 and after['goal']['since'] == TODAY.isoformat()
    moved = before['budget']['fun'] * aims.SAVING_SHIFT[2]
    assert after['budget']['saving'] == pytest.approx(before['budget']['saving'] + moved, abs=0.02)
    assert after['budget']['fun'] == pytest.approx(before['budget']['fun'] - moved, abs=0.02)
    # An aim that takes no money leaves the budget as it was.
    give(client, 'promotion')
    assert client.get('/api/today/money').json()['budget'] == before['budget']


def test_money_put_by_moves_a_savings_aim_a_quarter_at_a_time(client, nell, clock):
    reconcile(client)
    aim = give(client, 'cushion')
    months = aim['details']['months']
    walk_to(client, clock, TODAY + timedelta(days=int(months * 30.4 * 0.45)))
    found = shown(client)['aim']
    assert found['stage'] in (1, 2)
    texts = [row['text'] for row in logged(client, 'stage')]
    assert texts[0] == 'put by a quarter of the money for a six-month cushion'
    walk_to(client, clock, TODAY + timedelta(days=int(months * 30.4 * 0.8)))
    # Well past the months it was sized for: a dip into the savings on the way can leave them a little short at 1.15.
    walk_to(client, clock, TODAY + timedelta(days=int(months * 30.4 * 1.4)))
    assert shown(client)['past'][-1]['status'] == 'achieved'
    assert logged(client, 'achieved')[0]['text'] == 'put by all of the money for a six-month cushion'
    # Only this aim's own stages: by now a new one may have begun after the quiet spell.
    assert [row['stage'] for row in logged(client, 'stage') if row['aim_id'] == aim['id']] == [1, 2, 3]


# --- The slider ---

def test_off_nobody_is_working_toward_anything_and_turning_it_on_picks_one(client, nell, clock):
    set_life(client, aims_realism=0)
    reconcile(client)
    client.get('/api/life/hobbies')
    assert shown(client) == {'level': 0, 'aim': None, 'past': [], 'stages': list(aims.STAGES), 'undo': None}
    assert logged(client) == []
    with connect(client) as connection:
        companion = require_current(connection)
        timeline_id = companion['active_timeline_id']
        cello = dict(connection.execute("SELECT * FROM hobbies WHERE hobby='cello'").fetchone())
        assert aims.chapter_facts(connection, timeline_id, TODAY) == {} and aims.saving(connection, timeline_id, TODAY) is None
        assert aims.extra_sessions(connection, timeline_id, cello, TODAY) == 0
        assert aims.promotion_chance(connection, companion, TODAY, 0.15, 0.1, clock.now()) == 0.15
    assert set_life(client, aims_realism=2)['aims_realism'] == 2
    reconcile(client)
    assert shown(client)['aim'] is not None and logged(client)[0]['local_date'] == TODAY.isoformat()


def test_dramatic_can_give_up_an_aim_that_is_stuck_but_never_their_own_words(client, nell, clock, monkeypatch):
    reconcile(client)
    set_life(client, aims_realism=3)
    monkeypatch.setattr(aims, 'GIVE_UP', 1.0)
    # Given up on the first monthly check after 120 days (day 120 to 150); a seeded short quiet of 30 days could
    # pick the next aim by day 151, so the quiet here is long enough to still be on when we look.
    monkeypatch.setattr(aims, 'QUIET_AFTER_GIVING_UP', (45, 45))
    aim = give(client, 'trusted-with-the-big-jobs', chosen=3)
    walk_to(client, clock, TODAY + timedelta(days=aims.STUCK_DAYS + 31))
    assert shown(client)['aim'] is None
    assert logged(client, 'given_up')[0]['text'] == f"gave up on {aim['text']}"
    give(client, 'trusted-with-the-big-jobs', day=TODAY + timedelta(days=aims.STUCK_DAYS + 32), chosen=3,
         source='written')
    walk_to(client, clock, TODAY + timedelta(days=2 * aims.STUCK_DAYS + 70))
    assert shown(client)['aim'] is not None and len(logged(client, 'given_up')) == 0


def test_a_new_world_on_an_easy_life_gets_light_and_the_setting_is_kept(client, nell):
    assert client.get('/api/life/settings').json()['aims_realism'] == 2
    assert set_life(client, aims_realism=1)['aims_realism'] == 1
    assert client.put('/api/life/settings', json={'aims_realism': 4}).status_code == 422
    from companion import database
    assert database.UPGRADE_AIMS == {0: {'aims_realism': 1}}


# --- Forks ---

def test_a_fork_keeps_the_aim_as_it_stood_at_the_cutoff(client, nell, clock):
    reconcile(client)
    aim = give(client, 'promotion')
    happen(client, 'project', TODAY + timedelta(days=2), 'wrapped up the audit; it went well')
    happen(client, 'promotion', TODAY + timedelta(days=20), 'promoted at work')
    walk_to(client, clock, TODAY + timedelta(days=25))
    assert shown(client)['aim'] is None
    with connect(client) as connection:
        parent = aim['timeline_id']
        connection.execute("INSERT INTO timelines (id, companion_id, parent_id, status, created_at) SELECT 'fork', "
                           "companion_id, id, 'frozen', created_at FROM timelines WHERE id=?", (parent,))
        aims.copy(connection, parent, 'fork', (TODAY + timedelta(days=10)).isoformat() + 'T12:00:00Z')
        [copied] = [dict(row) for row in connection.execute("SELECT * FROM aims WHERE timeline_id='fork'")]
        kinds = [row['kind'] for row in connection.execute("SELECT kind FROM aim_log WHERE timeline_id='fork' ORDER BY "
                                                           'local_date')]
        days = dict(connection.execute("SELECT * FROM aim_days WHERE timeline_id='fork'").fetchone())
    assert (copied['status'], copied['ended_on'], copied['stage']) == ('active', None, 0)
    assert copied['steps'] == min(1, aim['per_stage']) and kinds == ['picked', 'step']
    assert days['through'] == (TODAY + timedelta(days=10)).isoformat() and days['quiet_until'] is None
