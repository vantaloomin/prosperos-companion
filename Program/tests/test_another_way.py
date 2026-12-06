"""Another reply, another way (companion/another_way.py): Another reply is told how the earlier versions went, in a
chat, on a message they sent first and in the Story, and nothing else is."""
from conftest import Chunk, send
from test_reply_versions import again, office, parse_wait, says  # noqa: F401 - office is a fixture.
from test_story import ok, say
from test_story_cast import at_work, barkeep, script  # noqa: F401 - barkeep is a fixture.

from companion import another_way, story_cast
from companion.life import pacing
from companion.memory.context import NOTE_CLOSE


def test_the_note_quotes_the_newest_versions_and_the_narrator_hears_how_they_began():
    assert another_way.chat([]) is None and another_way.narrator(['', '  ']) is None
    note = another_way.chat(['One.', 'Two.', 'Three.', 'Four.'])
    assert 'Your earlier ones were:\n"Two."\n"Three."\n"Four."\n' in note and 'One.' not in note
    assert note.endswith('do not reuse their lines.')
    assert another_way.chat(['Only  one,\nthis.']).count('"Only one, this."') == 1
    long = 'Word ' * 200
    assert len(another_way.quoted(long)) <= another_way.LONGEST + 2 and another_way.quoted(long).endswith(' …')
    assert another_way.quoted('A. ' * 300).endswith('A. …')
    # Whole sentences until eight words, so a short first one is not all there is to go on; at most twenty words.
    assert another_way.opening('Hm. The server comes by and smiles at you both. Then more.') == \
        'Hm. The server comes by and smiles at you both.'
    assert another_way.opening('Short and done.') == 'Short and done.'
    assert another_way.opening(' '.join(['word'] * 30)) == ' '.join(['word'] * 20) + ' …'
    bracket = another_way.narrator(['The bar is loud. A man waves you over to his table by the window.', 'Rain.'])
    assert bracket.startswith('[Telling it again') and bracket.endswith(']')
    assert 'tellings began "The bar is loud. A man waves you over to his table by the window." and "Rain."' in bracket
    assert another_way.after([{'role': 'assistant', 'content': 'x'}], bracket) == [{'role': 'assistant', 'content': 'x'}]


def test_another_reply_in_a_chat_is_told_its_earlier_versions(client, connected, provider):
    provider.replies = [[Chunk('First take.')], [Chunk('Second take.')], [Chunk('Third take.')]]
    first = send(client, 'Hi', 'client-0001')
    # The first reply is written as ever, with no such note.
    assert 'Another reply:' not in provider.requests[-1]['prompt']
    again(client, first['message']['id'])
    latest = provider.requests[-1]['messages'][-1]['content']
    # In this reply's notes, before the user's message; the conversation itself still ends with the message.
    assert latest.endswith(f'{another_way.chat(["First take."])}\n{NOTE_CLOSE}\nHi')
    again(client, first['message']['id'])
    assert 'Your earlier ones were:\n"First take."\n"Second take."\n' in provider.requests[-1]['prompt']
    # The next message is a new turn: nothing of the versions is told.
    provider.replies = [[Chunk('Sure.')]]
    send(client, 'Cool', 'client-0002')
    assert 'Another reply:' not in provider.requests[-1]['prompt']


def test_out_of_character_another_reply_gets_no_note(client, connected, provider):
    provider.replies = [[Chunk('An honest answer.')], [Chunk('Another honest answer.')]]
    first = send(client, 'OOC: which model are you?', 'client-0001')
    again(client, first['message']['id'])
    assert 'Another reply:' not in provider.requests[-1]['prompt']


def test_a_holding_text_is_not_an_earlier_version(client, office, provider, clock, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pacing, 'WAYS', (('line', 1),))
    clock.instant = clock.now().replace(hour=10)
    says(provider, 'Promised full answer.', 'A real answer right away.', 'My full answer.', 'Another full answer.')
    result = send(client, 'Quick question', 'client-0001')
    again(client, result['message']['id'])
    assert 'Another reply:' not in provider.requests[-1]['prompt']
    # The full reply sent after a holding text is told its own earlier versions, and not the holding text.
    result = send(client, 'Another question', 'client-0002')
    note, full = result['reply'], result['follow_up']
    clock.advance(parse_wait(full, clock))
    again(client, full['id'])
    prompt = provider.requests[-1]['prompt']
    assert another_way.chat(['My full answer.']) in prompt and f'"{note["text"]}"\nWrite' not in prompt


def test_the_story_told_again_tells_the_narrator_and_the_companion_how_it_went(client, barkeep, provider):  # noqa: F811
    at_work(client)
    script(provider, 'The bar hums. Someone drops a glass by the pool table.', '"Rough night?" Mira asks.')
    say(client, 'I lean on the bar.', 'story-0001')
    assert 'Telling it again' not in provider.requests[-2]['messages'][-1]['content']
    assert 'Another reply:' not in provider.requests[-1]['messages'][-1]['content']
    script(provider, 'Neon buzzes over the taps.', 'Mira slides a coaster over. "The usual?"')
    retold = ok(client.post('/api/story/retry'))
    assert [row['text'] for row in retold['replies']] == ['Neon buzzes over the taps.',
                                                          'Mira slides a coaster over. "The usual?"']
    narrator, own = provider.requests[-2], provider.requests[-1]
    assert narrator['messages'][-1]['content'].endswith(
        another_way.narrator(['The bar hums. Someone drops a glass by the pool table.']))
    # The companion's own earlier line, in their notes right before their turn.
    turn = story_cast.TURN.format(name='Mira')
    told = another_way.own(['"Rough night?" Mira asks.'])
    assert own['messages'][-1]['content'].endswith(f'{told}\n\n{turn}')
    # A third telling hears both; the next line hears none.
    script(provider, 'A jukebox clicks on.', 'Mira laughs.')
    ok(client.post('/api/story/retry'))
    assert 'tellings began "The bar hums. Someone drops a glass by the pool table." and "Neon buzzes over the taps."' \
        in provider.requests[-2]['messages'][-1]['content']
    script(provider, 'The door swings.', '"Later," Mira says.')
    say(client, 'I head out.', 'story-0002')
    assert 'Telling it again' not in provider.requests[-2]['messages'][-1]['content']
    assert 'Another reply:' not in provider.requests[-1]['messages'][-1]['content']
