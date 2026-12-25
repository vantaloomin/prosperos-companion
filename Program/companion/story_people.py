"""The people the user has met in their own story (Story mode, docs/story.md), kept apart from every companion.

Someone present in the scene is met once their name comes up: the narrator voices them giving it, or the
user uses it. Each local day they come up counts as one meeting, and an evening that runs past midnight is still the
one it began as (`same_evening`). A few sentences of the story about them
are kept as notes, so the narrator remembers them the next time they are in the scene, however far back
the story has been trimmed. Townsfolk keep no memories of their own; this is the user's side only.

Bystanders (tester, 2026-12-06: the diners around a date knew the user, and not the companion sitting with them):
while a companion is in the scene the narrator only sets the place around the two of them (story_cast.BESIDE), so
someone it merely names has not met anyone. There they are met once the user uses their name or a sentence that
names them has speech in it (`voiced`). And whoever the user does meet with a companion there has met the companion
too (`along`): read from when the meetings and the companion's time in the scene were (companion/story_visits.py),
so nothing more is kept.
"""
import re
from datetime import date, timedelta

from companion import story_forget
from companion.clock import parse
from companion.database import decode, encode, many, optional

# Midnight does not end an evening: someone who came up this recently the day before is still being met.
EVENING_GAP = timedelta(hours=6)
NOTES = 8
NOTE_CHARS = 240
SENTENCE = re.compile(r'[^.!?\n]+[.!?]["”’)]?')
# Speech marks: a sentence with one has someone talking. A straight or closing single one is an apostrophe too.
SPEECH = re.compile('["“”‘«»„「」『』]')


def known(connection) -> dict[str, dict]:
    return {row['key']: row | {'notes': decode(row['notes'])} for row in many(
        connection, 'SELECT * FROM story_people ORDER BY last_met_at DESC')}


def became(connection) -> set[str]:
    """The keys of everyone who is a companion now: the Story has them as one (companion/story_cast.py), never as a
    townsperson beside themself. The primary tester's Yasuo was listed twice (2026-12-24)."""
    return {row['townsfolk_key'] for row in many(connection, 'SELECT townsfolk_key FROM companions '
                                                 "WHERE COALESCE(townsfolk_key, '')!=''")}


def named(sheet: dict, text: str) -> bool:
    """Their given name (or full name) as a word in the text, capitalized as a name is."""
    return any(name and re.search(rf'(?<![\w-]){re.escape(name)}(?![\w-])', text)
               for name in (sheet.get('full'), sheet.get('name')))


def about(sheet: dict, text: str, limit: int = 2) -> list[str]:
    """The sentences of the text that name them, trimmed for the notes."""
    found = [sentence.strip() for sentence in SENTENCE.findall(text) if named(sheet, sentence)]
    return [sentence if len(sentence) <= NOTE_CHARS else sentence[:NOTE_CHARS - 1].rstrip() + '…'
            for sentence in found[:limit]]


def same_evening(row: dict, now: str, day: date) -> bool:
    """Whether this is still the meeting that began the day before (tester, 2026-12-24: together from 22:00 to 1:00
    read "Met twice")."""
    return day - date.fromisoformat(row['last_day']) == timedelta(days=1) and \
        timedelta(0) <= parse(now) - parse(row['last_met_at']) <= EVENING_GAP


def mend_evenings(connection) -> None:
    """Evenings counted twice before 1.7.1 count once. Only the certain ones: two meetings in all, with no more than
    EVENING_GAP from the first to the last of it, which `meet` no longer counts as two. So it can run at
    every start and changes nothing it should not."""
    connection.execute(
        "UPDATE story_people SET meetings=1, last_day=date(last_day, '-1 day') WHERE meetings=2 AND "
        '(julianday(last_met_at) - julianday(first_met_at)) * 24 BETWEEN 0 AND ?',
        (EVENING_GAP / timedelta(hours=1),))


def meet(connection, sheet: dict, city_id: str, now: str, day: date, notes=()):
    """Record that the user met this person (again): one meeting per local day, or per evening past
    midnight, the newest notes kept.
    Other features that put the user with someone in the story (a date, say) call this too."""
    row = optional(connection, 'SELECT * FROM story_people WHERE key=?', (sheet['key'],))
    if row is None:
        story_forget.met_again(connection, sheet['key'])  # Someone the user chose to forget starts anew.
        connection.execute(
            'INSERT INTO story_people (key, city_id, name, first_met_at, last_met_at, last_day, meetings, notes) '
            'VALUES (?, ?, ?, ?, ?, ?, 1, ?)', (sheet['key'], city_id, sheet['full'], now, now, day.isoformat(),
                                                 encode([note for note in notes][-NOTES:])))
        return
    kept = decode(row['notes'])
    kept += [note for note in notes if note not in kept]
    if same_evening(row, now, day):
        day = date.fromisoformat(row['last_day'])  # So that the day after midnight can still have its own meeting.
    connection.execute('UPDATE story_people SET last_met_at=?, last_day=?, meetings=meetings+?, notes=? WHERE key=?',
                       (now, day.isoformat(), int(row['last_day'] != day.isoformat()), encode(kept[-NOTES:]),
                        sheet['key']))


def voiced(sheet: dict, text: str) -> bool:
    """Whether the narrator has them speak, or someone speak to them by name: a sentence that names them has speech
    in it (`"I'm Dana," she says.`), not only what they are doing across the room."""
    return any(named(sheet, sentence) and SPEECH.search(sentence) for sentence in SENTENCE.findall(text))


def note_exchange(connection, people: list[dict], city_id: str, said: str, reply: str, now: str, day: date,
                  beside: bool = False):
    """After the narrator's reply: everyone present whose name came up has met the user. `beside` a companion, the
    people the narrator only names are bystanders: the user's own words or the narrator's voice for them count."""
    for person in people:
        sheet = person['sheet']
        if named(sheet, said) or (voiced(sheet, reply) if beside else named(sheet, reply)):
            meet(connection, sheet, city_id, now, day, about(sheet, reply))


def along(connection, companion: dict) -> dict[str, str]:
    """{key: place} for the people the user met while this companion was in the scene with them: the companion was
    there, so they have met too. By the first and the latest meeting, the place of the earliest one."""
    rows = many(connection, 'SELECT person.key, visit.place_name FROM story_people person JOIN story_visits visit ON '
                'visit.companion_id=? AND visit.timeline_id=? AND '
                "(person.first_met_at BETWEEN visit.started_at AND COALESCE(visit.ended_at, '9') OR "
                "person.last_met_at BETWEEN visit.started_at AND COALESCE(visit.ended_at, '9')) "
                'ORDER BY visit.started_at DESC', (companion['id'], companion['active_timeline_id']))
    return {row['key']: row['place_name'] for row in rows}


def reworded(connection, row: dict, sheet: dict, old: str, new: str) -> None:
    """A reply's wording was changed by the user (companion/story_again.py): the sentences kept from the old wording
    go, and what the new wording says of them stands in their place. `row` is theirs from `known`."""
    gone, said = about(sheet, old), about(sheet, new)
    kept = [note for note in row['notes'] if note not in gone]
    if len(kept) == len(row['notes']):
        return  # Nothing of this reply was kept about them.
    at = next(index for index, note in enumerate(row['notes']) if note in gone)
    at = len([note for note in row['notes'][:at] if note not in gone])
    notes = kept[:at] + [note for note in said if note not in kept] + kept[at:]
    connection.execute('UPDATE story_people SET notes=? WHERE key=?', (encode(notes[-NOTES:]), row['key']))


def remembered(row: dict | None) -> str:
    """What the narrator is told about someone the user has met, or '' for a stranger."""
    if not row:
        return ''
    times = 'once' if row['meetings'] == 1 else 'twice' if row['meetings'] == 2 else f"{row['meetings']} times"
    notes = ' '.join(row['notes'][-4:])
    return f" The user has met them {times} and knows their name; last on {row['last_day']}." + \
        (f' From before: {notes}' if notes else '')
