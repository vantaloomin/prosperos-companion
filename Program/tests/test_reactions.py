"""How a companion takes what the user did: only four sure things, and only through traits the user built in."""
from datetime import timedelta

import pytest
from conftest import reconcile, send, set_life, show
from test_groups import companion_named, ok, say, start
from test_secrets import declare

from companion import consequences
from companion.characters import by_id, insert_version
from companion.database import identifier
from companion.life import reactions
from companion.models import CharacterDefinition
from companion.providers.chat import Chunk


@pytest.fixture(autouse=True)
def shown(client):
    """How they took it shows on Today only with Hidden values > Show how they're feeling on."""
    show(client, show_moods=True)


def likeliest(monkeypatch):
    monkeypatch.setattr(consequences, 'roll', lambda _seed, found: max(found, key=lambda item: item['odds'])['option'])


def stinging(monkeypatch):
    """The dice land on the sting whenever it is possible at all."""
    monkeypatch.setattr(consequences, 'roll', lambda _seed, found: found[-1]['option'] if found[-1]['odds'] else 0)


def with_traits(client, companion_id, *traits):
    """The companion's definition again, with these emotional traits ({name: intensity})."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        found = by_id(connection, companion_id)
        definition = {**found['version']['definition'],
                      'emotional_traits': [{'name': name, 'intensity': level} for name, level in traits]}
        version_id = insert_version(connection, companion_id, found['version']['number'] + 1,
                                    CharacterDefinition(**definition), '', database.now())
        connection.execute('UPDATE companions SET active_version_id=? WHERE id=?', (version_id, companion_id))


def test_only_a_trait_that_speaks_to_it_can_make_it_sting():
    plain = {'name': 'Mira'}
    assert reactions.minds(plain, 'user:forgot_occasion') == (0, '')
    loyal = {'name': 'Mira', 'emotional_traits': [{'name': 'Fiercely loyal', 'intensity': 'strong'},
                                                   {'name': 'Jealousy', 'intensity': 'mild'}]}
    assert reactions.minds(loyal, 'user:told_secret') == (3, 'Fiercely loyal')
    assert reactions.minds(loyal, 'user:missed_plan') == (0, '')
    companion = {'version': {'definition': plain}}
    calm = reactions.what_if(companion, 'user:told_secret', {'a': 'Sally'})
    assert [item['odds'] for item in calm] == [1, 0]
    assert calm[1]['reasons'] == ["nothing in Mira's character says this would bother them"]
    hurt = reactions.what_if({'version': {'definition': loyal}}, 'user:told_secret', {'a': 'Sally'})
    assert hurt[1]['odds'] == 0.6 and hurt[1]['label'] == 'Mira is hurt the secret got out'
    assert 'Mira\'s character includes "Fiercely loyal"' in hurt[1]['reasons']


@pytest.fixture
def birthday_today(client, clock):
    today = clock.now().date()
    response = client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC',
                                                     'birthday': today.strftime('%m-%d')})
    assert response.status_code == 200, response.text
    return response.json()


def test_chatting_on_a_birthday_without_mentioning_it_can_sting(client, birthday_today, clock, provider, monkeypatch):
    with_traits(client, birthday_today['id'], ('Sentimental about birthdays', 'strong'))
    stinging(monkeypatch)
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    send(client, 'How was work?', 'client-reaction-01')
    clock.advance(timedelta(days=1))
    reconcile(client)
    listed = client.get('/api/life/reactions').json()
    assert len(listed) == 1 and listed[0]['choice'] == 'user:forgot_occasion' and listed[0]['picked'] == 1
    assert listed[0]['marks'][0]['kind'] == 'mood'
    # Today says "you" and whose birthday it was (E2E v0.13); the companion is still told it as theirs.
    assert listed[0]['label'] == 'How Mira takes you not mentioning their birthday'
    assert listed[0]['marks'][0]['note'] == "Mira is hurt you didn't mention their birthday"
    prompt = client.get('/api/context/preview').json()['prompt']
    assert "You're a little hurt that the user chatted with you on your birthday without mentioning it." in prompt

    reconcile(client)
    assert len(client.get('/api/life/reactions').json()) == 1
    changed = ok(client.post(f"/api/life/consequences/{listed[0]['id']}/change", json={'option': 0}))
    assert changed['picked_by'] == 'user' and changed['marks'] == []
    assert 'a little hurt' not in client.get('/api/context/preview').json()['prompt']


def test_mentioning_it_or_not_minding_leaves_nothing(client, birthday_today, clock, provider, monkeypatch):
    stinging(monkeypatch)
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    send(client, 'How was work?', 'client-reaction-02')
    clock.advance(timedelta(days=1))
    reconcile(client)
    listed = client.get('/api/life/reactions').json()
    # No trait says Mira minds: she lets it go, whatever the dice.
    assert [item['picked'] for item in listed] == [0] and listed[0]['marks'] == []


def agreed_for(client, companion, day):
    """A movie night the two of them agreed on for that day."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        now = database.now()
        connection.execute(
            "INSERT INTO memories (id, companion_id, timeline_id, layer, subject, value, reality, authority, status, "
            "plan_status, stated_at, applies_from, created_at, updated_at) VALUES (?, ?, ?, 'plan', 'movie night', "
            "'movie night together', 'real', 'confirmed', 'active', 'agreed', ?, ?, ?, ?)",
            (identifier(), companion['id'], companion['active_timeline_id'], now, day.isoformat(), now, now))


def test_an_agreed_plan_passing_without_a_word(client, companion, clock, monkeypatch):
    with_traits(client, companion['id'], ('Feels let down easily', 'moderate'))
    stinging(monkeypatch)
    agreed_for(client, companion, (clock.now() - timedelta(days=1)).date())
    client.app.state.life.spread_news()  # Its day passed, so it closed on its own: it still counts as missed.
    reconcile(client)
    listed = client.get('/api/life/reactions').json()
    assert [item['choice'] for item in listed] == ['user:missed_plan']
    # By its name, not its words, which can say "tomorrow" (E2E v0.13).
    assert listed[0]['marks'][0]['note'] == 'Mira is let down the plan (movie night) passed without a word'


def test_telling_someone_a_secret_in_a_group(client, companion, connected, provider, monkeypatch):
    from test_groups import by_speaker
    provider.respond = by_speaker
    cast = {'Mira': companion['id'], 'Billy': companion_named(client, 'Billy Hart'),
            'Sally': companion_named(client, 'Sally Moss')}
    with_traits(client, cast['Billy'], ('Values his privacy', 'strong'))
    likeliest(monkeypatch)
    declare(client, cast)
    group = start(client, [cast['Billy'], cast['Sally']])
    say(client, group['id'], 'Sally, I have to tell you: Billy and Ottoline are seeing each other.', 'group-0001')
    with client.app.state.database.connect() as connection:
        billy = by_id(connection, cast['Billy'])
        found = consequences.recent(connection, billy['active_timeline_id'], 'user:', '2000-01-01')
    assert [(item['choice'], item['picked']) for item in found] == [('user:told_secret', 1)]
    assert found[0]['label'] == 'How Billy takes you telling Sally a secret'


def test_out_of_character_what_if_gets_the_odds(client, provider, clock, monkeypatch):
    from test_storylines import WORKDAY

    from companion.life import body, storylines
    monkeypatch.setattr(body, 'state_on', lambda *_args: None)
    ok(client.post('/api/companion', json={'name': 'Mira', 'timezone': 'UTC', 'schedule': WORKDAY,
                                           'location': 'Fells Point, Baltimore'}))
    monkeypatch.setattr(storylines, 'START', (1, 1, 1, 1))
    monkeypatch.setattr(storylines, 'STORIES', (storylines.find_story('promotion_chance'),))
    client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                        'api_key': 'secret-key'})
    reconcile(client)
    send(client, 'OOC: what happens with the promotion?', 'client-reaction-ooc')
    prompt = '\n'.join(str(item) for item in provider.requests[-1].values())
    assert 'answer honestly from these odds' in prompt
    assert 'Whether Mira gets the promotion' in prompt and 'Mira got the promotion (about 50%)' in prompt
    send(client, 'How was work?', 'client-reaction-in')
    assert 'answer honestly from these odds' not in '\n'.join(str(item) for item in provider.requests[-1].values())


def test_showing_a_newcomer_everything_said_before(client, companion, connected, provider, monkeypatch):
    from test_groups import by_speaker
    provider.respond = by_speaker
    billy, sally = companion_named(client, 'Billy Hart'), companion_named(client, 'Sally Moss')
    with_traits(client, billy, ('Guarded', 'strong'))
    likeliest(monkeypatch)
    group = start(client, [billy, companion['id']], name='Book club')
    say(client, group['id'], 'Billy, how was your week?', 'group-0001')
    ok(client.post(f"/api/groups/{group['id']}/members", json={'companion_id': sally, 'history': 'everything'}))
    with client.app.state.database.connect() as connection:
        found = consequences.recent(connection, by_id(connection, billy)['active_timeline_id'], 'user:', '2000-01-01')
    assert [(item['choice'], item['picked']) for item in found] == [('user:showed_everything', 1)]
    assert found[0]['marks'][0]['note'] == 'Billy feels exposed that Sally can read everything said in Book club'


def test_an_outcome_recorded_before_the_shown_names_still_changes():
    """Outcomes kept before v0.13's "you" wording have no `occasion_shown`: their marks use the plain name."""
    names = consequences.Names({'name': 'Mira', 'occasion': 'your birthday'})
    assert "{name} is hurt you didn't mention {occasion_shown}".format_map(names) == \
        "Mira is hurt you didn't mention your birthday"
    with pytest.raises(KeyError):
        '{missing}'.format_map(names)
    assert reactions.occasion_shown('three months since you two first talked') == \
        'that it had been three months since you two first talked'


# A first-talk milestone that came up between them (tester, v1.5.3: "Sett mentioned it first and we spoke about it") ---

A_MONTH = ['Whether a rough patch starts with Mira over you not mentioning that it had been a month since you two '
           'first talked', 'How Mira takes you not mentioning that it had been a month since you two first talked']


@pytest.fixture
def a_month_on(client, connected, clock, monkeypatch):
    """Mira and the user first talked a month ago today; an occasion that goes unmentioned can open a rough patch."""
    monkeypatch.setattr('companion.life.rough_patches.ACTIVE', True)
    send(client, 'Hi there', 'client-month-00')
    clock.advance(timedelta(days=31))  # 5 October to 5 November.


def next_day(client, clock):
    clock.advance(timedelta(days=1))
    reconcile(client)
    with client.app.state.database.connect() as connection:
        patches = connection.execute('SELECT COUNT(*) FROM rough_patches').fetchone()[0]
    return [item['label'] for item in client.get('/api/life/reactions').json()], patches


def test_answering_their_first_text_about_a_month_of_talking_is_not_forgetting_it(client, a_month_on, clock, monkeypatch):
    from test_openers import check
    stinging(monkeypatch)
    with_traits(client, client.get('/api/companion').json()['companion']['id'], ('Sentimental', 'strong'))
    sent = check(client)
    assert sent['kind'] == 'occasion' and 'a month since we started talking' in sent['message']['text']
    send(client, 'Aw, already? Time flies.', 'client-month-01')
    assert next_day(client, clock) == ([], 0)


def test_saying_how_long_it_has_been_mentions_it(client, a_month_on, clock, monkeypatch):
    stinging(monkeypatch)
    set_life(client, texts_first=False)
    send(client, 'How was work?', 'client-month-01')
    send(client, 'Happy one month to us, by the way!', 'client-month-02')
    assert next_day(client, clock) == ([], 0)


def test_them_saying_it_in_a_reply_counts_once_the_user_writes_back(client, a_month_on, clock, provider, monkeypatch):
    stinging(monkeypatch)
    set_life(client, texts_first=False)
    provider.replies = [[Chunk("Good! Hey, it's been a month since we started talking."), Chunk('', 'stop')]]
    send(client, 'How was work?', 'client-month-01')
    send(client, 'Ha, so it has.', 'client-month-02')
    assert next_day(client, clock) == ([], 0)


def test_a_month_of_talking_that_never_came_up_still_rolls(client, a_month_on, clock, monkeypatch):
    stinging(monkeypatch)
    set_life(client, texts_first=False)
    send(client, 'How was work?', 'client-month-01')
    send(client, 'See you next week then.', 'client-month-02')
    assert next_day(client, clock) == (A_MONTH, 1)


def test_words_for_the_day():
    month, birthday = reactions.mentions('a month since you two first talked'), reactions.mentions('your birthday')
    for text in ('one month already', 'Three months!', 'our monthiversary', 'since we first met', 'happy anniversary'):
        assert month.search(text), text
    assert reactions.mentions('100 days since you two first talked').search('a hundred days of this')
    assert reactions.mentions('2 years since you two first talked').search('two years, can you believe it')
    assert not month.search('How was work this morning?') and not birthday.search('one month already')
    assert birthday.search('Happy bday!')
    said = [{'role': 'companion', 'text': 'Guess what today is.', 'opener': 'occasion:anniversary:2026-11-05'},
            {'role': 'user', 'text': 'What?', 'opener': None}]
    assert reactions.came_up(said, month, 'occasion:anniversary:2026-11-05')
    # Their first text about something else that day, or theirs with no answer, is not the day coming up.
    assert not reactions.came_up(said, month, 'occasion:own_birthday:2026-11-05')
    assert not reactions.came_up(said[:1], month, 'occasion:anniversary:2026-11-05')
    assert not reactions.came_up(said[::-1], month, 'occasion:anniversary:2026-11-05')


def test_talking_about_it_face_to_face_in_the_story_counts(client, clock, provider, monkeypatch):
    from test_drop_by import SHIFTS
    from test_story import say
    from test_story_cast import at_work, script
    from test_together import mira
    mira(client, monkeypatch, schedule=SHIFTS)
    reconcile(client)
    monkeypatch.setattr('companion.life.rough_patches.ACTIVE', True)
    stinging(monkeypatch)
    send(client, 'Hi there', 'client-month-00')
    clock.advance(timedelta(days=31))
    reconcile(client)
    set_life(client, texts_first=False)
    send(client, 'On my way over.', 'client-month-01')
    at_work(client)
    script(provider, 'The bar hums quietly.', 'Mira grins. "A whole month. Who knew."')
    say(client, 'I lean on the bar. "Mira, a month of us talking, as of today."', 'story-0001')
    assert next_day(client, clock) == ([], 0)


def test_an_outcome_rolled_before_the_day_counted_as_talked_about_is_taken_back(client, a_month_on, clock, monkeypatch):
    """What v1.5.3 and earlier left on Today, and the rough patch it could open, go on the next daily pass."""
    stinging(monkeypatch)
    with_traits(client, client.get('/api/companion').json()['companion']['id'], ('Sentimental', 'strong'))
    set_life(client, texts_first=False)
    send(client, 'Happy one month to us!', 'client-month-01')
    read_now = reactions.talked_about
    monkeypatch.setattr(reactions, 'talked_about', lambda *_args: False)  # As it was read then.
    assert next_day(client, clock) == (A_MONTH, 1)
    assert 'a little hurt' in client.get('/api/context/preview').json()['prompt']
    monkeypatch.setattr(reactions, 'talked_about', read_now)
    assert next_day(client, clock) == ([], 0)
    with client.app.state.database.connect() as connection:
        assert connection.execute('SELECT COUNT(*) FROM marks').fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM consequences WHERE choice LIKE 'user:%'").fetchone()[0] == 0
    assert 'a little hurt' not in client.get('/api/context/preview').json()['prompt']


def test_one_the_user_had_a_hand_in_stays_as_it_went(client, a_month_on, clock, monkeypatch):
    stinging(monkeypatch)
    set_life(client, texts_first=False)
    send(client, 'Happy one month to us!', 'client-month-01')
    read_now = reactions.talked_about
    monkeypatch.setattr(reactions, 'talked_about', lambda *_args: False)
    assert next_day(client, clock) == (A_MONTH, 1)
    listed = client.get('/api/life/reactions').json()
    took = next(item for item in listed if item['choice'] == 'user:forgot_occasion')
    ok(client.post(f"/api/life/consequences/{took['id']}/change", json={'option': 1}))  # "Make it go this way".
    monkeypatch.setattr(reactions, 'talked_about', read_now)
    assert next_day(client, clock) == (A_MONTH, 1)
