"""The marks a moment leaves (companion/life/moment_marks.py) and moments in a plan played as a Story scene
(companion/story_moments.py): the plan's memory and Feed post say what happened, a townsperson who walked in has met
the companion, and the Story's narrator and the companion are told the moment after the user's line."""
# ruff: noqa: F811 - the fixtures come from test_out_moments
from datetime import timedelta

from conftest import reconcile
from test_out_moments import certain, dinner_tonight, mira, moments, only, outing, talk  # noqa: F401
from test_story import ok, say
from test_story_plans import script

from companion import story_cast, story_moments
from companion.database import decode
from companion.life import encounters, moment_marks, outings
from companion.memory import records

SPECIAL = 'The server comes by to say the kitchen has just run out of the special.'
WALKED_IN = {'text': 'Their close friend Fatima comes in with a few others, spots the two of you and waves.',
             'told': 'Your close friend Fatima comes in with a few others, spots the two of you and waves.',
             'person': {'kind': 'circle', 'id': 'f', 'name': 'Fatima Haddad'}}


def memory_of(client):
    with client.app.state.database.connect() as connection:
        return connection.execute("SELECT m.* FROM outings o JOIN memories m ON m.id=o.memory_id").fetchone()


def post_of(client, outing_id):
    with client.app.state.database.connect() as connection:
        rows = [decode(row['details']) for row in connection.execute("SELECT details FROM life_events")]
    return next(details['post'] for details in rows if (details.get('outing') or {}).get('id') == outing_id)


def test_the_plans_memory_and_post_say_what_happened(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner = dinner_tonight(client, provider, clock)
    talk(client, clock, 4, 'early')
    assert [row['text'] for row in moments(client)] == [SPECIAL]
    clock.advance(timedelta(hours=5))
    reconcile(client)
    memory = memory_of(client)
    assert memory['value'].startswith(f"Went out together for dinner at {dinner['place']['name']}")
    assert memory['value'].endswith(f'. A moment from it: “{SPECIAL}”')
    post = post_of(client, dinner['id'])
    assert post.startswith(f'{SPECIAL} ') and post.removeprefix(f'{SPECIAL} ') in outings.CAPTIONS


def test_a_moment_taken_out_leaves_no_mark(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner = dinner_tonight(client, provider, clock)
    talk(client, clock, 4, 'early')
    [moment] = moments(client)
    assert client.post(f"/api/life/moments/{moment['id']}/remove").status_code == 200
    clock.advance(timedelta(hours=5))
    reconcile(client)
    assert 'moment' not in memory_of(client)['value'] and post_of(client, dinner['id']) in outings.CAPTIONS


def test_someone_who_walked_in_reads_right_to_both_of_them():
    said = moment_marks.remembered(WALKED_IN, 'Mira')
    assert said == "Mira's close friend Fatima comes in with a few others, spots you and Mira and waves."
    memory = {'origin': 'automatic', 'layer': 'shared_experience', 'subject': 'Dinner together at Ouzo Bay',
              'value': f'Went out together for dinner at Ouzo Bay on Sunday, December 6. A moment from it: “{said}”'}
    told = records.as_told(memory, 'Mira')['value']
    assert told.endswith('A moment from it: “your close friend Fatima comes in with a few others, spots the user and '
                         'you and waves.”')
    assert moment_marks.voiced(WALKED_IN) == ('My close friend Fatima comes in with a few others, spots the two of us '
                                              'and waves.')
    local = {'told': 'Dana, the baker there, nods a hello.', 'person': {'kind': 'townsfolk', 'key': 'k'}}
    assert moment_marks.voiced(local) == 'Dana, the baker there, nods a hello.'


def test_a_townsperson_who_walked_in_has_met_them(client, mira, provider, clock, certain, monkeypatch):
    from companion.world import catalog, townsfolk
    only(monkeypatch, 'eat-local-nod')
    dinner = dinner_tonight(client, provider, clock)
    sheet = townsfolk.at_place(catalog.city('baltimore'), dinner['place']['id'], clock.now().date())[0]
    monkeypatch.setattr(encounters, 'present', lambda *_args, **_kwargs: (None, {sheet['key']: {'doing': 'working'}}))
    met = {sheet['key']: [{'place': 'Somewhere', 'local_date': '2026-10-01', 'met_at': '2026-10-01T19:00:00Z'}]}
    monkeypatch.setattr(encounters, 'history_for', lambda *_args, **_kwargs: met)
    talk(client, clock, 4, 'local')
    [moment] = moments(client)
    timeline_id = mira['active_timeline_id']

    def meetings():
        with client.app.state.database.connect() as connection:
            return encounters.counts(connection, timeline_id, clock.now())
    assert meetings() == {sheet['key']: [{'place': dinner['place']['name'], 'local_date': f'{clock.now():%Y-%m-%d}',
                                         'met_at': moment['created_at']}]}
    with client.app.state.database.connect() as connection:
        assert encounters.counts(connection, timeline_id, None, before=moment['created_at']) == {}
    # Taken out of the chat, they never walked in.
    assert client.post(f"/api/life/moments/{moment['id']}/remove").status_code == 200
    assert meetings() == {}


def story_rows(client):
    with client.app.state.database.connect() as connection:
        return [dict(row) for row in connection.execute('SELECT * FROM story_moments ORDER BY created_at')]


def test_a_plan_played_as_a_scene_gets_moments(client, mira, provider, clock, certain, monkeypatch):
    only(monkeypatch, 'eat-special-gone')
    dinner = dinner_tonight(client, provider, clock)
    ok(client.post('/api/story/plan', json={'outing_id': dinner['id']}))
    # The line the app says to start the scene is not an exchange, and the first three bring nothing.
    script(provider, 'Candles on every table.', '"Finally."')
    ok(client.post('/api/story/begin', json={'client_id': 'story-begin'}))
    for index in range(3):
        script(provider, 'A waiter passes.', '"Mm," Mira says.')
        say(client, f'Mira, number {index}.', f'story-early-{index}')
        clock.advance(timedelta(minutes=5))
    assert story_rows(client) == []
    script(provider, 'The server stops at the table with bad news.', '"Of course they have."')
    say(client, 'Mira, shall we order?', 'story-the-one')
    [moment] = story_rows(client)
    assert moment['text'] == SPECIAL and moment['outing_id'] == dinner['id']
    narrator, own = provider.requests[-2], provider.requests[-1]
    told = narrator['messages'][-1]['content']
    tell = story_moments.TELL.format(moment=SPECIAL)
    assert tell in told and told.index('Mira, shall we order?') < told.index(tell) < told.index('will answer in')
    assert story_moments.SEEN.format(moment=SPECIAL) in own['messages'][-1]['content']
    # Today lists it on the plan, and the chat does not bring another within the hour.
    assert [item['text'] for item in outing(client)['moments']] == [SPECIAL]
    clock.advance(timedelta(minutes=5))
    script(provider, 'Mm.')
    talk(client, clock, 2, 'chat')
    assert moments(client) == [] and len(story_rows(client)) == 1
    # The next line in the scene is told nothing new.
    script(provider, 'The room hums.', '"Mussels, then."')
    say(client, 'Mira, mussels?', 'story-after')
    assert 'Just now:' not in provider.requests[-2]['messages'][-1]['content']
    assert 'Just now:' not in provider.requests[-1]['messages'][-1]['content']
    assert story_cast.AFTER.split('{')[0] in provider.requests[-2]['messages'][-1]['content']
    # The plan's memory says it.
    clock.advance(timedelta(hours=5))
    reconcile(client)
    assert memory_of(client)['value'].endswith(f'. A moment from it: “{SPECIAL}”')


def test_the_narrator_reads_whose_friend_walked_in():
    moment = {**WALKED_IN, 'companion_id': 'c1'}
    assert story_moments.for_narrator(moment, [{'id': 'c1', 'name': 'Mira'}]).startswith("Mira's close friend Fatima")
    assert story_moments.for_narrator(moment, []) == WALKED_IN['text']
