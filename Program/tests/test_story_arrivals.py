"""A companion the user writes into the Story is really in the scene (companion/story_arrivals.py)."""
from datetime import timedelta

import pytest
from conftest import reconcile, send
from test_coming_over import LATE_SHIFT
from test_joining import go_out
from test_story import ok, say
from test_story_plans import script
from test_together import mira, notes, where

from companion import story, story_arrivals

MINE = {'names': ['Luna'], 'pronoun': 'she', 'third': False, 'starred': False}
THIRD = {**MINE, 'third': True}


@pytest.fixture
def out(client, monkeypatch, clock):
    """Monday 18:00: Mira is at the pits until 22:00, and the user's story is at a park."""
    mira(client, monkeypatch, schedule=LATE_SHIFT)
    clock.advance(timedelta(hours=6))
    return go_out(client)


@pytest.fixture
def reads(client, out, clock):
    """Whether a line brings Mira in."""
    with client.app.state.database.connect() as connection:
        view = story.scene(connection, clock.now())
        found = story_arrivals.absent(connection, view, clock.now())
    assert [item['name'] for item in found] == ['Mira']
    he = [{**found[0], 'pronouns': 'he/him'}]
    return lambda text, user=MINE, mine=True: bool(story_arrivals.brought(text, he, view, user, mine))


def test_what_brings_someone_in(reads, out):
    assert [text for text in ('Mira shows up.', 'Mira finally walks in and shakes off the rain.', 'I look up as Mira comes over.',
                 'Mira arrives, out of breath.', 'When Mira arrives, I wave.', 'Mira sits down next to me.',
                 'I text Mira. He comes over ten minutes later.', 'In walks Mira.', 'Here comes Mira, late as ever.',
                 'I hug Mira tight.', 'I sit down next to Mira.', 'I see Mira walking up the path.', "I take Mira's hand.",
                 'Mira and I sit by the water.', 'Mira is here, waiting for me.', 'Mira comes up behind me and says "boo"',
                 f"Mira walks into {out['name']}.", 'Mira, still in his work clothes, joins me.', 'Mira walked in.') if not reads(text)] == []
    assert [text for text in ('Luna waves. Mira runs up to her.', '*Mira sits down beside her*', 'She hugs Mira.', 'Luna and Mira sit down.', 'Luna smiles at Mira and shrugs.', '*She turns to Mira*') if not reads(text, THIRD)] == []
    assert [text for text in ('Mira comes up the path toward you.', 'You look up. Mira walks in, hands in his pockets.') if not reads(text, mine=False)] == []


def test_what_does_not(reads, client):
    assert [text for text in ('I wait for Mira.', 'I wait until Mira shows up.', 'I hope Mira comes over.', 'Mira is at work.',
                 'I think about Mira.', "Mira doesn't show up.", 'Mira never shows up.', "Mira's brother walks in.",
                 'I imagine Mira walks in.', 'Mira texts me.', 'I call Mira.', 'Mira appears on my phone screen.',
                 '"Mira is here," I lie.', 'If Mira shows up I will hide.', 'Maybe Mira comes over later.',
                 'I will smile when Mira arrives.', 'Mira always comes here after work.', 'Mira comes to mind.',
                 'Mira arrives at his place.', "I hug Mira's jacket.", 'I remember when Mira walked in here.',
                 'I look for Mira. A stranger sits down next to me.', 'I text Mira. A dog walks in.', 'I dream Mira hugs me.',
                 'I see Mira tomorrow.', 'Mira walks into the kitchen at his home.', 'I tell him about Mira.', 'Mira walks into Lupa.', 'I wave at Mira as he leaves.', 'I smile at the idea of Mira.', "I look at Mira's photo.",
                 'I look for Mira.', 'I talk to Mira on the phone.', 'I watch Mira walk away.', 'Ten minutes later I text Mira.') if reads(text)] == []
    assert [text for text in ('Mira works up at the pits.', 'Across town, Mira walks in to start his shift.', "Mira's name lights up your phone.") if reads(text, mine=False)] == []


def test_written_in_they_speak_for_themself_and_remember(client, out, provider, clock):
    script(provider, 'Footsteps on the path.', '"You came all this way," Mira says.')
    sent = say(client, 'Mira shows up and sits down next to me.', 'story-in-01')
    assert [row['role'] for row in sent['replies']] == ['narrator', 'companion']
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert 'here with the user, who was here first' in narrator['prompt']
    assert 'Mira speaks and acts for' in narrator['prompt']
    read = own['messages'][-1]['content']
    assert 'The user was here first, and you have come to be with them. You left work early to come' in read and 'Mira shows up and sits down' in read
    found = ok(client.get('/api/story'))
    assert [row['text'] for row in found['messages'] if row['role'] == 'cast'] == ['Mira joins you.']
    assert found['companions'][0]['here']
    assert where(client)['story']['with'] == {'place': out['name']}
    # An hour of talk later they are still there; the chat knows, then and afterwards.
    clock.advance(timedelta(minutes=70))
    script(provider, 'The light goes.', '"Cold?"')
    assert len(say(client, 'I lean back.', 'story-in-02')['replies']) == 2
    script(provider, 'hey')
    send(client, 'hey you', 'client-in-01')
    assert f"Right now you are with the user at {out['name']}, in person. They were there first" in notes(provider)
    clock.advance(timedelta(hours=5))
    reconcile(client)
    script(provider, 'hey')
    send(client, 'home now', 'client-in-02')
    assert f"you came to {out['name']} to be with the user" in notes(provider)


def test_the_narrator_brings_in_someone_the_user_named(client, out, provider):
    script(provider, 'Mira comes up the path toward you. "Hey," says Mira.')
    say(client, 'I sit and wait for Mira.', 'story-in-03')
    script(provider, 'A breeze.', '"Sorry I am late."')
    sent = say(client, 'I smile.', 'story-in-04')
    assert [row['role'] for row in sent['replies']] == ['narrator', 'companion']
    assert 'I sit and wait for Mira.' in provider.requests[-1]['messages'][-1]['content']


def test_not_someone_nobody_asked_for(client, out, provider):
    script(provider, 'Mira comes up the path toward you.')
    say(client, 'I sit down.', 'story-in-05')
    script(provider, 'A breeze.')
    assert len(say(client, 'I look at the water.', 'story-in-06')['replies']) == 1


def test_the_line_said_differently(client, out, provider):
    """The words that brought them in are what has them there, also once they are changed."""
    script(provider, 'Leaves move.')
    sent = say(client, 'I sit down.', 'story-in-07')
    script(provider, 'Footsteps.', '"Hi."')
    url = f"/api/story/messages/{sent['message']['id']}"
    changed = ok(client.put(url, json={'text': 'I sit down. Mira joins me.'}))
    assert [row['role'] for row in changed['replies']] == ['narrator', 'companion']
    assert 'Mira joins me.' in provider.requests[-1]['messages'][-1]['content']
    lines = [row['text'] for row in ok(client.get('/api/story'))['messages']]
    assert lines.index('Mira joins you.') == lines.index('I sit down. Mira joins me.') - 1
    script(provider, 'Footsteps again.', '"Hello."')
    assert len(ok(client.post('/api/story/retry'))['replies']) == 2
    script(provider, 'Leaves move.')
    assert len(ok(client.put(url, json={'text': 'I sit down alone.'}))['replies']) == 1
    found = ok(client.get('/api/story'))
    assert 'Mira joins you.' not in [row['text'] for row in found['messages']] and not found['companions'][0]['here']


def test_they_come_along_and_can_be_parted_from(client, out, provider):
    script(provider, 'Footsteps.', '"Hi."')
    say(client, 'Mira shows up.', 'story-in-08')
    companion = ok(client.get('/api/story'))['companions'][0]
    ok(client.post('/api/story/part', json={'companion_id': companion['id']}))
    script(provider, 'Quiet.')
    assert len(say(client, 'I look at Mira and then at the water.', 'story-in-09')['replies']) == 1
    script(provider, 'Footsteps.', '"Forgot my coat."')
    assert len(say(client, 'Mira comes back.', 'story-in-10')['replies']) == 2
