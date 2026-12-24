"""Which lore stays when more of it applies than fits (companion/lore.py `fit`): the entries the talk is about."""
import pytest

from companion import lore
from companion.characters import require_current
from companion.memory import packing
from companion.memory.context import HEADINGS, RECENT_MESSAGES, WINDOW_STEP, Packet
from tests.conftest import send
from tests.test_bring_characters import as_json, bring

TRADES = ('cooper', 'chandler', 'weaver', 'tanner', 'glazier', 'fletcher', 'thatcher', 'brewer', 'farrier', 'potter',
          'joiner', 'mason', 'miller', 'cutler', 'saddler', 'dyer', 'baker', 'printer', 'clockmaker', 'ropemaker')
HOUSES = ('Amber', 'Birch', 'Cinder', 'Dove')
# Eighty guild houses, every one of them brought in by the word "guild".
GUILDS = [(f'{house} {trade}s', house, trade) for house in HOUSES for trade in TRADES]


def book(entries: list[dict]) -> dict:
    return {'name': 'Guild Town', 'entries': {str(index): entry for index, entry in enumerate(entries)}}


def guild_book() -> dict:
    return book([{'key': ['guild', trade], 'comment': title,
                  'content': f'The {house} house trains every {trade} on the east bank and pays the guild in silver.'}
                 for title, house, trade in GUILDS])


def offered(app, texts: list[str], budget: int = 100_000, now=None) -> tuple[Packet, list[dict]]:
    recent = [{'id': f't{index}', 'role': 'user', 'text': text} for index, text in enumerate(texts)]
    packet = Packet(budget)
    with app.state.database.connect() as connection:
        lore.offer(packet, connection, require_current(connection), recent, texts[-1], now)
    return packet, recent


def titles(packet: Packet) -> list[str]:
    return [line[2:].partition(':')[0] for line in packet.sections.get('lore_now', [])]


@pytest.mark.parametrize('title, house, trade', GUILDS[::13])
def test_the_entry_being_talked_about_makes_the_cut_wherever_it_is_in_a_big_book(app, client, companion, title, house,
                                                                                   trade):
    bring(client, 'guilds.json', as_json(guild_book()))
    packet, _ = offered(app, ['The guild met again today.', 'Oh, which guild?', f'The {house} one. I met a {trade}.'])
    kept = titles(packet)
    assert len(kept) == lore.MAX_TRIGGERED and kept[0] == title


def test_when_every_entry_fits_they_keep_the_books_order(app, client, companion):
    bring(client, 'guilds.json', as_json(book([
        {'key': [word], 'comment': word.title(), 'content': f'Something about the {word}.'}
        for word in ('ferry', 'mill', 'chapel', 'bridge')])))
    packet, _ = offered(app, ['The ferry, the chapel, the mill.', 'The bridge! That bridge, the old bridge.'])
    assert titles(packet) == ['Ferry', 'Mill', 'Chapel', 'Bridge']


def test_entries_that_only_fit_the_moment_come_after_the_ones_mentioned(app, client, companion):
    moment = [{'key': ['morning', 'afternoon', 'evening', 'night'], 'comment': f'Hour {index}',
               'content': f'The bells ring {index} times.'} for index in range(6)]
    said = [{'key': ['guild'], 'comment': f'Guild {index}', 'content': 'A house on the east bank.'} for index in range(6)]
    bring(client, 'guilds.json', as_json(book(moment + said)))
    now = lore.parse(app.state.database.now())
    packet, _ = offered(app, ['Tell me about the guild.'], now=now)
    assert titles(packet) == [f'Guild {index}' for index in range(6)] + ['Hour 0', 'Hour 1']


def test_a_small_context_drops_the_worst_fitting_first(app, client, companion):
    bring(client, 'guilds.json', as_json(book([
        {'key': [word], 'comment': word.title(), 'content': f'The {word} is old. ' + 'Stone and salt and rope. ' * 12}
        for word in ('ferry', 'mill', 'chapel', 'bridge')])))
    packet, recent = offered(app, ['We passed the ferry, the mill and the chapel.', 'And then the bridge?',
                                   'Yes, that bridge, the old bridge.'], budget=330)
    assert packet.omitted['lore_now'] and 'Bridge' not in titles(packet)
    packing.repack(packet, recent, set(HEADINGS), (RECENT_MESSAGES, WINDOW_STEP), {'lore_now': lore.MAX_TRIGGERED})
    assert 'Bridge' in titles(packet) and packet.omitted['lore_now'] and packet.used <= packet.budget


def test_the_best_fitting_lore_reaches_the_reply(client, connected, provider):
    bring(client, 'guilds.json', as_json(guild_book()))
    title, house, trade = GUILDS[-1]
    send(client, f'What does the guild want with the {house} {trade}?', 'lore-fit-1')
    prompt = provider.requests[-1]['prompt']
    assert f'- {title}: ' in prompt and prompt.count('pays the guild in silver') == lore.MAX_TRIGGERED
