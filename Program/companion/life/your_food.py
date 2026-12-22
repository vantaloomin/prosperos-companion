"""What the user eats, so nobody plans, cooks or offers them something they can't (tester, 2026-12-22).

A tester told their companion in October that they can only eat animal products. The app kept it as one of 180 lines
about them, which a full context leaves out, and drew the dinners cooked for them from the companion's diet alone:
goose with apples, then Kaiserschmarrn with plum compote.

It is read by rules, without a model, from the first of these that says: what the user picked on the Persona page
(`persona.diet` and `persona.avoids`), their own About you, and what they told this companion (their diet, food and
allergy memories, newest first). Nothing said means nothing is assumed.

`line` is in the context's section about who the user is, which every context keeps, so chat, first texts, group chats
and companions in the Story all have it. Kitchen and food (kitchen.py) draws what a companion makes for the user from
dishes both can eat.
"""
import re

from companion.clock import stamp
from companion.database import decode, many, optional
from companion.life import kitchen
from companion.memory import records

# Subjects that are about what the user eats. "Dogs' diet" and "Food affordability" are not.
SUBJECT = re.compile(r'^(?:my_|your_|special_|current_)?(?:diet(?:s|ary)?|eating|food|allerg(?:y|ies)|nutrition)'
                     r'(?:_(?:allerg(?:y|ies)|type|choices?|restrictions?|preferences?|needs?|habits?|intolerances?))?$')
CLAUSE = re.compile(r'[.;!?\n]+')
# No longer, not yet, or somebody else: "I used to be vegan", "want to try the diet without dairy", "my sister is vegan".
NOT_NOW = re.compile(r"\b(?:used to|no longer|any ?more|former(?:ly)?|(?:was|were|been) (?:a |an )?(?:vegan|vegetarian|"
                     r"pescatarian|carnivore)|tried|try(?:ing)?|want(?:s|ed)? to|would like to|might|considering|"
                     r"thinking (?:of|about))\b"
                     r"|\b(?:my|his|her|their|our) (?!diet|food|eating)\w+(?:'s|’s)? (?:is|are|was|eats?|can)\b", re.I)
DENIED = re.compile(r"(?:\bnot|n['’]t|\bnever|\bhates?|\bnon)\b[^,]{0,20}$", re.I)
ANIMAL = r'(?:meat|fish|seafood|eggs?|dairy|cheese|butter|beef|animal (?:products?|foods?))'
NAMED = (('carnivore', re.compile(r'\bcarnivore\b|\bcarnivorous diet\b', re.I)), *kitchen.DIET_WORDS)
# "I can only eat meat and fish and animal products", but not "I only eat meat on weekends".
ONLY_ANIMAL = re.compile(rf'\b(?:only|just|nothing but)\s+(?:(?:eats?|eating|have|has)\s+)?({ANIMAL}'
                         rf'(?:(?:\s*,\s*|\s+)(?:(?:and|or|&)\s+)?{ANIMAL})*)\b(?!-)'
                         r'(?!\s+(?:on|at|when|if|once|twice|during|from|that|substitutes?)\b)', re.I)
MEAT = re.compile(r'\b(?:meat|beef|animal)\b', re.I)
NONE_OF = r"(?:\b(?:no|not|never|without|avoids?|can['’]t|cannot)\b|n['’]t\b)[^.;]{0,30}"
NO_PLANTS = re.compile(rf"{NONE_OF}\bvegetables?\b[^.;]{{0,20}}\bgrains?\b|{NONE_OF}\bgrains?\b[^.;]{{0,20}}\bvegetables?\b",
                       re.I)
NEVER = (r"\b(?:no|not|avoids?|without|never eats?|intolerant to|(?:do|does)(?:n['’]t| not) (?:eat|have)|"
         r"(?:can['’]t|cannot|can not) (?:eat|have))\s+(?:any\s+)?")
FOODS = {'nuts': r'(?:pea|tree )?nuts?', 'shellfish': r'shellfish', 'dairy': r'(?:dairy|milk|lactose)',
         'gluten': r'(?:gluten|wheat)', 'pork': r'pork'}
AVOIDED = {name: re.compile(rf'{NEVER}{food}\b|\ballerg\w*\b[^.;]{{0,30}}\b{food}\b', re.I)
           for name, food in FOODS.items()}
# How each way of eating is told to a companion.
EATS = {'pescatarian': 'pescatarian: fish and seafood, but no meat',
        'vegetarian': 'vegetarian: no meat, no fish', 'vegan': 'vegan: no meat, fish, eggs, dairy or honey'}
RULE = ('Anything you cook, order, bring or offer them is something they can eat; your own plate can be whatever you '
        'like.')


def clauses(text: str) -> list[str]:
    return [part for part in CLAUSE.split(text or '') if part.strip() and not NOT_NOW.search(part)]


def diet_in(text: str) -> str:
    """The diet someone's own words name, or ''."""
    for clause in clauses(text):
        only = ONLY_ANIMAL.search(clause)
        if only and MEAT.search(only.group(1)) or NO_PLANTS.search(clause):
            return 'carnivore'
        for name, pattern in NAMED:
            found = pattern.search(clause)
            if found and not DENIED.search(clause[:found.start()]):
                return name
    return ''


def avoids_in(text: str) -> list[str]:
    """What someone's own words say they can't have or never eat, in the order the app lists them."""
    parts = clauses(text)
    found = {name for name in kitchen.AVOIDS for part in parts
             if AVOIDED[name].search(part) or kitchen.AVOID_WORDS[name].search(part)}
    if any(kitchen.KOSHER.search(part) for part in parts):
        found.add('shellfish')
    return [name for name in kitchen.AVOIDS if name in found]


def told(connection, companion: dict | None, now) -> list[str]:
    """What the user said about their eating, newest first: to this companion, as far as their timeline knows it, or
    to anyone in this world without one."""
    rows = many(connection, "SELECT * FROM memories WHERE status='active' AND layer='user_fact' AND reality='real' AND "
                "authority IN ('stated', 'confirmed') ORDER BY stated_at DESC, id")
    rows = [row for row in rows if SUBJECT.match(row['subject_key']) and records.current_at(row, stamp(now))]
    if companion:
        share = bool(records.settings(connection)['share_profile_across_timelines'])
        timelines = records.scope(connection, companion['active_timeline_id'])
        rows = [row for row in rows if row['companion_id'] == companion['id'] and
                records.in_scope(row, timelines, share)]
    return [f"{row['subject']}: {row['value']}" for row in rows]


def read(about: str, said: list[str]) -> dict:
    """The app's own reading: {diet, avoids, source}, where `source` is 'about', 'chat' or '' for nothing said."""
    diet = diet_in(about)
    source = 'about' if diet else ''
    if not diet:
        diet = next((name for text in said if (name := diet_in(text))), '')
        source = 'chat' if diet else ''
    avoids = avoids_in(about)
    spoken = {name for text in said for name in avoids_in(text)}
    if avoids or spoken:
        source = source or ('about' if avoids else 'chat')
    return {'diet': diet, 'avoids': [name for name in kitchen.AVOIDS if name in avoids or name in spoken],
            'source': source}


def of(connection, companion: dict | None, now) -> dict:
    """What the user eats: {diet, avoids}, with their own picks before what the app read. '' is not said."""
    row = optional(connection, 'SELECT about, diet, avoids FROM persona WHERE id=1')
    if not row:
        return {'diet': '', 'avoids': []}
    found = read(row['about'], told(connection, companion, now))
    return {'diet': row['diet'] or found['diet'], 'avoids': decode(row['avoids']) if row['avoids'] else found['avoids']}


def eats_animal_only(avoids: list[str]) -> str:
    kinds = [name for name in ('meat', 'fish', 'eggs', 'dairy') if name not in avoids]
    return (f"only animal products ({', '.join(kinds)}). No fruit, vegetables, grains, bread, pasta, rice, cakes or "
            'other sweets')


def line(connection, companion: dict | None, now) -> str:
    """'What they eat: vegan: no meat, ...' for the section about who the user is, or '' when nothing is known or
    they eat everything."""
    found = of(connection, companion, now)
    diet, avoids = found['diet'], found['avoids']
    parts = [eats_animal_only(avoids) if diet == 'carnivore' else EATS.get(diet, '')]
    if avoids:
        parts.append(f'never {kitchen.listing(avoids).replace(" and ", " or ")}')
    text = '; '.join(part for part in parts if part)
    return f'What they eat: {text}. {RULE}' if text else ''
