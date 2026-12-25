"""Who sends the first text of a chat: the user or the companion.

Someone met in the Story or around town who becomes a companion has no way to reach the user until there is a reason they
would: a tester made Yasuo a companion, wrote nothing, and was texted an invitation the next day by someone who had never
been given the number (2026-12-25). So the app decides from what happened: the first text is the user's when the two only
know each other in person, and the companion may write first when they matched on the dating app, the person said yes to
seeing the user, numbers changed hands in the Story, they are a couple, or they share a group chat. A companion the user
made or brought in already knows them, and writes first as always.

Until the first message the chat says whose it is and the user can change it (`choose`, kept in `companions.first_word`).
A companion told to write first does so at the next check they are awake for (`due`), whatever the setting for first
messages says. After the first message, from either side, none of this applies.
"""
import re

from companion.characters import by_id
from companion.database import many, optional
from companion.errors import require
from companion.memory import pairs

YOU, THEM = 'you', 'them'
KIND = 'hello'
# A number given, swapped or saved, or word that one of them will text: plain phrases only, one sentence at a time.
SWAPPED = re.compile(
    r"\b(?:(?:swap|exchang|trad)\w*\s+(?:\w+\s+){0,2}(?:numbers|contacts)\b|"
    r"(?:giv|gave|hand|slip|slid|pass|writ|wrote|scribbl|scrawl|typ|put|punch|tap|enter|add|sav|program|got|have|take|took)"
    r"\w*\s+(?:[\w']+\s+){0,3}(?:his|her|their|my|your|the|a)\s+(?:(?:phone|cell|mobile)\s+)?number\b|"
    r"here(?:'s|\s+is)\s+my\s+(?:(?:phone|cell|mobile)\s+)?number\b|"
    r"(?:i'll|i\s+will|he'll|she'll|they'll|you\s+can|just|should|and)\s+text\s+(?:me|you)\b)", re.IGNORECASE)
NOT = re.compile(r"(?:n't|\bnot|\bnever|\bwithout|\bnobody|\brefus\w*|\bwrong|\binstead\s+of|\bno)\b", re.IGNORECASE)
SENTENCE = re.compile(r'[^.!?\n]+')


def begun(connection, timeline_id: str) -> bool:
    """Whether anything was ever said in this chat, an old chat brought in included."""
    return optional(connection, 'SELECT 1 FROM messages WHERE timeline_id=? LIMIT 1', (timeline_id,)) is not None


def names(text: str) -> set[str]:
    return {name for name in (text.strip(), *text.split()[:1]) if name}


def says(name: str, text: str) -> bool:
    return re.search(rf'(?<![\w-]){re.escape(name)}(?![\w-])', text) is not None


def gave_number(text: str, mine: set[str], others: set[str]) -> bool:
    """Whether a sentence here has the two of them swap numbers; one that names only someone else is about them."""
    for sentence in SENTENCE.findall(text.replace('’', "'")):
        if SWAPPED.search(sentence) and not NOT.search(sentence):
            if any(says(name, sentence) for name in mine) or not any(says(name, sentence) for name in others):
                return True
    return False


def swapped(connection, name: str) -> bool:
    """Whether numbers changed hands in the Story, in a line of the user's and its answers that has this person in it."""
    lines = many(connection, "SELECT id, reply_to, text, name FROM story_messages WHERE status='complete' AND hidden=0 AND "
                 "role!='scene' AND COALESCE(reply_to, id) IN (SELECT COALESCE(reply_to, id) FROM story_messages WHERE "
                 "status='complete' AND (text LIKE '%number%' OR text LIKE '%contacts%' OR text LIKE '%text me%' OR "
                 "text LIKE '%text you%')) ORDER BY seq")
    if not lines:
        return False
    mine, exchanges = names(name), {}
    for line in lines:
        exchanges.setdefault(line['reply_to'] or line['id'], []).append(line)
    others = {known for row in many(connection, 'SELECT name FROM story_people UNION SELECT v.name FROM companions c JOIN '
                                    'character_versions v ON v.id=c.active_version_id') for known in names(row['name'])} - mine
    return any(gave_number(line['text'], mine, others) for exchange in exchanges.values()
               if any(line['name'] in mine or says(who, line['text']) for line in exchange for who in mine)
               for line in exchange)


def can_reach(connection, companion: dict) -> bool:
    """Whether they would have a way to text the user (see the module notes)."""
    row = optional(connection, 'SELECT townsfolk_key, has_number FROM companions WHERE id=?', (companion['id'],))
    if not row['townsfolk_key'] or row['has_number'] or companion['version']['definition'].get('relationship') == 'romance':
        return True
    if optional(connection, 'SELECT 1 FROM dating_swipes WHERE person_key=? AND matched=1', (row['townsfolk_key'],)) or \
            optional(connection, 'SELECT 1 FROM group_members WHERE member=?', (pairs.companion_key(companion['id']),)):
        return True
    return swapped(connection, companion['version']['name'])


def chosen(connection, companion_id: str) -> str | None:
    row = optional(connection, 'SELECT first_word FROM companions WHERE id=?', (companion_id,))
    return row and row['first_word']


def waits(connection, companion: dict) -> bool:
    """The first text is the user's, and it has not been sent."""
    if begun(connection, companion['active_timeline_id']):
        return False
    choice = chosen(connection, companion['id'])
    return choice == YOU or choice is None and not can_reach(connection, companion)


def asked(connection, companion: dict) -> bool:
    """The user told them to write first, and nothing has been said yet."""
    return chosen(connection, companion['id']) == THEM and not begun(connection, companion['active_timeline_id'])


def held(connection, companion: dict, life: dict) -> str | None:
    """'off' when first messages are switched off, unless the user told this one to write first; 'your_turn' while the
    first text is the user's."""
    if not life['texts_first'] and not asked(connection, companion):
        return 'off'
    return 'your_turn' if waits(connection, companion) else None


def view(connection, companion: dict) -> dict:
    """What the start of the chat says: whose the first text is, whether the user picked that, and, when it is the user's,
    whether the companion has no number to write to anyway."""
    choice = chosen(connection, companion['id'])
    reach = can_reach(connection, companion)
    texts = optional(connection, 'SELECT texts_first FROM life_settings WHERE id=1')['texts_first']
    return {'who': choice or (THEM if reach and texts else YOU), 'chosen': choice is not None,
            'no_number': choice != THEM and not reach}


def choose(database, companion_id: str, who: str) -> dict:
    with database.connect(write=True) as connection:
        companion = by_id(connection, companion_id)
        require(companion is not None, 'That companion is no longer in this workspace.', 404)
        connection.execute('UPDATE companions SET first_word=? WHERE id=?', (who, companion_id))
        return view(connection, companion)


def reason(connection, companion: dict) -> str:
    """Why they text, for the model: a friend of two years who said "it's Sam, finally using your number" is no friend,
    and someone met once must not make up where they got it (wording check 2026-12-25)."""
    definition = companion['version']['definition']
    row = optional(connection, 'SELECT townsfolk_key, has_number FROM companions WHERE id=?', (companion['id'],))
    if (not row['townsfolk_key'] or row['has_number']) and (
            (definition.get('history_together') or '').strip() or (definition.get('starting_closeness') or 1) > 1):
        return ('You felt like talking to them. You already know each other, so write it the way you would any other day, '
                'with no introduction, and do not call it a first text.')
    return ('You barely know each other and this is the first text between you, so let them know who it is. If you say how '
            'you met, use only what you were told about it and add no details of your own. Never mention their number '
            'or how you got it.')


def template(companion: dict) -> str:
    return f"Hey, it's {companion['version']['name'].split()[0]}. How's your day going?"
