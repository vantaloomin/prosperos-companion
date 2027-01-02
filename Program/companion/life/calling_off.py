"""A plan comes off when the user says in chat that they can't make it, and an invitation isn't settled while they say
they are not sure (Dove, 2027-01-02: "I said a few days ago that I wasn't sure about the 8th", and the dinner at his
mother's stayed on Today as coming up).

An invitation the companion sends books the plan at once (companion/life/their_people.py, shared_storylines.py), so
that nobody has to confirm anything. This is the other half: words that turn it down take it off again, before the
reply is written, and the reply is told. Said later that they can come after all, it is back on.

Rules only, and only plain words about a plan: its day, the family it is with, or an answer right after the
invitation. Anything that asks for another day, time or meal moves the plan instead (companion/life/moving_plans.py).
"""
import re
from datetime import date, datetime

from companion.clock import parse
from companion.database import optional
from companion.life import moving_plans, outings, own_plans, plan_meals

# Who can't come: the user, or the two of them; never "my sister can't come on the 8th".
WHO = (r"(?:\b(?:i|we)|(?:^|[,;])\W*(?:(?:sorry|oh|no|and|but|hm+|honestly|actually|so)\W+)*)"
       r"(?:(?:'m|'re| am| are)? ?(?:really|probably|just|still|also|actually|honestly|unfortunately))*\s*")
CANT = re.compile(rf"{WHO}(?:can'?t|cannot|can not|won'?t(?: be able to)?|(?:'m |'re |am |are )?not (?:able to|going to|gonna)"
                  r"(?: be able to)?) (?:really |actually )?(?:make|come|do|go|attend|be there|join)\b", re.IGNORECASE)
OFF = re.compile(r"\b(?:cancel|call(?:ing)? off|skip|rain ?check on)\b|\bcall(?:ing)? (?:\w+ ){1,6}off\b|"
                 r"\bcount me out\b|\bdon'?t count me in\b", re.IGNORECASE)
# "Not sure about the 8th", "I don't know if I can make it Friday"; never "not sure what to wear".
DOUBT = (r"(?:\b(?:not|wasn'?t|ain'?t|isn'?t)(?: \w+)? (?:sure|certain)|\bunsure|\b(?:don'?t|didn'?t) know(?: yet)?)")
UNSURE = re.compile(rf"{DOUBT}(?: yet)?(?: (?:about|for|of|on)\b(?! (?:what|how|who|where|the (?:time|gift|food|dress)))|"
                    r" (?:if|whether|that)? ?(?:i|we|it)(?:'ll| will| can| could|'d| would|'m| am|'re| are)\b"
                    r"(?=.*\b(?:make|come|go|be|free|available|join|work)\b))|"
                    r"\b(?:i|we) (?:might|may) not (?:be able|make|come|be there|be free)\b", re.IGNORECASE)
BARE = re.compile(rf"^\W*(?:(?:oh|um+|hm+|uh|i'?m|i|honestly|sorry)\W+)*(?:{DOUBT}(?: yet)?|(?:can'?t|cannot))\W*$",
                  re.IGNORECASE)
KEEP = re.compile(r"\b(?:don'?t|do not|never|won'?t|not|why) (?:\w+ ){0,3}(?:cancel|skip|call)\b|\bwould you\b|\bcan'?t (?:wait|believe)\b|"
                  r"^\W*(?:why|did|have|has)\b|\bcan'?t (?:we|i|you)\b", re.IGNORECASE)
BACK = re.compile(r"\b(?:i|we) can (?:\w+ )?(?:make|do|come|go|be there|join)\b|\bafter all\b|\bcount me in\b|"
                  r"\b(?:i|we)(?:'ll| will) (?:be there|come|make it|go)\b|\bi'?m (?:in|free|coming)\b|"
                  r"\bworks\b|\blet'?s (?:do|go|keep)\b", re.IGNORECASE)


def about(sentence: str, plan: dict, named: list) -> bool:
    """Whether a sentence speaks of a plan: by its day when it names one, else by the family it is with, its place or
    what it is."""
    if named:
        return any(item.day == date.fromisoformat(plan['local_date']) for item in named)
    place = plan['place']['name']
    meal = plan_meals.WORDS.search(sentence) and plan['activity'] in plan_meals.EATING
    return bool(plan_meals.family_named(sentence, plan) or meal
                or len(place) >= 4 and re.search(rf'\b{re.escape(place)}\b', sentence, re.IGNORECASE))


def invited(connection, plan: dict) -> bool:
    """The companion asked the user to it, so it stands on an answer."""
    row = optional(connection, 'SELECT role FROM messages WHERE id=?', (plan['message_id'],))
    return bool(row) and row['role'] == 'companion'


def answering(connection, message: dict, plans: list[dict]) -> list[dict]:
    """The plan whose invitation is the message right before this one."""
    before = optional(connection, 'SELECT id, origin_id FROM messages WHERE timeline_id=? AND active=1 AND redacted_at '
                      'IS NULL AND seq<? ORDER BY seq DESC LIMIT 1', (message['timeline_id'], message['seq']))
    return [plan for plan in plans if before and plan['message_id'] in (before['id'], before['origin_id'])]


def turned_down(sentence: str) -> str | None:
    """'off' (they can't come), 'unsure', or None."""
    if KEEP.search(sentence) or own_plans.PAST.search(sentence) or own_plans.clock(sentence)[0]:
        return None
    if UNSURE.search(sentence):
        return 'unsure'
    return 'off' if CANT.search(sentence) or OFF.search(sentence) else None


def read(connection, message: dict, plans: list[dict], today: date, holidays: dict) -> tuple[dict, str] | None:
    """(the plan, 'off' or 'unsure') a message takes off."""
    asked = answering(connection, message, plans)
    for sentence in moving_plans.sentences(message['text']):
        if asked and BARE.search(sentence):
            return asked[0], 'unsure'
        how = turned_down(sentence)
        named = moving_plans.days_named(sentence, today, holidays) if how else []
        found = [plan for plan in plans if about(sentence, plan, named)] if how else []
        found = found or (asked if how and not named else [])
        found = [plan for plan in found if how == 'off' or invited(connection, plan)]
        if found:
            return found[0], how
    return None


def reopened(connection, message: dict, companion: dict, now: datetime, today: date, holidays: dict) -> dict | None:
    """A plan that came off in chat and that the user can come to after all."""
    off = [plan for plan in outings.in_force(connection, companion['active_timeline_id'], today.isoformat(), True)
           if plan['status'] == 'cancelled' and plan['called_off_by']
           and outings.window(plan, companion['version']['timezone'])[0] > now]
    for sentence in moving_plans.sentences(message['text']) if off else ():
        if not BACK.search(sentence) or own_plans.NEGATED.search(sentence) or moving_plans.UNSURE.search(sentence) or \
                UNSURE.search(sentence):
            continue
        named = moving_plans.days_named(sentence, today, holidays)
        found = next((plan for plan in off if about(sentence, plan, named)), None)
        if found and not outings.taken(connection, companion, date.fromisoformat(found['local_date'])):
            return found
    return None


def note(connection, message: dict, companion: dict) -> dict | None:
    """Take off the plan a user message turns down, or put it back on, before the reply is written (outings.note calls
    this after moving_plans). Idempotent per message."""
    if again := optional(connection, 'SELECT id FROM outings WHERE called_off_by=? OR back_on_by=?',
                         (message['id'], message['id'])):
        return outings.get(connection, again['id'])
    now = parse(message['created_at'])
    today = moving_plans.local_day(message, companion)
    holidays = own_plans.holiday_dates(connection, companion['version']['definition'], today)
    if back := reopened(connection, message, companion, now, today, holidays):
        from companion.life import their_people
        connection.execute("UPDATE outings SET status='planned', cancelled_at=NULL, called_off_by=NULL, "
                           'called_off_how=NULL, back_on_by=? WHERE id=?', (message['id'], back['id']))
        their_people.back_on(connection, companion, back, now)
        return outings.get(connection, back['id'])
    plans = moving_plans.coming(connection, companion, now)
    found = read(connection, message, plans, today, holidays) if plans else None
    if not found:
        return None
    plan, how = found
    connection.execute("UPDATE outings SET status='cancelled', cancelled_at=?, called_off_by=?, called_off_how=?, "
                       'back_on_by=NULL WHERE id=?', (message['created_at'], message['id'], how, plan['id']))
    if how == 'off':  # On its own day it can leave a little friction, as on Today (companion/life/rough_patches.py).
        from companion.life import rough_patches
        rough_patches.called_off(connection, companion, plan, now)
    return outings.get(connection, plan['id'])


# --- What the reply is told ---------------------------------------------------------------------------------------

def back_line(outing: dict) -> str:
    return (f"- The user can make it after all, so it is on again: {outings.what(outing)}, "
            f"{outings.day_text(outing['local_date'])} at {outing['at_time']}. Say so in this reply, in your own words.")


def off_line(outing: dict, fresh: bool) -> str:
    plan = f"{outings.what(outing)}, {outings.day_text(outing['local_date'])}"
    if outing['called_off_how'] == 'unsure':
        line = f"- Not settled: {plan}. The user is not sure about it, so nothing is booked and it is not a plan yet."
        return line + (' Let them know that is fine and leave it open in this reply, in your own words: no pressing, '
                       'and no speaking of it as set.' if fresh else ' Do not speak of it as set.')
    line = f'- Off: {plan}. The user said they can not make it.'
    return line + (' Take that in and answer it in this reply, in your own words.' if fresh else
                   ' Do not speak of it as still on.')


def context_lines(connection, companion: dict, now: datetime, today: date, fresh_ids: set[str]) -> list[tuple[str, str]]:
    """Plans that came off in chat, until their day is over: the conversation before it still names them as on."""
    return [(f"outing:{outing['id']}:off:{outing['called_off_by'] in fresh_ids}",
             off_line(outing, outing['called_off_by'] in fresh_ids))
            for outing in outings.in_force(connection, companion['active_timeline_id'], today.isoformat(), True)
            if outing['status'] == 'cancelled' and outing['called_off_by']
            and outings.window(outing, companion['version']['timezone'])[1] > now]
