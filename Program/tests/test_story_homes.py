"""A companion's own home is a place the Story can be at (companion/story_homes.py): they are in when their day has
them nowhere else, the user can stay the night, and a key lets the user in whoever is home."""
from datetime import timedelta

import pytest
from conftest import reconcile
from test_drop_by import SHIFTS
from test_story import ok, say
from test_story_cast import at_work, script
from test_together import mira

from companion import story_cast, story_homes, story_partings, story_visits
from companion.characters import current
from companion.life import story_moves
from companion.memory import records


@pytest.fixture
def barkeep(client, monkeypatch):
    """Mira works a shift at Club Charles, 09:00 to 17:00, and is home of an evening; the clock starts on Monday at
    noon."""
    mira(client, monkeypatch, schedule=SHIFTS, relationship='romance')
    reconcile(client)
    # Her evenings are spent at home: her day names nowhere else she is.
    at_work = story_cast.place_now
    monkeypatch.setattr(story_homes, 'elsewhere', lambda *_args: False)
    monkeypatch.setattr(story_cast, 'place_now', lambda *args: found if (found := at_work(*args)) and found[1] == story_cast.AT_WORK else None)


def her_place(client) -> dict:
    homes = ok(client.get('/api/story'))['scene']['homes']
    assert [home['name'] for home in homes] == ["Mira's place"] and homes[0]['id'].startswith(story_homes.PREFIX)
    return homes[0]


def go(client, place_id):
    return ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': place_id}))


def test_their_home_is_a_place_and_they_are_in_of_an_evening(client, barkeep, provider, clock):
    home = her_place(client)
    assert home['neighborhood']  # In the neighbourhood their home is in.
    clock.instant = clock.now() + timedelta(hours=7)  # 19:00: home, on her own time.
    found = ok(client.get('/api/story'))['companions'][0]
    assert found['place'] == {'id': home['id'], 'name': "Mira's place", 'city_id': 'baltimore'}
    # Finding her goes to her place, as it goes to her work during a shift.
    moved = ok(client.post('/api/story/find', json={'key': found['key']}))
    assert moved['scene']['place']['id'] == home['id'] and moved['scene']['place']['host_name'] == 'Mira'
    assert moved['scene']['around'] == ['Mira'] and moved['scene']['place']['home'] is False
    assert [(row['role'], row['text']) for row in moved['messages'][-2:]] == [
        ('scene', f"You arrive at Mira's place, {home['neighborhood']}."), ('cast', 'Mira is here.')]

    script(provider, 'The hallway light is on.', 'Mira opens the door. "You came."')
    sent = say(client, 'I knock.', 'home-0001')
    assert [(row['role'], row['name']) for row in sent['replies']] == [('narrator', None), ('companion', 'Mira')]
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert f"Place: Mira's own home, in {home['neighborhood']}, Baltimore. Mira lives here, and the user is their guest." \
        in narrator['prompt']
    assert 'at home here, on their own time. The user knows Mira well.' in narrator['prompt']
    assert 'only passers-by' not in narrator['prompt']
    assert f"Place: Your own home, in {home['neighborhood']}, Baltimore. You live here, and the user is your guest." \
        in own['prompt']
    notes = own['messages'][-1]['content']
    assert 'You are Mira, in person with the user at your own home. You are at home on your own time.' in notes
    assert 'You were here first. The user has come in' in notes


def test_staying_the_night_keeps_them_in_the_scene_until_their_day_takes_them_out(client, barkeep, provider, clock):
    home = her_place(client)
    clock.instant = clock.now() + timedelta(hours=10)  # 22:00.
    go(client, home['id'])
    script(provider, 'The lamp is low.', '"Stay," Mira says.')
    say(client, 'I sit beside Mira.', 'night-0001')
    clock.instant = clock.now() + timedelta(hours=3)  # 01:00: her night, and the user is still there.
    script(provider, 'The street outside has gone quiet.', 'Mira pulls the blanket over you both.')
    sent = say(client, 'I stay the night.', 'night-0002')
    assert [row['role'] for row in sent['replies']] == ['narrator', 'companion']
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert 'at home here; it is their night, and the user is staying over.' in narrator['prompt']
    assert 'It is your night at home, and the user is staying over with you.' in own['messages'][-1]['content']
    assert ok(client.get('/api/story'))['scene']['around'] == ['Mira']
    # Her chat knows where the two of them are, and its header says so.
    with client.app.state.database.connect() as connection:
        visit = story_visits.going(connection, current(connection), clock.now())
        assert visit['place_name'] == "Mira's place" and story_visits.header(visit) == "At Mira's place"
        assert story_visits.now_text(visit, []).startswith(
            '- Right now the user is over at your place with you, in person.')
    # Morning: her shift takes her out, and the user is left in a home that is not theirs.
    clock.instant = clock.now() + timedelta(hours=9)  # 10:00.
    scene = ok(client.get('/api/story'))
    assert scene['scene']['around'] == [] and scene['companions'][0]['place']['id'] == 'club-charles'


def test_nobody_answers_when_they_are_out_or_asleep_unless_the_user_has_a_key(client, barkeep, provider, clock):
    home = her_place(client)
    moved = go(client, home['id'])  # Monday noon: she is at work.
    assert moved['scene']['around'] == [] and moved['messages'][-1]['role'] == 'scene'
    script(provider, 'Nobody comes to the door.')
    say(client, 'I knock.', 'out-0001')
    assert ('- Nobody is home: Mira is out. The door is locked and the user has no key, so the user is outside, at '
            'the door.') in provider.requests[-1]['prompt']
    clock.instant = clock.now() + timedelta(hours=13)  # 01:00: asleep.
    assert ok(client.get('/api/story'))['companions'][0]['place'] is None
    script(provider, 'The windows are dark.')
    say(client, 'I knock again.', 'out-0002')
    assert '- Nobody answers the door: Mira is asleep inside.' in provider.requests[-1]['prompt']

    # With a key to her place the user lets themself in: she wakes, and is in the scene.
    ok(client.put('/api/life/steps', json={'step': 'key'}))
    found = ok(client.get('/api/story'))['companions'][0]
    assert found['place']['id'] == home['id']
    script(provider, 'The key turns.', 'Mira sits up. "It\'s you."')
    sent = say(client, 'I let myself in.', 'out-0003')
    assert [row['role'] for row in sent['replies']] == ['narrator', 'companion']
    assert 'they were asleep in bed until the user let themself in' in provider.requests[-2]['prompt']
    assert 'You were asleep in bed; the user has a key to your place' in provider.requests[-1]['messages'][-1]['content']
    # And when she is out, the user is inside on their own.
    clock.instant = clock.now() + timedelta(hours=11)  # Tuesday noon.
    go(client, 'club-charles'), go(client, home['id'])
    script(provider, 'The flat is still.')
    say(client, 'I look around.', 'out-0004')
    assert '- Nobody else is here: Mira is out. The user has a key to this place and has let themself in.' \
        in provider.requests[-1]['prompt']


def test_the_story_follows_the_two_of_them_to_their_place_by_what_is_written(client, barkeep, provider, clock):
    home = her_place(client)
    clock.instant = clock.now() + timedelta(hours=4, minutes=45)  # 16:45: the end of her shift.
    at_work(client)
    script(provider, 'The bar is dim.', '"Nearly done," Mira says.')
    say(client, 'I sit at the bar.', 'walk-0001')
    clock.instant = clock.now() + timedelta(minutes=30)  # 17:15.
    script(provider, 'The two of you step out into the evening.', '"Come on, then."')
    say(client, 'Mira and I walk back to her place.', 'walk-0002')
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['id'] == home['id'] and scene['around'] == ['Mira']
    assert "Place: Mira's own home, in" in provider.requests[-2]['prompt']
    # By name too, from anywhere, and "my place" is still the user's own.
    place = {'id': 'club-charles', 'name': 'Club Charles', 'neighborhood': 'station-north'}
    theirs = {'Mira': {'id': home['id']}, '': {'id': home['id']}}
    yours = {'id': '~you'}

    def after(text, role='user', known=theirs):
        rows = [{'role': role, 'text': text}]
        return story_moves.place_after({'places': [], 'neighborhoods': []}, place, rows, yours, ('Mira',), known)['id']
    assert after("I head over to Mira's apartment.") == home['id']
    assert after('We go back to your place.') == home['id']
    assert after('You walk back to her place together.', 'narrator') == home['id']
    assert after('We go back to my place.') == '~you'
    assert after("I head over to Dana's place.") == 'club-charles'  # Nobody the story can visit.
    assert after('We go back to your place.', known={'Mira': {'id': home['id']}}) == 'club-charles'  # With nobody.
    assert after('We could go back to your place.') == 'club-charles'  # A thought, not a move.


def test_time_at_their_place_is_remembered_and_told_as_theirs():
    from datetime import UTC, datetime
    visit = {'place_name': "Mira's place", 'place_id': story_homes.place_id('abc'), 'companion_id': 'abc',
             'came': 'user', 'doing': story_homes.AT_HOME, 'outing_id': None,
             'ended_at': '2026-11-26T20:00:00+00:00', 'last_at': '2026-11-26T20:00:00+00:00'}
    memory = story_visits.memory_text(visit, 'Mira')
    assert memory == {'subject': "In person at Mira's place", 'value': "Mira and you spent time together at Mira's place."}
    told = records.as_told({**memory, 'origin': 'automatic', 'layer': 'shared_experience'}, 'Mira')
    assert told['value'] == 'You and the user spent time together at your place.'
    text = story_visits.told_text(visit, [], datetime(2026, 11, 26, 22, tzinfo=UTC), UTC)
    assert 'the user was over at your place with you, and the two of you spent time together in person' in text


def test_a_home_shared_with_the_user_or_in_another_city_is_not_a_place_to_visit(client, barkeep):
    with client.app.state.database.connect(write=True) as connection:
        companion = current(connection)
        data = {'name': 'Baltimore', 'neighborhoods': [{'id': 'x', 'name': story_homes.home_item(connection, companion)['neighborhood']}]}
        assert story_homes.place(connection, data, companion)['neighborhood'] == 'x'
        assert story_homes.place(connection, {**data, 'name': 'Lisbon'}, companion) is None
        assert story_homes.place(connection, {**data, 'neighborhoods': []}, companion) is None
        assert story_homes.host_id('~you') is None and story_homes.host_id('club-charles') is None
        connection.execute("UPDATE home_items SET details=json_set(details, '$.shared', json('true')) WHERE kind='home'")
        assert story_homes.place(connection, data, companion) is None


def test_a_visit_planned_at_their_place_is_played_there(client, provider, clock, monkeypatch):
    from conftest import send
    from test_story_plans import EVENINGS

    from companion.database import encode
    mira(client, monkeypatch, schedule=EVENINGS)
    reconcile(client)
    script(provider, 'Yes, tonight!')
    send(client, 'Want to get dinner tonight at 7?', 'client-plan-01')
    outing = ok(client.get('/api/life/outings'))['outings'][0]
    clock.instant = clock.now().replace(hour=19, minute=10)
    with client.app.state.database.connect(write=True) as connection:  # Dinner at their place, as the chat settles it.
        connection.execute('UPDATE outings SET place=?, activity=? WHERE id=?', (
            encode({**outing['place'], 'id': '~home', 'kind': 'home', 'name': "Mira's place"}), 'visit-in', outing['id']))
    assert ok(client.get('/api/life/outings'))['outings'][0]['story'] is True
    played = ok(client.post('/api/story/plan', json={'outing_id': outing['id']}))
    assert played['scene']['place']['host_name'] == 'Mira' and played['scene']['around'] == ['Mira']
    script(provider, 'Something is on the stove.', '"Sit," Mira says.')
    say(client, 'I hang up my coat.', 'plan-home-0001')
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert "The plan: the user has come over to Mira's home for" in narrator['prompt']
    notes = own['messages'][-1]['content']
    assert 'You are Mira, in person with the user at your own home. The user has come over:' in notes
    assert 'The user came over as planned.' in notes and 'You came here together' not in notes


def at_hers(client, clock, provider) -> dict:
    """An evening at Mira's place with something said, so the two are together there."""
    home = her_place(client)
    clock.instant = clock.now() + timedelta(hours=7)  # 19:00.
    go(client, home['id'])
    script(provider, 'The hallway light is on.', 'Mira opens the door. "You came."')
    say(client, 'I knock.', 'leave-0001')
    return home


def test_going_home_from_their_place_leaves_them_at_home(client, barkeep, provider, clock):
    """1.6.2 (the primary tester walked out of an evening at Sett's and pressed Go home: "You and Sett arrive
    home."): the one who lives there stays, and is parted from, unless the user takes them along."""
    at_hers(client, clock, provider)
    found = ok(client.get('/api/story'))['scene']['with_you']
    assert [(item['name'], item['coming'], item['host'], item['working']) for item in found] == [('Mira', False, True, False)]
    moved = go(client, '~you')
    assert [(row['role'], row['text']) for row in moved['messages'][-2:]] == [
        ('cast', 'You and Mira part ways.'), ('scene', "You're home.")]
    assert moved['scene']['around'] == [] and moved['scene']['with_you'] == []
    with client.app.state.database.connect() as connection:
        assert story_visits.open_visits(connection) == []  # Her time with the user ended at her door.


def test_a_tick_still_takes_them_along_from_their_own_place(client, barkeep, provider, clock):
    at_hers(client, clock, provider)
    mira_id = ok(client.get('/api/story'))['scene']['with_you'][0]['id']
    moved = ok(client.put('/api/story/scene', json={'city_id': 'baltimore', 'place_id': '~you', 'coming': [mira_id]}))
    assert moved['messages'][-1]['text'] == 'You and Mira arrive home.' and moved['scene']['around'] == ['Mira']


def test_walking_out_of_their_place_in_your_own_words_leaves_them_there(client, barkeep, provider, clock):
    home = at_hers(client, clock, provider)
    script(provider, 'The street is cold and quiet all the way back.')  # Only the narrator: she is not there to answer.
    sent = say(client, 'I pick up my coat and walk home.', 'leave-0002')
    assert [row['text'] for row in sent['replies'][1:]] == ["You're home."]  # The app's own line, and none of hers.
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['home'] and scene['around'] == []
    # Taking her along in the line's own words still does.
    go(client, home['id'])
    script(provider, 'The hallway light is on.', '"Back already?"')
    say(client, 'I knock again.', 'leave-0003')
    script(provider, 'The two of you walk back through the evening.', '"Lead the way."')
    say(client, 'We walk back to my place together.', 'leave-0004')
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['home'] and scene['around'] == ['Mira']


def test_the_narrator_walking_the_user_home_leaves_them_too(client, barkeep, provider, clock):
    """The narrator's own telling can end at the user's door: whoever lives where they left does not answer it."""
    at_hers(client, clock, provider)
    script(provider, 'It is full dark by the time you walk home, and the quiet of your own rooms closes around you.',
           '*sleep well*')
    sent = say(client, 'I take my bag and leave without a word.', 'leave-0005')
    assert [row['text'] for row in sent['replies'][1:]] == ["You're home."]
    scene = ok(client.get('/api/story'))['scene']
    assert scene['place']['home'] and scene['around'] == [] and scene['with_you'] == []


def test_who_stays_at_their_own_home():
    mira, sam = ({'id': 'm', 'name': 'Mira', 'full': 'Mira'}, {'id': 's', 'name': 'Sam', 'full': 'Sam Reyes'})

    def left(text, present=(mira,), host='m'):
        return [item['name'] for item in story_partings.left_by(text, list(present), host)]
    assert left('I walk home.') == ['Mira']
    assert left('She simply walks home.') == ['Mira']
    assert left('"We should talk tomorrow." I head home.') == ['Mira']  # What is said out loud takes nobody along.
    assert left('We walk down to the harbour.') == []
    assert left('Mira comes with me to the market.') == []
    assert left('I walk home with Mira.') == []
    assert left('I say goodnight and walk home.') == ['Mira']
    # A guest at someone else's home comes along as anywhere else; the host stays.
    assert left('I walk to the market.', (mira, sam)) == ['Mira']
    assert left('I say goodnight to Sam and walk home.', (mira, sam)) == ['Sam', 'Mira']
    assert left('I walk home.', (mira,), None) == []  # Not their home: they come along, as before.
