"""Another reply, another way (Hit List #110): Another reply is told how the earlier versions went.

Asked for another reply, the model used to get the very same prompt again, so a retelling differed only by chance: in
the A/B of 2026-12-06 (project files companion-reroll-turn-ab) 26 of 66 retellings opened with the
earlier one's first words. With one line saying how the earlier versions went and asking for a different turn with
the same facts, none did, they reused far fewer of its words and a blind judge found them more different, with
no fact lost and nothing said about trying again. No extra model call is made: the line goes in this reply's notes.

- In a chat (and on another version of a message they sent first) the earlier versions are quoted, the newest few.
- In the Story the narrator is told only how each earlier telling began, in a bracket after the user's line, the last
  of the brackets: quoted whole, a telling led the narrator to write a companion's part more often. Anything a rule
  decided for the line (how asking someone out went, companion/story_pursuit.py) stays as it was, and the line says
  so. A companion's own line is told its earlier lines, as in a chat.
"""
import re

from companion.database import many

KEEP = 3  # The newest earlier versions told; older ones add little and cost room.
LONGEST = 600  # Characters of one earlier version quoted.

CHAT = ('Another reply: the user asked to see a different {what}. {earlier}\nWrite a new one that takes a different '
        'turn: start another way, pick up on something else, or lead with another feeling. Keep to the same facts '
        '({facts}), and do not reuse {its} lines.')
FACTS = {'reply': 'what has happened, where you are, any answer or plan', 'scene': 'what has happened, where you are, '
         'anything you already did in the scene'}
NARRATOR = ('[Telling it again: the user asked for another reply to this line. {earlier} Keep to the same facts and the '
            'same outcome of anything tried, and tell it another way: another angle, other details of the place.]')


def quoted(text: str) -> str:
    """One earlier version as the note quotes it: on one line, at most LONGEST characters, cut at a sentence."""
    text = ' '.join(text.split())
    if len(text) <= LONGEST:
        return text
    cut = text[:LONGEST]
    end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    return (cut[:end + 1] if end > LONGEST // 3 else cut.rsplit(' ', 1)[0]) + ' …'


def opening(text: str) -> str:
    """How a telling began: whole sentences until there are eight words ("Hm." alone says nothing), at most twenty."""
    words = []
    for sentence in re.split(r'(?<=[.!?])\s+', ' '.join(text.split())):
        words += sentence.split()
        if len(words) >= 8:
            break
    shown = ' '.join(words[:20])
    return shown if shown == ' '.join(text.split()) or (len(words) <= 20 and shown[-1:] in '.!?"') else f'{shown} …'


def newest(versions: list[str]) -> list[str]:
    return [text for text in versions if text and text.strip()][-KEEP:]


def chat(versions: list[str], what: str = 'reply to this message', facts: str = 'reply') -> str | None:
    """The note for Another reply in a chat, or None when nothing was written before."""
    versions = newest(versions)
    if not versions:
        return None
    one = len(versions) == 1
    shown = '\n'.join(f'"{quoted(text)}"' for text in versions)
    earlier = f"Your earlier {'one was' if one else 'ones were'}:\n{shown}"
    return CHAT.format(what=what, earlier=earlier, facts=FACTS[facts], its='its' if one else 'their')


def own(versions: list[str]) -> str | None:
    """The note for a companion's own line in the Story, told again."""
    return chat(versions, 'take on your turn', 'scene')


def narrator(versions: list[str]) -> str | None:
    """The bracket for the narrator's reply told again, or None when nothing was told before."""
    versions = newest(versions)
    if not versions:
        return None
    began = ' and '.join(f'"{opening(text)}"' for text in versions)
    return NARRATOR.format(earlier=f"The earlier {'telling' if len(versions) == 1 else 'tellings'} began {began}.")


def after(chat_messages: list[dict], note: str | None) -> list[dict]:
    """The narrator's conversation with the bracket after the user's line, after any other bracket there."""
    if not note or not chat_messages or chat_messages[-1]['role'] != 'user':
        return chat_messages
    return [*chat_messages[:-1], {'role': 'user', 'content': f"{chat_messages[-1]['content']}\n\n{note}"}]


# The earlier versions -------------------------------------------------------------------------------------

def replies(connection, user: dict, follow_up: dict | None) -> list[str]:
    """The finished earlier versions of the reply to `user`, oldest first: the replies to it, or the full reply sent
    after a holding text and its versions (`follow_up`). A holding text itself ("brb, boss is here") is not one."""
    if follow_up:
        return versions(connection, follow_up['id'])
    rows = many(connection, "SELECT text FROM messages WHERE reply_to=? AND role='companion' AND status='complete' "
                "AND redacted_at IS NULL AND superseded_at IS NULL AND text NOT IN (SELECT held_line FROM messages "
                "WHERE timeline_id=? AND held_line IS NOT NULL) ORDER BY seq", (user['id'], user['timeline_id']))
    return [row['text'] for row in rows]


def versions(connection, root_id: str) -> list[str]:
    """A message that answers nothing of its own (a full reply after a holding text, or one they sent first) and its
    other versions, finished ones only, oldest first."""
    rows = many(connection, "SELECT text FROM messages WHERE (id=? OR version_of=?) AND status='complete' "
                'AND redacted_at IS NULL ORDER BY seq', (root_id, root_id))
    return [row['text'] for row in rows]


def told(tellings: list[dict | None], role: str, speaker: str | None = None) -> list[str]:
    """What `role` (and `speaker`, for a companion's own line) said in the earlier tellings of the replies to a Story
    line, oldest first (companion/story_again.py `tellings`: the one being told now holds None)."""
    found = []
    for telling in tellings:
        for row in (telling or {}).get('rows', ()):
            if row['role'] == role and row['status'] == 'complete' and (speaker is None or row['speaker'] == speaker):
                found.append(row['text'])
    return found
