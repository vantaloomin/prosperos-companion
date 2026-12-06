"""Storylines: things that unfold over days in the companion's life and their circle's (realism).

"Omg, my dad just got a promotion." "The new person at work keeps taking credit for my work." "I got
drunk and kissed my best friend." Each storyline is a fixed template with a cast drawn from the
circle (or the companion's own work, or their own days outside it), and two or three beats spread over the following days. Which
storyline starts on which day, who is in it and how each beat turns out are all decided by a seed
when it starts, never by a model. Beats stay hidden until their day comes, like the agenda.

The Life setting `drama` is the slider from quiet to soap opera: it sets how often a storyline
starts, how many can run at once and how far they can go. Quiet keeps to good news; realistic adds
everyday trouble; dramatic adds health scares, feuds and secret romances; soap opera adds drunk
kisses, separations and family secrets. A companion in a romance with the user never gets a
storyline about their own love life, and one seeing someone (a partner in their circle) never gets the drunk kiss
(a partner-aware version was tried and did not read better with the real model: v0.14 follow-ups, ab-b.md).

Beats reach the chat context told to the companion as "you" (decided, never contradicted, the ending
never guessed); a settled one stays pinned for two months by its outcome, then goes to memory search.
They can open a conversation (companion/life/openers.py) and are listed in Today, where the user can
end one.
Text names people as they are named now, so renaming someone carries over; removing someone ends
the storylines they are in.
"""
import random
from dataclasses import dataclass
from datetime import date, time, timedelta

from companion.clock import parse, stamp, zone
from companion.database import decode, encode, identifier, many, one, optional
from companion.errors import require
from companion.life import casting, circle, happenings, position, pronouns, routine, world_drama
from companion.life.position import BOSSED, STAFF
from companion.life.story_parts import Beat, Spent, Story, beat, either
from companion.life.storyline_bank import MORE, MORE_EFFECTS
from companion.life.storyline_charge import IN_CHARGE
from companion.world import lifespans, perception

LEVELS = ('quiet', 'realistic', 'dramatic', 'soap opera')
# Per drama level: chance a storyline starts on a given day, and how many can run at once.
START = CHANCES = (0.04, 0.08, 0.15, 0.28)
RUNNING = (1, 2, 3, 4)
REPEAT_AFTER = timedelta(days=90)
CATCH_UP_DAYS = 14
# A beat happens at its own time of day, seeded by the storyline and the beat (`beat_time`), so one person's news
# and another's never land at the same moment (tester, 2026-10-31: Sarek's and Spock's both at 13:13). Waking hours.
BEAT_HOURS = (time(8, 30), time(21, 0))
RECENT_DAYS = 21
SETTLED_DAYS = 60
# A beat that takes the companion's evening is pinned to the free block that holds this time (own_plans.assign); one
# that no slot could take happens in these hours instead, told without the claim on their time (Spent.short).
SPENT_AT = '19:00'
SPENT_HOURS = (time(18, 0), time(21, 0))
BUSY = {'work', 'study', 'sleep'}


STORIES = (
    # Quiet and up: good news.
    Story('parent_promotion', 0, 'employed parent', (
        beat('{a}, {name}\'s {a_rel}, got a promotion at work.', 'Omg, my {a_rel} just got a promotion!!', 'good'),)),
    # A parent who works for themselves (from home, their own shop) has their good news instead (v1.3.4).
    Story('parent_big_order', 0, 'independent parent', (
        beat('{a}, {name}\'s {a_rel}, landed a big order.', 'My {a_rel} just landed a huge order!!', 'good'),)),
    Story('sibling_engaged', 0, 'unmarried sibling', (
        beat('{name}\'s {a_rel} {a} got engaged.', 'BIG news: {a} just got engaged!!', 'good'),
        beat('{a} set a wedding date for next year.', "{a} set a date! I'm already stressing about what to wear lol",
             'good')), (5, 14)),
    # Grown into `expecting` (companion/life/families.py); kept so storylines told before v0.14 still read.
    Story('cousin_baby', 0, 'cousin', (
        beat('{name}\'s cousin {a} announced they are expecting a baby.',
             "My cousin {a} is having a baby!! What does that make me, a second cousin? idk", 'good'),), own=True),
    Story('friend_new_job', 0, 'friend with a job', (
        beat('{a} got a job offer and keeps asking {name} whether to take it.',
             "{a} got a job offer and won't stop asking me what to do"),
        either(('{a} took the new job.', '{a} took the job!! so proud of them', 'good'),
               ('{a} turned the job offer down and is staying where they are.',
                '{a} turned the job down in the end. honestly kind of relieved'))), (2, 5)),
    Story('promotion_chance', 0, 'work', (
        beat("{name} heard they are being considered for a promotion.",
             "ok don't jinx it but I might be up for a promotion??"),
        either(('{name} got the promotion.', 'I GOT IT. the promotion. I got it!!', 'good'),
               ('{name} did not get the promotion; it went to someone else.',
                "didn't get the promotion. it's fine. (it's not fine)", 'bad'))), (4, 10), positions=BOSSED),
    # Realistic: everyday trouble.
    Story('credit_taker', 1, 'work', (
        beat("A new coworker keeps taking credit for {name}'s work in meetings.",
             'the new person at work keeps taking credit for MY work. in meetings. out loud', 'bad'),
        either(('{name} spoke up in a meeting and made it clear whose work it was.',
                'spoke up in the meeting today. everyone knows whose work it was now', 'good'),
               ('{name} took the credit problem to their manager, who is keeping an eye on it.',
                "talked to my manager about the credit thing. they're keeping an eye on it"))), (2, 5),
        positions=BOSSED),
    Story('friend_breakup', 1, 'friend seeing someone', (
        beat('{a} went through a breakup, and {name} spent the evening on the phone with them.',
             'rough night. {a} got dumped and I was on the phone with them for hours', 'bad', Spent(
                 'stood-by', '{name} spent the evening on the phone with {a} after the breakup.',
                 '{own} spent the evening on the phone with {other} after the breakup.',
                 '{a} went through a breakup, and {name} has been checking in on {a_them}.',
                 '{a} got dumped. been checking in on {a_them}', 'sad')),
        beat('{a} is doing better after the breakup.', "{a}'s doing a lot better btw. bounced back fast",
             'good')), (4, 9)),
    Story('coworker_leaving', 1, 'coworker', (
        beat('{a} told {name} they are quitting.', 'noooo {a} is quitting. who am I supposed to eat lunch with',
             'bad'),
        beat("{a} had their last day, and {name} went to the send-off drinks.",
             "{a}'s last day today. we gave them a proper send-off", spent=Spent(
                 'send-off', "{name} went to the send-off drinks for {a}'s last day at work.",
                 '{own} had send-off drinks with {other}.',
                 "It was {a}'s last day at work.", "{a}'s last day today. it won't be the same", 'social'))),
     (5, 12), positions=BOSSED),
    Story('layoff_rumors', 1, 'work', (
        beat("There are rumors of layoffs at {name}'s work.", 'everyone at work is whispering about layoffs. fun times',
             'bad'),
        either(("The layoffs hit another team; {name}'s job is safe.", "my job's safe. the layoffs hit another team. "
                                                                         'feel awful for them though'),
               ('The layoffs at work were called off.', 'false alarm, the layoffs got called off!', 'good'))),
          (3, 8), positions=STAFF),
    # Dramatic: health scares, feuds, secret romances.
    Story('parent_health', 2, 'parent', (
        beat("{name}'s {a_rel} {a} had a health scare and is waiting on test results.",
             "kind of a scary day. my {a_rel} had a health thing and they're running tests", 'bad'),
        either(("{a}'s test results came back fine.", "{a_rel}'s results came back fine. I can breathe again",
                'good'),
               ("{a}'s test results mean treatment; they start soon and say they feel positive.",
                "{a_rel}'s starting treatment soon. they're being really positive about it", 'bad'))), (3, 7)),
    Story('friends_feud', 2, 'two friends', (
        beat('{a} and {b} had a falling out, and both of them are venting to {name}.',
             "ugh, {a} and {b} are fighting and I'm stuck in the middle", 'bad'),
        either(('{a} and {b} made up.', '{a} and {b} made up! peace has returned', 'good'),
               ("{a} and {b} still aren't speaking; {name} is seeing them separately.",
                "{a} and {b} are STILL not talking. I'm doing everything twice now"))), (3, 9)),
    Story('secret_couple', 2, 'two single friends', (
        beat('{name} found out {a} and {b} have been secretly seeing each other.', 'WAIT. {a} and {b}?? since WHEN'),
        either(('{a} and {b} made it official.', "{a} and {b} are official now lol. called it (I did not call it)",
                'good'),
               ("{a} and {b} broke it off, and it's awkward when they're in the same room.",
                '{a} and {b} broke up. group hangs are going to be SO awkward', 'bad'))), (5, 14)),
    Story('friend_fight', 2, 'close friend', (
        beat("{name} and {a} had an argument and haven't talked since.",
             "{a} and I had a big fight. I don't really want to get into it yet", 'bad'),
        either(('{name} and {a} talked it out and are okay again.', 'talked to {a}. we\'re good again', 'good'),
               ('{name} and {a} are still a bit cold with each other.',
                "things with {a} are still weird. we're talking but it's not the same", 'bad'))), (3, 8)),
    # Soap opera: drunk kisses, separations, family secrets, a coworker who won't take no.
    Story('work_creep', 3, 'work', (
        beat('A new guy at {name}\'s work keeps hitting on them, and it is getting uncomfortable.',
             'I hate the new guy at work. He keeps hitting on me.', 'bad'),
        either(('{name} told the new guy to knock it off, and he finally backed off.',
                'update on the new guy: I told him to knock it off and he actually did', 'good'),
               ('{name} reported the new guy to their manager after he kept at it.',
                'had to go to my manager about the new guy. ugh. glad I did though'))), (2, 5), positions=STAFF),
    Story('drunk_kiss', 3, 'best friend, single', (
        beat('{name} got drunk and kissed {a}, their best friend.', 'I got drunk and kissed my best friend. what do I do'),
        beat('{name} and {a} are being weird around each other.', "{a} and I are being so weird around each other. help"),
        either(('{name} and {a} agreed it was a mistake and are staying friends.',
                '{a} and I talked. we\'re staying friends. it was the tequila'),
               ('{name} and {a} decided to try dating.', "so... {a} and I are kind of trying a thing??", 'good'))),
          (1, 4)),
    Story('parents_separating', 3, 'parents', (
        beat("{a} and {b}, {name}'s parents, told {name} they are separating.",
             "my parents are separating. I did not see that coming", 'bad'),
        beat('{name} had a long dinner with {a} about the separation.',
             'long dinner with {a} about everything. it helped, I think', spent=Spent(
                 'family-dinner', '{name} had a long dinner with {a} about the separation.',
                 '{own} had a long dinner with {other} about the separation.',
                 '{name} and {a} talked through the separation.',
                 'talked with {a} about everything. it helped, I think', 'sad'))), (3, 8)),
    Story('love_triangle', 3, 'two single friends', (
        beat('{a} and {b} have both fallen for the same person, and it is turning into a whole thing.',
             "{a} and {b} like the SAME person. this is a soap opera"),
        either(('The person picked {a}, and {b} is not taking it well.', 'they picked {a}. {b} is NOT okay', 'bad'),
               ('The person picked neither of them, and {a} and {b} are bonding over it.',
                "plot twist: they picked neither. {a} and {b} are bonding over it lmao"))), (3, 9)),
    Story('family_secret', 3, 'parent', (
        beat('{name}\'s {a_rel} {a} let slip that {name} has a half-sibling they never knew about.',
             'so... apparently I have a half-sibling??'),
        beat('{name} looked the half-sibling up online but has not reached out.',
             "found my half-sibling online. haven't messaged. not sure I will")), (2, 6)),
)


# The rest of the bank, past a hundred stories in all (companion/life/storyline_bank.py, v1.5.0).
STORIES += MORE + IN_CHARGE

# Births and growing families (companion/life/families.py) writes these beats out in full, with the baby's name, the
# day each storyline starts; the stages here only stand for them.
STORIES += tuple(Story(key, 0, 'family', (beat('{name} heard some family news from {a}.', 'family news from {a}!', 'good'),),
                       own=True)
                 for key in ('expecting', 'adopting', 'baby_update', 'babysat', 'first_birthday'))
FAMILY = frozenset(('expecting', 'adopting', 'baby_update', 'babysat', 'first_birthday'))
OWN = frozenset(story.key for story in STORIES if story.own)
# Storylines the user is part of (companion/life/shared_storylines.py, v1.5.0) are rows here too, with the story
# `shared:<key>`. That module starts them, writes each beat out in full and decides what comes next from what the user
# did; this one tells them like any other.
SHARED = 'shared:'
SHARED_STORY = Story('shared', 0, 'you', (), own=True)


def shared(key: str) -> bool:
    return key.startswith(SHARED)


def own(key: str) -> bool:
    """Started and run by its own module, never by the drama roll, and outside its caps."""
    return key in OWN or shared(key)


# What each beat (story, beat, the alternative it took) does to the people in it (companion/life/happenings.py), and
# whom: 'a', or 'ab' for both.
EFFECTS = {
    ('parent_promotion', 0, 0): ('promoted', 'a'), ('parent_big_order', 0, 0): ('big_order', 'a'),
    ('friend_new_job', 0, 0): ('job_offer', 'a'), ('friend_new_job', 1, 0): ('new_job', 'a'),
    ('friend_new_job', 1, 1): ('stayed_put', 'a'),
    ('coworker_leaving', 0, 0): ('gave_notice', 'a'), ('coworker_leaving', 1, 0): ('left_job', 'a'),
    ('friend_breakup', 0, 0): ('broke_up', 'a'), ('friend_breakup', 1, 0): ('doing_better', 'a'),
    ('friends_feud', 0, 0): ('fell_out', 'ab'), ('friends_feud', 1, 0): ('made_up', 'ab'),
    ('friends_feud', 1, 1): ('not_speaking', 'ab'),
    ('secret_couple', 1, 0): ('together', 'ab'), ('secret_couple', 1, 1): ('apart', 'ab'),
    ('love_triangle', 1, 0): ('picked', 'a'),
    ('sibling_engaged', 0, 0): ('engaged', 'a'),
    ('parents_separating', 0, 0): ('separated', 'ab'),
    ('parent_health', 0, 0): ('health_scare', 'a'), ('parent_health', 1, 0): ('results_fine', 'a'),
    ('parent_health', 1, 1): ('treatment', 'a'),
    ('drunk_kiss', 2, 1): ('dating_companion', 'a'),
} | MORE_EFFECTS


def find_story(key) -> Story:
    if shared(key):
        return SHARED_STORY
    return next(story for story in STORIES if story.key == key)


def drama(connection) -> int:
    return world_drama.level(connection)


# Casting ------------------------------------------------------------------------------------------

def kind(person: dict) -> str:
    return circle.role_kind(person['role'])


def working(person: dict) -> bool:
    details = decode(person['details'])
    # Retiring follows their age in human terms (companion/world/lifespans.py; the city's own lifespans aside).
    span = lifespans.lifespan_of(details.get('folk'), None, details.get('lifespan'))
    return (lifespans.life_age(details.get('age'), span) or 40) < 67 and details.get('career') != 'Retired'


FRIENDLY = {'friends', 'old friends', 'coworkers'}
# Casts about someone's work, for people under retirement age.
WORKING_CASTS = {'employed parent', 'independent parent'}
# Someone the companion is seeing, in their circle (companion/life/love_life.py, or named on their sheet).
PARTNERS = {'partner', 'spouse', 'wife', 'husband', 'girlfriend', 'boyfriend', 'fiancée', 'fiancé'}


def casts(story: Story, people: list[dict], definition: dict, known: casting.Facts | None = None) -> list[tuple[str, ...]]:
    """Every cast this story could have from these people (ids), in circle order: only people the story can be true
    for (companion/life/casting.py). `known` is what the rules know of the world (casting.facts)."""
    known = known or casting.Facts(people=people)
    if not position.fits(story.positions, known.position):
        return []  # A story about their work that needs someone above them, or someone under them.
    if story.cast == 'work':
        return [()] if circle.work_blocks(definition) and known.companion_employed else []
    if story.cast == 'self':  # The companion's own days outside work: true for anyone.
        return [()]
    if story.cast == 'best friend, single' and (definition.get('relationship') == 'romance' or
                                                 any(person['role'] in PARTNERS for person in people)):
        return []
    if story.cast in casting.SINGLE:
        rule = casting.SINGLE[story.cast]
        return [(person['id'],) for person in people if rule(person, known) and
                (story.cast not in WORKING_CASTS or working(person))]
    return [cast for cast in pair_casts(story.cast, people) if casting.PAIRS[story.cast](
        *(next(person for person in people if person['id'] == person_id) for person_id in cast), known)]


def pair_casts(cast: str, people: list[dict]) -> list[tuple[str, str]]:
    """Two people a story could be about by how they know each other: married parents, or two friends."""
    pairs = []
    for index, first in enumerate(people):
        for second in people[index + 1:]:
            how = circle.tie(first, second)
            if cast == 'parents' and how == 'married':
                pairs.append((first['id'], second['id']))
            elif cast != 'parents' and how in FRIENDLY and not {kind(first), kind(second)} & circle.FAMILY:
                pairs.append((first['id'], second['id']))
    return pairs


def running(connection, timeline_id, today: str) -> list[dict]:
    rows = many(connection, "SELECT * FROM storylines WHERE timeline_id=? AND status='running'", (timeline_id,))
    return [row for row in rows if decode(row['stages'])[-1]['on'] > today]


def start(connection, companion, people, day: date, level: int, lone: bool = False) -> dict | None:
    """The storyline that starts on this day, if one does: seeded by the timeline and the date. A companion alone
    in their world gets a few more (companion/life/world_drama.py)."""
    timeline_id, definition = companion['active_timeline_id'], companion['version']['definition']
    rng = random.Random(f'storyline:{timeline_id}:{day.isoformat()}')
    drawn = [row for row in running(connection, timeline_id, day.isoformat()) if not own(row['story'])]
    if rng.random() >= START[level] * (world_drama.ALONE if lone else 1) or len(drawn) >= RUNNING[level]:
        return None
    since = (day - REPEAT_AFTER).isoformat()
    recent = many(connection, 'SELECT story, cast_ids FROM storylines WHERE timeline_id=? AND started_on>=?',
                  (timeline_id, since))
    used = {row['story'] for row in recent}
    busy = {person for row in running(connection, timeline_id, day.isoformat()) for person in decode(row['cast_ids'])}
    options, known = [], casting.facts(connection, companion, people, day)
    for story in STORIES:
        if story.own or story.level > level or story.key in used:
            continue
        free = [cast for cast in casts(story, people, definition, known) if not set(cast) & busy]
        if free:
            options.append((story, free, 3 if story.level == level else 1))
    if not options:
        return None
    story, free, _weight = rng.choices(options, [weight for *_rest, weight in options])[0]
    cast, on, stages = rng.choice(free), day, []
    for index, alternatives in enumerate(story.stages):
        if index:
            on += timedelta(days=rng.randint(*story.gap))
        if len(alternatives) > 1:
            # How it turns out is left to the consequence engine on the day (settle).
            stages.append({'on': on.isoformat(), 'text': '', 'share': '', 'tone': '', 'pending': choice_key(story, index)})
            continue
        chosen = alternatives[0]
        stages.append({'on': on.isoformat(), 'text': chosen.text, 'share': chosen.share, 'tone': chosen.tone})
    return {'story': story.key, 'level': story.level, 'cast_ids': list(cast), 'stages': stages}


def choice_key(story: Story, index: int) -> str:
    return f'storyline:{story.key}:{index}'


def settle(connection, companion, today: date, now) -> int:
    """Turnings whose day has come are decided by the consequence engine (companion/consequences.py), from the
    people in the storyline as things stand now, and written into the storyline. Returns how many."""
    timeline_id, settled = companion['active_timeline_id'], 0
    for row in many(connection, "SELECT * FROM storylines WHERE timeline_id=? AND status='running'", (timeline_id,)):
        if shared(row['story']):
            continue  # What comes next follows what the user did (shared_storylines.follow).
        stages = decode(row['stages'])
        due = [index for index, stage in enumerate(stages) if stage.get('pending') and stage['on'] <= today.isoformat()]
        for index in due:
            stages[index] = decided_stage(connection, companion, row, index, stages[index], now)
            settled += 1
        if due:
            connection.execute('UPDATE storylines SET stages=? WHERE id=?', (encode(stages), row['id']))
    return settled


def decided_stage(connection, companion, row, index: int, stage: dict, now) -> dict:
    from companion import consequences
    story, definition = find_story(row['story']), companion['version']['definition']
    alternatives = story.stages[index]
    names = cast_names(connection, row, definition)
    outcome = consequences.decide(
        connection, timeline_id=row['timeline_id'], choice=stage['pending'], subject=f"storyline:{row['id']}",
        facts=facts(connection, companion, row, now), names=names,
        labels=[fill(item.text, row, names_by_id(connection, row), definition) for item in alternatives],
        day=stage['on'], timestamp=stamp(now), holders=holders(companion, row), now=now)
    return outcome_stage(stage['on'], alternatives[outcome['picked']], outcome['id'])


def outcome_stage(on: str, chosen: Beat, consequence_id: str) -> dict:
    return {'on': on, 'text': chosen.text, 'share': chosen.share, 'tone': chosen.tone, 'consequence': consequence_id}


def names_by_id(connection, row) -> dict:
    return {person['id']: named(person) for person in circle.people(connection, row['timeline_id'], include_removed=True)}


def named(person: dict) -> dict:
    """{name, role, pronouns} of someone in a storyline, as its text names them."""
    return {'name': person['name'], 'role': person['role'], 'pronouns': circle.details_of(person).get('pronouns')}


def holders(companion, row) -> dict:
    """Whom an outcome's marks can land on: the companion (me) and the people in the story (a, b)."""
    from companion.memory import pairs
    return {'me': pairs.companion_key(companion['id']), **dict(zip(('a', 'b'), decode(row['cast_ids']), strict=False))}


def cast_names(connection, row, definition: dict) -> dict:
    """{name, a, b} for the engine's reasons."""
    found = names_by_id(connection, row)
    cast = [found.get(person, {'name': 'someone'})['name'] for person in decode(row['cast_ids'])]
    return {'name': definition['name'].split()[0], 'a': cast[0] if cast else 'someone',
            'b': cast[1] if len(cast) > 1 else 'someone'}


def facts(connection, companion, row, now) -> dict:
    """What the engine reads for a storyline: the drama level, how close the companion is to each person in
    it, how the two of them know each other, the first person's age, and the companion's own description."""
    from companion import consequences
    from companion.memory import pairs
    people = {person['id']: person for person in circle.people(connection, row['timeline_id'], include_removed=True)}
    cast = [people[person] for person in decode(row['cast_ids']) if person in people]
    me, definition = pairs.companion_key(companion['id']), companion['version']['definition']
    day = local_today(companion, now).isoformat()
    found = {'drama': drama(connection), 'sheet': {group for group in consequences.WORDS
                                                  if consequences.sheet_has(definition, group)},
             'mood': consequences.total(connection, row['timeline_id'], me, 'mood', day),
             'money': consequences.total(connection, row['timeline_id'], me, 'money', day)}
    for field, person in zip(('a', 'b'), cast, strict=False):
        found[f'closeness_{field}'] = pairs.closeness(connection, me, person['seed'], now)
    if cast:
        found['age_a'] = decode(cast[0]['details']).get('age')
    if len(cast) > 1:
        found['tie'] = circle.tie(cast[0], cast[1])
    return found


def fork_stages(connection, row, copy_id: str, timeline_id: str, cutoff: str) -> list[dict]:
    """A storyline's stages for a new timeline's copy: turnings decided by the fork keep their outcome (copied
    with it), later ones are left for the copy's own engine to decide."""
    from companion import consequences
    if shared(row['story']):
        from companion.life import shared_storylines
        return shared_storylines.fork_stages(connection, row, copy_id, timeline_id, cutoff)
    story, stages = find_story(row['story']), decode(row['stages'])
    for index, stage in enumerate(stages):
        if stage.get('odds'):  # A baby's odds (families.keep_odds), on the news the fork already had.
            stages[index] = {**stage, 'odds': consequences.copy(connection, stage['odds'], timeline_id, f'baby:{copy_id}')}
        if not stage.get('consequence'):
            continue
        if stage['on'] > cutoff:
            stages[index] = {'on': stage['on'], 'text': '', 'share': '', 'tone': '', 'pending': choice_key(story, index)}
        else:
            copied = consequences.copy(connection, stage['consequence'], timeline_id, f'storyline:{copy_id}')
            stages[index] = {**stage, 'consequence': copied}
    return stages


def local_today(companion, now) -> date:
    return now.astimezone(zone(companion['version']['timezone'])).date()


def advance(connection, companion, now) -> int:
    """Decide the storylines that started on each day since the last check, how their turnings went, and write what
    happened into people's lives (cheap, no model). Returns how many started."""
    started = start_due(connection, companion, now)
    settle(connection, companion, local_today(companion, now), now)
    record_due(connection, companion, now)
    return started


def start_due(connection, companion, now) -> int:
    """Start the storylines due on each day since the last check. The agenda runs this before it writes the days
    ahead (companion/life/agenda.py extend), so an evening a storyline takes is in the days it fills in."""
    timeline_id, today = companion['active_timeline_id'], local_today(companion, now)
    end_removed(connection, timeline_id, today, now)
    end_unfitting(connection, companion, today, now)
    level, lone = drama(connection), world_drama.alone(connection)
    cursor = optional(connection, 'SELECT through FROM storyline_days WHERE timeline_id=?', (timeline_id,))
    first = today - timedelta(days=CATCH_UP_DAYS)
    day = max(date.fromisoformat(cursor['through']) + timedelta(days=1), first) if cursor else today
    people = circle.people(connection, timeline_id)
    started = 0
    while day <= today:
        found = start(connection, companion, people, day, level, lone)
        if found:
            connection.execute(
                'INSERT INTO storylines (id, timeline_id, story, level, cast_ids, stages, started_on, status, created_at) '
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?)",
                (identifier(), timeline_id, found['story'], found['level'], encode(found['cast_ids']),
                 encode(found['stages']), day.isoformat(), stamp(now)))
            started += 1
        day += timedelta(days=1)
    connection.execute('INSERT INTO storyline_days (timeline_id, through) VALUES (?, ?) ON CONFLICT(timeline_id) '
                       'DO UPDATE SET through=excluded.through', (timeline_id, today.isoformat()))
    return started


def chosen_beat(row: dict, index: int, stage: dict) -> Beat | None:
    """The beat a stage took, once it has its outcome."""
    story = find_story(row['story'])
    if stage.get('pending') or index >= len(story.stages):
        return None
    return next((item for item in story.stages[index] if item.text == stage['text']), None)


def effect_of(row: dict, index: int, stage: dict) -> tuple[str, str] | None:
    """(happenings kind, who) for a beat that has its outcome, or None."""
    found = chosen_beat(row, index, stage)
    if found is None:
        return None
    chosen = find_story(row['story']).stages[index].index(found)
    return EFFECTS.get((row['story'], index, chosen))


def spent_of(row: dict, index: int, stage: dict) -> Spent | None:
    """The time with someone a beat takes from the companion's day, or None."""
    found = chosen_beat(row, index, stage)
    return found.spent if found else None


def record_due(connection, companion, now) -> int:
    """Every beat that has happened is written into the lives of the people in it (companion/life/happenings.py): a
    line in their diary and the change it describes. Once each, so it also fills in beats from before v1.3.4, for
    storylines still within the two months they stay in mind (SETTLED_DAYS)."""
    local = now.astimezone(zone(companion['version']['timezone']))
    today, clock = local.date().isoformat(), local.strftime('%H:%M')
    since = (local.date() - timedelta(days=SETTLED_DAYS)).isoformat()
    rows = [row for row in many(connection, "SELECT * FROM storylines WHERE timeline_id=? AND status='running' AND "
                                'started_on>=? ORDER BY started_on', (companion['active_timeline_id'], (local.date() - timedelta(
                                    days=SETTLED_DAYS * 3)).isoformat()))
            if not own(row['story']) and (decode(row['stages'])[-1]['on'] >= since or decode(row['stages'])[-1].get('pending'))]
    times, recorded = timing(connection, companion, rows), 0
    for row in rows:
        stages, cast = decode(row['stages']), decode(row['cast_ids'])
        for index, stage in enumerate(stages):
            found, at = effect_of(row, index, stage), beat_at(row, index, stage, times)
            if not found or not happened(stage, at, today, clock):
                continue
            kind, who = found
            for place, subject in enumerate(cast[:len(who)]):
                other = cast[1 - place] if len(cast) > 1 else None
                when = lead_in(connection, subject, stage['on'], at) if spent_of(row, index, stage) else at
                recorded += happenings.record(connection, companion, subject=subject, source=f"storyline:{row['id']}:{index}",
                                              kind=kind, day=stage['on'], at=when, other=other if who == 'ab' else None,
                                              now=now)
    return recorded


def lead_in(connection, subject: str, day: str, at: str) -> str:
    """When what happened to someone comes before the evening spent with them ("It was Dana's last day at work.", then
    the send-off): the end of their work that day when it ends by then, else just before the evening."""
    row = optional(connection, 'SELECT schedule FROM circle_people WHERE id=?', (subject,))
    schedule, _default = routine.blocks({'schedule': decode(row['schedule']) or []}) if row and row['schedule'] else ([], True)
    ends = [block.end.strftime('%H:%M') for block in schedule if block.kind in ('work', 'study') and
            block.on(date.fromisoformat(day)) and block.start < block.end and block.end.strftime('%H:%M') < at]
    return max(ends) if ends else clock_of(max(minutes(time(int(at[:2]), int(at[3:]))) - 1, 0))


# Time with someone ---------------------------------------------------------------------------------------------------

def as_plans(connection, timeline_id: str, since: str) -> dict[str, list[dict]]:
    """The evenings running storylines take from the companion's day (the friend after a breakup, a coworker's send-off,
    a long dinner with a parent), by local date in the shape own_plans.assign takes (companion/life/agenda.py). The
    entry names the person, so their own day holds the same evening (companion/life/joint.py)."""
    result = {}
    for row in many(connection, "SELECT * FROM storylines WHERE timeline_id=? AND status='running'", (timeline_id,)):
        if own(row['story']):
            continue
        cast = decode(row['cast_ids'])
        for index, stage in enumerate(decode(row['stages'])):
            spent = spent_of(row, index, stage)
            if not spent or stage['on'] < since or spent.with_cast >= len(cast):
                continue
            person = optional(connection, "SELECT id, name FROM circle_people WHERE id=? AND status='active'",
                              (cast[spent.with_cast],))
            if person:
                result.setdefault(stage['on'], []).append({
                    'id': f"storyline:{row['id']}:{index}", 'at_time': SPENT_AT,
                    'storyline': {'id': row['id'], 'beat': index, 'story': row['story'],
                                  'with': {'id': person['id'], 'name': person['name']}}})
    return result


def entry(plan: dict, block: dict, definition: dict) -> dict:
    """The agenda entry for the slot a storyline's evening takes: the companion with that person, as the beat says."""
    found = plan['storyline']
    spent = next(item.spent for item in find_story(found['story']).stages[found['beat']] if item.spent)
    period = era_words(definition)
    return {'summary': period(spent.summary).format(name=definition['name'], a=found['with']['name']),
            'post': None, 'mood': spent.mood, 'activity': spent.activity, 'place': None, 'with': found['with'],
            'weather': block.get('weather'),
            'storyline': {'id': found['id'], 'beat': found['beat'], 'theirs': period(spent.theirs)},
            'composer_version': 'storyline-1'}


def era_words(definition: dict):
    """What a line says in a city of another era instead of today's phone or internet (PERIOD)."""
    if perception.era_modern(definition):
        return lambda text: text

    def period(text: str) -> str:
        for today, then in PERIOD.items():
            text = text.replace(today, then)
        return text
    return period


@dataclass(frozen=True)
class Timing:
    """What sets the time of day a beat happens: the companion's routine, and the slots storylines' evenings took
    ({(storyline id, beat): 'HH:MM'})."""
    schedule: list
    pins: dict


def timing(connection, companion, rows) -> Timing:
    schedule, _default = routine.blocks(companion['version']['definition'])
    return Timing(schedule, pinned(connection, companion, rows))


def pinned(connection, companion, rows) -> dict[tuple[str, int], str]:
    """When each storyline evening began in the companion's day, where a slot took it."""
    tz, found = zone(companion['version']['timezone']), {}
    for row in rows:
        for index, stage in enumerate(decode(row['stages'])):
            if not spent_of(row, index, stage):
                continue
            slot = optional(connection, "SELECT starts_at FROM life_agenda WHERE timeline_id=? AND subject='companion' "
                            "AND local_date=? AND json_extract(entry, '$.storyline.id')=? AND "
                            "json_extract(entry, '$.storyline.beat')=? LIMIT 1",
                            (row['timeline_id'], stage['on'], row['id'], index))
            if slot:
                found[(row['id'], index)] = parse(slot['starts_at']).astimezone(tz).strftime('%H:%M')
    return found


# A thought or a piece of news about an ended storyline: its topic or source is `storyline:<id>:<beat>`.
ENDED_SOURCE = ("EXISTS (SELECT 1 FROM storylines s WHERE s.status='ended' AND {column} LIKE 'storyline:' || s.id || ':%')")


def end_removed(connection, timeline_id, today: date, now):
    """Someone removed from the circle takes their unfinished storylines with them; settled ones stay told."""
    removed = {row['id'] for row in many(connection, "SELECT id FROM circle_people WHERE timeline_id=? "
                                         "AND status='removed'", (timeline_id,))}
    for row in many(connection, "SELECT id, cast_ids, stages FROM storylines WHERE timeline_id=? AND status='running'",
                    (timeline_id,)):
        last = decode(row['stages'])[-1]
        settled = last['on'] <= today.isoformat() and not last.get('pending')
        if set(decode(row['cast_ids'])) & removed and not settled:
            connection.execute("UPDATE storylines SET status='ended' WHERE id=?", (row['id'],))
            happenings.take_back(connection, timeline_id, f"storyline:{row['id']}:", now)


def end_unfitting(connection, companion, today: date, now):
    """A story about their work that no longer fits where they stand there (companion/life/position.py: the user
    says they run the place, or their card now reads that way) ends quietly before its next beat, the way one about
    someone removed does: an owner is not left waiting to hear whether the layoffs reach them."""
    held = position.companion_position(connection, companion)
    if not held:
        return
    stories = {story.key: story for story in STORIES}
    for row in many(connection, "SELECT id, story, stages FROM storylines WHERE timeline_id=? AND status='running'",
                    (companion['active_timeline_id'],)):
        story = stories.get(row['story'])
        if not story or position.fits(story.positions, held):
            continue
        last = decode(row['stages'])[-1]
        if not (last['on'] <= today.isoformat() and not last.get('pending')):
            connection.execute("UPDATE storylines SET status='ended' WHERE id=?", (row['id'],))
            happenings.take_back(connection, companion['active_timeline_id'], f"storyline:{row['id']}:", now)


# The chat context speaks to the companion: a template's third person becomes "you" before it is filled.
SECOND_PERSON = (("{name}'s", 'your'), ('{name} is ', 'you are '), ('{name} was ', 'you were '), ('{name} has ', 'you have '), ('{name} keeps ', 'you keep '),
                 ('but has not', 'but have not'), ('{name} heard they are', 'you heard you are'),
                 ('hitting on them', 'hitting on you'), ('to their manager', 'to your manager'),
                 ('their best friend', 'your best friend'), ('they never knew', 'you never knew'), ('{name}', 'you'))


# Phrases about the companion, said with their own pronouns when those are known (companion/life/pronouns.py).
THIRD_PERSON = (('heard they are', 'heard {they} {are}'), ('hitting on them', 'hitting on {them}'),
                ('to their manager', 'to {their} manager'), ('their best friend', '{their} best friend'),
                ('they never knew', '{they} never knew'))


def second_person(text: str) -> str:
    for old, new in SECOND_PERSON:
        text = text.replace(old, new)
    return text


# Views --------------------------------------------------------------------------------------------

# What a beat (and what they tell the user of it) says in a city of another era instead of today's phone or internet (companion/world/perception.py).
PERIOD = {'spent the evening on the phone with': 'spent the evening sitting up with',
          'I was on the phone with them for hours': 'I sat up with them for hours',
          'looked the half-sibling up online': 'asked around about the half-sibling',
          "found my half-sibling online. haven't messaged": "found out where my half-sibling lives. haven't written"}


# The user in a storyline they are part of: "you" on the screens, "the user" when it is told to the companion.
USER_SHOWN = {'user': 'you', 'User': 'You', 'user_s': 'your'}
USER_TOLD = {'user': 'the user', 'User': 'The user', 'user_s': "the user's"}


def fill(text: str, row: dict, names: dict, definition: dict, you=False) -> str:
    text = era_words(definition)(text)
    text = second_person(text) if you else text
    cast = decode(row['cast_ids'])
    people = [names.get(person_id, {'name': 'someone', 'role': 'friend'}) for person_id in cast]
    values = {'name': definition['name'], 'a': '', 'b': '', 'a_rel': '', 'a_them': 'them', 'a_their': 'their',
              **(USER_TOLD if you else USER_SHOWN)}
    if people:
        theirs = pronouns.person(people[0].get('pronouns'))
        values |= {'a': people[0]['name'], 'a_rel': people[0]['role'], 'a_them': theirs['them'],
                   'a_their': theirs['their']}
    if len(people) > 1:
        values['b'] = people[1]['name']
    filled = pronouns.said(text.format(**values), THIRD_PERSON, definition)
    return filled[0].upper() + filled[1:] if filled else filled


def beat_time(storyline_id: str, index: int) -> str:
    """The seeded time of day for a beat, 'HH:MM': it stays put, and is different for every storyline."""
    start, end = (minutes(moment) for moment in BEAT_HOURS)
    found = random.Random(f'beat-time:{storyline_id}:{index}').randrange(start, end + 1)
    return clock_of(found)


def minutes(moment: time) -> int:
    return moment.hour * 60 + moment.minute


def clock_of(found: int) -> str:
    return f'{found // 60:02d}:{found % 60:02d}'


def beat_at(row: dict, index: int, stage: dict, times: Timing) -> str:
    """When a beat happens, 'HH:MM'. One that takes the companion's evening happens when the slot it took begins, or
    in the evening hours when no slot could take it; any other keeps to the companion's waking hours outside work
    that day (v1.4.0), at its seeded time where that fits."""
    seeded = beat_time(row['id'], index)
    if spent_of(row, index, stage):
        return times.pins.get((row['id'], index)) or within(seeded, [tuple(minutes(moment) for moment in SPENT_HOURS)],
                                                            f"{row['id']}:{index}")
    return within(seeded, free_hours(times.schedule, date.fromisoformat(stage['on'])), f"{row['id']}:{index}")


def free_hours(schedule, day: date) -> list[tuple[int, int]]:
    """The stretches of BEAT_HOURS on this day the companion is not at work, in class or asleep: [low, high] in
    minutes."""
    spans = [tuple(minutes(moment) for moment in BEAT_HOURS)]
    for begins, ends in busy_hours(schedule, day):
        spans = [piece for low, high in spans for piece in cut(low, high, begins, ends)]
    return spans


def cut(low: int, high: int, begins: int, ends: int) -> list[tuple[int, int]]:
    """[low, high] without [begins, ends)."""
    if ends <= low or begins > high:
        return [(low, high)]
    return [piece for piece in ((low, begins - 1), (ends, high)) if piece[0] <= piece[1]]


def busy_hours(schedule, day: date) -> list[tuple[int, int]]:
    """[start, end) in minutes of the day's work, study and sleep blocks, a night's from the evening before too."""
    found = []
    for block in schedule:
        if block.kind not in BUSY:
            continue
        begins, ends = minutes(block.start), minutes(block.end)
        if block.on(day):
            found.append((begins, ends if ends > begins else 24 * 60))
        if ends <= begins and block.on(day - timedelta(days=1)):
            found.append((0, ends))
    return found


def within(seeded: str, spans: list[tuple[int, int]], seed: str) -> str:
    """The seeded time where it falls in one of these spans, else a time drawn across them; the seeded time when there
    are none."""
    found = int(seeded[:2]) * 60 + int(seeded[3:])
    if not spans or any(low <= found <= high for low, high in spans):
        return seeded
    pick = random.Random(f'beat-within:{seed}').randrange(sum(high - low + 1 for low, high in spans))
    for low, high in spans:
        if pick <= high - low:
            return clock_of(low + pick)
        pick -= high - low + 1
    return seeded


def happened(stage: dict, at: str, today: str, clock: str) -> bool:
    """A beat has happened once its day has come and, on that day, its time (`beat_at`) has too."""
    return not stage.get('pending') and (stage['on'] < today or (stage['on'] == today and at <= clock))


def told(row: dict, index: int, stage: dict, times: Timing) -> tuple[str, str]:
    """(text, share) of a beat: a storyline evening no slot took is told without the claim on their time."""
    spent = spent_of(row, index, stage)
    if spent and (row['id'], index) not in times.pins:
        return spent.short, spent.short_share
    return stage['text'], stage['share']


def view(row: dict, names: dict, definition: dict, today: str, you=False, clock: str = '24:00',
         times: Timing | None = None) -> dict:
    """`clock` is the companion's local time ('HH:MM'); a beat due later today waits for it."""
    stages, times = decode(row['stages']), times or Timing([], {})
    beats = []
    for index, stage in enumerate(stages):
        at = beat_at(row, index, stage, times)
        if not happened(stage, at, today, clock):
            continue
        text, share = told(row, index, stage, times)
        beats.append({'on': stage['on'], 'time': at, 'text': fill(text, row, names, definition, you),
                      'share': fill(share, row, names, definition), 'tone': stage['tone'],
                      'consequence': stage.get('consequence') or stage.get('odds'), 'told': stage.get('told')})
    return {'id': row['id'], 'story': row['story'], 'level': LEVELS[row['level']], 'started_on': row['started_on'],
            'status': row['status'], 'cast': [{'id': person_id, **names[person_id]} for person_id in
                                              decode(row['cast_ids']) if person_id in names],
            'beats': beats, 'unfolding': row['status'] == 'running' and len(beats) < len(stages),
            'with_you': shared(row['story'])}


def visible(connection, companion, now, include_ended=False, you=False, shown=False, with_you=True,
            started_from: str = '') -> list[dict]:
    """Storylines with at least one beat that has happened, newest first; `you` tells them to the companion. Babies
    and children (companion/life/families.py) only reach a prompt while the adult side is off; `shown` is for the
    screens, which always list them. `with_you` False leaves out the ones the user is part of
    (companion/life/shared_storylines.py), for readers that pass a beat on in words written about other people.
    `started_from` keeps to the ones that began on or after that day."""
    from companion.life import families
    timeline_id, definition = companion['active_timeline_id'], companion['version']['definition']
    local = now.astimezone(zone(companion['version']['timezone']))
    today, clock = local.date().isoformat(), local.strftime('%H:%M')
    names = {row['id']: named(row) for row in circle.people(connection, timeline_id, include_removed=True)}
    status = '' if include_ended else "AND status='running' "
    rows = many(connection, f'SELECT * FROM storylines WHERE timeline_id=? {status}AND started_on<=? '
                'AND started_on>=? ORDER BY started_on DESC', (timeline_id, today, started_from))
    if not shown and families.withheld(connection):
        rows = [row for row in rows if row['story'] not in FAMILY]
    if not with_you:
        rows = [row for row in rows if not shared(row['story'])]
    times = timing(connection, companion, rows)
    found = (view(row, names, definition, today, you, clock, times) for row in rows)
    return [item for item in found if item['beats']]


def context_lines(connection, companion, now) -> list[tuple[str, str]]:
    """Recent storylines for the chat context, told to the companion: what happened so far, and whether it is
    still unfolding. A settled one stays pinned for SETTLED_DAYS after its last beat, by its outcome once older."""
    today = local_today(companion, now)
    recent, pinned = ((today - timedelta(days=days)).isoformat() for days in (RECENT_DAYS, SETTLED_DAYS))
    result = []
    # One the user is part of is told with their part in it (shared_storylines.context_lines).
    for item in visible(connection, companion, now, you=True, with_you=False):
        last = item['beats'][-1]
        if last['on'] >= recent:
            text = ' Then: '.join(beat_['text'] for beat_ in item['beats'])
            tail = ' Still unfolding: you do not know how it ends yet.' if item['unfolding'] else ''
            result.append((item['id'], f"- Since {item['started_on']}: {text}{tail}"))
        elif not item['unfolding'] and last['on'] >= pinned:
            result.append((item['id'], f"- Settled on {last['on']}: {last['text']}"))
    return result


def recall_items(connection, companion, now) -> list[dict]:
    """Settled storylines past the pinned window, for memory search (companion/memory/context.py): {id, day, text}."""
    pinned = (local_today(companion, now) - timedelta(days=SETTLED_DAYS)).isoformat()
    return [{'id': item['id'], 'day': item['beats'][-1]['on'],
             'text': ' Then: '.join(beat_['text'] for beat_ in item['beats'])}
            for item in visible(connection, companion, now, you=True)
            if not item['unfolding'] and item['beats'][-1]['on'] < pinned]


def news_reason(told: str, day: str, today: date) -> str:
    """Why a first text tells a beat: one of today "just happened"; one from an earlier day names it. The lunch the two
    had the day before, sent the next evening as "just happened", was told as that day's in 8 replies of 8 on the
    tester's world, with Sett at work and her at home; 0 of 16 with the day named (A/B, tester 2026-12-06)."""
    if day >= today.isoformat():
        return f'Something just happened in your life: {told} Tell the user, the way you would text a friend. Do not ' \
            'add what happens next.'
    then = date.fromisoformat(day)
    named = f'{then:%A} {then:%B} {then.day}'
    when, short = (f'yesterday, {named}', 'yesterday') if (today - then).days == 1 else (f'on {named}', then.strftime('%A'))
    return f'Something happened in your life {when} (not today): {told} Tell the user, the way you would text a ' \
        f'friend, as something from {short}. Do not add what happens next.'


def fresh_beats(connection, companion, now) -> list[tuple[str, dict]]:
    """Beats that happened today or yesterday, for a first message: (trigger key, beat)."""
    yesterday = (local_today(companion, now) - timedelta(days=1)).isoformat()
    result = []
    # One the user is part of sends its own texts and invitations (shared_storylines.beats_due).
    for item in visible(connection, companion, now, you=True, with_you=False):
        for index, beat_ in enumerate(item['beats']):
            if beat_['on'] >= yesterday and not beat_.get('told'):  # Told by the companion already (said_events).
                result.append((f"storyline:{item['id']}:{index}", beat_))
    return result


def listing(database, include_ended=False) -> list[dict]:
    from companion.characters import require_current
    with database.connect() as connection:
        return on_screen(connection, require_current(connection), database.clock.now(), include_ended)


def on_screen(connection, companion, now, include_ended=False) -> list[dict]:
    """Today's list: the ones the user is part of carry their part in each beat, and leave a week after they are
    over (shared_storylines.on_today)."""
    from companion.life import shared_storylines
    found = visible(connection, companion, now, include_ended, shown=True)
    return found if include_ended else shared_storylines.on_today(connection, companion, found, now)


def end(database, storyline_id) -> list[dict]:
    """The user ends a storyline: it leaves the context and Today, and its later beats never happen. Nothing written
    from it stays either: a thought it put on their mind goes (companion/life/thoughts.py) and its news stops spreading
    (companion/news.py)."""
    from companion.characters import require_current
    with database.connect(write=True) as connection:
        row = one(connection, 'SELECT * FROM storylines WHERE id=?', (storyline_id,))
        companion = require_current(connection)
        require(row['timeline_id'] == companion['active_timeline_id'], 'That storyline is not on this timeline.', 404)
        require(row['status'] == 'running', 'This storyline has already ended.', 409)
        connection.execute("UPDATE storylines SET status='ended' WHERE id=?", (storyline_id,))
        # What it changed in their lives goes back: the diary line, the breakup, the new job (happenings.py).
        happenings.take_back(connection, row['timeline_id'], f'storyline:{storyline_id}:', database.clock.now())
        return on_screen(connection, companion, database.clock.now())



def change_outcome(database, consequence_id: str, option: int) -> dict:
    """The user changes how a turning went: the storyline takes the other way, and the outcome says the user
    chose it. Returns the outcome."""
    from companion import consequences
    from companion.characters import require_current
    with database.connect(write=True) as connection:
        found = consequences.by_id(connection, consequence_id)
        companion = require_current(connection)
        row = optional(connection, 'SELECT * FROM storylines WHERE id=?', (found['subject'].removeprefix('storyline:'),))
        require(row is not None and row['timeline_id'] == companion['active_timeline_id'],
                'That outcome is not on this timeline.', 404)
        now = database.clock.now()
        outcome = consequences.redo(connection, consequence_id, option, now, local_today(companion, now),
                                    holders(companion, row), cast_names(connection, row, companion['version']['definition']))
        stages = decode(row['stages'])
        index = next(index for index, stage in enumerate(stages) if stage.get('consequence') == consequence_id)
        chosen = find_story(row['story']).stages[index][option]
        stages[index] = outcome_stage(stages[index]['on'], chosen, consequence_id)
        connection.execute('UPDATE storylines SET stages=? WHERE id=?', (encode(stages), row['id']))
        # The other way's change replaces the first's (companion/life/happenings.py).
        happenings.take_back(connection, row['timeline_id'], f"storyline:{row['id']}:{index}", now, forget=True)
        record_due(connection, companion, now)
        return outcome


def upcoming_odds(connection, companion, now) -> list[dict]:
    """Turnings not decided yet in running storylines, with the odds as things stand now (nothing is rolled):
    {label, on, options: [{label, odds, reasons}]}, for out-of-character "what if" answers."""
    from companion import consequences
    definition, found = companion['version']['definition'], []
    for row in many(connection, "SELECT * FROM storylines WHERE timeline_id=? AND status='running'",
                    (companion['active_timeline_id'],)):
        story, names = find_story(row['story']), cast_names(connection, row, definition)
        for index, stage in enumerate(decode(row['stages'])):
            if not stage.get('pending') or shared(row['story']):
                continue
            options = consequences.odds(stage['pending'], facts(connection, companion, row, now), names)
            for item, way in zip(options, story.stages[index], strict=True):
                item['label'] = fill(way.text, row, names_by_id(connection, row), definition)
            found.append({'label': consequences.tables()[stage['pending']]['label'].format(**names), 'on': stage['on'],
                          'options': options})
    return found
