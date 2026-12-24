"""Money and budget: what the companion earns, what rent takes, and what is left until payday.

Everything is computed from static data, with no model call and no stored state: the career's pay
tier (companion/world/data/careers.json), the home city's rents, prices and currency, and the
character's own money setup. The same character and date always give the same budget, splurge,
surprise bill and savings progress. The model only phrases what is listed here.

`affordable(definition, activity_key, local_date)` is the composer's one hook: on a tight day an
outing that costs money gives way to a free one. Settings with no money (Oz) or no known city
leave every activity affordable.
"""
import json
import random
import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cache, lru_cache

from companion.characters import require_current
from companion.clock import zone
from companion.life import owning
from companion.world import catalog, changes, custom, decades, destinations, intimacy, money_fill, ships

PAY_TIERS = {'$': 0, '$$': 1, '$$$': 2, '$$$$': 3}
DEFAULT_TIER = 1
# Monthly take-home in US dollars for a city with typical rents, by pay tier; dearer cities pay a
# little more, but not as much more as their rents.
US_TAKE_HOME = (2600, 4300, 6900, 11500)
US_BASE_RENT = 1900
COST_EXPONENT = 0.3
# Elsewhere: take-home as a multiple of a labourer's wage, or of a typical one-bedroom rent. A modern city's wage is
# already an ordinary job's take-home, and pay spreads less there: a London pharmacist takes home about 1.5 times a
# low-paid job, not 2.8 times (E2E v0.13 found GBP 7,546 a month).
WAGE_MULTIPLE = (1.0, 1.7, 2.8, 5.0)
MODERN_WAGE_MULTIPLE = (1.0, 1.25, 1.5, 2.4)
RENT_MULTIPLE = (2.4, 3.4, 5.0, 8.0)
WORK_DAYS = {'month': 22, 'week': 6}
ESSENTIALS = {'modern': 0.3, 'jazz-age': 0.35, 'other': 0.4}
# A medieval kingdom or a fairy-tale land: payments on a place, not a mortgage, and no pension (big_turns.py).
MEDIEVAL = {'medieval', 'fantasy'}
# Share of what is left after rent and essentials that goes on fun; the rest is saved.
STYLES = {'careful': 0.45, 'balanced': 0.65, 'spender': 0.9}
# How fast the fun money goes through a pay cycle; spenders run dry before payday.
PACE = {'careful': 0.65, 'balanced': 0.8, 'spender': 1.15}
SPLURGE_CHANCE = {'careful': 0.15, 'balanced': 0.3, 'spender': 0.55}
SPLURGE_SHARE = 0.25
# Better-paid people can dip into savings for an outing: this share of a cycle's savings, by pay tier.
CUSHION = (0, 0.15, 0.4, 0.8)
SURPRISE_CHANCE = 0.12
SURPRISE_SHARE = 0.4
TIGHT = 0.15
# The place each pay tier looks for first, then smaller ones.
UNITS = (('studio',), ('studio',), ('one_bedroom', 'studio'), ('two_bedroom', 'one_bedroom', 'studio'))
UNIT_LABELS = {
    'modern': {'studio': 'a studio', 'one_bedroom': 'a one-bedroom', 'two_bedroom': 'a two-bedroom',
               'shared': 'a room in a shared place'},
    'jazz-age': {'studio': 'a furnished room', 'one_bedroom': 'a two-room flat', 'two_bedroom': 'a four-room flat',
                 'shared': 'a room in a boarding house'},
    'other': {'studio': 'a rented room', 'one_bedroom': 'a couple of rented rooms', 'two_bedroom': 'a small house',
              'shared': 'a shared room'},
}
# A place they own, as the budget says it when no home names it (an older past rents "rooms" but owns a house).
OWNED_LABELS = {
    'modern': {'studio': 'a studio condo', 'one_bedroom': 'a one-bedroom condo', 'two_bedroom': 'a small house',
               'shared': 'a share in a family house'},
    'jazz-age': {'studio': 'a little bungalow', 'one_bedroom': 'a small house', 'two_bedroom': 'a house',
                 'shared': 'a share in a family house'},
    'other': {'studio': 'a cottage', 'one_bedroom': 'a small house', 'two_bedroom': 'a house',
              'shared': 'a share in a family house'},
}
RENT_CEILING = 0.45
# A paid worker takes a bigger place while its rent stays within this share of their pay (`roomier`).
ROOMY = 0.3
# Someone paid so well that even the biggest place in their quarter is cheap pays at least this share for the best one.
FLOOR = 0.15
SIZES = ('studio', 'one_bedroom', 'two_bedroom')
HOOD_TIERS = (('low', 'mid'), ('mid', 'low'), ('mid', 'high'), ('high', 'very-high'))
FIRST_FRIDAY = date(2026, 1, 2)

# What an outing costs: the city's price items to look for (first found wins, times a count), else
# a share of a month's take-home. Activities not listed cost nothing extra (home, work, walks, or a
# gym membership already in the essentials).
COSTS = {
    'dinner': (('dinner', 'inn-meal', 'chophouse', 'eating-house', 'meal'), 1, 0.012),
    'drinks': (('cocktail', 'beer', 'ale', 'wine', 'whiskey'), 3, 0.008),
    'show': (('show', 'theatre', 'music-hall', 'opera-house', 'movie'), 2, 0.012),
    'museum': ((), 1, 0.005),
    'lunch-out': (('cheap-lunch', 'pie-and-peas', 'pie', 'meal'), 1, 0.004),
    'coffee': (('latte', 'coffee', 'coffee-stall'), 1, 0.0015),
    'study-cafe': (('latte', 'coffee', 'coffee-stall'), 2, 0.003),
    'market': ((), 1, 0.006),
    'browse': ((), 1, 0.008),
    'festival': ((), 1, 0.008),
    'birthday': (('dinner', 'inn-meal', 'chophouse', 'eating-house', 'meal'), 2, 0.02),
    # A pastime with the user (companion/life/hobbies.py): a day pass, a class or a lane for two.
    'hobby': ((), 1, 0.004),
}
OUTING_NAMES = {'dinner': 'dinner out', 'drinks': 'a night out for drinks', 'show': 'tickets to a show',
                'museum': 'museum tickets', 'lunch-out': 'lunch out', 'coffee': 'café coffee',
                'study-cafe': 'an afternoon at a café', 'market': 'a browse at the market',
                'browse': 'a bit of shopping', 'festival': 'a day at a festival', 'birthday': 'a birthday dinner',
                'hobby': 'a pastime together'}

SPLURGES = {
    'modern': ('new running shoes', 'a really nice dinner out', 'concert tickets', 'an impulse-buy jacket',
               'a stack of new books', 'a fancy coffee machine', 'takeout three nights in a row'),
    'jazz-age': ('a new cloche hat', 'a steak dinner downtown', 'a night at a speakeasy', 'a stack of phonograph '
                 'records', 'orchestra seats at a revue', 'silk stockings', 'a new radio set on the installment plan'),
    'other': ('a new hat', 'a good meal at the inn', 'a bottle of something fine', 'ribbon and lace',
              'a seat at the theatre', 'a pair of fine gloves'),
}
SURPRISES = {
    'modern': ('a vet bill', 'a cracked phone screen', 'a parking ticket', 'a dentist visit', 'new tyres',
               'a broken laptop charger', 'an overdue utility bill'),
    'jazz-age': ('a doctor\'s house call', 'a resoled pair of shoes', 'a dentist\'s bill', 'a cracked window',
                 'a coal delivery', 'a fine from the magistrate', 'a coat that needed mending'),
    'other': ('a doctor\'s visit', 'a broken boot heel', 'a fine from the watch', 'a cracked window',
              'a lame horse\'s shoeing', 'a coat that needed mending'),
}
GOALS = {
    'modern': (('an emergency fund', 'a new phone', 'a weekend away', 'summer concert tickets'),
               ('a trip abroad', 'a used car', 'a new laptop', 'a deposit on a nicer place'),
               ('a trip abroad', 'a down payment fund', 'a new car', 'a sabbatical fund'),
               ('a down payment', 'a long trip abroad', 'a small investment portfolio', 'a renovation')),
    'jazz-age': (('a good winter coat', 'a radio set', 'a little nest egg', 'a trip to visit family'),
                 ('a phonograph', 'a week at the shore', 'a nest egg in the savings bank', 'a better flat'),
                 ('a secondhand Ford', 'a few shares of stock', 'a trip to Europe', 'a down payment on a house'),
                 ('a new motorcar', 'a summer place', 'a portfolio of stocks', 'a trip to Europe')),
    'other': (('a good winter coat', 'new boots', 'a little nest egg', 'a trip to visit family'),
              ('a good winter coat', 'a trip to the seaside', 'a nest egg', 'a better room')),
}


# Surprise bills that need a car, which nobody has aboard a ship or station (companion/world/ships.py).
CAR_BILLS = {'a parking ticket', 'new tyres'}


@cache
def ship_goals() -> list[list[str]]:
    """What people save for aboard a ship or station, by pay tier (world/data/ship_money.json)."""
    return json.loads((catalog.DATA / 'ship_money.json').read_text(encoding='utf-8'))['goals']


def goals(found: 'Profile') -> list[str]:
    """The savings goals to seed one from: the era's for their pay tier, or a ship's aboard one."""
    bank = ship_goals() if ships.enclosed(found.city) else GOALS[found.era]
    options = bank[min(found.tier, len(bank) - 1)]
    # Only an owner swaps house-hunting goals; a ship or station has cabins to rent (and callers may pass a bare era).
    owner = getattr(found, 'tenure', 'rent') != 'rent' and not ships.enclosed(found.city)
    return owning.owner_goals(list(options), found.era, found.seed) if owner else options


def surprises(found: 'Profile') -> list[str]:
    bills = SURPRISES[found.era]
    return [bill for bill in bills if bill not in CAR_BILLS] if ships.enclosed(found.city) else list(bills)


@dataclass(frozen=True)
class Profile:
    """A character's budget per pay cycle and per budget period, in the city's currency."""
    city: dict
    era: str
    career: dict | None
    guessed: bool
    tier: int
    style: str
    period: str
    cycle_days: int
    income: float
    rent: float
    unit: str
    neighborhood: str
    essentials: float
    fun: float
    saving: float
    seed: str
    # Pets and vehicles from their home (companion/life/home.py), per budget period.
    upkeep: float = 0
    # Renting, paying off a mortgage or owning outright (companion/life/owning.py); `rent` is the mortgage payment on
    # a mortgage and 0 when owned outright, and `owner_costs` the taxes and repairs an owner pays on top.
    tenure: str = 'rent'
    tenure_set: bool = False  # The user picked it (MoneySetup.home), so it wins over the home's.
    owner_costs: float = 0
    value: float = 0  # What the place costs before how it is held: its rent, or the payment on a mortgage.

    @property
    def per_cycle(self) -> float:
        """Budget-period amounts times this give one pay cycle's."""
        return self.cycle_days * 12 / 365 if self.period == 'month' else self.cycle_days / 7

    @property
    def fun_cycle(self) -> float:
        return self.fun * self.per_cycle


def city_for(definition: dict) -> dict | None:
    """Their home city: built in, from a pack, or the user's own (written in the app or brought from a world map)."""
    yours = custom.known()
    for text in (definition.get('home_city'), definition.get('location')):
        if not text:
            continue
        found = destinations.city(text) if destinations.is_stand_in(text) else changes.resolve(text, yours)
        if found:
            return found
    return None


def era_of(city: dict) -> str:
    """The era's wording for money: modern, the 1920s, or any other past."""
    return 'modern' if city['era'] in ('modern', 'future') else city['era'] if city['era'] in ESSENTIALS else 'other'


def has_money(city: dict) -> bool:
    return city['currency']['code'] != 'none' and any(hood.get('rent') for hood in city['neighborhoods'])


def guess_career(definition: dict, offered: dict[str, dict]) -> dict | None:
    """The career named in who they are, their background or routine, by its name or its id's words
    ("teacher" finds "Public school teacher"); the first one mentioned, the longest name on a tie."""
    text = ' '.join(definition.get(key) or '' for key in ('identity', 'background', 'routine'))
    words = f' {plain(text)} '
    found = [(words.find(f' {name} '), -len(name), career['id'])
             for career in offered.values() for name in {plain(career['name']), plain(career['id'])}
             if f' {name} ' in words]
    return offered[min(found)[2]] if found else None


def plain(text: str) -> str:
    return ' '.join(re.findall(r'[a-z]+', text.casefold()))


def career_for(definition: dict, city: dict) -> tuple[dict | None, bool]:
    offered = catalog.careers_for(city)
    if intimacy.reads_as_minor(definition):
        # Adult work is only ever an adult's (companion/world/intimacy.py makes the same check).
        offered = catalog.everyday(offered)
    setup = definition.get('money') or {}
    chosen = setup.get('career') or ''
    if chosen == OWN and (setup.get('job') or '').strip():
        like = guess_career({'identity': setup['job']}, offered)
        return own_career(setup['job'].strip(), city, set_pay(setup), like), False
    if chosen in offered:
        return offered[chosen], False
    return guess_career(definition, offered), True


# The Work picker's "Something else": work the user writes in (`job`), paid by `pay` or an ordinary wage.
OWN = 'own'


def set_pay(setup: dict) -> float | None:
    """The month's take-home the user set: None when left to their work and city, 0 when unpaid. The budget cache
    keys it as text, so 'None' and '' read as left empty."""
    value = setup.get('pay')
    return None if value in (None, '', 'None') else max(float(value), 0.0)


def own_career(job: str, city: dict, pay: float | None, like: dict | None = None) -> dict:
    """Work of their own as a career the rest of the life simulation can read, on the pay tier nearest what it pays.
    Its hours and the kind of work come from a career its words name ("night nurse at a clinic" works a nurse's
    shifts), else office hours."""
    tier = DEFAULT_TIER
    if pay is not None:
        monthly = [take_home(city, rank) * (52 / 12 if city['rent_period'] == 'week' else 1) for rank in range(4)]
        tier = min(range(4), key=lambda rank: abs(monthly[rank] - pay))
    if like and pay is None:
        tier = PAY_TIERS.get(like['pay'], DEFAULT_TIER)
    like = like or {}
    name = job[:1].upper() + job[1:]
    return {'id': OWN, 'name': name, 'sector': like.get('sector', 'business'), 'schedule': like.get('schedule', 'office'),
            'employment': like.get('employment'), 'position': like.get('position'), 'pay': '$' * (tier + 1),
            'summary': f'{name}.'[:400],
            'themes': like.get('themes') or ['work'], 'eras': [city['era']], 'needs': [], 'adult': False,
            'worked_by': None, 'ages': None, 'years': None, 'own': True}


def price(city: dict, ids) -> float | None:
    found = {item['id']: item for item in city.get('prices', [])}
    for key in ids:
        if key in found:
            return (found[key]['low'] + found[key]['high']) / 2
    return None


def typical_rent(city: dict, unit: str = 'one_bedroom') -> float:
    rents = [sum(hood['rent'][unit]) / 2 for hood in city['neighborhoods'] if hood.get('rent')]
    return sum(rents) / len(rents)


def take_home(city: dict, tier: int) -> float:
    """Income per budget period (the city's rent period). A city dated to a past year (decades.dated) pays that
    year's money: the US pay scale is today's, so it is read from today's rents and scaled back the same way."""
    if city['currency']['code'] == 'USD' and era_of(city) == 'modern':
        share = decades.price_share(city)
        return US_TAKE_HOME[tier] * share * (typical_rent(city) / share / US_BASE_RENT) ** COST_EXPONENT
    wage = price(city, ('wage',))
    if wage:
        multiple = MODERN_WAGE_MULTIPLE if era_of(city) == 'modern' else WAGE_MULTIPLE
        return wage * WORK_DAYS[city['rent_period']] * multiple[tier]
    return typical_rent(city) * RENT_MULTIPLE[tier]


LIVES = re.compile(r'\b(lives?|living|home|apartment|flat|house|rowhouse|condo)\b', re.IGNORECASE)


def where_they_live(definition: dict) -> str:
    """The sentences of who they are (and their routine) that say where they live, such as "He lives
    alone in a small rowhouse in Canton." Their background is left out: it is where they grew up."""
    text = ' '.join(definition.get(key) or '' for key in ('identity', 'routine'))
    return ' '.join(sentence for sentence in re.split(r'(?<=[.!?])\s+', text) if LIVES.search(sentence))


# What their own words say of their place: shared with someone who is not family or a partner, or how big it is.
SHARES = re.compile(r"\b(?:with|has|have) (?:(?:his|her|their|a|an|two|three|four|some|\w+) ){0,3}(?:room|flat|house)mates?\b",
                    re.IGNORECASE)
SAID_SIZE = (('studio', re.compile(r'\b(?:in|rents?|has) (?:a|an|his|her|their) (?:[\w-]+ ){0,3}studio (?:apartment|flat)\b'
                                   r'|\blives? (?:\w+ )?in (?:a|an|his|her|their) (?:[\w-]+ ){0,2}studio\b', re.IGNORECASE)),
             ('one_bedroom', re.compile(r'\bone-bed(?:room)?\b', re.IGNORECASE)),
             ('two_bedroom', re.compile(r'\btwo-bed(?:room)?\b', re.IGNORECASE)))
NOT_NOW = re.compile(r"\b(?:without|no longer|never|used to|until|former|ex-?)\b|n't\b", re.IGNORECASE)


def said_unit(definition: dict) -> str | None:
    """The size of place their own words give them ("rents half of a rowhouse with a roommate" is a shared one), which
    beats what their pay would take: the chat said a shared rowhouse and the Story a studio (1.7.0 review)."""
    lived = [sentence for sentence in re.split(r'(?<=[.!?])\s+', where_they_live(definition))
             if not NOT_NOW.search(sentence)]
    if any(SHARES.search(sentence) for sentence in lived):
        return 'shared'
    return next((unit for unit, words in SAID_SIZE for sentence in lived if words.search(sentence)), None)


def name_pattern(name: str) -> re.Pattern | None:
    """A neighbourhood or place name as it shows up in someone's words: without its "The", in any case, one or many
    ("The Pits" in "above the fighting pits", "The Great Pit"). None for a name too short to tell."""
    core = re.sub(r'^the\s+', '', name.strip(), flags=re.IGNORECASE)
    core = core[:-1] if core.endswith('s') and not core.endswith('ss') else core
    return re.compile(rf"(?<!\w){re.escape(core)}s?(?!\w)", re.IGNORECASE) if len(core) >= 3 else None


def mentions(text: str, city: dict, places: bool = True) -> list[tuple[int, dict]]:
    """(where in `text`, neighbourhood) for each neighbourhood the text names, or names a place in (`places`)."""
    hoods = {hood['id']: hood for hood in city.get('neighborhoods') or []}
    found = []
    named = [(hood['name'], hood) for hood in hoods.values()]
    if places:
        named += [(place['name'], hoods[place['neighborhood']]) for place in city.get('places') or ()
                  if place.get('neighborhood') in hoods]
    for name, hood in named:
        pattern = name_pattern(name)
        match = pattern and pattern.search(text)
        if match:
            found.append((match.start(), hood))
    return sorted(found, key=lambda item: item[0])


def named_hood(definition: dict, city: dict, first: tuple[str, ...] = (), loose: bool = True) -> dict | None:
    """The neighbourhood their own words put their home in: `first` (their home's description, as the user wrote it),
    then their location, then the sentences that say where they live (the neighbourhood, or a place there, nearest
    after "lives"), then, when `loose`, a neighbourhood their identity names at all ("runs the fighting pits"). None
    when nothing names one."""
    location = ' '.join(definition.get(key) or '' for key in ('near', 'location'))
    by_id = next((hood for hood in city.get('neighborhoods') or () if hood['id'] == location.strip().casefold()), None)
    for text in (*first, location):
        hits = mentions(text, city)
        if text is location and by_id:
            return by_id
        if hits:
            return hits[0][1]
    for sentence in re.split(r'(?<=[.!?])\s+', where_they_live(definition)):
        lives = LIVES.search(sentence)
        hits = mentions(sentence, city)
        if hits:
            return min(hits, key=lambda hit: (hit[0] < lives.start(), abs(hit[0] - lives.start())))[1]
    hits = mentions(definition.get('identity') or '', city, places=False) if loose else []
    return hits[0][1] if hits else None


def home_hood(definition: dict, city: dict, tier: int, seed: str) -> dict:
    """Their neighbourhood: one their own words put them in (`named_hood`), else one with rents that fit their pay."""
    hoods = [hood for hood in city['neighborhoods'] if hood.get('rent')]
    named = named_hood(definition, city)
    if named and named in hoods:
        return named
    fitting = [hood for hood in hoods if hood['rent_tier'] in HOOD_TIERS[tier]] or hoods
    return random.Random(f'{seed}:hood').choice(fitting)


def housing(hood: dict, tier: int, income: float, seed: str, said: str | None = None) -> tuple[str, float]:
    """The place they can manage: a smaller one, or a shared one, when rent would take too much; a bigger one when
    they are paid well enough that a small place would cost them next to nothing (`roomier`). A size their own words
    give (`said`) is the one they have."""
    point = random.Random(f'{seed}:rent').random()
    rent = hood['rent']
    if said in rent:
        low, high = rent[said]
        return said, low + (high - low) * point
    for unit in UNITS[tier] if said != 'shared' else ():
        low, high = rent[unit]
        amount = low + (high - low) * point
        if amount <= income * RENT_CEILING:
            return roomier(rent, unit, amount, income, point) if tier else (unit, amount)
    low, _high = rent['two_bedroom']
    return 'shared', min(low / 2, income * 0.5)


def roomier(rent: dict, unit: str, amount: float, income: float, point: float) -> tuple[str, float]:
    """A bigger place in the same neighbourhood while its rent stays within ROOMY of their pay. Someone paid well who
    lives in a cheap quarter takes more room rather than keep a single one for a tenth of their pay (tester,
    2026-11-04: a pit boss in The Pits paid 19 gold of 186)."""
    for bigger in SIZES[SIZES.index(unit) + 1:]:
        low, high = rent[bigger]
        cost = low + (high - low) * point
        if cost > income * ROOMY:
            break
        unit, amount = bigger, cost
    if unit == SIZES[-1]:  # The best place in the quarter: never less than FLOOR of their pay, up to twice its rent.
        amount = max(amount, min(income * FLOOR, rent[unit][1] * 2))
    return unit, amount


def pay_tier(city: dict, income: float) -> int:
    """The pay tier a take-home they set falls in (the highest whose usual take-home it reaches), so a pit boss
    the user pays 1,000 gold lives like one, not like the job's usual pay (tester, 2026-11-04)."""
    return max((tier for tier in range(4) if take_home(city, tier) <= income * 1.1), default=0)


def same_money(one: dict | None, other: dict) -> bool:
    """Whether a home's rent is in this city's money: the same currency code (its wording may have changed since)."""
    return isinstance(one, dict) and one.get('code') == other.get('code')


def rent_at(definition: dict, hood: dict) -> tuple[str, float] | None:
    """The place their budget takes in this neighbourhood, and its rent per the city's rent period."""
    found = profile(definition)
    return housing(hood, found.tier, found.income, found.seed, said_unit(definition)) if found else None


def build(definition: dict) -> Profile | None:
    city = city_for(definition)
    if not city or not has_money(city):
        return None
    setup = definition.get('money') or {}
    career, guessed = career_for(definition, city)
    tier = PAY_TIERS.get(career['pay'], DEFAULT_TIER) if career else DEFAULT_TIER
    style = setup.get('style') if setup.get('style') in STYLES else 'balanced'
    seed = f"money:{definition.get('name', '')}:{city['id']}"
    # Pay they set is a month's take-home; a city paid by the week gets a week's share of it.
    pay = set_pay(setup)
    income = take_home(city, tier) if pay is None else pay * (12 / 52 if city['rent_period'] == 'week' else 1)
    if pay is not None:
        tier = pay_tier(city, income)
    hood = home_hood(definition, city, tier, seed)
    unit, rent = housing(hood, tier, income, seed, said_unit(definition))
    era = era_of(city)
    essentials = income * ESSENTIALS[era]
    weekly = city['rent_period'] == 'week'
    found = Profile(city=city, era=era, career=career, guessed=guessed, tier=tier, style=style,
                    period=city['rent_period'], cycle_days=7 if weekly else 14, income=income, rent=rent, unit=unit,
                    neighborhood=hood['name'], essentials=essentials, fun=0, saving=0, seed=seed)
    chosen = setup.get('home') if setup.get('home') in owning.TENURES and not ships.enclosed(city) else ''
    value = owning.payment(rent, seed) if chosen == 'mortgage' else rent
    return housed(replace(found, tenure_set=bool(chosen)), value, chosen or 'rent', 0.0)


def housed(found: Profile, value: float, tenure: str, upkeep: float) -> Profile:
    """The budget once its place is paid for: `value` is the rent (the payment, on a mortgage), and what is left after
    the place, owning it, essentials and upkeep goes on fun and savings by their style."""
    rent, extra = owning.costs(value, tenure, found.era, found.city.get('era') in MEDIEVAL)
    spare = max(found.income - rent - extra - found.essentials - upkeep, 0)
    share = STYLES[found.style]
    return replace(found, rent=rent, owner_costs=extra, upkeep=upkeep, tenure=tenure, value=value, fun=spare * share,
                   saving=spare * (1 - share))


@lru_cache(maxsize=256)
def cached(key: tuple) -> Profile | None:
    definition = dict(key)
    definition.pop('year')  # Only keys the cache: a world in a past year has that year's prices.
    definition.pop('city')  # So does the city's data_version.
    return build({**definition, 'money': dict(definition['money'])})


PROFILE_KEYS = ('name', 'home_city', 'location', 'near', 'identity', 'background', 'routine')


def profile(definition: dict) -> Profile | None:
    """The budget for this definition (cached: the composer asks once per option per slot)."""
    setup = definition.get('money') or {}
    key = tuple((name, definition.get(name) or '') for name in PROFILE_KEYS)
    city = city_for(definition)
    # The city's data_version keys it too, so a user's city given new rents or a new currency is read afresh.
    key += (('money', tuple(sorted((name, str(value)) for name, value in setup.items()))),
            ('year', decades.world_year()), ('city', (city or {}).get('data_version', '')))
    return cached(key)


# Pay cycles: every other Friday where rent is monthly, every Saturday where it is weekly.
def cycle_start(found: Profile, day: date) -> date:
    if found.cycle_days == 7:
        return day - timedelta(days=(day.weekday() - 5) % 7)
    offset = 7 * (random.Random(f'{found.seed}:payweek').random() < 0.5)
    anchor = FIRST_FRIDAY + timedelta(days=offset)
    return day - timedelta(days=(day - anchor).days % 14)


@dataclass(frozen=True)
class Cycle:
    start: date
    splurge: tuple[str, date, float] | None
    surprise: tuple[str, date, float] | None


def cycle(found: Profile, start: date) -> Cycle:
    """One pay cycle's seeded splurge (on or just after payday) and surprise bill (any day)."""
    rng = random.Random(f'{found.seed}:{start.isoformat()}')
    splurge = surprise = None
    if rng.random() < SPLURGE_CHANCE[found.style] and found.fun > 0:
        splurge = (rng.choice(SPLURGES[found.era]), start + timedelta(days=rng.randint(0, 1)),
                   found.fun_cycle * SPLURGE_SHARE)
    if rng.random() < SURPRISE_CHANCE:
        surprise = (rng.choice(surprises(found)), start + timedelta(days=rng.randint(0, found.cycle_days - 1)),
                    found.income * found.per_cycle * SURPRISE_SHARE)
    return Cycle(start, splurge, surprise)


def left_on(found: Profile, day: date) -> float:
    """Money they can spend at the start of this day until the next payday: what is left of the fun
    money, plus what they would dip into savings for. Negative when overspent."""
    current = cycle(found, cycle_start(found, day))
    elapsed = (day - current.start).days
    left = found.fun_cycle * (1 - PACE[found.style] * elapsed / found.cycle_days)
    for happening in (current.splurge, current.surprise):
        if happening and happening[1] <= day:
            # A surprise bill is half covered from savings.
            left -= happening[2] if happening is current.splurge else happening[2] / 2
    return left + found.saving * found.per_cycle * CUSHION[found.tier]


def cost(found: Profile, activity_key: str) -> float:
    if activity_key not in COSTS:
        return 0
    ids, count, share = COSTS[activity_key]
    unit = price(found.city, ids)
    return unit * count if unit else found.income * share * (1 if found.period == 'month' else 52 / 12)


def affordable(definition: dict, activity_key: str, local_date: str) -> bool:
    """Whether the character can pay for this activity on this local date. Free ones always are."""
    found = profile(definition)
    if not found or activity_key not in COSTS:
        return True
    return cost(found, activity_key) <= left_on(found, date.fromisoformat(local_date))


def goal_since(setup: dict, day: date, aim: dict | None = None) -> date:
    """When saving for the goal began: their own goal's start, else when they set their mind on what they are
    working toward (`aim`, companion/life/aims.py `saving`), else the start of this half of the year."""
    half = date(day.year, 1 if day.month <= 6 else 7, 1)
    aimed = aim.get('since') if aim and not setup.get('saving_for') else None
    try:
        since = date.fromisoformat(aimed or setup.get('goal_since') or '') if aimed or setup.get('saving_for') else half
    except ValueError:
        since = date(day.year, day.month, 1)
    return min(since, day)


def goal(found: Profile, setup: dict, day: date, drawn: float = 0.0, aim: dict | None = None) -> dict:
    """What they are saving for and how far along they are, less what big buys took from savings meanwhile
    (`drawn`: an engagement ring, their share of a wedding). Without a goal of their own, it is what they are working
    toward when that takes money (`aim`: its label, amount and since when, companion/life/aims.py), else one is seeded
    for each half of the year, sized so steady saving just about reaches it."""
    half = date(day.year, 1 if day.month <= 6 else 7, 1)
    custom = bool(setup.get('saving_for'))
    aimed = aim if aim and aim.get('label') and not custom else {}
    since = goal_since(setup, day, aimed)
    rng = random.Random(f'{found.seed}:goal:{half.isoformat()}')
    options = goals(found)
    label = setup['saving_for'] if custom else aimed.get('label') or rng.choice(options)
    cycles = 26 if found.cycle_days == 14 else 52
    amount = float(setup.get('goal') or 0) if custom else float(aimed.get('amount') or 0)
    amount = amount or found.saving * found.per_cycle * cycles / 2 * rng.uniform(0.8, 1.3)
    saved = max(saved_since(found, since, day) - drawn, 0)
    return {'label': label, 'amount': round(amount, 2), 'saved': round(min(saved, amount), 2),
            'share': round(min(saved / amount, 1), 2) if amount else 0, 'custom': custom,
            'since': since.isoformat(), 'stalled': found.saving <= 0}


def saved_since(found: Profile, since: date, day: date) -> float:
    """Savings put by from `since` up to `day`, less the half of each surprise bill they covered."""
    total, start = 0.0, cycle_start(found, since)
    for _ in range(260):
        if start > day:
            break
        if start >= since:
            total += found.saving * found.per_cycle
        current = cycle(found, start)
        if current.surprise and since <= current.surprise[1] <= day:
            total -= current.surprise[2] / 2
        start += timedelta(days=found.cycle_days)
    return max(total, 0)


# Currencies without minor units, and symbols written before the number.
WHOLE = {'JPY', 'KRW'}
# Coins counted whole: silver pennies, groschen, silver weights (a part of one rounds up to one).
COINS = {'penny', 'groschen', 'sw'} | money_fill.COIN_CODES
# Shillings, said in shillings and pence (twelve pence to the shilling): 4s. 1d., 2d.
SHILLINGS = {'shilling', 's'}
# Shillings of the pound sterling (London 1895), twenty to the pound.
STERLING = {'shilling'}
PREFIXES = ('$', '£', '€', '¥', '₩', '₹')


def shillings(value: float, symbol: str, pounds: bool = False) -> str:
    """'4s. 1d.', '2d.' or '15s.': whole shillings and pence, never a decimal. With `pounds` (sterling), a pound or
    more reads as pounds and shillings: '£36 16s.' for 736 shillings."""
    dot = '.' if symbol.endswith('.') else ''
    if pounds and value >= 20:
        whole, rest = divmod(round(value), 20)
        return f'£{whole:,}' + (f' {rest}s{dot}' if rest else '')
    if value >= 20:
        return f'{round(value):,}s{dot}'
    whole, pence = divmod(max(1, round(value * 12)), 12)
    return ' '.join(part for part in (f'{whole}s{dot}' if whole else '', f'{pence}d{dot}' if pence else '') if part)


def amount(value: float, currency: dict, short: bool = False) -> str:
    """A rough amount as people say it: $1,240, £85, $5.50, ¥68,000, ₩1,250,000, 4s. 1d., 3 d. A world's own money
    (a city pack's gold, one picked for it by world/money_fill.py) is said by name, "28 gold", since "28 g" could be
    grams; `short` keeps its symbol, for a tight cost chip (Iris, PR #538)."""
    code = currency.get('code')
    if code in SHILLINGS and value > 0:
        return shillings(value, currency['symbol'], code in STERLING)
    if code in COINS and 0 < value < 1:
        value = 1
    if value >= 100_000:
        rounded = round(value, -3)
    elif value >= 200:
        rounded = round(value, -1)
    else:
        rounded = round(value) if value >= 10 or code in WHOLE | COINS else round(value, 2)
    # Whole amounts without cents, the rest with both cent digits: $5, $5.50, never $5.5.
    number = f'{rounded:,.0f}' if rounded == int(rounded) else f'{rounded:,.2f}'
    symbol = currency['symbol']
    if symbol in PREFIXES:
        return f'{symbol}{number}'
    if not short and code not in money_fill.shipped_codes():
        name = currency['name']
        return f'{number} {name[:-1] if number == "1" and name.endswith("s") and not name.endswith("ss") else name}'
    return f'{number} {symbol or currency["name"]}'.strip()


def happened(item, day: date) -> dict | None:
    if not item or item[1] > day:
        return None
    return {'label': item[0], 'on': item[1].isoformat(), 'cost': round(item[2], 2)}


# What their home costs to keep, as shares of a month's take-home (so it works in any currency), and
# what a home change costs by its spend tier.
UPKEEP = {'dog': 0.025, 'cat': 0.015, 'rabbit': 0.01, 'bird': 0.005, 'parrot': 0.01, 'fish': 0.004, 'hamster': 0.004,
          'guinea-pig': 0.006, 'lizard': 0.008, 'snake': 0.006, 'tortoise': 0.005, 'ferret': 0.012, 'chickens': 0.006,
          'car': 0.08, 'motorcar': 0.08, 'scooter': 0.02, 'horse': 0.06, 'bike': 0.003, 'bicycle': 0.003}
PURCHASES = {'$': 0.01, '$$': 0.04, '$$$': 0.1, '$$$$': 0.25}
# A big bill that can't wait for savings (a child's nursery, an adoption agency's fees: companion/life/expecting.py):
# what their savings on hand cover comes out of them, the rest month by month from their pay, about this share of a
# month's take-home each month and paid off within OWED_MONTHS, as people pay such a bill off.
OWED_SHARE, OWED_MONTHS, OWED_DAYS = 0.12, 60, 30


def household(connection, timeline_id: str, definition: dict, day: date) -> dict | None:
    """The home's rent, pets and vehicles, and what home changes, new clothes, looks, takeout, pastimes, outings with the
    user and trips cost this pay cycle, read through home.py's `monthly_costs` and `purchases`, wardrobe.py's, grooming.py's,
    kitchen.py's, media.py's, hobbies.py's, outings.py's, trips.py's and admin.py's
    `purchases`. None before the home exists or where money does not apply."""
    from companion.life import (  # all build from this budget, so import late
        admin,
        aims,
        big_days,
        big_turns,
        expecting,
        grooming,
        hobbies,
        home,
        kitchen,
        media,
        our_child,
        outings,
        own_family,
        trips,
        wardrobe,
        wedding,
        work,
    )

    found = profile(definition)
    from companion.life import moving_in
    # Living together, the rent is split (companion/life/moving_in.py).
    costs = moving_in.split(connection, timeline_id, home.monthly_costs(connection, timeline_id, day), day) \
        if found else None
    if not costs:
        return None
    start = cycle_start(found, day)
    bought = [*home.purchases(connection, timeline_id, start, day), *wardrobe.purchases(connection, timeline_id, start, day),
              *grooming.purchases(connection, timeline_id, start, day),
              *outings.purchases(connection, timeline_id, start, day), *trips.purchases(connection, timeline_id, start, day),
              *kitchen.purchases(connection, timeline_id, start, day, definition, None, None),
              *media.purchases(connection, timeline_id, start, day, definition),
              *admin.purchases(connection, timeline_id, start, day),
              *hobbies.purchases(connection, timeline_id, start, day),
              *wedding.purchases(connection, timeline_id, start, day),
              *big_days.purchases(connection, timeline_id, start, day),
              *big_turns.purchases(connection, timeline_id, start, day),
              *own_family.purchases(connection, timeline_id, start, day),
              *expecting.purchases(connection, timeline_id, start, day),
              *our_child.purchases(connection, timeline_id, start, day)]
    # Raises, promotions and time between jobs (companion/life/work.py), or a pension once retired (big_turns.py);
    # what big buys took from savings since the goal began (`drawn_from`).
    # An aim that takes money (companion/life/aims.py) moves some of their fun money to savings and names the goal.
    aim = aims.saving(connection, timeline_id, day)
    drawn = drawn_since(connection, timeline_id, drawn_from(connection, definition, day, aim), day)
    return {'costs': costs, 'purchases': sorted(bought, key=lambda item: item['date']),
            'pay': big_turns.pay(connection, timeline_id, day, work.pay(connection, timeline_id, day, start)),
            'drawn': drawn, 'aim': aim}


def drawn_from(connection, definition: dict, day: date, aim: dict | None = None) -> date:
    """When big buys start counting against the savings goal: when the goal began, but never before the world's
    first day on v0.14 (the town's start, companion/life/ages.py: the upgrade day for an older world), so a ring or a
    wedding from v0.13 doesn't empty the goal at the upgrade."""
    from companion.life import ages
    since, began = goal_since(definition.get('money') or {}, day, aim), ages.town_began(connection)
    return max(since, began) if began else since


def drawn_since(connection, timeline_id: str, since: date, day: date) -> float:
    """What big buys took from savings between two dates: a ring or a wedding, a deposit on a place, or a child's
    nursery and an agency's fees (companion/life/expecting.py)."""
    from companion.life import big_turns, expecting, wedding
    found = [item for item in [*big_turns.purchases(connection, timeline_id, since, day),
                               *expecting.purchases(connection, timeline_id, since, day)] if item.get('savings')]
    return sum(item['cost'] for item in [*wedding.purchases(connection, timeline_id, since, day), *found])


# How far back savings on hand reach: what they put by in this long, less what came out of it.
SAVED_DAYS = 365


def on_hand(connection, timeline_id: str, definition: dict, day: date) -> float | None:
    """The savings they have to draw on for a big buy (a ring, their share of a wedding): what they put by in the
    last year at their pay and rent now, less what big buys took from it. None where money does not apply."""
    found = profile(definition)
    if not found:
        return None
    home = household(connection, timeline_id, definition, day)
    if home:
        found = with_home(found, home['costs'], home.get('pay'), home.get('aim'))
    since = day - timedelta(days=SAVED_DAYS)
    drawn = drawn_since(connection, timeline_id, since, day)
    return max(saved_since(found, since, day) - drawn, 0.0)


def paying(cost: float, saved: float | None, month: float) -> dict:
    """How a big bill is paid ({saved, monthly, months}): from savings what `saved` covers, the rest in equal
    payments of about OWED_SHARE of a month's take-home (`month`), never over OWED_MONTHS."""
    from_savings = round(min(cost, max(saved or 0.0, 0.0)), 2)
    rest = round(cost - from_savings, 2)
    if rest < 1 or month <= 0:
        return {'saved': round(cost, 2), 'monthly': 0.0, 'months': 0}
    months = min(max(round(rest / (month * OWED_SHARE)), 1), OWED_MONTHS)
    return {'saved': from_savings, 'monthly': round(rest / months, 2), 'months': months}


def typical_month(city: dict) -> float:
    """A middle wage's take-home for a month in this city: what a fee everyone there pays alike is reckoned in."""
    income = take_home(city, DEFAULT_TIER)
    return income if city['rent_period'] == 'month' else income * 52 / 12


def monthly_share(found: Profile) -> float:
    """A month's take-home in this budget's period: shares of it become amounts per period."""
    return found.income if found.period == 'month' else found.income * 52 / 12


def with_home(found: Profile, costs: dict, pay: dict | None = None, aim: dict | None = None) -> Profile:
    """The budget with the home's rent (when it names one in this city's money) and its upkeep, and their pay after
    raises, or what they live on between jobs (`pay`, from work.pay). An aim that takes money (`aim`,
    companion/life/aims.py `saving`) puts a share of their fun money by instead."""
    if pay and pay.get('factor'):
        found = replace(found, income=found.income * pay['factor'])
    rent = found.value
    if costs.get('rent') and same_money(costs.get('currency') or found.city['currency'], found.city['currency']):
        rent = costs['rent'] if costs.get('rent_period', 'month') == found.period else \
            costs['rent'] * (12 / 52 if found.period == 'week' else 52 / 12)
    month = monthly_share(found)
    upkeep = sum(UPKEEP.get(kind, 0) for kind in [*costs.get('pets', ()), *costs.get('vehicles', ())]) * month
    upkeep *= 1 if found.period == 'month' else 12 / 52
    found = housed(found, rent, found.tenure if found.tenure_set else home_tenure(costs), upkeep)
    moved = found.fun * (aim or {}).get('shift', 0)
    return replace(found, fun=found.fun - moved, saving=found.saving + moved) if moved else found


def home_tenure(costs: dict) -> str:
    """How their home is held: as it says, else a place bought on a big turn (big_turns.py) has a mortgage."""
    return costs.get('tenure') if costs.get('tenure') in owning.TENURES else 'mortgage' if costs.get('owned') else 'rent'


def spent_at_home(found: Profile, purchases: list[dict]) -> list[dict]:
    """Home changes, clothes, outings and trips this cycle with what they cost ({label, on, cost, for}). Outings and
    trips carry their own cost; `shown` is the screen's wording when it differs from the model's. An engagement ring and their share of the wedding come from savings
    (`savings`), so they leave this cycle's money alone."""
    month = monthly_share(found)
    return [{'label': item['text'], 'on': item['date'],
             'cost': round(item.get('cost') or PURCHASES.get(item['spend'], 0) * month, 2),
             'for': item.get('for', 'home'), **({'savings': True} if item.get('savings') else {}),
             **({'shown': item['shown']} if item.get('shown') else {})}
            for item in purchases if item.get('cost') or PURCHASES.get(item['spend'])]


def spendable(connection, timeline_id: str, definition: dict, day: date) -> float:
    """What is left to spend on this day once the home's rent and this cycle's outings, trips, clothes and home
    purchases are counted, as the Today panel shows it."""
    found = snapshot(definition, day.isoformat(), household(connection, timeline_id, definition, day))
    return found['left'] if found['available'] else 0.0


def snapshot(definition: dict, local_date: str, home: dict | None = None) -> dict:
    """The budget as the Today panel and chat context see it on this local date. `home` is from
    `household`: with it, rent and upkeep come from their home and its purchases count as spending."""
    found = profile(definition)
    if found and home:
        found = with_home(found, home['costs'], home.get('pay'), home.get('aim'))
    if not found:
        city = city_for(definition)
        reason = 'Money follows a home city with rents and prices. Pick one in Character.'
        if city:  # Only a city with no currency at all (Oz) is without money: others get rents (world/money_fill.py).
            reason = f"There is no money in {city['name']}." if city['currency']['code'] == 'none' else \
                f"{city['name']} has no rents to work out a budget from."

        return {'available': False, 'reason': reason}
    day = date.fromisoformat(local_date)
    start = cycle_start(found, day)
    bought = spent_at_home(found, home['purchases']) if home else []
    current = cycle(found, start)
    left = left_on(found, day) - sum(item['cost'] for item in bought if not item.get('savings'))
    setup = definition.get('money') or {}
    currency = found.city['currency']
    payday = start + timedelta(days=found.cycle_days)
    return {
        'available': True, 'currency': currency, 'period': found.period, 'style': found.style,
        'career': {'id': found.career['id'], 'name': found.career['name'], 'pay': found.career['pay'],
                   'guessed': found.guessed} if found.career else None,
        'between_jobs': bool(home and (home.get('pay') or {}).get('between_jobs')),
        'retired': bool(home and (home.get('pay') or {}).get('retired')),
        'business': (home.get('pay') or {}).get('business') if home else None,
        # A mortgage or owned outright (companion/life/owning.py); `owned` is either, as the screens read it.
        'owned': found.tenure != 'rent', 'tenure': found.tenure,
        'owner_words': owning.words(found.era, found.city.get('era') in MEDIEVAL),
        'medieval': found.city.get('era') in MEDIEVAL,  # No mortgage or pension there.
        'housing': {'unit': found.unit, 'neighborhood': found.neighborhood,
                    'label': (UNIT_LABELS if found.tenure == 'rent' else OWNED_LABELS)[found.era][found.unit]},
        'budget': {key: round(getattr(found, key), 2) for key in ('income', 'rent', 'owner_costs', 'upkeep',
                                                                  'essentials', 'fun', 'saving')},
        'rent_from': 'home' if home and home['costs'].get('rent') and same_money(
            home['costs'].get('currency') or currency, currency) else 'budget', 'bought': bought,
        'payday': {'last': start.isoformat(), 'next': payday.isoformat(), 'cycle_days': found.cycle_days,
                   'today': day == start},
        'left': round(left, 2), 'fun_cycle': round(found.fun_cycle, 2),
        'tight': left < found.fun_cycle * TIGHT, 'flush': left > found.fun_cycle * 0.75,
        'splurge': happened(current.splurge, day), 'surprise': happened(current.surprise, day),
        'cant_afford': [OUTING_NAMES[key] for key in COSTS if cost(found, key) > left and key != 'birthday'],
        'goal': goal(found, setup, day, home.get('drawn', 0.0) if home else 0.0, home.get('aim') if home else None),
        'text': {'income': amount(found.income, currency), 'rent': amount(found.rent, currency),
                 'essentials': amount(found.essentials, currency), 'fun': amount(found.fun, currency),
                 'upkeep': amount(found.upkeep, currency), 'owner_costs': amount(found.owner_costs, currency),
                 'saving': amount(found.saving, currency), 'left': amount(max(left, 0), currency)},
    }


def context_lines(definition: dict, local_date: str, home: dict | None = None) -> list[tuple[str, str]]:
    """(identity, line) pairs for the chat context's money section; [] where money does not apply."""
    view = snapshot(definition, local_date, home)
    if not view['available']:
        return []
    text, per = view['text'], 'a month' if view['period'] == 'month' else 'a week'
    job = view['career']['name'].lower() if view['career'] else ''
    work = f" as {'an' if job[:1] in 'aeiou' else 'a'} {job}" if job else ''
    place = 'your home' if view['rent_from'] == 'home' else \
        f"{view['housing']['label']} in {view['housing']['neighborhood']}"
    housing = housing_line(view, place)
    lines = [('budget', f"- You take home about {text['income']} {per}{work}; {housing}.")]
    if view.get('between_jobs'):
        lines = [('budget', f"- Between jobs, you have about {text['income']} {per} to live on; {housing}.")]
    if view.get('retired'):
        lines = [('budget', f"- You have given up work and live on what you put by, about {text['income']} {per}; "
                            f'{housing}.' if view.get('medieval') else
                  f"- Retired, you live on a pension of about {text['income']} {per}; {housing}.")]
    if view.get('business'):  # Their own business (companion/life/business.py).
        lines = [('budget', f"- Your {view['business']} brings in about {text['income']} {per}; {housing}.")]
    if view['budget']['upkeep']:
        lines.append(('upkeep', f"- Your pets and getting around cost about {text['upkeep']} {per}."))
    for item in view['bought']:
        where = SPENT_ON.get(item['for'], 'at home')
        lines.append((f"bought:{item['on']}" + (f":{item['for']}" if item['for'] != 'home' else ''), f"- This pay period you spent money {where}: you {item['label']}."))
    lines.append(('payday', '- ' + payday_text(view, local_date)))
    if view['splurge']:
        lines.append(('splurge', f"- This pay period you splurged on {view['splurge']['label']}."))
    if view['surprise']:
        lines.append(('surprise', f"- An unexpected expense hit this pay period: {view['surprise']['label']}."))
    if view['cant_afford']:
        lines.append(('cant', f"- Right now you can't really afford {', '.join(view['cant_afford'][:4])}."))
    found = view['goal']
    progress = 'saving has stalled for now' if found['stalled'] else f"about {round(found['share'] * 100)}% there"
    lines.append(('goal', f"- Saving for {found['label']}: {progress}."))
    # An amount in pennies or shillings ends in its own stop ('2 d.'): one stop at the end of the line, not two.
    return [(f'money:{local_date}:{key}', re.sub(r'(?<=[a-z])\.\.$', '.', line)) for key, line in lines]


def housing_line(view: dict, place: str) -> str:
    """What their place costs them, for the chat's budget line: rent, a mortgage (payments on a place in a medieval
    city) and an owner's taxes and repairs, or owned outright with only those (companion/life/owning.py)."""
    text, words = view['text'], view['owner_words']
    if view['tenure'] == 'owned':
        return f"you own {place} outright and pay about {text['owner_costs']} for {words}"
    if view['tenure'] == 'mortgage':
        loan = 'payments on' if view.get('medieval') else 'the mortgage on'
        return (f"{loan} {place} {'are' if view.get('medieval') else 'is'} about {text['rent']}, plus about "
                f"{text['owner_costs']} for {words}")
    return f"rent is about {text['rent']} for {place}"


SPENT_ON = {'clothes': 'on clothes', 'outing': 'going out', 'trip': 'on a trip', 'food': 'on takeout',
            'hobby': 'on your pastimes', 'ring': 'from your savings', 'wedding': 'from your savings',
            'gift': 'on gifts', 'school': 'on your course', 'deposit': 'from your savings',
            'business': 'from your savings', 'care': "on a parent's care", 'funeral': 'for a funeral',
            'family': 'from your savings', 'owed': 'on what you still owe', 'childcare': 'for the family',
            'sitter': 'for the family', 'baby': 'for the family', 'admin': 'on errands and paperwork'}


def payday_text(view: dict, local_date: str) -> str:
    days = (date.fromisoformat(view['payday']['next']) - date.fromisoformat(local_date)).days
    payday = date.fromisoformat(view['payday']['next'])
    when = 'tomorrow' if days == 1 else f'on {payday:%A, %B} {payday.day} (in {days} days)'
    if view['payday']['today']:
        head = 'Payday was today.'
    else:
        head = f'Next payday is {when}.'
    if view['tight']:
        return f'{head} Money is tight until then.'
    if view['flush']:
        return f"{head} You have some spending money (about {view['text']['left']})."
    return f"{head} About {view['text']['left']} left to spend until then."


def worked_out_pay(definition: dict) -> dict | None:
    """What their work and city pay a month, before any pay the user set (the Pay field's placeholder), and the
    money it is in. None where there is no money."""
    found = profile({**definition, 'money': {**(definition.get('money') or {}), 'pay': None}})
    if not found:
        return None
    monthly = found.income * (52 / 12 if found.period == 'week' else 1)
    currency = found.city['currency']
    return {'monthly': round(monthly, 2), 'text': amount(monthly, currency), 'currency': currency,
            'prefix': currency['symbol'] in PREFIXES}


def view(database) -> dict:
    """The current companion's budget on their local today (GET /api/today/money)."""
    with database.connect() as connection:
        companion = require_current(connection)
        version = companion['version']
        day = database.clock.now().astimezone(zone(version['timezone'])).date()
        home = household(connection, companion['active_timeline_id'], version['definition'], day)
    return {'date': day.isoformat(), **snapshot(version['definition'], day.isoformat(), home)}
