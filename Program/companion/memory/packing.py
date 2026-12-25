"""What a full context keeps (PRD M10): by what matters, not by what was offered first.

`context.fill` offers every section in one fixed order, and a context with room takes them all: nothing here runs
then, and the prompt is byte for byte what it was. A context without room used to keep whatever came first, so the long
lists offered early pushed out the short ones offered late. On a tester's six-week-old world at 16K, 147 lines about
the user (a third of the window) stayed while the people in their life, the people around town, their storylines,
their week and every recalled memory were left out of all eleven replies measured, and of fourteen open plans the
four kept were the oldest (2026-12-06, /mnt/project-files/companion-small-context/).

So when something did not fit, the same offers are packed again:

- The system prompt gets a share of the room that stays the same from one reply to the next (it depends on the
  budget and on the turns the conversation's window starts with, never on this reply's notes), and fills it with the
  facts that matter, then the long lists, then colour. Its text then changes only when its contents do, so a
  service that reuses the start of a prompt still can.
- The rest is this reply's: what is true right now, the newest turns, what was recalled or saved in this
  conversation, the older turns, and last the notes that only add colour.
- Someone the day's lines or the last few turns name keeps their line even where their section did not fit.

The sections are still rendered in their usual order: only which lines are in them changes.
"""
import re
from dataclasses import dataclass

from companion.memory.budget import token_estimate

ACTIVE = True
# Of the room left after the character, the boundaries and the clock: the turns' share at most, and this reply's
# notes'. The system prompt gets the rest.
TURNS_SHARE = 0.4
NOTES_SHARE = 0.2
# Of this reply's room after the notes for right now: what the newest turns may take before its facts are looked at.
NEWEST_SHARE = 2 / 3
# True right now: a reply that lacks one of these gets the moment wrong (whose place they are at, what they are in
# the middle of, the picture that goes with it).
RIGHT_NOW = ('time', 'style', 'booked', 'where', 'together', 'group', 'story', 'feeling', 'patch', 'breakup', 'day_shifts',
             'wearing', 'photo', 'no_photo', 'feed_reference', 'outside')
# This reply's notes that carry facts: what was saved in this conversation, what was recalled, what comes next.
NOTE_FACTS = ('commitments+', 'temporary+', 'profile+', 'people+', 'self_facts+', 'recalled', 'circle_now',
              'intentions', 'ask', 'lore_now', 'library')
# The system prompt, first: who the two of them are to each other, what is planned and what is done, who the people
# around them are. In this order, so the smallest context still knows they are a couple before it knows the neighbours.
FACTS = ('persona', 'closeness', 'relationship_mood', 'steps', 'love', 'wedding', 'big_days', 'loss', 'occasions',
         'year', 'commitments', 'own_plans', 'planned_week', 'shared_storylines', 'storylines', 'temporary', 'people',
         'townsfolk', 'circle', 'kids', 'known_companions', 'acquaintances', 'newcomers', 'knowledge', 'news', 'lately',
         'companion_life', 'work', 'earlier', 'lore')
# Then the lists that grow without end, and after them everything else: colour.
LONG = ('self_facts', 'profile', 'history', 'their_people', 'recommendations')
# People: one of them named in the day's lines or the last few turns keeps their line.
WHO = ('circle', 'townsfolk', 'acquaintances', 'known_companions', 'kids', 'people')
NAMED_TURNS = 6
# Said once and true every day: a diet or an allergy told in October is not older news than Tuesday's coffee.
ALWAYS = re.compile(r'(?:food_)?(?:diet|dietary|allerg(?:y|ies))(?:_|$)')
NAME = re.compile(r'^- ([^\W\d_][^(:,\n]{1,40}?)(?= \(|,|:|\.)')
# The most of the whole budget one section takes while something else is still waiting.
CEILINGS = {'lore': 0.1, 'circle': 0.1, 'recalled': 0.1, 'self_facts': 0.06}


@dataclass
class Offer:
    section: str
    identity: str
    text: str
    cost: int
    index: int
    required: bool = False
    # Within its section, what goes first when not all of it fits (lowest first); the order offered when None.
    rank: tuple | None = None
    kept: bool = False

    @property
    def order(self) -> tuple:
        return self.rank if self.rank is not None else (self.index,)


def latest(when: str | None) -> tuple:
    """Sorts a later time first."""
    return tuple(-ord(character) for character in when or '')


def memory_rank(section: str, memory: dict, now: str) -> tuple:
    """Which memories of a list stay when the list does not fit: plans still ahead, the nearest first, before the
    ones whose day has passed, the latest of those first; what the user is going through, the newest first; what is
    known about the user, the pinned and what they can't eat first and then the newest."""
    if section == 'commitments':
        start = memory['applies_from']
        return (True, latest(start)) if start and start < now else (False, start or '~')
    return (not memory['pinned'] and not ALWAYS.match(memory.get('subject_key') or ''), latest(memory['stated_at']))


def tiered(offers: list[Offer], *tiers: tuple) -> list[Offer]:
    """The offers of the named sections, tier by tier and section by section, each section's best first; a last empty
    tier stands for every section not named, in the order they were first offered. Ranks are only ever compared within
    one section: each kind of line ranks by its own measure (a date, a score), and they don't compare."""
    place = {section: (tier, spot) for tier, sections in enumerate(tiers) for spot, section in enumerate(sections)}
    if tiers and not tiers[-1]:
        for offer in sorted(offers, key=lambda offer: offer.index):
            place.setdefault(offer.section, (len(tiers) - 1, offer.index))
    found = [(place.get(offer.section), offer) for offer in offers]
    return [offer for spot, offer in sorted(((spot, offer) for spot, offer in found if spot is not None),
                                            key=lambda item: (item[0], item[1].order, item[1].index))]


class Headings:
    """What a section's heading costs (`heading`, section to tokens), owed once: by the first of its lines kept."""

    def __init__(self, heading=None, begun=()):
        self.heading = heading
        self.begun = set(begun)

    def owed(self, section: str) -> int:
        return self.heading(section) if self.heading and section not in self.begun else 0


def take(offers: list[Offer], room: float, budget: int, limits: dict | None = None,
         headings: Headings | None = None) -> int:
    """Keep the offers that fit, in the order given; one that does not fit is passed over and a smaller one after
    it may still go in. A section stops at its ceiling and at the most lines it may have, counting what it already
    keeps; its first line kept pays for its heading too. Returns the tokens used."""
    used, spent, count = 0, {}, {}
    headings = headings or Headings()
    for offer in offers:
        ceiling = CEILINGS.get(offer.section, 1) * budget
        cost = offer.cost + headings.owed(offer.section)
        fits = (not offer.kept and used + cost <= room and spent.get(offer.section, 0) + offer.cost <= ceiling
                and count.get(offer.section, 0) < (limits or {}).get(offer.section, len(offers)))
        if fits:
            offer.kept = True
            used += cost
            headings.begun.add(offer.section)
        if fits or offer.kept:
            spent[offer.section] = spent.get(offer.section, 0) + offer.cost
            count[offer.section] = count.get(offer.section, 0) + 1
    return used


def newest(costs: list[int], count: int, room: float) -> tuple[int, int]:
    """How many of the newest turns fit, counting on from the `count` already kept, and what they cost. Turns stay
    in one run: the first that does not fit ends it."""
    used = 0
    while count < len(costs) and used + costs[-count - 1] <= room:
        used += costs[-count - 1]
        count += 1
    return count, used


def named(offers: list[Offer], notes: list[Offer], recent: list[dict]) -> list[Offer]:
    """The people whose line was left out and whose name the notes for right now or the last few turns say."""
    said = '\n'.join([*(offer.text for offer in notes if offer.section in RIGHT_NOW),
                      *(message['text'] or '' for message in recent[-NAMED_TURNS:])]).casefold()
    found = []
    for offer in offers:
        name = NAME.match(offer.text) if offer.section in WHO and not offer.kept else None
        words = [name.group(1).strip().casefold()] if name else []
        words += [words[0].split()[0]] if words and ' ' in words[0] else []
        if any(len(word) > 2 and re.search(rf'\b{re.escape(word)}\b', said) for word in words):
            found.append(offer)
    return found


def system_room(free: int, costs: list[int], window: tuple[int, int]) -> tuple[float, float]:
    """The system prompt's room and the turns' reserve, out of the room its required parts leave. The reserve is what
    the conversation's window will hold when it is longest, reckoned from the turns it starts with: those stay the
    same until the window steps, so the room does too."""
    first, step = window
    reserve = min(free * TURNS_SHARE, sum(costs[:first]) * (first + step - 1) / first)
    return max(0.0, free - reserve - free * NOTES_SHARE), reserve


def repack(packet, recent: list[dict], system: set[str], window: tuple[int, int], limits: dict | None = None,
           more=None) -> list[dict]:
    """Decide again what a context that could not hold everything keeps, and return the turns it keeps.
    `system` names the sections of the system prompt, `window` is (turns a window starts with, turns it grows by),
    `limits` the most lines some sections may have, and `more` is given what the system prompt left out and returns
    (identity, text) of what to recall of it for this reply."""
    offers = [offer for offer in packet.offers if not offer.required]
    for offer in offers:
        offer.kept = False
    needed = [offer for offer in packet.offers if offer.required]
    costs = [token_estimate(message['text']) for message in recent]
    stable = [offer for offer in offers if offer.section in system]
    room, reserve = system_room(packet.budget - sum(offer.cost for offer in needed if offer.section in system),
                                costs, window)
    left = packet.budget - sum(offer.cost for offer in needed)
    # A section's heading is paid for by its first line kept; what is required has paid for its own.
    heads = Headings(packet.heading, {offer.section for offer in needed})
    # The message being answered has its room before anything else is kept.
    latest = min(costs[-1], left) if costs else 0
    left -= take(tiered(stable, FACTS, LONG, ()), min(room, left - latest), packet.budget, limits, heads)
    again = recall(packet, stable, more)
    notes = [offer for offer in offers if offer.section not in system] + again
    left -= take(named(stable, notes, recent), left - latest, packet.budget, None, heads)
    left -= take(tiered(notes, RIGHT_NOW), left - latest, packet.budget, None, heads)
    # The newest turns before this reply's facts, which are left a third so neither goes without in a small context.
    count, used = newest(costs, 0, max(latest, min(left * NEWEST_SHARE, reserve)))
    left -= used + take([*again, *tiered(notes, NOTE_FACTS)], left - used, packet.budget, limits, heads)
    count, more_used = newest(costs, count, left)
    left -= more_used + take(tiered(notes, ()), left - more_used, packet.budget, limits, heads)
    return settle(packet, recent, count, left)


def recall(packet, stable: list[Offer], more) -> list[Offer]:
    """What `more` recalls of the lines the system prompt left out, as recalled memories: the first of this reply's
    facts to go in, since they are few, short and about the very message being answered."""
    found = more({offer.identity for offer in stable if not offer.kept}) if more else []
    extra = [Offer('recalled', identity, text, token_estimate(text), len(packet.offers) + spot)
             for spot, (identity, text) in enumerate(found)]
    packet.offers += extra
    return extra


def settle(packet, recent: list[dict], count: int, left: float) -> list[dict]:
    """The packet as packed again: every section's kept lines in the order they were offered."""
    packet.sections, packet.included, packet.omitted = {}, {}, {}
    for offer in packet.offers:
        if offer.required or offer.kept:
            packet.place(offer.section, offer.identity, offer.text)
        else:
            packet.omitted.setdefault(offer.section.rstrip('+'), []).append(offer.identity)
    kept = recent[len(recent) - count:]
    packet.included['conversation'] = [message['id'] for message in kept]
    if count < len(recent):
        packet.omitted['conversation'] = [message['id'] for message in recent[:len(recent) - count]]
    packet.used = round(packet.budget - left)
    return kept
