"""A picture shows the companion whose chat it is in, whoever's chat is open when it is made: Sett's selfie came out as
Yasuo, whose chat the tester had opened while Sett was still writing (2026-12-29)."""
import pytest

from companion.cast import focus_on
from companion.characters import make_main
from companion.database import decode
from companion.providers.chat import Chunk
from tests.conftest import life_reply, send
from tests.test_chat_photos import adapters, app, client, drain  # noqa: F401
from tests.test_chats import another
from tests.test_images import local_comfy, make_post

MIRA, SALLY = 'Long copper hair and green eyes.', 'A black ponytail and a blue scarf.'


def two(client):  # noqa: F811
    """Mira, whose chat is open, and Sally, each with looks of their own."""
    current = client.get('/api/companion').json()['companion']
    client.post('/api/companion/versions', json={'expected_version_id': current['active_version_id'], 'definition': {
        **current['version']['definition'], 'appearance': MIRA}}).raise_for_status()
    sally, _timeline = another(client, appearance=SALLY)
    return current['id'], sally


def shown_in(client, job_id):  # noqa: F811
    with client.app.state.database.connect() as connection:
        row = connection.execute('SELECT job.inputs, version.companion_id FROM image_jobs job JOIN character_versions '
                                 'version ON version.id=job.character_version_id WHERE job.id=?', (job_id,)).fetchone()
    return row['companion_id'], decode(row['inputs'])


@pytest.mark.parametrize('said', ['[sent a photo: selfie in my kitchen, three eggshells on the counter behind me]\n\n'
                                  'come over hungry', 'kitchen is already in motion'])
def test_a_selfie_shows_whose_chat_it_is_when_another_chat_is_opened_meanwhile(client, life, provider, adapters,  # noqa: F811
                                                                               said):
    mira, sally = two(client)

    def reply(system, messages):
        if 'Rephrase one ordinary moment' in system:
            return life_reply(system, messages)
        focus_on(client.app.state.database, sally)  # The user opens Sally's chat while Mira writes.
        return [Chunk(said), Chunk('', 'stop')]
    local_comfy(client)
    provider.respond = reply
    photo = send(client, 'send me a selfie!', 'ask-0001')['reply']['photo']
    drain(client)
    owner, inputs = shown_in(client, photo['job_id'])
    assert owner == mira and inputs['character_name'] == 'Mira' and inputs['framing'] == 'selfie'
    prompt = adapters['comfyui'].requests[-1].prompt
    assert 'copper hair' in prompt and 'ponytail' not in prompt


def test_an_automatic_picture_shows_the_main_companion_while_another_chat_is_open(client, life, clock):  # noqa: F811
    mira, sally = two(client)
    local_comfy(client)
    client.put('/api/settings', json={'background_activity': True}).raise_for_status()
    client.put('/api/images/settings', json={'automatic_images': True}).raise_for_status()
    post = make_post(client, clock)
    with client.app.state.database.connect(write=True) as connection:
        make_main(connection, mira)
    focus_on(client.app.state.database, sally)
    client.app.state.images.automatic()
    with client.app.state.database.connect() as connection:
        [job] = connection.execute('SELECT id FROM image_jobs WHERE post_id=?', (post['id'],)).fetchall()
    owner, inputs = shown_in(client, job['id'])
    assert owner == mira and 'copper hair' in inputs['prompt'] and 'ponytail' not in inputs['prompt']
