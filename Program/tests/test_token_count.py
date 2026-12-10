"""Prompts are sized by the model's own token count, learned from what its service reports (companion/memory/budget.py)."""
import asyncio
import json

import httpx
import pytest

from companion.clock import FixedClock
from companion.database import Database, optional
from companion.memory import budget, packing
from companion.memory.budget import token_estimate
from companion.memory.context import HEADINGS, NOTE_CLOSE, NOTE_OPEN, RECENT_MESSAGES, WINDOW_STEP, Packet, render
from companion.providers.chat import ChatProvider
from tests.conftest import START, send

CLAUDE = {'provider': 'anthropic', 'model': 'claude-sonnet-5-5'}
TEXT = 'The harbour lights came on one by one. ' * 100  # 3,900 bytes: 1,300 tokens at three bytes a token.


@pytest.fixture(autouse=True)
def nothing_seen(monkeypatch):
    monkeypatch.setattr(budget, 'SEEN', {})


@pytest.fixture
def database(tmp_path):
    return Database(tmp_path / 'companion.sqlite3', FixedClock(START))


def in_force(database, config=CLAUDE) -> float:
    with database.connect() as connection:
        return budget.per_token(connection, config)


def reported(database, per_token: float, sent: int = 30_000, config=CLAUDE):
    budget.learn(database, config, sent, {'input_tokens': round(sent / per_token)})


def test_a_token_is_three_bytes_until_the_models_service_says_otherwise(database):
    assert token_estimate(TEXT) == 1300
    with database.connect() as connection, budget.counting(connection, CLAUDE):
        assert token_estimate(TEXT) == 1300
    reported(database, 2.6)
    with database.connect() as connection:
        with budget.counting(connection, CLAUDE):
            # Claude counted a token for every 2.6 bytes; a margin of a twentieth is kept on top.
            assert token_estimate(TEXT) == 1579
        with budget.counting(connection, {'provider': 'openai', 'model': 'gpt-5.5'}):
            assert token_estimate(TEXT) == 1300  # Another model keeps its own count.
        with budget.counting(connection, None):
            assert token_estimate(TEXT) == 1300
    assert token_estimate(TEXT) == 1300  # And outside a prompt being built, the plain rule.


def test_what_is_not_a_fair_measure_is_left_out(database):
    reported(database, 2.6, sent=2000)  # Too small: what a service adds around each message would weigh too much.
    reported(database, 9.0)  # A service that counted only the part of the prompt it had not seen before.
    reported(database, 1.0)
    budget.learn(database, CLAUDE, None, {'input_tokens': 9000})  # A picture went with it.
    budget.learn(database, CLAUDE, 30_000, {})
    budget.learn(database, CLAUDE, 30_000, {'input_tokens': 0})
    budget.learn(database, {'provider': 'claude_code', 'model': 'sonnet'}, 30_000, {'input_tokens': 10_000})
    assert in_force(database) == 3.0 and in_force(database, {'provider': 'claude_code', 'model': 'sonnet'}) == 3.0


def test_the_count_in_force_stays_put_unless_the_measure_moves(database):
    reported(database, 2.80)
    first = in_force(database)
    assert first == pytest.approx(2.80 * 0.95, abs=0.005)
    for measured in (2.82, 2.79, 2.84, 2.78):  # Reply to reply the text differs a little: the count does not follow.
        reported(database, measured)
    assert in_force(database) == first
    reported(database, 2.60)  # A message that takes many more tokens: the next prompt is counted by it.
    assert in_force(database) == pytest.approx(2.60 * 0.95, abs=0.005)
    for _reply in range(budget.RECENT):  # Once it has left the last figures, the count goes back.
        reported(database, 2.80)
    assert in_force(database) == pytest.approx(2.80 * 0.95, abs=0.005)


def test_after_a_restart_the_count_in_force_is_not_raised_by_one_light_prompt(database, monkeypatch):
    reported(database, 2.60)
    monkeypatch.setattr(budget, 'SEEN', {})  # The app starts again: the last figures are gone, the table is not.
    reported(database, 2.90)
    assert in_force(database) == pytest.approx(2.60 * 0.95, abs=0.005)
    with database.connect() as connection:
        assert optional(connection, 'SELECT COUNT(*) AS n FROM token_rates')['n'] == 1


@pytest.mark.parametrize(('provider', 'usage', 'tokens'), [
    ('anthropic', {'input_tokens': 12, 'cache_read_input_tokens': 9000, 'cache_creation_input_tokens': 700,
                   'output_tokens': 80}, 9712),
    ('anthropic', {'output_tokens': 80}, None),
    ('openai', {'input_tokens': 5000, 'output_tokens': 80}, 5000),
    ('openrouter', {'prompt_tokens': 5000, 'completion_tokens': 80, 'prompt_tokens_details': {'cached_tokens': 4000}},
     5000),
    ('local', {'prompt_tokens': 0, 'completion_tokens': 80}, None),
    ('google', {'promptTokenCount': 5000, 'candidatesTokenCount': 80}, 5000),
    ('compatible', {'prompt_tokens': '5000'}, None),
])
def test_each_service_says_what_it_counted_in_its_own_words(provider, usage, tokens):
    assert budget.prompt_tokens(provider, usage) == tokens


def sse(events) -> httpx.Response:
    return httpx.Response(200, text=''.join(f'data: {json.dumps(event)}\n\n' for event in events),
                          headers={'content-type': 'text/event-stream'})


def asked(provider: str, events: list[dict], messages=None) -> list[tuple]:
    """What the chat provider hands on after one reply: (config's provider, bytes sent, usage)."""
    heard = []
    chat = ChatProvider(httpx.MockTransport(lambda request: sse(events)))
    chat.learned_tokens = lambda config, sent, usage: heard.append((config['provider'], sent, usage))
    config = {'provider': provider, 'base_url': 'https://example.test/v1', 'model': 'm', 'max_output_tokens': 100,
              'context_tokens': 8000, 'timeout_seconds': 10}

    async def run():
        return [chunk async for chunk in chat.stream(config, 'k', 'sys', messages or [{'role': 'user',
                                                                                         'content': 'héllo'}])]
    assert ''.join(chunk.text for chunk in asyncio.run(run())) == 'Hi'
    return heard


def test_claudes_count_is_put_together_from_the_start_and_the_end_of_its_reply():
    heard = asked('anthropic', [
        {'type': 'message_start', 'message': {'usage': {'input_tokens': 4, 'cache_read_input_tokens': 6000,
                                                        'cache_creation_input_tokens': 0, 'output_tokens': 1}}},
        {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'Hi'}},
        {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}, 'usage': {'output_tokens': 2}},
        {'type': 'message_stop'}])
    assert heard == [('anthropic', 3 + 6, {'input_tokens': 4, 'cache_read_input_tokens': 6000,
                                           'cache_creation_input_tokens': 0, 'output_tokens': 2})]
    assert budget.prompt_tokens('anthropic', heard[0][2]) == 6004


def test_a_count_that_comes_after_the_last_text_is_still_heard():
    heard = asked('openrouter', [
        {'choices': [{'delta': {'content': 'Hi'}, 'finish_reason': 'stop'}]},
        {'choices': [], 'usage': {'prompt_tokens': 2100, 'completion_tokens': 2}},
        {'_done': True}])
    assert heard == [('openrouter', 9, {'prompt_tokens': 2100, 'completion_tokens': 2})]
    # A request with a picture has no fair measure in bytes; a service that reports nothing is not passed on.
    picture = [{'role': 'user', 'content': [{'type': 'text', 'text': 'look'}]}]
    assert asked('openrouter', [{'choices': [{'delta': {'content': 'Hi'}, 'finish_reason': 'stop'}]},
                                {'choices': [], 'usage': {'prompt_tokens': 2100}}], picture)[0][1] is None
    assert asked('compatible', [{'choices': [{'delta': {'content': 'Hi'}, 'finish_reason': 'stop'}]}]) == []


def test_the_app_learns_from_the_replies_it_gets(client, companion):
    """Wired in the app: what the provider hears goes to the world's own table."""
    learn = client.app.state.conversation.provider.inner.learned_tokens
    learn(CLAUDE, 30_000, {'input_tokens': 10_000, 'cache_read_input_tokens': 1000, 'cache_creation_input_tokens': 0})
    with client.app.state.database.connect() as connection:
        assert budget.per_token(connection, CLAUDE) == pytest.approx(30_000 / 11_000 * 0.95, abs=0.001)


def whole(packet: dict) -> int:
    """Everything a prompt sends, counted as one text."""
    return token_estimate(packet['system']) + sum(token_estimate(message['content']) for message in packet['messages'])


def offered(room: int) -> Packet:
    packet = Packet(room)
    packet.require('character', 'v1', 'You are Mya. ' * 20)
    packet.require('time', 'clock', 'Your local time: 20:19.')
    for section in ('where', 'circle', 'townsfolk', 'wardrobe', 'kitchen', 'media', 'hobbies', 'commitments',
                    'temporary', 'recalled', 'intentions', 'wearing'):
        for index in range(3):
            packet.offer(section, f'{section}{index}', f'- A line of {section}, number {index}.')
    return packet


def test_headings_and_the_lines_around_the_notes_are_counted():
    """A section's heading is part of what is sent; uncounted, a full context sent more than it had reckoned."""
    recent = [{'id': 't1', 'role': 'user', 'text': 'So what are you up to tonight?'}]
    roomy = offered(100_000)
    lines = sum(len(texts) for texts in roomy.sections.values())
    assert not roomy.omitted
    # Each line is rounded up on its own, so the count runs a little over the text's; never under it by more than
    # the line breaks, a third of a token each.
    sent = whole(render(roomy, recent)) - token_estimate(recent[0]['text'])
    assert sent - lines <= roomy.used <= sent + lines
    assert roomy.used > sum(offer.cost for offer in roomy.offers if not offer.required) + 100  # The headings.
    first = render(roomy, recent)['messages'][0]['content']
    assert first.startswith(NOTE_OPEN) and NOTE_CLOSE in first
    for room in (300, 420, 560, 700):
        tight = offered(room)
        assert tight.omitted
        kept = packing.repack(tight, recent, set(HEADINGS) | {'character'}, (RECENT_MESSAGES, WINDOW_STEP))
        assert kept == recent and tight.used <= room
        assert whole(render(tight, kept)) <= room + lines // 3 + 1


def test_what_is_sent_beside_the_context_has_its_room_first(client, connected, provider):
    """The user's author's note goes with the reply, so the context is filled around it and the receipt counts it."""
    database = client.app.state.database
    send(client, 'Morning!', 'room-client-01')
    note = 'Keep it light today. ' * 20
    response = client.put(f"/api/authors-notes/companion:{client.get('/api/companion').json()['companion']['id']}",
                          json={'text': note.strip(), 'enabled': True})
    assert response.status_code == 200, response.text
    send(client, 'Want takeout later?', 'room-client-02')
    with database.connect() as connection:
        receipts = [json.loads(row['receipt']) for row in connection.execute(
            "SELECT receipt FROM messages WHERE role='companion' AND receipt IS NOT NULL ORDER BY seq")]
    before, after = receipts[-2], receipts[-1]
    assert after['budget_tokens'] == before['budget_tokens']  # Still out of the whole allowance.
    assert after['estimated_tokens'] - before['estimated_tokens'] >= token_estimate(note.strip())
