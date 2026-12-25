"""Moods (Feature Hit List #14, wave E, widened to every companion): how each companion feels right now, in group
chats and in their own chat with the user, who they're not speaking to, and walking out (docs/group-chat.md, "Moods").

Every companion has at most one current mood (`moods`): a feeling (calm, happy, excited, annoyed, hurt, angry,
anxious, sad, and since 1.6 lonely, proud, nervous, content, wistful), an intensity from 1 to 3 and, for some, who it
is about. All by rules, never a model:

- Events lead. Finding out a secret that was kept from them (companion/secrets.py) hurts, toward whoever it is
  about: hurt 2, or furious (angry 3) for someone with a temper. A storyline beat of their own that turned out badly
  today leaves them sad, and a good one happy, when nothing else is going on.
- A reply nudges it: a sentence of their own that names a feeling and another member ("honestly I'm so annoyed
  with Sally") moves that feeling toward that person one step, never past 2 (angry replies alone never reach
  furious, so two members can't talk each other into walking out). Negations, quotes, "lol" and "jk" don't count,
  and it is at most one step a reply.
- Their own day sets it when nothing else has (`day_moods`): a bad storyline beat, a mood mark from the consequence
  engine, their day going off plan. Everyday moods stay mild.
- The user's words move it a step (`from_user`): care or an apology lifts a low mood, words that sting build up by
  the Rough patches slider (`stung`: a bit irritable first on true to life, then a little hurt, angry only with a
  temper), and teasing never stings (`teasing`). How hard they land fits who hears them (`landing`, 1.6): their
  stress and warmth sliders, how close the two are, and Their moods on deeply felt. It never goes past the ladder. Their own chat gets it as a per-reply note (`chat_lines`) that
  colors their tone.
- Talking it through clears it (`from_reply`): when they are upset with the user and their own reply says it's
  alright now ("I understand", "we're good", the phrases that accept an apology), it's made up and they're calm.
- It fades a step every `FADE` and resets overnight, their time.
- Big things linger (Hit List #92, "Their moods" on true to life and up): a mood from a big event (finding out a
  secret, losing a job, a promotion, a breakup, a hard turn in a storyline; `since` on the mood, and
  companion/life/lingering.py for the ones read from their life) holds through the day, carries over a night or two
  and drops a step each morning. Everyday moods still clear overnight.
- Under it sits a background mood that lasts days and has a cause (companion/life/background_mood.py): a slammed
  week, a cold, money tight, a grey week, or a good stretch. Hidden values shows it with its cause, and their own
  chat gets it as a second line (`chat_lines`) that gives them a true reason when asked how they are.
- Five quieter shades come from their own day (companion/life/shades.py): nervous before an exam, a review or the
  user meeting their people; proud after a milestone or a promotion; wistful on an anniversary; lonely after a quiet
  stretch; content on an easy evening. Content is tracked and shown but never sent to a chat (`UNSAID`).
- Settings > Realism > In chat > Their moods (`level`, life_settings.moods_realism) scales it: off, always even;
  light, mild moods that clear overnight and no background mood, as before 1.6; true to life; deeply felt, where
  moods linger a morning longer and the background mood sets in sooner.
- Only someone with a temper gets angry: a temper the user wrote into their character ("hot-tempered", "quick to
  anger"), or the temper flaw a townsperson came with. Anyone else tops out at annoyed or hurt.

What it does, the ladder:
- annoyed: their replies stay short;
- hurt or angry at 2 or more toward someone here: they ignore them. They are never picked to answer them, their
  prompt says "You're not speaking to Sally right now", and a reply that still names Sally is written once more;
- furious toward someone here for `WALK_OUT_REPLIES` replies, or two people furious at each other (the one with
  the stronger temper goes first): they walk out ("Billy left the group."), only when the group's "People can walk
  out" switch is on (off by default). They can be added back once they're no longer angry; until then Add says why.

Moods are a hidden value: the people panel and Today show them only with the workspace's `show_moods` on.
"""
import random
import re
from datetime import date, timedelta
from functools import cache

from companion import consequences
from companion.characters import by_id, made_from
from companion.clock import parse, stamp, zone
from companion.database import decode, many, optional
from companion.life import pets, storylines
from companion.world import perception

FEELINGS = ('calm', 'happy', 'excited', 'annoyed', 'hurt', 'angry', 'anxious', 'sad', 'lonely', 'proud', 'nervous',
            'content', 'wistful')
# Tracked and shown in Hidden values, never sent to a chat: content reads the same as no mood at all (the 1.6 wording
# test), so its line would be tokens for nothing.
UNSAID = ('calm', 'content')
FADE = timedelta(hours=3)
# Their moods (Settings > Realism > In chat): off, light, true to life (the default), deeply felt.
OFF, LIGHT, TRUE_TO_LIFE, DEEPLY_FELT = range(4)
DEFAULT_LEVEL = TRUE_TO_LIFE
WALK_OUT_REPLIES = 3
NUDGE_LIMIT = 2
IGNORES = ('hurt', 'angry')
IGNORE_LEVEL = 2
# How a reply's words name a feeling; longer phrases first.
WORDS = (
    ('angry', r'angry|mad at|furious|pissed|livid'),
    ('hurt', r'hurt|upset with|let down|betrayed'),
    ('annoyed', r'annoyed|irritated|fed up|sick of|over it'),
    ('anxious', r'worried|anxious|nervous'),
    ('excited', r'excited|thrilled|can\'t wait'),
    ('happy', r'happy|glad|grateful'),
    ('sad', r'sad|miss'),
)
NEGATION = re.compile(r"\b(?:not|never|isn't|aren't|wasn't|don't|didn't|no)\b", re.IGNORECASE)
JOKING = re.compile(r'\b(?:lol|lmao|jk|haha\w*|kidding)\b|["“”]', re.IGNORECASE)
SENTENCE = re.compile(r'(?<=[.!?])\s+|\n+')
TEMPER = re.compile(r"\b(?:hot[- ]?tempered|short[- ]tempered|quick[- ]tempered|bad[- ]tempered|(?:a|her|his|their|"
                    r"short|quick|bad|fiery|explosive) temper|hot[- ]?headed|quick to anger|easily angered|"
                    r"flies off the handle|volatile)\b", re.IGNORECASE)
SHEET_FIELDS = ('identity', 'personality', 'voice', 'background', 'flaws')
ADVERB = {1: 'a bit ', 2: '', 3: 'really '}
PREPOSITION = {'annoyed': 'with', 'hurt': 'by', 'angry': 'at', 'happy': 'with', 'excited': 'about',
               'anxious': 'about', 'sad': 'about', 'lonely': 'without', 'proud': 'of', 'nervous': 'about',
               'content': 'with', 'wistful': 'about'}


# Who has a temper ----------------------------------------------------------------------------------------

def temper(connection, key: str) -> int:
    """How strong a member's temper is: 0 without one. The user's words on the character, or the temper flaw a
    companion made from a townsperson came with."""
    companion_id = key.removeprefix('companion:') if key.startswith('companion:') else None
    companion = by_id(connection, companion_id) if companion_id else None
    if companion is None:
        return 0
    definition = companion['version']['definition']
    text = ' '.join(' '.join(value) if isinstance(value, list) else str(value or '')
                    for value in (definition.get(field) for field in SHEET_FIELDS))
    found = sum(1 for match in TEMPER.finditer(text) if not NEGATION.search(text[max(0, match.start() - 12):match.start()]))
    if made_from(companion) and perception.for_companion(companion['id'], definition)['picks'].get(
            'flaw') == 'temper':
        found += 1
    return found


def capped(feeling: str, intensity: int, has_temper: bool) -> tuple[str, int]:
    """Anger needs a temper; without one it is hurt, at most 2."""
    if feeling == 'angry' and not has_temper:
        return 'hurt', min(intensity, 2)
    return feeling, max(1, min(intensity, 3))


# Reading and writing ----------------------------------------------------------------------------------------

def level(connection) -> int:
    """The Their moods slider: 0 off, 1 light, 2 true to life, 3 deeply felt."""
    row = optional(connection, 'SELECT moods_realism FROM life_settings WHERE id=1')
    return row['moods_realism'] if row and row['moods_realism'] in range(4) else DEFAULT_LEVEL


def lingers(chosen: int) -> bool:
    """Whether big things carry over a night at this level."""
    return chosen >= TRUE_TO_LIFE


def eased(nights: int, chosen: int) -> int:
    """How many steps a lingering mood has dropped after this many nights: one each morning, and on deeply felt the
    first morning leaves it as it was."""
    return max(0, nights - 1) if chosen >= DEEPLY_FELT else nights


def local_day(connection, key: str, instant) -> str:
    companion = by_id(connection, key.removeprefix('companion:')) if key.startswith('companion:') else None
    timezone = zone(companion['version']['timezone']) if companion else zone('UTC')
    return instant.astimezone(timezone).date().isoformat()


def stored(connection, key: str, now) -> dict | None:
    """The mood as it stands now. An everyday one fades a step per FADE since it last changed and is gone overnight;
    one from something big (`since`) holds through the day and drops a step each morning. None with moods off."""
    row = optional(connection, 'SELECT * FROM moods WHERE holder=?', (key,))
    chosen = level(connection)
    if row is None or not chosen:
        return None
    nights = (date.fromisoformat(local_day(connection, key, now)) - date.fromisoformat(row['day'])).days
    lasting = bool(row['since']) and lingers(chosen) and row['feeling'] != 'calm'
    if nights < 0 or nights and not lasting:
        return None
    if row['feeling'] == 'calm':
        return row  # Cheered up: it lasts the day.
    if lasting:
        intensity = row['intensity'] - eased(nights, chosen)
    else:
        # Words that landed hard (`landing`) take twice as long to fade.
        intensity = row['intensity'] - int((now - parse(row['updated_at'])) / (FADE * (2 if row['weight'] else 1)))
    return {**row, 'intensity': intensity} if intensity > 0 else None


SHIFT_FEELINGS = {'cancelled': 'sad', 'over': 'annoyed', 'late': 'annoyed', 'came_up': 'anxious', 'drop_by': 'happy'}


def day_moods(connection, companion: dict, now) -> list[dict]:
    """How their own day leaves them, mildest last: a storyline beat today (a bad one leaves them sullen, a good
    one brighter), how an outcome left them (the consequence engine's mood marks, not the ones about the user),
    then their day going off plan."""
    key, today = f"companion:{companion['id']}", storylines.local_today(companion, now)
    found = []
    for item in storylines.visible(connection, companion, now):
        if item.get('with_you'):
            continue  # Told with "you" for the user (companion/life/shared_storylines.py); left out here.
        beat = next((beat for beat in reversed(item['beats']) if beat['on'] == today.isoformat()), None)
        if beat and beat['tone'] in ('good', 'bad') and item['story'] not in ('secret_couple', 'family_secret'):
            found.append((('sad', 2) if beat['tone'] == 'bad' else ('happy', 1), beat['text'].rstrip('.')))
    for row in consequences.active(connection, companion['active_timeline_id'], today.isoformat(), 'mood', key):
        if not row['told']:
            found.append((('sad', 1) if row['amount'] < 0 else ('happy', 1), row['note'].rstrip('.')))
    for pet, died in pets.losses(connection, companion['active_timeline_id'], today):
        # Losing a pet weighs most that day and lingers a few days after.
        found.append((('sad', 2 if died == today else 1), f"{first_of(companion)}'s {pets.label(pet['kind'])} "
                      f"{pet['name']} died"))
    from companion.life import loss
    found += loss.moods(connection, companion, now)  # Grief: sad while it is raw or heavy.
    for row in many(connection, "SELECT block FROM life_agenda WHERE timeline_id=? AND subject='companion' "
                    "AND local_date=? AND status='happened' ORDER BY starts_at DESC", (companion['active_timeline_id'],
                                                                                        today.isoformat())):
        shift = decode(row['block']).get('shift') or {}
        if shift.get('key') in SHIFT_FEELINGS and shift.get('text'):
            text = shift['text'].format(friend=(shift.get('friend') or {}).get('name', 'a friend'))
            found.append(((SHIFT_FEELINGS[shift['key']], 1), f'{first_of(companion)} {text}'))
    moods = [{'holder': key, 'feeling': feeling, 'intensity': intensity, 'target': None, 'reason': reason,
              'furious_replies': 0, 'since': None} for (feeling, intensity), reason in found]
    from companion.life import lingering, shades
    chosen = level(connection)
    # Big things from the last days, then the quieter shades of today (lonely, proud, nervous, content, wistful).
    return moods + lingering.moods(connection, companion, now, chosen) + shades.moods(connection, companion, now, chosen)


def first_of(companion: dict) -> str:
    name = companion['version']['name']
    return name.split()[0] if name.split() else name


def from_today(connection, key: str, now) -> dict | None:
    """With nothing else going on: how their own day leaves them (`day_moods`), the strongest first."""
    companion = by_id(connection, key.removeprefix('companion:')) if key.startswith('companion:') else None
    if companion is None or not level(connection):
        return None
    found = day_moods(connection, companion, now)
    return max(found, key=lambda mood: mood['intensity']) if found else None


def current(connection, key: str, now) -> dict | None:
    """Someone's mood right now, or None for calm."""
    return stored(connection, key, now) or from_today(connection, key, now)


def save(connection, key: str, feeling: str, intensity: int, target: str | None, reason: str, now,
         since: str | None = None, weight: int = 0):
    """Sets someone's mood. `since` marks one from something big, as the local day it began (True for today): it
    lingers over a night or two (`stored`). `weight` 1 marks one the user's words left on someone they land hard on
    (`landing`): it fades half as fast. Nothing is kept with moods off."""
    if not level(connection):
        return
    feeling, intensity = capped(feeling, intensity, temper(connection, key) > 0)
    today = local_day(connection, key, now)
    connection.execute(
        'INSERT INTO moods (holder, feeling, intensity, target, reason, day, furious_replies, updated_at, since, '
        'weight) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?) ON CONFLICT(holder) DO UPDATE SET feeling=excluded.feeling, '
        'intensity=excluded.intensity, target=excluded.target, reason=excluded.reason, day=excluded.day, '
        'furious_replies=0, updated_at=excluded.updated_at, since=excluded.since, weight=excluded.weight',
        (key, feeling, intensity, target, reason[:300], today, stamp(now), today if since is True else since,
         int(weight > 0)))


def furious(mood: dict | None) -> bool:
    return bool(mood) and mood['feeling'] == 'angry' and mood['intensity'] >= 3


def ignores(mood: dict | None, other: str) -> bool:
    """Whether this mood means not speaking to `other`."""
    return bool(mood) and mood['target'] == other and mood['feeling'] in IGNORES and mood['intensity'] >= IGNORE_LEVEL


# Events ---------------------------------------------------------------------------------------------------

def found_out(connection, secret: dict, member: str, now):
    """`member` found out a secret that was kept from them: hurt, or furious with a temper, toward whoever it's
    about (the first person in it who is in the app)."""
    target = next((subject['key'] for subject in secret['subjects']
                   if subject.get('key') and subject['key'] != member), None)
    if target is None:
        return
    feeling, intensity = ('angry', 3) if temper(connection, member) else ('hurt', 2)
    # Something big: it lingers a night or two.
    save(connection, member, feeling, intensity, target, f"found out {secret['statement'].rstrip('.')}", now, since=True)
    from companion.life import rough_patches  # A secret about the user coming out can start a rough patch.
    rough_patches.found_out(connection, secret, member, now)


def feeling_in(sentence: str) -> str | None:
    for feeling, pattern in WORDS:
        found = re.search(rf"\b(?:{pattern})\b", sentence, re.IGNORECASE)
        if found and not NEGATION.search(sentence[:found.start()][-20:]):
            return feeling
    return None


def named(sentence: str, members: list[dict], author: str) -> str | None:
    for stay in members:
        if stay['member'] == author:
            continue
        words = {stay['name'], stay['name'].split()[0]}
        if any(re.search(rf'(?<!\w){re.escape(word)}(?!\w)', sentence, re.IGNORECASE) for word in words if word):
            return stay['member']
    return None


def nudge(connection, author: str, text: str, members: list[dict], now) -> bool:
    """A reply of theirs names a feeling and another member in one sentence: that feeling toward them moves a
    step, never past NUDGE_LIMIT. Returns whether it moved."""
    if not level(connection):
        return False
    for sentence in SENTENCE.split(text or ''):
        if JOKING.search(sentence):
            continue
        feeling, target = feeling_in(sentence), named(sentence, members, author)
        if feeling is None or target is None:
            continue
        mood = stored(connection, author, now)
        same = mood and mood['feeling'] == capped(feeling, 1, temper(connection, author) > 0)[0] \
            and mood['target'] == target
        if same and mood['intensity'] >= NUDGE_LIMIT:
            return False
        intensity = mood['intensity'] + 1 if same else 1
        name = next(stay['name'] for stay in members if stay['member'] == target)
        save(connection, author, feeling, intensity, target, f'said they were {feeling} {PREPOSITION[feeling]} '
             f'{name}', now, since=mood['since'] if same else None)
        return True
    return False


def counted(connection, author: str, now):
    """One more reply while furious."""
    if furious(stored(connection, author, now)):
        connection.execute('UPDATE moods SET furious_replies=furious_replies+1 WHERE holder=?', (author,))


def walking_out(connection, members: list[dict], now) -> dict | None:
    """Who walks out now, if anyone: two members furious at each other (the stronger temper first, ties by the
    seeded dice), or someone furious at a member here for WALK_OUT_REPLIES replies."""
    here = {stay['member']: stay for stay in members}
    moods = {member: stored(connection, member, now) for member in here}
    for member, mood in moods.items():
        if not furious(mood) or mood['target'] not in here:
            continue
        other = moods.get(mood['target'])
        if furious(other) and other['target'] == member:
            pair = sorted((member, mood['target']))
            strengths = [temper(connection, key) for key in pair]
            if strengths[0] == strengths[1]:
                return here[random.Random(f"walk:{'|'.join(pair)}").choice(pair)]
            return here[pair[strengths.index(max(strengths))]]
        if mood['furious_replies'] >= WALK_OUT_REPLIES:
            return here[member]
    return None


def blocked(connection, key: str, members: list[dict], now) -> str | None:
    """Why someone can't be added back yet: still angry at someone in the group."""
    mood = stored(connection, key, now)
    if mood and mood['feeling'] == 'angry' and mood['target'] in {stay['member'] for stay in members}:
        name = next(stay['name'] for stay in members if stay['member'] == mood['target'])
        companion = by_id(connection, key.removeprefix('companion:'))
        first = companion['version']['name'].split()[0] if companion else 'They'
        return f'{first} is still angry at {name}.'
    return None


# Showing it ----------------------------------------------------------------------------------------------

def text(mood: dict | None, labels: dict[str, str]) -> str:
    """"Seems angry at Sally", "Seems a bit sad"; "Seems calm" without a mood."""
    if not mood or mood['feeling'] == 'calm':
        return 'Seems calm'
    # Content is plain "Seems content": there is no being a bit content.
    adverb = '' if mood['feeling'] == 'content' else ADVERB[mood['intensity']]
    word = 'furious' if furious(mood) else f"{adverb}{mood['feeling']}"
    target = labels.get(mood['target']) if mood['target'] else None
    return f"Seems {word}" + (f" {'at' if mood['feeling'] == 'angry' else PREPOSITION[mood['feeling']]} {target}"
                              if target else '')


def view(connection, key: str, labels: dict[str, str], now) -> dict:
    """How someone seems right now, for the screens: `since` is the day a lingering mood began, when that was before
    today."""
    mood = current(connection, key, now)
    since = mood.get('since') if mood and mood['feeling'] != 'calm' else None
    return {'feeling': mood['feeling'] if mood else 'calm', 'intensity': mood['intensity'] if mood else 0,
            'text': text(mood, labels), 'reason': mood['reason'] if mood else None,
            'since': since if since and since < local_day(connection, key, now) else None,
            'ignoring': labels.get(mood['target']) if mood and ignores(mood, mood['target']) else None}


def lines(connection, speaker: str, members: list[dict], now) -> list[tuple[str, str]]:
    """The speaker's own mood for their group section, and who they're not speaking to."""
    mood = current(connection, speaker, now)
    if not mood or mood['feeling'] in UNSAID:
        return []
    labels = {stay['member']: stay['name'] for stay in members}
    target = labels.get(mood['target'])
    word = 'furious' if furious(mood) else f"{ADVERB[mood['intensity']]}{mood['feeling']}"
    about = f" {'at' if mood['feeling'] == 'angry' else PREPOSITION[mood['feeling']]} {target}" if target else ''
    result = [(f"mood:{mood['feeling']}:{mood['intensity']}:{mood['target']}",
               f"- Right now you feel {word}{about} (why: {mood['reason']}).")]
    if mood['feeling'] == 'annoyed':
        result.append(('mood:short', '- Keep your messages short while you feel this way.'))
    if target and ignores(mood, mood['target']):
        result.append((f"mood:ignoring:{mood['target']}", f"- You're not speaking to {target} right now; talk to the "
                       f"others, not to {target}."))
    return result


def ignored_named(connection, speaker: str, reply: str, members: list[dict], now) -> str | None:
    """The member a reply names although the speaker isn't speaking to them, if any."""
    mood = stored(connection, speaker, now)
    if not mood or not ignores(mood, mood['target']):
        return None
    stay = next((item for item in members if item['member'] == mood['target']), None)
    if stay and named(reply, [stay], speaker):
        return stay['name']
    return None


# One-to-one chats ---------------------------------------------------------------------------------------

USER = 'user'
# Words in the user's message, checked by rules: care lifts a low mood a step; words that sting hurt a step.
KIND = re.compile(r"\b(?:sorry|that sucks|that'?s rough|that'?s awful|(?:big )?hugs?|proud of you|here for you|"
                  r"love you|miss(?:ed)? you|you'?ve got this|you got this|are you ok(?:ay)?|what'?s wrong|"
                  r"want to talk|how was your day|how are you(?: doing| feeling)?|thinking (?:of|about) you|"
                  r"cheer up|you deserve)\b", re.IGNORECASE)
HURTFUL = re.compile(r"\b(?:shut up|leave me alone|go away|whatever|(?:i )?(?:don'?t|do not) care|hate you|"
                     r"you(?:'?re| are)? (?:so |such an? |an? |really )?(?:stupid|dumb|pathetic|annoying|boring|useless|"
                     r"idiot|loser)|(?:stupid|dumb|useless|pathetic) (?:bot|robot|ai|machine|app))\b", re.IGNORECASE)
# Said to them, not about something else: "go away", "leave me alone" and "shut up" only as an order, with nothing but a
# word like "ugh" or "just" before it ("my kids wouldn't leave me alone", "we should go away for the weekend").
ORDERS = ('shut up', 'go away', 'leave me alone', 'whatever')
ORDER_LEAD = re.compile(r"^\W*(?:(?:oh|ugh|god|omg|seriously|honestly|just|please|pls|so|well|fine|ok|okay|no|now|and|"
                        r"then|can you|could you|would you|will you|i said|i told you to)\W+)*$", re.IGNORECASE)
NOT_AIMED = {
    'go away': re.compile(r"\s+(?:for (?:the|a|an|\d)|to\b|together|somewhere|on (?:a|the|holiday|vacation)|this|next|"
                          r"with\b)", re.IGNORECASE),
    'whatever': re.compile(r"\W*\w", re.IGNORECASE),  # "whatever you want": only "whatever." on its own stings.
    "don't care": re.compile(r"\s+(?:what|which|where|when|how|who|if|whether|as long|either|for|much)\b", re.IGNORECASE),
    'hate you': re.compile(r"\s+(?:have|had|got|guys|to|can'?t|couldn'?t|need|missing|being|'re|are|were)\b", re.IGNORECASE),
}
# "I don't care" stings only on its own or about them: "I don't care.", "I don't care about you", "... anymore".
CARE_AIMED = re.compile(r"(?:\s+(?:about (?:you|us|this|that|it|any of (?:this|it))|any ?more|at all))*\s*(?:[.!]+\s*)?$",
                        re.IGNORECASE)
# Excited, not hurtful: "shut up, you got the job?!"
SURPRISED = re.compile(r"\?|\bno way\b|\bcongrat|\bamazing\b|\bomg\b", re.IGNORECASE)


def aimed(sentence: str, found: re.Match, text: str) -> bool:
    """Whether words that can sting are aimed at them in this sentence of the message `text`."""
    words = found.group(0).casefold().replace('do not', "don't").replace('dont', "don't")
    key = next((key for key in (*ORDERS, "don't care", 'hate you') if key in words), '')
    if key in ORDERS and not ORDER_LEAD.search(sentence[:found.start()]):
        return False
    if key == 'shut up' and SURPRISED.search(text):
        return False
    if key == "don't care" and not CARE_AIMED.match(sentence, found.end()):
        return False  # "I don't care, both sound great": only "I don't care." or "... about you" stings.
    after = NOT_AIMED.get(key)
    return not (after and after.match(sentence, found.end()))


def hurtful(text: str, pattern: re.Pattern = HURTFUL, negation: re.Pattern | None = None,
            skip: re.Pattern | None = None) -> str | None:
    """The sentence of the message whose words sting, aimed at them, if any; negations (and sentences `skip` finds,
    such as jokes) don't count."""
    for sentence in SENTENCE.split(text or ''):
        if skip and skip.search(sentence):
            continue
        for found in pattern.finditer(sentence):
            before = sentence[:found.start()]
            negated = negation.search(before.casefold()) if negation else NEGATION.search(before[-20:])
            if not negated and aimed(sentence, found, text):
                return sentence.strip()
    return None


LOW = ('sad', 'hurt', 'annoyed', 'angry', 'anxious', 'lonely', 'nervous')
# Without a temper, what the user says hurts at most this much: a bit cooler, never sulking or ignoring.
USER_LIMIT = 1
STYLE = {
    'sad': ('a little low today', "subdued and a bit sullen: shorter, quieter replies, less joking, though you "
            'still answer and still care'),
    'annoyed': ('a bit irritable', 'short-tempered: keep replies short'),
    'anxious': ('a bit on edge', 'distracted and on edge'),
    'hurt': ('a little hurt', 'hurt: cooler and more guarded'),
    'angry': ('irritated', 'angry: curt'),
    'happy': ('in a good mood', 'in a great mood: warmer and more playful'),
    'excited': ('excited', 'excited and eager to share'),
    # The five shades of 1.6 (companion/life/shades.py), in the words that passed the wording test.
    'lonely': ('a little lonely today', 'lonely: glad of the company and slower to let the conversation end'),
    'proud': ('quietly pleased with yourself', 'proud of yourself: lighter and surer than usual'),
    'nervous': ('a bit nervous', 'nervous: jumpy and scattered, your mind keeps going back to it'),
    'content': ('settled and at ease', 'content: unhurried and warm, with nothing to prove'),
    'wistful': ('a little wistful', 'wistful: softer and slower, half your mind on how things used to be'),
}
# The background mood's line, under the mood of the moment or on its own (companion/life/background_mood.py), and
# how each one leans.
UNDER = ('- {opening} been {label} (why: {cause}). It sits under whatever else you feel: {lean}. Leave it unsaid '
         'unless it comes up.')
UNDER_OPENING = {True: 'Under that, for a few days now, you have', False: 'For a few days now you have'}


def from_user(connection, key: str, text: str, now) -> bool:
    """The user's message nudges the companion's mood, by rules: words that sting hurt (anger needs a temper),
    care lifts a low mood a step back toward calm. At most one step a message; jokes, teasing and negations don't
    count. Returns whether it moved."""
    if not text or JOKING.search(text) or not level(connection):
        return False
    if sentence := hurtful(text):
        if teasing(connection, key, text, sentence):
            return False
        return stung(connection, key, now)
    mood = current(connection, key, now)
    if mood is None or mood['feeling'] not in LOW:
        return False
    if not KIND.search(text) and not (mood['target'] == USER and apologises(text)):
        return False
    # Care from someone whose words land hard lifts it two steps.
    left = mood['intensity'] - (2 if landing(connection, key, now) > 0 else 1)
    if left <= 0:
        save(connection, key, 'calm', 1, None, 'you cheered them up', now)
    else:
        save(connection, key, mood['feeling'], left, mood['target'], mood['reason'], now, since=mood.get('since'),
             weight=mood.get('weight', 0))
    return True


# Nudges that fit them (Hit List #92): how hard the user's words land depends on who hears them and who says them.
# Someone steady takes less to heart and someone who feels everything more (their "How they handle stress" slider);
# words from someone they barely know weigh less and from someone close more (the closeness stage); someone warm
# gives a jab the benefit of the doubt; and Their moods on deeply felt adds one. Light is as before 1.6.
DISTANT, CLOSE = 2, 4  # Closeness stages: up to "Getting to know each other", and from "Close".
SOFT, PLAIN, HARD = -1, 0, 1


def landing(connection, key: str, now, sting: bool = False) -> int:
    """How hard the user's words land on them: SOFT, PLAIN or HARD. What it changes stays inside the Rough patches
    ladder (`stung`): soft, a sting never gets past the ladder's first step; hard, the hurt or anger past that first
    step fades half as fast, and care lifts a low mood two steps where it lifts one."""
    companion = by_id(connection, key.removeprefix('companion:')) if key.startswith('companion:') else None
    chosen = level(connection)
    if chosen < TRUE_TO_LIFE or companion is None or not companion.get('active_timeline_id'):
        return PLAIN
    from companion.memory import closeness
    from companion.world import personality
    traits = personality.levels_of(companion['version']['definition'].get('personality_sliders') or {})
    stage = closeness.state(connection, companion, now)['level']
    total = (traits.get('stress', personality.MIDDLE) - personality.MIDDLE) + (stage >= CLOSE) - (stage <= DISTANT) \
        + (chosen >= DEEPLY_FELT)
    if sting and traits.get('warmth', personality.MIDDLE) > personality.MIDDLE:
        total -= 1
    return max(SOFT, min(HARD, total))


# Teasing, not stinging (Vanta's tester, 2026-11-09: a shared joke from day one made Sett angry halfway through a date).
# A wink, a grin or a laugh in the message ("you're such a dummy 😜", "*grins* shut up"), or the same words living in
# a joke or moment they share (memories), make it banter.
PLAYFUL = re.compile(r"[\U0001F602\U0001F606\U0001F923\U0001F61C\U0001F61D\U0001F61B\U0001F60F\U0001F609\U0001F643"
                     r"\U0001F618\U0001F970\U0001F60A\U0001F601\U0001F604\u2764\U0001F495\U0001F496]|"
                     r"(?<!\w)(?:[:;]-?[pPD)]|xD|XD|<3)(?!\w)|"
                     r"\*[^*\n]{0,40}\b(?:grin|smirk|wink|laugh|giggl|chuckl|snort|teas|nudg|bump|poke|tongue|smil|"
                     r"kiss|ruffl|boop)\w*[^*\n]{0,40}\*|\b(?:teasing|kidding|joking|dork|dummy|silly|goof|you know i love you)\b",
                     re.IGNORECASE)
# The words that carry the sting, as a shared joke would hold them: "dumb" in "you're so dumb", "shut up".
CORE = re.compile(r"shut up|go away|whatever|stupid|dumb|pathetic|annoying|boring|useless|idiot|loser|selfish|clingy|"
                  r"exhausting", re.IGNORECASE)
JOKE_WORDS = re.compile(r"\b(?:joke|joking|jokes|laugh|laughs|laughed|laughing|tease|teases|teased|teasing|banter|"
                        r"running|nickname|calls? (?:each other|you|him|her|them)|kidding|funny)\b", re.IGNORECASE)


def teasing(connection, key: str, text: str, sentence: str) -> bool:
    """Whether words that would sting are banter: said with a wink or a laugh, or words a joke or moment you share
    is made of (a running joke, a shared moment or anything they remember about you two joking)."""
    if PLAYFUL.search(text):
        return True
    words = {found.group(0).casefold() for found in CORE.finditer(sentence)}
    companion_id = key.removeprefix('companion:') if key.startswith('companion:') else None
    if not words or not companion_id:
        return False
    companion = by_id(connection, companion_id)
    if not companion or not companion.get('active_timeline_id'):
        return False
    for row in many(connection, "SELECT layer, subject, value FROM memories WHERE companion_id=? AND timeline_id=? "
                    "AND status='active'", (companion_id, companion['active_timeline_id'])):
        said = f"{row['subject']} {row['value']}"
        if not any(re.search(rf'\b{re.escape(word)}\b', said, re.IGNORECASE) for word in words):
            continue
        if row['layer'] in ('shared_experience', 'relationship') or JOKE_WORDS.search(said):
            return True
    return False


# How the user's words build up, by the Rough patches slider (life_settings.rough_patches_realism): off, they never
# upset them; easy, a bit irritable at most; true to life, a first sting leaves them a bit irritable (a warning sign
# they can talk through) and only a second one that day hurts, or angers someone with a temper; dramatic, it hurts or
# angers at once, as before.
BUILD_UP = {1: ('annoyed',), 2: ('annoyed', 'hurt'), 3: ('hurt',)}


def stung(connection, key: str, now) -> bool:
    """Words that sting move them one step along the slider's ladder. Returns whether it moved."""
    from companion.life import rough_patches
    ladder = BUILD_UP.get(rough_patches.level(connection))
    if not ladder:
        return False
    has_temper = temper(connection, key) > 0
    top = ('angry', NUDGE_LIMIT) if has_temper else ('hurt', USER_LIMIT)
    steps = [(feeling, 1) for feeling in ladder[:-1]]
    if ladder[-1] == 'hurt':
        steps += [(top[0], level) for level in range(1, top[1] + 1)]
    else:
        steps.append((ladder[-1], 1))
    weight = landing(connection, key, now, sting=True)
    if weight < PLAIN:
        steps = steps[:1]  # It lands softly: never past the first step.
    mood = stored(connection, key, now)
    at = (mood['feeling'], mood['intensity']) if mood and mood['target'] == USER else None
    nxt = steps[steps.index(at) + 1] if at in steps[:-1] else (None if at in steps else steps[0])
    if nxt is None:
        return False
    # The first step is a warning and fades as it always did, so words build up no faster than before; only past it
    # does a sting that landed hard take longer to pass.
    save(connection, key, nxt[0], nxt[1], USER, 'something you said stung', now,
         weight=weight if nxt != steps[0] else PLAIN)
    return True


def apologises(text: str) -> bool:
    from companion.life import rough_patches
    return rough_patches.says('apologies', text)


# A curt "Fine." or "It's fine, whatever." is still sulking: making up takes a few more words than that.
MADE_UP_WORDS = 6


# Phrases in the accepting bank that are about a plan called off, not about being upset: "rain check", "glad you're
# okay". Said in an everyday reply they don't mean it's made up.
CALLED_OFF = ('work comes first sometimes', 'you can make it up to me', 'make it up to me', 'next time then',
              "we'll do it another time", 'we can reschedule', "let's reschedule", 'rain check', 'raincheck',
              'another time then', "just glad you're okay", "glad you're okay", "hope everything's okay",
              'hope everything is okay', 'go take care of it', 'family comes first', "i'd have done the same",
              'it happens', 'things happen', 'stuff happens', 'life happens', 'these things happen')


@cache
def made_up_phrases() -> re.Pattern:
    from companion.life import rough_patches
    phrases = sorted((phrase for phrase in rough_patches.bank('accepting') if phrase not in CALLED_OFF),
                     key=len, reverse=True)
    return re.compile(r'(?<![\w])(?:' + '|'.join(re.escape(phrase) for phrase in phrases) + r')(?![\w])')


def made_up(text: str) -> bool:
    """Whether a reply says it's alright now, not negated ("it's not okay")."""
    from companion.life import rough_patches
    words = rough_patches.plain(text)
    return any(not rough_patches.NEGATED.search(words[:found.start()]) for found in made_up_phrases().finditer(words))


# Said it's alright but not all the way there yet ("we're okay, I just need a little time"): a step better, not over.
NOT_YET = re.compile(r"\b(?:not (?:yet|quite|all the way|completely|totally|fully)|still (?:processing|thinking|turning|"
                     r"a little|a bit|hurt|upset|mad|angry|raw|sitting with|wrapping)|(?:need|give me|want) (?:a little|"
                     r"a bit|a minute|a moment|a second|a while|some|more)|working on it|getting there|we'll see|"
                     r"(?:mad|angry|upset) exactly|for now|(?:that|it) stings|it stung|i'm still)\b")


def from_reply(connection, key: str, text: str, now) -> bool:
    """Their own reply, once written: upset with the user and saying it's alright now ("I understand, we're good"),
    the phrases that accept an apology (world/data/rough_patches/accepting.json), they've talked it through and the
    mood clears for the day; said with a "not yet" ("we're okay, I just need a little time"), it eases a step. By
    rules on what they said, never another model call. Returns whether it moved."""
    from companion.life import rough_patches
    mood = stored(connection, key, now)
    if (not mood or mood['target'] != USER or mood['feeling'] not in LOW
            or len((text or '').split()) < MADE_UP_WORDS or not made_up(text)):
        return False
    if mood['intensity'] > 1 and NOT_YET.search(rough_patches.plain(text)):
        save(connection, key, mood['feeling'], mood['intensity'] - 1, USER, mood['reason'], now, since=mood['since'],
             weight=mood['weight'])
    else:
        save(connection, key, 'calm', 1, None, 'you talked it through', now)
    return True


def chat_lines(connection, companion: dict, now) -> list[tuple[str, str]]:
    """A one-to-one reply's note on how they feel right now and how it colors their tone, and under it the mood
    that has sat in the background for days. Content is left unsaid (`UNSAID`)."""
    mood = current(connection, f"companion:{companion['id']}", now)
    lines = [] if not mood or mood['feeling'] in UNSAID else [moment_line(connection, mood)]
    from companion.life import background_mood
    under = background_mood.current(connection, companion, now)
    if under:
        lines.append((f"mood:under:{under['key']}", UNDER.format(
            opening=UNDER_OPENING[bool(lines)], label=under['label'], cause=under['cause'], lean=under['lean'])))
    return lines


def moment_line(connection, mood: dict) -> tuple[str, str]:
    mild, strong = STYLE[mood['feeling']]
    feel = strong if mood['intensity'] >= 2 else mild
    if mood['target'] == USER:
        about = ' with the user'
    elif mood['target']:
        about = f" with {labels_name(connection, mood['target'])}"
    else:
        about = ''
    return (f"mood:{mood['feeling']}:{mood['intensity']}:{mood['target']}",
            f"- You're {feel}{about} (why: {mood['reason']}). Let it show in how you write "
            '(shorter, blunter, messier, whatever fits you), not just in what you say. Never explain it unless asked.')


def labels_name(connection, key: str) -> str:
    companion = by_id(connection, key.removeprefix('companion:')) if key.startswith('companion:') else None
    return first_of(companion) if companion else 'someone'


def forget(connection, key: str):
    """Start over or Delete: their mood goes, and nobody stays upset with them."""
    connection.execute('DELETE FROM moods WHERE holder=? OR target=?', (key, key))
