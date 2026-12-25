"""A companion remembers what was said in the Story (1.7.2, docs/story.md, "What they remember of it").

Their chat was told how a visit ended for a day and a half (companion/story_visits.py), and after that only that the two
had been somewhere together. A later scene was told nothing of an earlier one, and someone met in the Story who became a
companion knew how often they had met and not a word of it. Memory search (companion/memory/context.py `offer_recalled`)
now also looks through the Story, an exchange at a time (`passages`). Rules only, no model:

- With a companion in the scene, an exchange is a line of the user's that was theirs to hear and what they answered
  (`visit_passages`): never the narrator's telling, and never what was meant for someone else.
- With someone who has since become a companion, it is a line of the user's and the narrator's reply that has them in it
  (`met_passages`), from the day the two met. Someone the user started over with starts from the day they met again.
- The lines are read from the pages, so a line told again or reworded is remembered as it now stands. Clearing the pages
  clears the writing and not what anyone remembers: the exchanges are kept first (`keep`, table `story_passages`).
- An exchange whose memory the user left out on Memories is left out here too.

All of it goes with Settings > Realism > "Story scenes count".
"""
from datetime import timedelta

from companion import in_character, story_people, story_visits
from companion.clock import parse, zone
from companion.database import decode, many, optional

ACTIVE = True
# A line's own time and the visit's or the meeting's are set moments apart, and a reply takes a while to write.
SLACK = timedelta(minutes=5)
# How much of the narrator's reply is told, where a companion's own answer takes story_visits.LINE_CHARS.
TOLD_CHARS = 600
# Someone just met who has hardly texted yet has the end of their last meeting in mind, whatever is said: the first
# "hey, remember me?" shares no word with any of it.
NEW_CHAT = 10
OPENING = 3
# This many exchanges that do not name them, between two that do, are still the same talk with them.
BETWEEN = 3
TOLD = '- In person{place} ({when}), what was really said: The user: {said}{reply}'
TOLD_MET = ("- In person{place} ({when}), when the user met you; it really happened, and you were there: The user: {said}"
            '{reply}')
ANSWERED, NARRATED = ' You: {reply}', ' What happened then, as a narrator told it: {reply}'


def key(companion_id: str) -> str:
    return f'companion:{companion_id}'


def spoken_of(name_sheet: dict, text: str) -> bool:
    """Whether the narrator has them there and talking: a sentence with speech in it that names them outside of the
    speech ("Dana says"), not one where somebody else talks about them. For replies from before each kept who was in it
    (story_messages.met)."""
    return any(story_people.SPEECH.search(sentence) and story_people.named(name_sheet, QUOTED.sub(' ', sentence))
               for sentence in story_people.SENTENCE.findall(text))


QUOTED = story_visits.SPOKEN


# With a companion in the scene ----------------------------------------------------------------------------

def left_out(connection, companion_id: str) -> set[str]:
    """The lines behind memories the user left out of what this companion is told."""
    return {row['story_message_id'] for row in many(
        connection, "SELECT s.story_message_id FROM story_memories s JOIN memories m ON m.id=s.memory_id WHERE "
        "s.companion_id=? AND m.status='excluded'", (companion_id,))}


def visit_passages(connection, companion_id: str, timeline_id: str) -> list[dict]:
    found = []
    for visit in many(connection, 'SELECT * FROM story_visits WHERE companion_id=? AND timeline_id=? AND said>0 '
                      'ORDER BY started_at', (companion_id, timeline_id)):
        # The visit's own lines, not ones that took their numbers after the pages were cleared.
        since, until = parse(visit['started_at']) - SLACK, parse(visit['last_at']) + SLACK
        lines = [line for line in story_visits.lines_of(connection, visit) if since <= parse(line['created_at']) <= until]
        for line, answer in zip(lines, [*lines[1:], None]):
            if line['role'] == 'user':
                replied = answer['text'] if answer and answer['role'] != 'user' else ''
                found.append({'source_id': line['id'], 'place': place_told(visit), 'at': line['created_at'],
                              'said': line['text'], 'reply': replied})
    return found


def place_told(visit: dict) -> str:
    """Where a visit was, as the companion is told it."""
    if story_visits.at_theirs(visit):
        return 'your place'
    return "the user's place" if visit['place_name'] == story_visits.AT_YOURS else visit['place_name']


# With someone who was not a companion yet -------------------------------------------------------------------

def met_passages(connection, person: dict) -> list[dict]:
    """The exchanges with someone met in the Story, by their story_people row."""
    since, until = parse(person['first_met_at']) - SLACK, parse(person['last_met_at']) + SLACK
    sheet = {'full': person['name'], 'name': person['name'].split()[0]}
    rows = [row for row in many(
        connection, "SELECT line.id, line.text AS said, line.created_at, line.city_id, line.place_id, line.private_for, "
        'reply.text AS reply, reply.met FROM story_messages line JOIN story_messages reply ON reply.reply_to=line.id AND '
        "reply.role='narrator' AND reply.status='complete' WHERE line.role='user' AND line.hidden=0 ORDER BY line.seq")
        if since <= parse(row['created_at']) <= until]
    theirs = [index for index, row in enumerate(rows) if there(person['key'], sheet, row)]
    with_them = set(theirs)
    for first, second in zip(theirs, theirs[1:]):  # "He laughs": the same talk, without the name.
        between = rows[first:second + 1]
        if second - first <= BETWEEN + 1 and len({row['place_id'] for row in between}) == 1:
            with_them.update(range(first, second))
    names = {}
    return [{'source_id': row['id'], 'place': place_name(connection, row, names), 'at': row['created_at'],
             'said': row['said'], 'reply': row['reply']}
            for index, row in enumerate(rows) if index in with_them and row['private_for'] in (None, f"person:{person['key']}")]


def there(person_key: str, sheet: dict, row: dict) -> bool:
    return person_key in decode(row['met']) if row['met'] else spoken_of(sheet, row['reply'])


def place_name(connection, row: dict, names: dict) -> str:
    """The place a line was said at, or '' for one the city no longer has, or somebody's home."""
    from companion import story  # Imported here: it reads this module.
    where = (row['city_id'], row['place_id'])
    if row['place_id'] == story.HOME:
        return "the user's place"
    if where not in names:
        place = story.place_of(connection, story.city_data(connection, row['city_id']), row['place_id'])
        names[where] = '' if place is None or place.get('host') else place['name']
    return names[where]


# Kept when the pages are cleared ------------------------------------------------------------------------------

def keep(connection) -> None:
    """The pages are about to be cleared: what was said on them stays remembered."""
    for visit in many(connection, 'SELECT DISTINCT companion_id, timeline_id FROM story_visits WHERE said>0'):
        save(connection, key(visit['companion_id']), visit['timeline_id'],
             visit_passages(connection, visit['companion_id'], visit['timeline_id']))
    for person in story_people.known(connection).values():
        save(connection, person['key'], '', met_passages(connection, person))


def save(connection, owner: str, timeline_id: str, found: list[dict]) -> None:
    connection.executemany(
        'INSERT OR IGNORE INTO story_passages (owner, timeline_id, source_id, place, at, said, reply) VALUES '
        '(?, ?, ?, ?, ?, ?, ?)', [(owner, timeline_id, item['source_id'], item['place'], item['at'], item['said'],
                                   item['reply']) for item in found])


def saved(connection, owner: str, timeline_id: str = '') -> list[dict]:
    return many(connection, 'SELECT * FROM story_passages WHERE owner=? AND timeline_id=? ORDER BY at, rowid',
                (owner, timeline_id))


# What memory search looks through -------------------------------------------------------------------------------

def passages(connection, companion: dict, in_scene: bool = False) -> list[dict]:
    """Every exchange this companion remembers from the Story, oldest first, as memory search reads one: {id, day, text},
    with the `line` it is told as and the user's words (`said`). In a scene, the ones it already has in front of it are
    left out (`in_scene`)."""
    if not ACTIVE or not story_visits.counts(connection):
        return []
    skip, companion_id, timeline_id = left_out(connection, companion['id']), companion['id'], companion['active_timeline_id']
    found = [told(companion, item, TOLD, ANSWERED, story_visits.LINE_CHARS) for item in (
        *saved(connection, key(companion_id), timeline_id), *visit_passages(connection, companion_id, timeline_id))]
    person = optional(connection, 'SELECT p.* FROM story_people p JOIN companions c ON c.townsfolk_key=p.key WHERE c.id=?',
                      (companion_id,))
    if person:
        since = parse(person['first_met_at']) - SLACK
        found += [told(companion, item, TOLD_MET, NARRATED, TOLD_CHARS) | {'met': True} for item in (
            *saved(connection, person['key']), *met_passages(connection, person)) if parse(item['at']) >= since]
    stay = in_scene and optional(connection, 'SELECT joined_at FROM story_cast WHERE companion_id=?', (companion_id,))
    kept = {item['id']: item for item in found if item['source_id'] not in skip
            and not in_character.out_of_character(item['said']) and not (stay and item['at'] >= stay['joined_at'])}
    return sorted(kept.values(), key=lambda item: item['at'])


def told(companion: dict, item: dict, words: str, answer: str, length: int) -> dict:
    from companion.memory.context import stated_text  # Imported here: it reads this module.
    timezone = companion['version']['timezone']
    said, reply = story_visits.clipped(item['said']), story_visits.clipped(item['reply'], length=length)
    line = words.format(place=f" at {item['place']}" if item['place'] else '', when=stated_text(item['at'], timezone),
                        said=said, reply=answer.format(reply=reply) if reply else '')
    return {'id': f"story-{item['source_id']}-{companion['id']}", 'source_id': item['source_id'], 'at': item['at'],
            'day': parse(item['at']).astimezone(zone(timezone)).date().isoformat(), 'said': said,
            'text': f"The user: {said}{answer.format(reply=reply) if reply else ''}", 'line': line}


def unsaid(found: list[dict], notes: list[str]) -> list[dict]:
    """The exchanges the notes for this reply do not already hold, word for word (companion/story_visits.py)."""
    held = '\n'.join(notes)
    return [item for item in found if f"The user: {item['said']}" not in held]


def opening(found: list[dict], messages: list[dict]) -> list[tuple[str, str]]:
    """(id, line) of the end of the last meeting, for someone met in the Story whose chat has only begun."""
    if sum(message['role'] == 'user' for message in messages) >= NEW_CHAT:
        return []
    return [(item['id'], item['line']) for item in found if item.get('met')][-OPENING:]
