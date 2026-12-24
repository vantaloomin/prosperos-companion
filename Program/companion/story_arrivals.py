"""A companion the story's own lines bring in (1.7, docs/story.md "Writing a companion in").

Who is in the scene is their own day's to say (companion/story_cast.py), or a plan's. Until 1.7 a user who wrote "Sett
walks in and sits down next to me" with nothing agreed in the chat got a Sett the narrator made up: he was not in the
scene, did not speak for himself and remembered none of it (the primary tester, 2026-12-23). The story is the user's to
write, so whoever they write in is there: at work, in bed or elsewhere by their day, they have come.

- **The user's own line** has them come or be there: "Sett shows up", "in walks Mira", "I hug Sett", "I text Sett. He
  comes over". They are in the scene before anyone answers it.
- **The narrator** brings in someone the user's latest lines have named ("Sett ducks under the lintel" after "I wait for
  Sett"). They are in the scene from the user's next line on, by the telling that is in the story then.

Being thought of, waited for, phoned, planned with or elsewhere is not being there. Someone away on a trip or living in
another city can't come. Rules only; no model is asked.

They stay as someone who came along does (companion/story_partings.py): `story_cast.along` is JOINED rather than 1 until
the two go on somewhere together, so that everyone knows the user was here first.
"""
import re
from datetime import datetime

from companion import in_character, story_cast, story_partings, story_voice
from companion.clock import stamp, zone
from companion.database import many, optional
from companion.life import scene_now, story_moves
from companion.world import newcomers

NAMED_IN = 8  # The user's latest lines that must name someone for the narrator to have brought them in.
JOINS = '{name} joins you.'

COMES = r"(?:come|comes|came|coming)"
STEPS = (r"(?:walk|step|stroll|run|rush|hurr(?:y|ie)|jog|stride|march|wander|saunter|duck|slip|burst|climb|stumble|head|"
         r"lean|bound|barge|sneak|swagger|trot|pad)(?:s|es|ed|ing)?|strode|ran|striding|running|slipped|slipping")
TOWARD = r"(?:in\b(?! his| her| their)|inside|over\b|up (?:to|behind|beside|next to|the)\b|through the|into (?:the\b|(?-i:[A-Z]))|towards? {me}|to {me}|out of the|around the corner)"
# What someone does who comes, or who is there. `{me}` is the user, as whoever writes the line has them.
THERE = (rf"(?:arriv(?:es|ed|ing)|(?:shows?|showed|showing|turns?|turned|turning) up|appears|appeared|"
         rf"{COMES} (?:in\b(?! (?:first|handy|second|last))|inside|over\b|by\b|here\b|along\b|back\b|home\b|running|walking|rushing|jogging|up (?:to|behind|"
         rf"beside|the)\b|through the|into the|out of the|around the corner|towards? {{me}}|to (?:{{me}}|join|find|meet|"
         rf"sit|see {{me}}))|(?:{STEPS}) {TOWARD}|(?:enters|entered)\b|(?:gets|got) here|"
         rf"(?:joins|joined|joining|finds|found|hugs|hugged|kisses|kissed|catches up (?:to|with)) {{me}}|"
         rf"(?:is|are|'s|was) (?:\w+ )?(?:here\b|(?:standing|sitting|waiting|lying) (?:here|there|next to|beside|in front of|across from|"
         rf"behind|for {{me}}))|(?:sits?|sat|stands?|stood|settles?|lies|flops|drops|plops|slides?|crouches|kneels|leans)"
         rf"(?: down| back| in| up)? (?:next to|beside|across from|opposite|against|behind|with|by) {{me}}|"
         rf"(?:takes|took|grabs|squeezes|holds) {{my}} (?:hand|arm|waist)|(?:pulls|pulled|wraps|wrapped|scoops|draws) "
         rf"(?:(?:his|her|their) (?:\w+ )?arms? around )?{{me}})")
# The other way around: "here comes Sett", "in walks Mira", "I hug Sett", "I sit down next to Mira".
BRINGS = (r"(?:\b(?:here|in|up|over|along) (?:comes?|came|walks?|walked|strolls?|strolled|steps?|stepped)|"
          r"{i} (?:\w+ly |then |also )?(?:hugs?|hugged|kiss(?:es|ed)?|embraces?|meets? up with|met up with|(?:sits?|sat|stands?|stood|lean|leans|leaned|"
          r"snuggles?|cuddles?|curls?)(?: \w+)? (?:next to|beside|across from|against|with|on|into|up to)|"
          r"(?:walks?|walked|runs?|ran|goes|go|steps?) (?:\w+ )?(?:up |over )?to|(?:is|am|are|'m) (?:here |out )?with|"
          r"(?:sees?|saw|spots?|spotted|notices?|noticed|watch|watches)(?= {name} (?:\w+ )?(?:coming|walking|arriv\w+|waiting|"
          r"approach\w+|running|standing|sitting|come|walk|step))|"
          r"(?:turns?|turned|looks?|looked|glances?|glanced|smiles?|smiled|grins?|grinned|nods?|nodded|waves?|waved|winks?|winked|"
          r"laughs?|laughed|says?|said|murmurs?|whispers?|whispered|mutters?|talks?|speaks?|hands? \w+(?: \w+)?|"
          r"offers? \w+(?: \w+)?)(?: (?:back|up|down|over|softly|shyly))? (?:to|at)|"
          r"(?:lets?|letting)(?= {name} in\b)|(?:opens? the door (?:for|to))|takes?(?= {name}['’]s (?:hand|arm)))"
          r"|greets?|greeted) {name}(?!['’]s (?!(?:\w+ )?(?:arms?|hands?|side|shoulder|chest|neck|waist|lap|cheek|lips|mouth|forehead)\b))")
BOTH = (r"(?:{name} and i|{user} and {name}) (?:\w+ly |both )?(?:sit|stand|walk|stroll|lie|dance|eat|share|wander|head|"
        r"look|watch|talk|laugh|lean|cuddle|kiss|hug)s?\b")
# In a phone, a picture or someone's head: nobody in the room.
REMOTE = re.compile(r"\b(?:phones?|texts?|texted|texting|messag\w+|calls?|called|calling|emails?|screen|photos?|photographs?|"
                    r"pictures?|selfies?|videos?|voicemail|ring tone|dreams?|dreamt|memor(?:y|ies)|thoughts?|poster|"
                    r"painting|statue|stories|story|always|usually|often|every (?:day|time|night|morning|week)|"
                    r"sometimes|to work|at work|to mind)\b", re.IGNORECASE)
# Not yet: "I wait until Sett arrives", "I smile when Sett shows up" (but "When Sett arrives, I wave").
NOT_YET = re.compile(r"\b(?:until|till|before|if|unless|whether|in case|by the time|as soon as|hop(?:e|es|ing)|expect\w*|"
                     r"will|(?:i|he|she|they|we|it|you)'ll|(?<=\w )(?:when|once))\b", re.IGNORECASE)
# "He comes over ten minutes later": told now, not a plan.
LATER = re.compile(r"\b(?:\w+ )?(?:seconds?|minutes?|moments?|hours?|bit|while) later\b", re.IGNORECASE)
# "I wave at Sett as he leaves", "I watch Sett walk away".
GOING = re.compile(r"^\W*(?:as (?:he|she|they) )?(?:\w+ly )?(?:leav(?:e|es|ing)|go(?:es|ing)?\b|(?:walk|driv|head|drift)\w* (?:away|off|out|home)|disappear\w*)",
                   re.IGNORECASE)
ELSEWHERE = re.compile(r"\b(?:across town|elsewhere|somewhere else|far away|miles away|back at)\b", re.IGNORECASE)
ASIDE = r"(?:, [^,]{1,60},)?"


# Reading a line -----------------------------------------------------------------------------------

def forms(mine: bool, user: dict) -> dict[str, str]:
    """The user as the line's writer has them: "me" and "I", with their name and pronoun where they write so; "you"."""
    names = [re.escape(name) for name in user['names']]
    pronoun = user['pronoun'] if user['third'] else None
    them, their = ([story_moves.OBJECT[pronoun]], [story_moves.OWN[pronoun][0]]) if pronoun else ([], [])
    if not mine:
        them, their, i = ['you', *them, *names], ['your', *their], ['you', *names]
    else:
        them, their, i = ['me', 'us', *them, *names], ['my', 'our', *their], ['i', 'we', *names, *([pronoun] if pronoun else [])]
    return {'me': f"(?:{'|'.join(them)})\\b", 'my': f"(?:{'|'.join([*their, *(f'{name}[’\']s' for name in names)])})",
            'i': f"\\b(?:{'|'.join(i)})\\b", 'user': f"(?:{'|'.join(['you', *names] if not mine else names or ['i'])})"}


def fits(template: str, words: dict[str, str]) -> str:
    for key, value in words.items():
        template = template.replace('{' + key + '}', value)
    return template


def patterns(item: dict, mine: bool, user: dict) -> list[re.Pattern]:
    name = rf"(?-i:(?<![\w'’-])(?:{re.escape(item['full'])}|{re.escape(item['name'])})(?![\w-]))"
    words = {**forms(mine, user), 'name': name}
    alone = rf"{name}(?!['’]s \w){ASIDE}\s*{story_moves.ADVERBS}{fits(THERE, words)}"
    # Parted from here, they are only back once the story has them come back: a look after them is not that.
    return [re.compile(text, re.IGNORECASE)
            for text in (alone, *(() if item.get('parted') else (fits(BRINGS, words), fits(BOTH, words))))]


def pronoun_pattern(item: dict, mine: bool, user: dict) -> re.Pattern | None:
    """ "He comes over": them, where the user is not who "he" is."""
    pronoun = (item['pronouns'] or '').split('/')[0].lower()
    if pronoun not in story_moves.OWN or user['third'] and pronoun == user['pronoun']:
        return None
    return re.compile(rf"\b{pronoun}\b\s*{story_moves.ADVERBS}{fits(THERE, forms(mine, user))}", re.IGNORECASE)


def happens(sentence: str, found: re.Match, view: dict) -> bool:
    """Whether the coming is told as happening, here and in person."""
    before, phrase, after = sentence[:found.start()], found.group(), LATER.sub('', sentence[found.end():])
    part = re.split(r'[,—–]|\b(?:and|then|while|as)\b', after)[0]
    near = story_moves.PART.split(before)[-1]
    if NOT_YET.search(before) or REMOTE.search(f'{near} {phrase}{part}') or ELSEWHERE.search(sentence) or \
            GOING.search(after):
        return False
    return story_moves.says_so(before, phrase, after) and not leads_away(f'{phrase}{part}', sentence, view)


def leads_away(words: str, sentence: str, view: dict) -> bool:
    """Whether they come to somewhere that is not where the story is: "Sett walks into the Pits", "arrives at his
    place"."""
    place = view['place']
    for to in re.finditer(r"\b(?:to|at|into|in|inside|home)\b", words):
        where = scene_now.destination(words[to.end():]) if to.group() != 'home' else ''
        if to.group() == 'into' and re.match(r'[A-Z]', where) and place['name'] not in where:
            return True  # "Sett walks into Joe's": a place the city has no name for, or another one.
        named = story_moves.whole_name(view['data'], where) or story_moves.part_name(view['data'], where, place) \
            if scene_now.STARTS.match(where) else None
        if named and named['id'] != place['id']:
            return True
        if story_moves.HOME_OF.search(where) and not (place.get('home') or place.get('host')):
            return True
    return False


def brought(text: str, absent: list[dict], view: dict, user: dict, mine: bool) -> list[dict]:
    """Whoever of these companions the line has come here, or be here."""
    told = story_moves.told(text, mine, user['starred'])
    others = [person['sheet']['name'] for person in view['people']] + [item['name'] for item in view['companions']]
    found, last = [], None  # `last`: whoever was named latest, who "he" is.
    names = {**{name: None for name in others}, **{item['name']: item for item in absent}}
    called = re.compile(rf"(?<![\w'’-])(?:{'|'.join(map(re.escape, names))})(?![\w-])")
    for sentence in story_moves.SENTENCE.split(told):
        sentence = sentence.strip()
        by_pronoun = last and pronoun_pattern(last, mine, user)
        if by_pronoun and not called.search(sentence) and holds(by_pronoun, sentence, view):
            found.append(last)
        found += [item for item in absent if any(holds(pattern, sentence, view) for pattern in patterns(item, mine, user))]
        for name in called.findall(sentence):
            last = names[name]
    return [item for item in absent if item in found]


def holds(pattern: re.Pattern, sentence: str, view: dict) -> bool:
    return any(happens(sentence, match, view) for match in pattern.finditer(sentence))


# Who can be written in ------------------------------------------------------------------------------

def absent(connection, view: dict, now: datetime) -> list[dict]:
    """The companions who are not in the scene and could come to it: they live in this city, are not away on a trip,
    and nobody here or among the companions shares their first name."""
    from companion.life import trips
    everyone = [story_cast.member(companion, '', main) for companion, main in story_cast.everyone(connection)]
    there = {item['id'] for item in view['companions']}
    taken = [item['name'] for item in everyone] + [person['sheet']['name'] for person in view['people']]
    return [item for item in everyone if item['id'] not in there and taken.count(item['name']) == 1 and
            newcomers.city_for(connection, item['companion']['version']['definition'])['id'] == view['data']['id'] and
            not trips.away_on(connection, item['id'],
                              now.astimezone(zone(item['companion']['version']['timezone'])).date())]


# Bringing them in -----------------------------------------------------------------------------------

def by_user(connection, add, view: dict, text: str, where: dict, now: datetime) -> bool:
    """Everyone the user's new line has come here is in the scene before it is said. Whether there was anyone."""
    if not story_cast.ACTIVE or in_character.out_of_character(text):
        return False
    at = view['place']['id']
    candidates = [{**item, 'parted': story_partings.parted_from(connection, item['id'], at)}
                  for item in absent(connection, view, now) if story_cast.named(item, text)]
    found = brought(text, candidates, view, story_voice.voice(connection, view), True) if candidates else []
    for item in found:
        come(connection, add, item, view, where, now)
    return bool(found)


def by_narrator(connection, add, view: dict, where: dict, now: datetime) -> bool:
    """Everyone the narrator's latest reply brought in, once the user has named them: they were there for all of it, so
    they read the story from the user's line it answered."""
    reply = optional(connection, "SELECT * FROM story_messages WHERE role IN ('narrator', 'scene') AND status='complete' "
                     'ORDER BY seq DESC LIMIT 1')
    if not story_cast.ACTIVE or not reply or reply['role'] == 'scene' or not reply['reply_to']:
        return False
    said = ' '.join(row['text'] for row in many(
        connection, "SELECT text FROM story_messages WHERE role='user' AND status='complete' ORDER BY seq DESC LIMIT ?",
        (NAMED_IN,)))
    candidates = [item for item in absent(connection, view, now) if story_cast.named(item, said) and
                  not story_partings.parted_from(connection, item['id'], view['place']['id'])]
    if not candidates:
        return False
    found = brought(reply['text'], candidates, view, story_voice.voice(connection, view), False)
    found += [item for item in candidates if item not in found and speaks(item, reply['text'])]
    line = optional(connection, 'SELECT seq FROM story_messages WHERE id=?', (reply['reply_to'],))
    for item in found:
        come(connection, add, item, view, where, now, line['seq'] - 1 if line else None)
    return bool(found)


def speaks(item: dict, text: str) -> bool:
    """'"Hey," says Sett.': the narrator gave them a line, and not over the phone."""
    told = story_moves.SPEECH.sub('""', text.replace('*', ''))
    names = rf"(?:{re.escape(item['full'])}|{re.escape(item['name'])})(?![\w-])"
    verb = r"(?:says|murmurs|asks|whispers|mutters|laughs|grins|calls out|breathes|rumbles|answers|replies)"
    return re.search(rf'""\s*(?:{verb} {names}|{names} {verb}\b)', told) is not None and not REMOTE.search(told)


def come(connection, add, item: dict, view: dict, where: dict, now: datetime, since: int | None = None) -> None:
    """They are in the scene, having come to the user, and read it from this line on (or from `since`)."""
    story_partings.back(connection, item['id'])  # Parted from here before: not any more.
    line = add(connection, stamp(now), story_cast.NOTE, JOINS.format(name=item['name']), where, speaker=item['id'],
               name=item['name'])
    connection.execute('INSERT OR REPLACE INTO story_cast (companion_id, since_seq, joined_at, place_id, along) VALUES '
                       '(?, ?, ?, ?, ?)', (item['id'], line['seq'] if since is None else since, stamp(now),
                                           view['place']['id'], story_partings.JOINED))


# The line said differently ----------------------------------------------------------------------------

def said_anew(connection, add, user: dict, text: str, view_now, now: datetime) -> dict:
    """The user's latest line gets new words (companion/story_again.py): whoever only the old ones brought in was never
    there, and whoever the new ones do is, from before the line. Returns the line, which may have moved down one."""
    last = optional(connection, "SELECT COALESCE(MAX(seq), 0) AS seq FROM story_messages WHERE role!='cast' AND seq<?",
                    (user['seq'],))['seq']
    for row in many(connection, 'SELECT * FROM story_cast WHERE along=? AND since_seq>? AND since_seq<?',
                    (story_partings.JOINED, last, user['seq'])):
        connection.execute('DELETE FROM story_messages WHERE seq=?', (row['since_seq'],))
        connection.execute('DELETE FROM story_cast WHERE companion_id=?', (row['companion_id'],))
        connection.execute('DELETE FROM story_visits WHERE companion_id=? AND first_seq=? AND ended_at IS NULL',
                           (row['companion_id'], user['seq']))
    if not by_user(connection, add, view_now(), text, user, now):
        return user
    # The lines saying so come before the one that brought them.
    notes = many(connection, 'SELECT id FROM story_messages WHERE seq>? ORDER BY seq', (user['seq'],))
    moved = user['seq'] + len(notes)
    connection.execute('UPDATE story_messages SET seq=-1 WHERE id=?', (user['id'],))
    for place, note in enumerate(notes):
        connection.execute('UPDATE story_messages SET seq=? WHERE id=?', (user['seq'] + place, note['id']))
    connection.execute('UPDATE story_messages SET seq=? WHERE id=?', (moved, user['id']))
    connection.execute('UPDATE story_cast SET since_seq=? WHERE along=? AND since_seq>?',
                       (moved - 1, story_partings.JOINED, user['seq']))
    connection.execute('UPDATE story_visits SET last_seq=? WHERE last_seq=? AND ended_at IS NULL', (moved, user['seq']))
    return {**user, 'seq': moved}
