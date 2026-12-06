"""The marks a moment leaves (Hit List #89, v1.6): what stays of "Moments when you're out" once the plan is over.

A moment is dealt by rules while the two are together in person, in chat (companion/life/out_moments.py) or in a plan
played as a Story scene (companion/story_moments.py). Its marks come from that record, never from what a reply said
about it (a small model may walk past a moment):

- The plan's memory says it, in quotes so its present tense reads as the line from the scene (Iris, 2026-12-06):
  "Went out together for dinner at Ouzo Bay on Sunday, December 6. A moment from it: “The server comes by to say the
  kitchen has just run out of the special.”"
- Their Feed post about the evening opens with it, in their own voice, and their caption is the verdict: "The server
  comes by to say the kitchen has just run out of the special. Good company."
- A townsperson who walked in has met the companion once more (companion/life/encounters.py `counts`), so they show
  under Around town with one more meeting, and what the companion knows of them grows as it does with any meeting.

A moment the user took out of the chat leaves none of these.
"""
from companion.clock import stamp
from companion.database import optional
from companion.life import out_moments

ONE, SEVERAL = 'A moment from it:', 'Moments from it:'
BOTH = 'the two of you'


def of_outing(connection, companion: dict, outing_id: str) -> list[dict]:
    """The moments of one plan still standing, oldest first: the chat's that were not taken out, and the Story's."""
    from companion import story_moments
    key = f'outing:{outing_id}'
    rows = out_moments.dealt(connection, companion['active_timeline_id'], key, removed=False) \
        + story_moments.dealt(connection, companion['id'], key)
    return sorted(rows, key=lambda row: row['created_at'])


# --- The memory --------------------------------------------------------------------------------------------------

def remembered(row: dict, name: str) -> str:
    """A moment as the plan's memory says it. The user reads it ("you" is the user, the companion goes by `name`) and
    the companion reads it turned round (memory/records.as_told), so someone who walked in is the companion's by
    name, and "the two of you" names them both."""
    text = row['text'].replace(BOTH, f'you and {name}')
    return f"{name}'s {text.removeprefix('Their ')}" if text.startswith('Their ') else text


def in_memory(connection, companion: dict, outing: dict, fields: dict) -> dict:
    """The memory a finished plan leaves (outings.memory_text), with its moments after it."""
    rows = of_outing(connection, companion, outing['id'])
    if not rows:
        return fields
    name = companion['version']['definition']['name'].split()[0]
    told = ' '.join(f'“{remembered(row, name)}”' for row in rows)
    return {**fields, 'value': f"{fields['value']} {ONE if len(rows) == 1 else SEVERAL} {told}"}


# --- The Feed post -----------------------------------------------------------------------------------------------

def voiced(row: dict) -> str:
    """A moment in the companion's own post: "My close friend Fatima", "the two of us"."""
    text = row['told'].replace(BOTH, 'the two of us')
    return f"My {text.removeprefix('Your ')}" if text.startswith('Your ') else text


def in_post(connection, companion: dict, precomputed: dict | None) -> dict | None:
    """The agenda's entry for a slot (agenda.companion_entry) with the plan's first moment opening the post, once
    the slot is over and becomes an event: the moment, then their caption as the verdict. A quiet day (a funeral)
    says nothing more."""
    entry = (precomputed or {}).get('entry') or {}
    outing = entry.get('outing')
    if not outing or not entry.get('post') or (entry.get('place') or {}).get('quiet') or entry.get('mood') == 'sad':
        return precomputed
    rows = of_outing(connection, companion, outing['id'])
    if not rows:
        return precomputed

    def more(words: dict | None) -> dict | None:
        return {**words, 'post': f"{voiced(rows[0])} {words['post']}"} if words and words.get('post') else words
    return {**precomputed, 'entry': more(entry), 'prepared': more(precomputed.get('prepared'))}


# --- Meeting a townsperson ---------------------------------------------------------------------------------------

def meetings(connection, timeline_id: str, now=None, before: str | None = None) -> dict[str, list[dict]]:
    """Townsfolk who walked in while the two were together, in the chat or in a plan played as a Story scene, as
    meetings by their key (encounters.counts): those by `now` when given, optionally only before `before`. One the
    user took out is none."""
    from companion import story_moments
    owner = optional(connection, 'SELECT companion_id FROM timelines WHERE id=?', (timeline_id,))
    told = story_moments.dealt(connection, owner['companion_id']) if owner else []
    result: dict[str, list[dict]] = {}
    for row in sorted(out_moments.dealt(connection, timeline_id, removed=False) + told,
                      key=lambda row: row['created_at']):
        person = row['person'] or {}
        if person.get('kind') != 'townsfolk' or not person.get('on') or (
                now is not None and row['created_at'] > stamp(now)) or (before and row['created_at'] >= before):
            continue
        result.setdefault(person['key'], []).append(
            {'place': person.get('place') or '', 'local_date': person['on'], 'met_at': row['created_at']})
    return result
