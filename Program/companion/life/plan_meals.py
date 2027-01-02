"""Make a dinner with the user a lunch, or a lunch a dinner, when they say so in chat (Dove, 2027-01-02: asked several
times to have the dinner at his mother's as a lunch, was told yes each time, and the evening still started).

companion/life/moving_plans.py moves a plan to another day or clock time; a meal names neither. This reads the meal: "can
we make it lunch instead?", "could we do lunch at your ma's?", "change dinner for lunch", and the companion's own "lunch
it is" after the user brought it up. The plan then moves to a usual hour for that meal. Rules only.

A dinner at someone's home keeps its kind of outing and remembers the meal on its place (`outings.meal`); a dinner out
becomes a lunch out.
"""
import re
from datetime import date

from companion.life import outings, own_plans

AT_HOME = ('meet-family', 'dinner-in', 'dinner-yours')  # These say which meal on their place.
EATING = (*AT_HOME, 'dinner', 'lunch-out')
EVENING = '16:00'  # A meal from this hour on is dinner.
# The hours tried for a meal asked for with no time, in this order.
HOURS = {'lunch': ('12:30', '12:00', '13:00', '13:30'), 'dinner': ('18:30', '19:00', '19:30', '18:00')}
WORDS = re.compile(r'\b(?:(?P<lunch>lunch(?:time)?|brunch|midday)|(?P<dinner>dinner(?:time)?|supper))\b', re.IGNORECASE)
WRONG_BEFORE = re.compile(r"\b(?:not|instead of|rather than|than|from|(?:instead of|rather than|than) (?:having|eating|doing)|can'?t (?:do|make|have|come (?:to|for)))"
                          r"(?: (?:a|an|the|for|at|our|this|that|family))*\s*$", re.IGNORECASE)
WRONG_AFTER = re.compile(r"^(?:\s+\w+){0,4}?\s+(?:doesn'?t|does not|won'?t|isn'?t|is not|is no|is too)\b", re.IGNORECASE)
PREFERS = re.compile(r"\b(?:prefer|better|rather)\b", re.IGNORECASE)
# Someone else's lunch or the user's own: "my shift moved to lunch", "she changed her lunch", "I'll have soup for lunch".
OTHERS = re.compile(r"\bmy(?! (?:mind|bad))\b|\b(?:shift|meeting|appointment)\b|\b(?:he|she|they) (?:\w+ )?(?:mov|chang|switch|had)\w*",
                    re.IGNORECASE)
MINE = re.compile(r"\bi(?:'m|'ll|'ve| am| will| have| had| got| ate)\b", re.IGNORECASE)
AGREES = re.compile(r"^(?:\s+(?:it is|it'?s|then|works|is (?:fine|good|better|perfect)|sounds)\b|\s*[,.!]|\s+(?:at|on|with)\b|$)",
                    re.IGNORECASE)
FAMILY = re.compile(r"\byour (?:family|folks|parents|ma|mama|mom|mum|mother|dad|father|sister|brother)\b|"
                    r"\b(?:ma|mama|mom|mum|family)(?:'s)?\b", re.IGNORECASE)


def meal_at(at: str) -> str:
    return 'lunch' if at < EVENING else 'dinner'


def family_named(text: str, plan: dict) -> bool:
    """Whether the text speaks of the family a plan is with, by what they are or by name."""
    if plan['activity'] != 'meet-family':
        return False
    names = [person['name'].split()[0] for person in plan['place'].get('people') or [] if person['name'].split()]
    return bool(FAMILY.search(text)) or any(re.search(rf'\b{re.escape(name)}\b', text, re.IGNORECASE) for name in names)


def wanted(sentence: str) -> tuple[str, int, int, bool] | None:
    """(meal, start, end, whether another meal is said to be the wrong one) the sentence asks for: the last one it
    does not turn down ("lunch instead of dinner", "change dinner for lunch")."""
    found, wrong = None, False
    for match in WORDS.finditer(sentence):
        if WRONG_BEFORE.search(sentence[:match.start()]) or WRONG_AFTER.search(sentence[match.end():]):
            wrong = True
        else:
            found = match
    return (found.lastgroup, found.start(), found.end(), wrong) if found else None


def theirs(before: str) -> bool:
    from companion.life import moving_plans
    part = moving_plans.PARTS.split(before)[-1]
    return bool(OTHERS.search(part) or MINE.search(part) and not moving_plans.WITH_THEM.search(part))


def asks(sentence: str, start: int, end: int, wrong: bool) -> bool:
    """Whether the sentence changes the meal in so many words."""
    from companion.life import moving_plans as moving
    before = sentence[:start]
    if moving.MOVES.search(before) or moving.AGREED.search(before):
        return True
    return not own_plans.PAST.search(sentence) and bool(
        wrong or moving.INSTEAD.search(sentence) or PREFERS.search(sentence))


def read(sentence: str, plans: list[dict], days: list[date]) -> tuple[str, dict] | None:
    """(the meal, the plan it changes) for a sentence that asks for another meal than a plan has. `days` are the days
    it names."""
    from companion.life import moving_plans as moving
    found = wanted(sentence)
    if not found or theirs(sentence[:found[1]]):
        return None
    meal, start, end, wrong = found
    others = [plan for plan in plans if plan['activity'] in EATING and meal_at(plan['at_time']) != meal]
    family = [plan for plan in others if family_named(sentence, plan)]
    planned = [plan for plan in others if date.fromisoformat(plan['local_date']) in days]
    changes = asks(sentence, start, end, wrong)
    asked = moving.ASKS.search(sentence) and not own_plans.PAST.search(sentence)
    if not changes and not (family and asked):
        return None
    # Another day named on its own is a plan of its own ("let's get lunch Saturday instead"), unless it is plainly this one.
    if days and not planned and not (family or wrong or moving.MOVES.search(sentence[:start])):
        return None
    if FAMILY.search(sentence) and not family:
        return None
    pool = [plan for plan in family or others if plan in planned] or family or others
    return (meal, pool[0]) if pool else None


def agreed(sentence: str) -> str | None:
    """The meal the companion's sentence settles on ("lunch it is", "i'll tell ma lunch")."""
    from companion.life import moving_plans as moving
    found = wanted(sentence)
    if not found or sentence.endswith('?') or own_plans.PAST.search(sentence) or moving.KEPT.search(sentence) or \
            moving.UNSURE.search(sentence) or own_plans.NEGATED.search(sentence[:found[1]]):
        return None
    return found[0] if AGREES.search(sentence[found[2]:]) or moving.MOVES.search(sentence[:found[1]]) else None


def changed(plan: dict, at: str) -> tuple[str, dict]:
    """(activity, place) of a plan at its new time: a lunch or a dinner by the hour."""
    meal, place = meal_at(at), plan['place']
    if plan['activity'] in AT_HOME:
        place = {key: value for key, value in place.items() if key != 'meal'} | ({'meal': meal} if meal == 'lunch' else {})
        return plan['activity'], place
    if plan['activity'] in EATING:
        return 'dinner' if meal == 'dinner' else 'lunch-out', place
    return plan['activity'], place


def moved_words(plan: dict, was_at: str) -> str:
    """' It is a lunch now, not a dinner.' once the meal changed with the time."""
    now, before = meal_at(plan['at_time']), meal_at(was_at)
    return f' It is {now} now, not {before}.' if plan['activity'] in EATING and now != before else ''


def free(connection, companion: dict, asked: dict, meal: str, local) -> tuple[date, str] | None:
    """The first usual hour for the meal they are free at, on the day asked for or, when that may move, near it."""
    for at in (asked['at'],) if asked['at'] else HOURS[meal]:
        found = outings.when_free(connection, companion, {**asked, 'at': at}, local)
        if found and found[1] == at:
            return found
    return None
