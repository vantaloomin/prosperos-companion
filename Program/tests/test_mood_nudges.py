"""Nudges that fit them (Hit List #92, companion/moods.py `landing`): how hard the user's words land goes by the
companion's stress and warmth sliders, how close the two are and Their moods on deeply felt. It only ever moves inside
the Rough patches ladder, and teasing never stings whoever hears it (the 1.3.3 cases, replayed at every weight)."""
import json
from itertools import product

import pytest
from conftest import set_life
from test_moods import comfortable, key, mood_of, remember, set_mood

from companion import moods

SOFT, PLAIN, HARD = moods.SOFT, moods.PLAIN, moods.HARD
# (stress slider, closeness stage) that land soft, plain and hard on true to life, for someone who is not warm.
WEIGHTS = {SOFT: (0, 3), PLAIN: (1, 3), HARD: (2, 3)}
TEASING = ("You're such a dummy 😜", '*grins* oh shut up', "You're so annoying :P", "*laughs* you're so dumb",
           "You're so boring lol", 'haha shut up', "You're so useless.")


def sliders(client, companion_id, **levels):
    """Sets personality sliders as the user would (0 low, 1 middle, 2 high)."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        version, definition = connection.execute(
            'SELECT v.id, v.definition FROM companions c JOIN character_versions v ON v.id=c.active_version_id '
            'WHERE c.id=?', (companion_id,)).fetchone()
        definition = json.loads(definition)
        chosen = {name: {'level': level, 'source': 'you'} for name, level in levels.items()}
        definition['personality_sliders'] = {**(definition.get('personality_sliders') or {}), **chosen}
        connection.execute('UPDATE character_versions SET definition=? WHERE id=?', (json.dumps(definition), version))


def lands(client, companion_id, sting=False) -> int:
    database = client.app.state.database
    with database.connect() as connection:
        return moods.landing(connection, key(companion_id), database.clock.now(), sting)


def says(client, companion_id, text) -> tuple | None:
    """The companion hears `text` from the user; how they feel after."""
    database = client.app.state.database
    with database.connect(write=True) as connection:
        moods.from_user(connection, key(companion_id), text, database.clock.now())
    mood = mood_of(client, companion_id)
    return mood and (mood['feeling'], mood['intensity'])


@pytest.fixture
def billy(client, companion, connected):
    """Billy, who has a temper; middle of every slider, Comfortable with the user."""
    from test_groups import companion_named
    found = companion_named(client, 'Billy Hart', 'Hot-tempered and loyal.')
    sliders(client, found, stress=1, warmth=1)
    comfortable(client, found)
    return found


@pytest.fixture
def mira(client, companion):
    """Mira, who has no temper; middle of every slider, Comfortable with the user."""
    sliders(client, companion['id'], stress=1, warmth=1)
    comfortable(client, companion['id'])
    return companion['id']


def weigh(client, companion_id, weight):
    stress, stage = WEIGHTS[weight]
    sliders(client, companion_id, stress=stress)
    comfortable(client, companion_id, stage)


# How hard words land -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(('stress', 'stage', 'moods_realism', 'expected'), [
    (1, 3, 2, PLAIN),  # Middle of the road, comfortable, true to life: as it always was.
    (0, 3, 2, SOFT),   # Steady: takes less to heart.
    (2, 3, 2, HARD),   # Feels everything.
    (1, 1, 2, SOFT),   # Just met: words from someone they barely know weigh less.
    (1, 2, 2, SOFT),
    (1, 4, 2, HARD),   # Close: they weigh more.
    (1, 5, 2, HARD),
    (0, 5, 2, PLAIN),  # Steady and deeply close even out.
    (2, 1, 2, PLAIN),
    (1, 3, 3, HARD),   # Deeply felt adds one.
    (0, 3, 3, PLAIN),
    (0, 1, 3, SOFT),
    (2, 5, 3, HARD),   # Never more than hard.
    (2, 5, 1, PLAIN),  # Light is as before 1.6, whoever they are.
    (0, 1, 1, PLAIN),
])
def test_how_hard_words_land(client, mira, stress, stage, moods_realism, expected):
    sliders(client, mira, stress=stress)
    comfortable(client, mira, stage)
    set_life(client, moods_realism=moods_realism)
    assert lands(client, mira) == lands(client, mira, sting=True) == expected


def test_someone_warm_gives_a_jab_the_benefit_of_the_doubt(client, mira):
    sliders(client, mira, warmth=2)
    assert (lands(client, mira, sting=True), lands(client, mira)) == (SOFT, PLAIN)  # Only for words that sting.
    sliders(client, mira, warmth=0)
    assert lands(client, mira, sting=True) == PLAIN  # Being blunt makes no one thicker-skinned.


# Words that sting ----------------------------------------------------------------------------------------------------

def test_plain_is_the_ladder_as_it_was(client, billy, mira):
    assert says(client, billy, "You're so boring.") == ('annoyed', 1)
    assert says(client, billy, 'Whatever.') == ('angry', 1)
    assert says(client, billy, 'Shut up.') == ('angry', 2)
    assert says(client, mira, "You're so boring.") == ('annoyed', 1)
    assert says(client, mira, 'Whatever.') == ('hurt', 1)


def test_soft_never_gets_past_the_warning(client, billy, mira):
    for companion_id in (billy, mira):
        weigh(client, companion_id, SOFT)
        for text in ("You're so boring.", 'Whatever.', 'Shut up.', 'I hate you.'):
            assert says(client, companion_id, text) == ('annoyed', 1), text


def test_hard_is_the_same_ladder_and_it_fades_half_as_fast(client, billy, mira, clock):
    weigh(client, billy, HARD)
    assert says(client, billy, "You're so boring.") == ('annoyed', 1)  # Still a warning first.
    assert says(client, billy, 'Whatever.') == ('angry', 1)
    assert says(client, billy, 'Shut up.') == ('angry', 2)
    assert says(client, billy, 'Shut up.') == ('angry', 2)  # And never past the top.
    weigh(client, mira, HARD)
    says(client, mira, "You're so boring.")
    assert says(client, mira, 'Whatever.') == ('hurt', 1)
    assert says(client, mira, 'I hate you.') == ('hurt', 1)
    clock.advance(moods.FADE)
    assert mood_of(client, mira)['intensity'] == 1  # A plain sting would be gone by now.
    clock.advance(moods.FADE)
    assert mood_of(client, mira) is None


@pytest.mark.parametrize('weight', [PLAIN, HARD])
def test_the_warning_fades_in_three_hours_however_hard_words_land(client, billy, clock, weight):
    """So words build up no faster than they did in 1.3.3: a second sting four hours later is a first one again."""
    weigh(client, billy, weight)
    assert says(client, billy, "You're so boring.") == ('annoyed', 1)
    clock.advance(moods.FADE)
    assert mood_of(client, billy) is None
    clock.advance(moods.FADE / 3)
    assert says(client, billy, 'Whatever.') == ('annoyed', 1)


def test_a_plain_hurt_still_fades_in_three_hours(client, mira, clock):
    says(client, mira, "You're so boring.")
    assert says(client, mira, 'Whatever.') == ('hurt', 1)
    clock.advance(moods.FADE)
    assert mood_of(client, mira) is None


@pytest.mark.parametrize(('weight', 'rough'), product((SOFT, PLAIN, HARD), (0, 1, 2, 3)))
def test_the_rough_patches_cap_holds_at_every_weight(client, billy, mira, weight, rough):
    """However hard words land, they get no further than the Rough patches slider lets them."""
    set_life(client, rough_patches_realism=rough)
    furthest = {0: None, 1: ('annoyed', 1)}
    for companion_id, top in ((billy, ('angry', 2)), (mira, ('hurt', 1))):
        weigh(client, companion_id, weight)
        found = None
        for _ in range(6):
            found = says(client, companion_id, 'Shut up.')
        allowed = furthest.get(rough, top)
        if weight == SOFT and rough >= 2:
            allowed = ('annoyed', 1) if rough == 2 else (top[0], 1)
        assert found == allowed, (weight, rough, companion_id == billy)


# Teasing: the 1.3.3 cases, at every weight -----------------------------------------------------------------------------

@pytest.mark.parametrize('weight', [SOFT, PLAIN, HARD])
def test_teasing_and_shared_jokes_never_sting_whoever_hears_them(client, billy, mira, weight):
    for companion_id in (billy, mira):
        weigh(client, companion_id, weight)
        remember(client, companion_id, 'shared_experience', 'the goose', 'We laugh that they are a useless goose guard')
        for text in TEASING:
            assert says(client, companion_id, text) is None, text
        # A fact about the user that happens to hold the word is not a joke between them.
        remember(client, companion_id, 'user_fact', 'museums', 'You find museums boring')
        assert says(client, companion_id, "You're so boring.") == ('annoyed', 1)


@pytest.mark.parametrize('moods_realism', [2, 3])
def test_deeply_felt_and_deeply_close_still_take_a_joke(client, billy, moods_realism):
    """Vanta's tester, 2026-11-09: a shared joke on a second date. The closest, most deeply felt case there is."""
    sliders(client, billy, stress=2)
    comfortable(client, billy, 5)
    set_life(client, moods_realism=moods_realism)
    remember(client, billy, 'relationship', 'our joke', 'You call Billy a dumb jock and he calls you a nerd; it is a joke')
    for text in ("You're so dumb", 'ok dumb jock', "*laughs* you're so dumb", "you're such an idiot 😜"):
        assert says(client, billy, text) is None, text


# Care ------------------------------------------------------------------------------------------------------------------

def test_care_lifts_a_step_and_from_someone_close_two(client, mira):
    set_mood(client, mira, 'sad', 3, reason='a bad day')
    assert says(client, mira, "That sucks, I'm here for you.") == ('sad', 2)
    weigh(client, mira, HARD)
    set_mood(client, mira, 'sad', 3, reason='a bad day')
    assert says(client, mira, "That sucks, I'm here for you.") == ('sad', 1)
    assert says(client, mira, 'Big hugs.') == ('calm', 1)
    set_mood(client, mira, 'sad', 2, reason='a bad day')
    assert says(client, mira, 'Big hugs.') == ('calm', 1)


def test_care_never_lifts_less_than_it_did(client, mira):
    weigh(client, mira, SOFT)
    set_mood(client, mira, 'sad', 3, reason='a bad day')
    assert says(client, mira, "That sucks, I'm here for you.") == ('sad', 2)


def test_light_is_as_before(client, billy, clock):
    set_life(client, moods_realism=1)
    sliders(client, billy, stress=2)
    comfortable(client, billy, 5)
    assert says(client, billy, "You're so boring.") == ('annoyed', 1)
    clock.advance(moods.FADE)
    assert mood_of(client, billy) is None
