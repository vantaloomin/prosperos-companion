import asyncio
import json
import os
import random
import zlib
from datetime import UTC, datetime, time
from pathlib import Path

import pytest
import quick_worlds
from fastapi.testclient import TestClient

from companion.clock import FixedClock
from companion.identity import CLIENT_HEADER
from companion.life import composer
from companion.main import create_app
from companion.memory.context import NOTE_CLOSE, NOTE_OPEN
from companion.providers.chat import Chunk
from companion.providers.vault import MemoryVault

START = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)


class FakeProvider:
    """Records each request and replies with scripted chunks."""

    def __init__(self):
        self.requests = []
        self.replies = []
        self.before_finish = None
        self.error = None
        self.respond = None
        self.delay = 0

    async def stream(self, config, key, system, messages):
        # `prompt` is what the reply is told besides the conversation: the system prompt and this reply's notes.
        latest = messages[-1]['content'] if messages and isinstance(messages[-1]['content'], str) else ''
        notes = latest.split(NOTE_CLOSE)[0] if NOTE_OPEN in latest else ''
        self.requests.append({'config': config, 'key': key, 'system': system, 'messages': messages,
                              'prompt': f'{system}\n\n{notes}'})
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        if self.respond:
            chunks = self.respond(system, messages)
        else:
            chunks = self.replies.pop(0) if self.replies else [Chunk('Hello again.'), Chunk('', 'stop')]
        for chunk in chunks:
            yield chunk
        if self.before_finish:
            self.before_finish()


@pytest.fixture(autouse=True, scope='session')
def quick_new_worlds(tmp_path_factory):
    """New worlds are copied from a ready one, and saves do not wait for the disk (tests/quick_worlds.py)."""
    quick_worlds.install(tmp_path_factory.mktemp('template'))


@pytest.fixture(autouse=True, scope='session')
def no_keys_from_this_machine():
    """The app falls back to API keys in the environment; a tester's own must not change a result or be used."""
    with pytest.MonkeyPatch.context() as patch:
        for name in [name for name in os.environ if name.upper().endswith('_API_KEY')]:
            patch.delenv(name)
        yield


@pytest.fixture(autouse=True)
def same_world_every_run(request, monkeypatch):
    """What the app draws by chance is seeded by ids, so a test gets the same ids every run (tests/quick_worlds.py)."""
    monkeypatch.setattr('companion.database.uuid4', quick_worlds.ids(request.node.nodeid))
    random.seed(f'{quick_worlds.SEED}{request.node.nodeid}')


@pytest.fixture(autouse=True)
def no_pc_timezone(monkeypatch):
    """Tests run in UTC whatever the machine's zone is; test_local_zone sets one where it needs it."""
    monkeypatch.setattr('companion.local_zone.detect', lambda: None)


@pytest.fixture(autouse=True)
def app_clock_back_in_the_present():
    """The app-wide clock (companion/clock.CURRENT) follows the last world opened; a test that opened a world in a
    past year (Back when) must not leave the next test reading that year (townsfolk are younger there)."""
    from companion import clock
    found = clock.CURRENT[0]
    yield
    clock.CURRENT[0] = found


@pytest.fixture(autouse=True)
def no_town_from_another_test():
    """Residents are kept while their town stays as it is (companion/world/remembered.py), and a test that patches
    how they are drawn changes nothing the app can see."""
    from companion.world import remembered
    remembered.forget()
    yield
    remembered.forget()


@pytest.fixture(autouse=True)
def no_graphics_card(monkeypatch):
    """Tests never ask the test machine for its graphics cards (nvidia-smi, PowerShell); tests/test_hardware.py and
    tests/test_image_fit.py hand in the cards they need."""
    monkeypatch.setattr('companion.hardware.find_gpus', lambda memory: ([], 'No graphics card in tests.'))


@pytest.fixture(autouse=True)
def no_hold_after_replies(monkeypatch):
    """Background work would wait for the user to pause after each reply; tests/test_scheduling.py checks that."""
    monkeypatch.setattr('companion.providers.scheduling.HOLD_AFTER_REPLY', 0)


@pytest.fixture(autouse=True)
def renters(monkeypatch):
    """Companions rent unless their words say they own (companion/life/owning.py): the odds of owning by age would
    turn some tests' renters into owners. tests/test_owning.py puts the odds back where it needs them."""
    monkeypatch.setattr('companion.life.owning.OWNS', (0.0,) * 6)


@pytest.fixture(autouse=True)
def no_storylines(monkeypatch):
    """Storylines start on seeded days (companion/life/storylines.py) and would add context lines and first
    messages to unrelated tests; tests/test_storylines.py turns them back on."""
    monkeypatch.setattr('companion.life.storylines.START', (0, 0, 0, 0))
    # Likewise the ones the user is part of (companion/life/shared_storylines.py), which a quiet-spell floor starts
    # for sure; tests/test_shared_storylines.py turns them on.
    monkeypatch.setattr('companion.life.shared_storylines.ACTIVE', False)
    # And the background mood (companion/life/background_mood.py), which reads a week's weather, work and money off
    # their life; tests/test_deeper_moods.py turns it on.
    monkeypatch.setattr('companion.life.background_mood.ACTIVE', False)
    # And the quieter shades of a day (companion/life/shades.py): nervous before a review, wistful on an
    # anniversary, lonely after quiet days; tests/test_mood_shades.py turns them on.
    monkeypatch.setattr('companion.life.shades.ACTIVE', False)
    # Likewise a birthday seeded by the companion's id (companion/life/occasions.py).
    monkeypatch.setattr('companion.life.occasions.SEEDED', False)
    # And replies held while the companion is busy (companion/life/pacing.py), on by default in the app.
    monkeypatch.setattr('companion.life.pacing.ACTIVE', False)
    # A storyline beat waits for its own seeded time of day; tests see it from midnight, and
    # tests/test_storylines.py checks the times themselves.
    monkeypatch.setattr('companion.life.storylines.BEAT_HOURS', (time(0, 0), time(0, 0)))
    # And the little while before a free companion reads a text (companion/life/reading.py).
    monkeypatch.setattr('companion.life.reading.ACTIVE', False)
    # Likewise group replies shown at a person's pace (companion/groups.py).
    monkeypatch.setattr('companion.groups.PACED', False)
    # And days going off plan (companion/life/disruptions.py), which would move seeded schedules by chance.
    monkeypatch.setattr('companion.life.disruptions.ACTIVE', False)
    # And friends' gatherings and run-ins (companion/life/network.py), which add people met by chance.
    monkeypatch.setattr('companion.life.network.ACTIVE', False)
    # And townsfolk met around the city (companion/life/encounters.py), likewise by chance.
    monkeypatch.setattr('companion.life.encounters.ACTIVE', False)
    # And check-ins at breaks in the companion's day (companion/life/openers.py), a seeded chance.
    monkeypatch.setattr('companion.life.openers.CHECK_INS', False)
    # And new clothes woven into the companion's day (companion/life/wardrobe.py), on seeded days.
    monkeypatch.setattr('companion.life.wardrobe.WEAVE', False)
    # And haircuts, nails and bold looks changes woven into the companion's day (companion/life/grooming.py).
    monkeypatch.setattr('companion.life.grooming.WEAVE', False)
    # And dinners and grocery runs woven into the day, and dinner invitations (companion/life/kitchen.py).
    monkeypatch.setattr('companion.life.kitchen.WEAVE', False)
    monkeypatch.setattr('companion.life.kitchen.INVITES', False)
    # And books, shows and songs woven into the day, and recommendations to the user (companion/life/media.py).
    monkeypatch.setattr('companion.life.media.WEAVE', False)
    monkeypatch.setattr('companion.life.media.RECOMMENDS', False)
    # And pastimes' practice sessions, milestone news and invitations (companion/life/hobbies.py).
    monkeypatch.setattr('companion.life.hobbies.WEAVE', False)
    monkeypatch.setattr('companion.life.hobbies.NEWS', False)
    monkeypatch.setattr('companion.life.hobbies.INVITES', False)
    # Getting together (companion/life/together.py): no knocks or suggestions to meet up in unrelated tests.
    monkeypatch.setattr('companion.life.together.FIRST_TEXTS', False)
    # Nor calls ringing, or texts after a missed one (companion/life/calls.py).
    monkeypatch.setattr('companion.life.calls.FIRST_TEXTS', False)
    # Nor news of a weekend visit planned across the distance (companion/life/long_distance.py).
    monkeypatch.setattr('companion.life.long_distance.FIRST_TEXTS', False)
    # Nor rough patches opening from what the user says or misses (companion/life/rough_patches.py).
    monkeypatch.setattr('companion.life.rough_patches.ACTIVE', False)
    # Nor warnings, breaks and breakups growing out of them (companion/life/breakups.py).
    monkeypatch.setattr('companion.life.breakups.ACTIVE', False)
    # Nor a next step or a confession brought up in a first text (companion/life/steps.py).
    monkeypatch.setattr('companion.life.steps.FIRST_TEXTS', False)
    # Nor news from their own love life, or a friend who saw someone out with another (companion/life/love_life.py).
    monkeypatch.setattr('companion.life.love_life.FIRST_TEXTS', False)
    # Nor an invitation to meet their people (companion/life/their_people.py).
    monkeypatch.setattr('companion.life.their_people.FIRST_TEXTS', False)
    # Nor an invitation to the evening they plan to propose (companion/life/wedding.py).
    monkeypatch.setattr('companion.life.wedding.FIRST_TEXTS', False)
    # Nor a text from the one you live with about another of your partners moving in (companion/life/moving_in.py).
    monkeypatch.setattr('companion.life.moving_in.FIRST_TEXTS', False)
    # Nor the news of a baby on the way or a child coming home (companion/life/expecting.py).
    monkeypatch.setattr('companion.life.expecting.FIRST_TEXTS', False)
    # And the Life deck's small moments (companion/life/deck.py), drawn on seeded days.
    monkeypatch.setattr('companion.life.deck.ACTIVE', False)
    # And the moments the world drops into time together in person (companion/life/out_moments.py), by seeded rolls.
    monkeypatch.setattr('companion.life.out_moments.ACTIVE', False)
    # And how the user's tries in the Story go (companion/story_attempts.py), by the line's own dice.
    monkeypatch.setattr('companion.story_attempts.ACTIVE', False)
    # And dreams (companion/life/dreams.py), on seeded nights.
    monkeypatch.setattr('companion.life.dreams.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_turnover(monkeypatch):
    """Townsfolk moving away and newcomers (companion/world/turnover.py) would change who unrelated tests meet as
    their clocks move on; tests/test_turnover.py turns it on."""
    monkeypatch.setattr('companion.world.turnover.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_grandparents(monkeypatch):
    """A companion under 40 has a grandparent on top of their circle's size (companion/life/circle.py), which would
    change unrelated tests' circles; tests/test_social_circle.py turns it on."""
    monkeypatch.setattr('companion.life.circle.ELDERS', False)


@pytest.fixture(autouse=True)
def no_new_babies(monkeypatch):
    """Pregnancies, updates and babysitting in the circle (companion/life/families.py) are seeded dice that would add
    storylines to unrelated tests; tests/test_families.py turns them on."""
    monkeypatch.setattr('companion.life.families.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_kids(monkeypatch):
    """Companions who already have kids (companion/life/kids.py): the engine may give a new companion kids and a
    co-parent, which would add people to unrelated tests' circles; tests/test_kids.py turns it on."""
    monkeypatch.setattr('companion.life.kids.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_family_plan(monkeypatch):
    """A new companion's own family (companion/life/family_tree.py) changes who is in every circle; unrelated tests
    keep the circle as the generator makes it, and tests/test_family_tree.py turns it on."""
    monkeypatch.setattr('companion.life.family_tree.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_big_days(monkeypatch):
    """Big days in the circle (companion/life/big_days.py) would plan weddings and parties, and their invitations,
    as unrelated tests' clocks move on; tests/test_big_days.py turns them on."""
    monkeypatch.setattr('companion.life.big_days.ACTIVE', False)
    monkeypatch.setattr('companion.life.big_days.FIRST_TEXTS', False)


@pytest.fixture(autouse=True)
def no_politics(monkeypatch):
    """Local politics (companion/life/politics.py) would add a section to unrelated tests' prompts and items to their
    papers; tests/test_politics.py turns it on."""
    monkeypatch.setattr('companion.life.politics.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_trips(monkeypatch):
    """Weekends away (companion/life/trips.py) are seeded dice; their own tests turn them on."""
    from companion.life import trips
    monkeypatch.setattr(trips, 'ACTIVE', False)


@pytest.fixture(autouse=True)
def no_onward(monkeypatch):
    """Meetups moving on to a second place (companion/life/onward.py) are seeded dice; their own tests turn them on."""
    from companion.life import onward
    monkeypatch.setattr(onward, 'ACTIVE', False)


@pytest.fixture(autouse=True)
def no_work_life(monkeypatch):
    """Work weeks, late nights and vacation days (companion/life/work.py) would change unrelated tests' days;
    tests/test_work_life.py turns them on."""
    monkeypatch.setattr('companion.life.work.ACTIVE', False)
    # And shifts and gigs (companion/life/shifts.py); tests/test_shifts.py turns them on.
    monkeypatch.setattr('companion.life.shifts.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_aims(monkeypatch):
    """What they're working toward (companion/life/aims.py) would tilt unrelated tests' chapters, reviews, pastimes
    and savings; tests/test_aims.py turns it on."""
    monkeypatch.setattr('companion.life.aims.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_life_admin(monkeypatch):
    """Seeded appointments, errands and surprises (companion/life/admin.py) would take slots in unrelated tests'
    days; tests/test_life_admin.py turns them on."""
    monkeypatch.setattr('companion.life.admin.ACTIVE', False)


@pytest.fixture(autouse=True)
def no_unasked_pictures(monkeypatch):
    """Unasked chat pictures are a seeded chance; test_chat_photos turns them on where it needs them."""
    monkeypatch.setattr('companion.images.photos.UNASKED', False)
    # Classic meme formats and reaction GIFs come from the network; tests never reach it (test_memes.py fakes it).
    monkeypatch.setattr('companion.images.meme_pictures.FETCH', False)
    monkeypatch.setattr('companion.images.gifs.FETCH', False)


@pytest.fixture(autouse=True)
def no_character_sheets(monkeypatch):
    """A Codex picture is made after a character sheet; test_character_sheet turns it on, since the extra
    call would change the request counts of unrelated tests."""
    monkeypatch.setattr('companion.images.sheet.ENABLED', False)


def slow_tests():
    """The tests listed in tests/slow_tests.txt, as (file name, test name)."""
    lines = (Path(__file__).parent / 'slow_tests.txt').read_text(encoding='utf-8').splitlines()
    return {tuple(line.strip().split('::')) for line in lines if line.strip() and not line.startswith('#')}


def pytest_configure(config):
    config.addinivalue_line('markers', 'slow: one of the slowest tests (tests/slow_tests.txt); an ordinary pull '
                                       'request leaves these out')


def pytest_collection_modifyitems(config, items):
    """Marks the tests in tests/slow_tests.txt as slow. Then COMPANION_TEST_SHARD=2/3 runs the second third of the
    tests, so CI can spread one suite over several jobs (.github/workflows/ci.yml). The slow tests are dealt out
    one by one, so no part gets most of them; the rest are picked by test name."""
    slow = slow_tests()
    heavy = []
    for item in items:
        if (Path(str(item.fspath)).name, item.originalname) in slow:
            item.add_marker(pytest.mark.slow)
            heavy.append(item.nodeid)
    shard = os.environ.get('COMPANION_TEST_SHARD')
    if not shard:
        return
    index, count = (int(part) for part in shard.split('/'))
    part = {nodeid: place % count for place, nodeid in enumerate(sorted(heavy))}
    kept, dropped = [], []
    for item in items:
        mine = part.get(item.nodeid, zlib.crc32(item.nodeid.encode()) % count) == index - 1
        (kept if mine else dropped).append(item)
    config.hook.pytest_deselected(items=dropped)
    items[:] = kept


@pytest.fixture
def clock():
    return FixedClock(START)


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
def app(tmp_path, clock, provider):
    return create_app(tmp_path / 'workspace' / 'companion.sqlite3', clock=clock, vault=MemoryVault(),
                      provider=provider, life_tasks=False)


@pytest.fixture
def client(app):
    with TestClient(app, headers={CLIENT_HEADER: 'workspace'}) as test_client:
        yield test_client


@pytest.fixture
def companion(client):
    response = client.post('/api/companion', json={'name': 'Mira', 'personality': 'Warm and curious',
                                                     'timezone': 'Europe/Lisbon'})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def connected(client, companion):
    response = client.put('/api/connection', json={'base_url': 'http://127.0.0.1:1234/v1', 'model': 'local-model',
                                                   'api_key': 'secret-key'})
    assert response.status_code == 200, response.text
    return response.json()


def send(client, text, client_id):
    response = client.post('/api/conversation/messages', json={'text': text, 'client_id': client_id})
    assert response.status_code == 200, response.text
    return response.json()


def life_reply(system, messages):
    if 'Rephrase one ordinary moment' not in system:
        return [Chunk('Hello again.'), Chunk('', 'stop')]
    facts = json.loads(messages[-1]['content'])
    payload = {'summary': f"Phrased: {facts['summary']}", 'post': 'Lovely light today.'}
    return [Chunk(json.dumps(payload)), Chunk('', 'stop')]


@pytest.fixture
def life(provider, connected, monkeypatch):
    """A connected model that phrases events, with no randomly quiet slots or plans, so counts are exact."""
    monkeypatch.setattr(composer, 'QUIET_SHARE', 0)
    monkeypatch.setattr(composer, 'PLAN_SHARE', 0)
    monkeypatch.setattr(composer, 'THREAD_SHARE', 0)
    provider.respond = life_reply
    return provider


def reconcile(client):
    response = client.post('/api/life/reconcile', json={'mode': 'return'})
    assert response.status_code == 200, response.text
    return response.json()


def show(client, **values):
    """Turn on Hidden values (show_moods, show_news); they are off by default."""
    response = client.put('/api/settings', json=values)
    assert response.status_code == 200, response.text
    return response.json()


def set_life(client, **values):
    response = client.put('/api/life/settings', json=values)
    assert response.status_code == 200, response.text
    return response.json()


def intimate(client):
    """Makes the next reply read intimate (companion/memory/sides.py), through the chat's author's note: with the
    adult side on it then carries the adult side and no child."""
    companion = client.get('/api/companion').json()['companion']
    response = client.put(f"/api/authors-notes/companion:{companion['id']}",
                          json={'text': 'Slow, sensual, the two of you alone in the bedroom.'})
    assert response.status_code == 200, response.text
