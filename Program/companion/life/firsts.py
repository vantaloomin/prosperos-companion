"""Firsts between the two of them, noticed by rule and kept as a shared memory (1.6.1, tester 2026-12-08: "none of
our first kiss or the 'we are a couple now' registered as a memory").

Time in person leaves one memory for the outing ("Went out together for dinner"), and what is acted out there is
not something the memory model keeps (companion/memory/suggest.py leaves roleplay out). So the moments a couple
would remember are read by rule, no model:

- The first kiss: while the two are together in person (out, at one of their places, or in a Story scene), a line
  of either of them in which they kiss. A kiss on the cheek or the hand, one only wished for, asked for, imagined or
  talked about, and words said out loud ("Kiss me") are not it. It is kept once for each companion: "Mira and you
  kissed for the first time at Lupa."
- Starting to date and becoming a couple (companion/life/steps.py): "Mira and you became a couple."

The user reads them on Memories, where they can edit or delete them like any other; the companion is told them the
other way round (companion/memory/records.py `as_told`).
"""
import re
from datetime import datetime

from companion.clock import stamp
from companion.database import optional

ACTIVE = True
KISS_SUBJECT = 'First kiss with {name}'
KISS_VALUE = '{name} and you kissed for the first time{where}.'
DATING_SUBJECT = 'Started dating {name}'
DATING_VALUE = '{name} and you started dating.'
COUPLE_SUBJECT = 'Became a couple with {name}'
COUPLE_VALUE = '{name} and you became a couple.'

QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
SENTENCE = re.compile(r'(?<=[.!?…])\s+|\n+|\*\s*\*')
KISS = re.compile(r"\b(?:kiss(?:es|ed|ing)?|lips (?:meet|met|touch|touched|brush|brushed|find|found|press|pressed)|"
                  r"(?:presses|pressed|press) (?:his|her|their|my|your) lips (?:to|against) (?:yours|his|hers|theirs|"
                  r"mine))\b", re.IGNORECASE)
# A peck that is not a first kiss.
ELSEWHERE = re.compile(r"\b(?:cheeks?|forehead|hands?|knuckles|temple|brow|nose|head|hair|shoulder|fingers?|palm|wrist|"
                       r"air[- ]kiss)\b", re.IGNORECASE)
# Before the kiss in its sentence: it is wished for, asked for, held back, imagined or remembered, not happening.
NOT_NOW = re.compile(r"\b(?:\w+'d|wants?|wanted|wanna|could|can|may|might|almost|nearly|about to|going to|gonna|will|would|"
                     r"should|shall|if|imagin\w+|think\w*|thought|dream\w*|wish\w*|hop\w+|don'?t|doesn'?t|didn'?t|do not|"
                     r"does not|did not|never|not|won'?t|wouldn'?t|can'?t|couldn'?t|let me|instead of|rather than|without|"
                     r"before|blow\w*|remember\w*|yesterday|last (?:night|time|week)|earlier|ago|first time we|when we)\b"
                     r"[^.!?]*$", re.IGNORECASE)
# After it: a kiss told about, not one happening ("we kissed last night").
TOLD_AFTER = re.compile(r"\b(?:yesterday|last (?:night|time|week)|earlier|ago|the other (?:day|night)|back then|that "
                        r"(?:night|day|time))\b", re.IGNORECASE)
# Who it is between: the two of them ("kisses you", "I kiss her", "their lips meet"), not "the couple at the next table".
THEM = re.compile(r"\b(?:you|your|yours|him|her|hers|them|their|they|we|us|our)\b", re.IGNORECASE)
# Asked for, not done: "Kiss me.", "Please, kiss me", "Just kiss me already".
ASKED = re.compile(r"(?:^|[,;:]|\b(?:please|just|now|so))[\s*]*$", re.IGNORECASE)
NEAR = 40  # How far after the kiss its place is named: "kisses the back of her hand".


def kissed(text: str, name: str = '') -> bool:
    """Whether a line has the two of them kiss, right there: read from what is done, never from what is said.
    `name` is the companion's first name, for a line that names them ("I kiss Mira")."""
    for sentence in SENTENCE.split(QUOTED.sub(' ', (text or '').replace('’', "'"))):
        found = KISS.search(sentence)
        if found and not sentence.rstrip(' *').endswith('?') and between(sentence, name) and here_and_now(sentence, found):
            return True
    return False


def between(sentence: str, name: str) -> bool:
    return bool(THEM.search(sentence) or (name and re.search(rf'\b{re.escape(name)}\b', sentence, re.IGNORECASE)))


def here_and_now(sentence: str, found: re.Match) -> bool:
    after = sentence[found.end():]
    if found.group().lower() == 'kiss' and after.lstrip().lower().startswith('me') and ASKED.search(sentence[:found.start()]):
        return False
    return not NOT_NOW.search(sentence[:found.start()]) and not ELSEWHERE.search(after[:NEAR]) and \
        not TOLD_AFTER.search(after)


def first_name(companion: dict) -> str:
    return companion['version']['definition']['name'].split()[0]


def allowed(companion: dict) -> bool:
    from companion.world import intimacy
    definition = companion['version']['definition']
    return ACTIVE and bool(companion.get('active_timeline_id')) and definition.get('relationship') != 'family' and \
        not intimacy.reads_as_minor(definition)


def known(connection, companion: dict, subject: str) -> bool:
    """Whether it was kept before and is still there in any form (edited, ended, set aside). One the user deleted
    is gone for good, so a kiss read wrongly can be deleted and the real first one is still noticed."""
    from companion.memory.records import subject_key
    subject = subject.format(name=first_name(companion))
    return optional(connection, 'SELECT 1 FROM memories WHERE companion_id=? AND timeline_id=? AND subject_key=?',
                    (companion['id'], companion['active_timeline_id'], subject_key(subject))) is not None


def keep(connection, companion: dict, subject: str, value: str, timestamp: str, sources=()) -> dict | None:
    """The shared memory of a first, once for each companion."""
    from companion.memory import records
    name = first_name(companion)
    if known(connection, companion, subject):
        return None
    fields = {'layer': 'shared_experience', 'subject': subject.format(name=name), 'value': value.replace('{name}', name),
              'stated_at': timestamp, 'applies_from': None, 'applies_until': None}
    memory, created = records.insert(connection, companion, fields, now=timestamp, origin='automatic', sources=sources)
    return memory if created else None


def first_kiss(connection, companion: dict, text: str, place: str, now: datetime, sources=()) -> dict | None:
    """A line said or done while the two are together in person: their first kiss, if it has one."""
    if not allowed(companion) or not kissed(text, first_name(companion)):
        return None
    where = f' at {place}' if place else ''
    return keep(connection, companion, KISS_SUBJECT, KISS_VALUE.replace('{where}', where), stamp(now), sources)


def note(connection, message: dict, companion: dict, now: datetime) -> dict | None:
    """A chat message of either of them, read while they are together in person (companion/life/together.py)."""
    from companion.life import together
    if message.get('status', 'complete') != 'complete' or not allowed(companion) or \
            not kissed(message['text'], first_name(companion)):
        return None
    outing = together.together_now(connection, companion, now)
    if not outing and not together.in_person(connection, companion, now):
        return None
    place = (outing or {}).get('place', {}).get('name') or ''
    # "Your place" and "Mira's place" read as they are; a place in town goes by its name.
    place = place[0].lower() + place[1:] if place.startswith('Your ') else place
    return first_kiss(connection, companion, message['text'], place, now, (message['id'],))


def dating(connection, companion: dict, timestamp: str) -> dict | None:
    """The two of them started dating by what was said, and are not a couple yet."""
    return keep(connection, companion, DATING_SUBJECT, DATING_VALUE, timestamp) if allowed(companion) else None


def couple(connection, companion: dict, timestamp: str) -> dict | None:
    """The two of them became a couple by what was said (companion/life/steps.py)."""
    return keep(connection, companion, COUPLE_SUBJECT, COUPLE_VALUE, timestamp) if allowed(companion) else None
