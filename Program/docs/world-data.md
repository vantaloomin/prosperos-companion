# World data

[Back to the README](../../README.md) · [Architecture](architecture.md) · [Life simulation API](life-api.md)

The Companion ships static facts about a few real cities so that everyday life is assembled from data
and the model only phrases it (PRD W1–W4). A companion's outing, job, commute, rent and the weather
they had are picked by deterministic code from these records. The model never has to invent a
museum, an employer or a neighbourhood, and the same inputs always give the same choice.

Built-in cities come in three kinds (`setting`):

| Setting | Cities |
| --- | --- |
| `real` | Baltimore, Chicago, New York, Miami, New Orleans, San Diego, Los Angeles (written by a beta tester), Las Vegas, London, Jeju (South Korea, in won) and Osaka (Japan, in yen); New York, 1925 is the real city in the Jazz Age (`jazz-age`) |
| `fictional` | Well-known settings that are free to ship: the Emerald City of Oz (Baum's public-domain books), London in 1895 (Conan Doyle's Holmes stories) Camelot (Malory, Tennyson and other public-domain Arthurian sources) and Ellerbrück, a fairy-tale market town drawn from Grimm, Perrault and Andersen. Grandport, the merchant republic's capital in Oak's dark fantasy world Neokosmos, ships with Oak's permission (see Credits below). Other settings owned by others (Gotham, Night City, Baldur's Gate) are not shipped; users can build cities like them for themselves. |
| `original` | Settings written for the Companion: Whitlock, an 1880s territorial railroad and mining town, Calderwick, an industrial canal city with a steampunk lean, Haddon Harbor, a modern Maine harbour town where everyone knows everyone, Pellmouth, a 1926 Massachusetts river-mouth town with a cosmic-horror lean (rumour and legend, never confirmed monsters; it names `category: fictional`), and The Long Meridian, a generation ship in the 188th year of its voyage, with Port Vesper, the trading station that flies beside it (both `future` and enclosed, three hours apart by shuttle; written by `scripts/world/long_meridian.py` and `port_vesper.py`). |

City lists (Settings > Cities and every city picker) shelve cities as **Real / Modern**, **Other Eras**,
**Fictional** and **Custom**. Custom holds the user's own cities. Any other city can name its shelf in
`category` (`real`, `other-eras` or `fictional`); otherwise it is worked out from `setting` and `era`: a real
city of today is Real / Modern, a real or original city in a past era (`victorian`, `frontier`, `medieval`,
`jazz-age`, `other`) is Other Eras, and the rest are Fictional. London 1895 is a `fictional` setting that names
`other-eras`, since it is real London with Holmes's places added. The summary from `GET /api/world/cities`
carries the result as `category`.

**Featured cities.** `companion/world/data/featured.json` names a release (`"0.8"`), a title, a short note and up
to four city ids, plus `new_cities`, the ones among them that first shipped in that release, and is edited at each
release. `GET /api/world/featured` returns the ones that load, in that order, with `new` true while the app's
major.minor version matches the release, and on each city `new` while that holds and it is in `new_cities`.
Settings > Cities shows them as a strip of cards above the shelves (hidden when the list is empty), with a New
badge on each city whose `new` is set; Quick start lists
them first under Featured.

Users can also build their own cities (see [Building a city](#building-a-city)). `GET /api/world/cities`
lists what a workspace actually has. Each city has neighbourhoods (with approximate centres, typical rents and
housing), places (attractions, museums, parks, venues, food, bars, shopping), colleges, major
employers, career hubs, transit, monthly climate and recurring annual events. A shared catalogue
of about 45 modern careers describes schedules and themes; a city whose `era` is not `modern`
(`victorian`, `medieval`, `fantasy`, `steampunk`, `frontier`, `jazz-age`, `future`, `other`) defines its own
careers. A career may say who did that work in its era (`worked_by`: `men` or `women`; left out, anyone). In a
city that keeps work by gender, townsfolk, circles and a companion's job changes only get the work of their side
(they/them people get any): `work_by_gender` turns it on or off, and left out the era decides (on for `victorian`,
`medieval`, `steampunk`, `frontier` and `jazz-age`, off otherwise; Ellerbrück turns it on, Grandport and Oz leave it
off). A career may also say the ages it is worked at (`ages`: `[18, 24]` for a squire; left out, any working age).
A career may say where someone in it stands at work (`position`: `owner` for a shopkeeper or an innkeeper, `lead` for
a head chef or a sergeant; left out, they work for someone unless their own words say otherwise,
companion/life/position.py). An owner never sits a yearly review, is never laid off and never draws a story that needs
a boss.
Each city also names its `currency` and `rent_period` (`month` or `week`); rents and climate
are optional, so a setting without money (Oz) or without weather data still works.

## Where the data lives

| Path | Holds |
| --- | --- |
| `companion/world/data/cities/<id>.json` | One city. Validated against `companion/world/schema.py` on load and in the tests. |
| `companion/world/data/careers-future.json` | The future era's shared careers (126: hydroponics technician, shuttle pilot, quartermaster, clinic nurse…), read with `careers.json` by `catalog.careers()`. Ships, stations and future cities offer these and their own. |
| `companion/world/data/careers.json` | Careers with sector, schedule pattern, pay band and themes. `adult: true` marks adult work: only chosen for adult companions (drafting, the character form with the adult side on), never rolled for townsfolk, circles or job changes (`catalog.everyday`). |
| `companion/world/data/names.json` | Name banks for residents, written by `scripts/world/names.py`. |
| `companion/world/data/given_names.json` | Popular given names by birth year, family names by culture and names that read as invented, written by `scripts/world/given_names.py` from `scripts/world/name_sources/`. |
| `companion/world/data/holidays.json` | Holiday calendars, written by `scripts/world/holidays.py`. |
| `companion/world/data/hobbies/` | Pastimes: `catalogue.json` (each pastime's words, eras, place, gear and fees) and one milestone bank per kind, checked by `tests/test_hobby_banks.py`. |
| `companion/world/data/aims.json` | What they're working toward (`companion/life/aims.py`): the bank of long aims in six kinds, 100 or more of each, with versions for each era and for life aboard a ship. Each has what moves it (`by`), the life chapters it makes likelier (`serves`), what finishes it (`done`, or a `finish` line for one thing done), who it can be true for (`needs`: job, position, career, sector, age, pay, renting, ship, a pet, pastimes they keep), eras and how long it takes. In an aim's words "their", "they" and "them" only ever mean the companion, because the chat says the aim to them as "you" (`companion/life/aim_words.py`). Checked by `tests/test_aims.py` and `tests/test_aim_words.py`. |
| `scripts/world/<city>.py` | The source each city's JSON is written from. Edit these, then rerun them. |

Nothing needs the network at run time. Every record names a source in its city's `sources` table
with kind, title, licence and retrieval date (`GET /api/world/cities/{id}/sources`). The current
records are curated from general knowledge and released as CC0; they are a snapshot for fiction,
not listings: businesses open and close, rents are rounded typical asking ranges and coordinates are
approximate. Each loaded city gets a `data_version` (a hash of its file) that generated results
carry, so an event can record exactly which data it was built from (PRD T7).

## Python API (for the life simulation)

```python
from companion.world import catalog, generators

data = catalog.city('baltimore')            # DomainError 404 for an unknown city
catalog.resolve('Fells Point, Baltimore')   # {'city': 'baltimore', 'neighborhood': 'fells-point'} or None
catalog.places(data, kind='museum', neighborhood='mount-vernon', tag=None, good_for='date')
catalog.nearby(data, 'canton', limit=4)     # closest neighbourhoods
catalog.find(data, 'fort-mchenry')          # any record by id

generators.conditions(data, day, seed)      # typical weather for the date, with a seeded rain chance
generators.annual_events(data, day)         # recurring events usually held that month
generators.holidays(data, start, end=None)  # holidays from start to end inclusive, each with its `date`
generators.commute(data, 'canton', 'towson', mode=None)
generators.outing(data, seed=..., day=..., day_part='evening', company='date',
                  neighborhood='fells-point', home='canton', budget='$$', kinds=None, exclude=[...])
generators.meal(data, seed=..., meal='brunch', neighborhood='hampden')
generators.job(data, 'registered-nurse', seed=..., home='canton', employer=None)  # employer: a record id
generators.schedule(career, seed)           # weekly routine blocks only
generators.home(data, seed=..., bedrooms='one_bedroom', budget=1400, vibe='arts', near='mount-vernon')
generators.facts(data, neighborhood='hampden')  # short lines to ground a prompt, including local colour
generators.local_color(data, seed=..., kinds=['dish'], day=..., count=3)  # dishes, sayings, customs, teams
generators.price(data, 'pint-of-beer', seed=...)  # one amount within the city's typical range

# People: the companion's social circle and anyone else in the city.
generators.circle(data, seed=..., size=6, home='canton', age=31, career='teacher', employer=None,
                  family=None, group=None)
generators.resident(data, seed=..., role='friend', career=None, age=None, near=None, employer=None,
                    family=None, group=None, local=True, pronouns=None)  # pronouns: whose side's work
generators.name(data, seed=..., pronouns=None, group=None, family=None)
```

**Seeds.** Choices come from SHA-256 of the seed, never from `random`, so they are identical on every
machine and Python version. Use a seed that is stable for the moment being simulated, such as the
routine slot key (`evening@2026-10-04`) plus the companion id, so a resumed batch picks the same
outing. Pass recently used place ids in `exclude` for variety.

**Results** are plain dictionaries. Every generator result includes `city`, `data_version`, `refs`
(ids of every record used) and `sources` (source ids those records cite), ready to store in an
event's generation inputs.

| Generator | Returns |
| --- | --- |
| `outing`, `meal` | `place` (full record), `neighborhood`, `day_part`, `company`, `weather` (when `day` is given), `travel` (a commute from `home` or `neighborhood`), plus `meal` for meals. `None` only when no place of the requested kinds exists. Constraints relax (day part, then company) rather than fail. Rain or extreme heat or cold strongly favours indoor places; seasonal places only appear in season. |
| `job` | Careers come from `catalog.careers_for(data)`: the shared ones for the city's era plus its own. Returns `career`, `employer` (`name`, `id`, `named`, `fit`), `neighborhood`, `schedule`, `commute` (when `home` is given). `fit` says how the employer was found: `employer` (a named employer for that career), `college` (students), `workplace` (a fitting place, such as a cafe for a barista or a tavern for a career in hospitality), `hub` (an unnamed workplace in a matching career hub) or `weak` (no matching sector in this city). Unnamed employers are described, never given invented names. |
| `schedule` | Routine blocks in exactly the character `schedule` shape of the [life simulation API](life-api.md): `work` (or `study`), `sleep`, `after-work` leisure when there is time, and `day-off` leisure. They can be passed straight to `POST /api/companion`. |
| `home` | `neighborhood`, `housing` type, `bedrooms`, `rent` within the neighbourhood's range and the budget (in the city's `currency` per `rent_period`), `rent_range`; both `null` where the setting has no rents. |
| `commute` | `mode`, `line` (transit name or `null`), `distance_km`, `minutes`; walking for short trips, a shared rail line, then a shared bus, then one change of line (`line` reads "A, then B", with `change: {at, name, lines}` and seven minutes added), then a car. All values are estimates. |
| `circle` | `family` (the companion's family name, given or chosen) and `people`, closest first: close friend, coworker, sibling, friend, parent, neighbor, friend, cousin, old classmate, friend, mentor, coworker (up to 12). Coworkers share the companion's `employer` (or `career` when only that is known; with neither there are no coworkers). Neighbors live in the `home` neighbourhood. Parents and siblings share the family name and heritage group; cousins do half the time. Relatives live out of town about 40% of the time. Ages sit around the companion's `age`. Names are unique within a circle. |
| `resident` | `id` (stable for the seed), `role`, `closeness` (`close`, `regular`, `occasional`), `name`, `age`, `local`, `home` (a `home` result), `job` (a `job` result with a commute from home, or `null` when retired at 67 or out of town), `schedule` (routine blocks like `job`'s; a simple retired day; `null` out of town) and `haunts` (up to three affordable cafes, bars, parks and the like near home). Feed `schedule` to the background simulation the same way as a companion's. |
| `name` | `given`, `family`, `full`, `pronouns` (`she/her`, `he/him` or `they/them`) and `group` (the heritage group drawn from). |
| `conditions` | `season`, `month`, `high_f`, `low_f`, `rain`, `note`, `typical: true` (monthly climate, not a forecast), or `None` for a city without a climate. |

**Names.** Each era has a bank of name groups (`GET /api/world/names`): modern American heritages,
Victorian Britain, a West Riding mill town, medieval England and Wales, the 1880s territories, and a
plain storybook set for fantasy. Cities can also pick banks for Edo Japan (`edo-japan`), Qing China
(`qing-china`), the Ottoman Empire (`ottoman`), ancient Rome (`ancient-rome`) and Mughal India
(`mughal-india`). Most of a resident's family names come from the same group as the
given name; one in five come from any group in the city. Real cities weight the groups by rough
local estimates in their `names.mix` (Miami leans Hispanic and Caribbean, Baltimore Black American).
A city may set `names` to pick another `bank`, weight groups with `mix`, or add its own `groups`
(`{"feminine": […], "masculine": […], "neutral": […], "family": […]}`); a city with its own groups and no
`mix` uses only those. Weights for groups a bank lacks are ignored, so changing a city's era keeps working. The modern bank includes `german` and
`french-canadian` (Québécois family names) groups; `anglo` stands for the city's local majority, so `{anglo: 1}`
gives Korean names in Jeju and Japanese names in Osaka. Pellmouth adds its own `portuguese` group this way.

**Names by birth year.** A group's `cultures` weights
(`{"us-black": 0.6, "local": 0.4}`) send the given name to what babies were actually called around the
person's birth year: `given_names.json` holds, per culture, the most popular names per birth year or
cohort, most popular first, and the generator samples a year up to three either side of
`present_year − age` and favours higher-ranked names. The present year is 2026 in modern and other
settings, 1895 for Victorian, 1890 for steampunk, 1885 for frontier, 1926 for the Jazz Age and 2077 for the future (`era_years`;
a city may set its own `names.year`); people born after the newest lists take the newest. Medieval and
fantasy settings have no birth-year lists and use their banks' own names. Victorian and frontier groups
take given names from England and Wales, Scotland, Ireland, Jewish diaspora, Italian, United States,
Mexican and German lists going back to the 1790s, but set `own_family` to keep their period family
names. The future mixes the modern groups from across the world rather than one country. `local` is the city's own country (`countries`
maps country names to cultures; the United States lists stand in elsewhere). A culture with its own
`surnames` (India, Korea, Mexico…) supplies the family name too, so a Korean given name never meets a
Japanese family name; a relative keeps the shared family name and draws from a culture that fits it. Polish and Russian
women take the feminine form (Kowalska, Ivanova).
Only family shares a family name. Someone drawn without one (`family` unset) never gets a name listed in
`avoid` or in the city data's `kin`: only the family name is drawn again, from the same seed, so their given
name and everyone else's name stay as they were. The life simulation's city (`companion/life/network.py`)
sets `kin` to the companion's family names and their relatives', so townsfolk, residents, newcomers and
friends of friends never share them, except someone the user met before under that name, who keeps it (`called`); a circle's friends, coworkers and neighbors never share its `family`.
The world API's own city views (`/api/world/cities/...`) have no companion and show the plain draw.
The United States lists for 1880–2008 are the Social Security Administration's top 100 per year and sex
(`scripts/world/fetch_us_names.py`); 2009 onwards and every other culture (Black American and Hispanic
American trends, England and Wales, Ireland, Italy, Mexico, Spain, Germany, France, Poland, Russia,
China, Korea, Japan, Vietnam, the Philippines, India, Arabic-speaking countries, Nigeria, Ghana,
Jamaica, Haiti, Israel) were written from general knowledge of the published rankings because the
statistics offices are unreachable from the build machine, and are marked `estimate`, as are every
list before 1880. Most lists hold about 100 names per sex for each decade and 150 family names; their
tops follow published rankings where they could be read (Office for National Statistics, National Records
of Scotland and the Central Statistics Office Ireland through the CC0 `ukbabynames` data; INSEE's Fichier
des prénoms; national top lists for Spain, Italy, Poland, Korea, Japan and others; each file's `source`
line says which). Modern American family names follow the Census Bureau's 2000 surname table.

**Invented-sounding names.** `given_names.json` also lists names that read as made up by a language
model (Elara, Lyra, Kael, Vex, Voss, Thorne…; edit `name_sources/invented.txt`). No popular-name list
may contain one (validation fails), generators never produce one, and a pattern check also catches
the coined names a model reaches for that are not listed (Vaeryn, Kaelith, Duskmere, Ravencrest), while
any word found in a real list (Bronwyn, Mikael) passes.  `companion/world/naming.py`
checks model-written text for them: character drafting retries once naming the problem, then swaps
each one for an ordinary name; a name the user typed (or one in the world data) is always allowed. Chat
gets a short "names for anyone new" context section of ready-made names for the companion's city and a
spread of ages (`companion/world/newcomers.py`), so the model never has to invent one.

**Names the story already has.** `generators.name` takes `taken` (`naming.Taken`): the names of the people a story
has and the text it is told in. A name drawn with it has no given name among them or one letter from one (a
newcomer Maria, or Marla, beside the companion's sister Maria), an unrelated person's family name is none of
them, and each name drawn joins them, so a list drawn together has no twins. Only the part that clashes is drawn
again, and without `taken` a seed's name is unchanged. The newcomer names are drawn against the companion's own
name, their circle, their sheet and the conversation in context; a draft's name choices against the user's words.

**Kinds and lifespans.** A name group may tie its people to a kind with `"kind": "elf"` (Grandport's `elven`
group does). Kinds and their average lifespans are in `lifespans.json` (Human 80, Elf 600, Half-elf 180, Dwarf 300,
Halfling 110, Orc 55, Doesn't age); a city may add a `kinds` block that changes a built-in kind's lifespan there
(`{"elf": {"lifespan": 750}}`) or adds a kind of its own (`{"tiefling": {"label": "Tiefling", "lifespan": 110,
"words": ["tiefling"]}}`). A lifespan is a whole number from 40 to 5000, or null for a kind that doesn't age; a bad
entry, or a group naming an unknown kind, is dropped with a note and the city still loads. Real ages stay as they
are; rules about how far through life someone is read their life age (`companion/world/lifespans.py`): their real
age through childhood, then adulthood stretched to their kind's lifespan, so an elf of 300 is 48 in human terms and
is seeded, retires, dates and passes away like it. A city file can only change how long adulthood lasts.

**How many people of each kind.** A kind in the city's `kinds` block can carry a `share`: the fraction of the
town's seeded townsfolk and residents of that kind, from 0 to 1 (`{"vulcan": {..., "share": 0.12}}`; a built-in kind
can be listed with only a share, `{"elf": {"share": 0.04}}`). Humans are the rest; shares that add up past 1 are
scaled down, so nobody is human. A kind listed without a share gets 10% when no kind in the block has one (never
more than 30% for all of them together), and none when another kind there does, so `"share": 0` and a missing share
both mean none in a block that sets shares. Each person's kind is rolled from their seed first, then their name
group is drawn by `names.mix` weights from the groups tied to that kind (`"kind": "vulcan"`), or from the kind's own
`groups` list (Camelot's fae take Welsh names), else from the human groups. A kind may also weigh its own
`pronouns` (`{"she": 0.8, "he": 0.15, "they": 0.05}`, Grandport's elves, most of whom are women); others keep the
town's usual mix. A city with no `kinds` block draws from
the whole mix as before. Townsfolk of another kind are named as such when the companion meets them ("Got talking
with Thalion Mossfall, the barkeep there, an Elf, who ...") and in Around town ("Elf, about 253, industrious; ..."). Built in: Grandport's city elves
(4%), Camelot's fae (3%), Ellerbrück's dwarves and elves, and the Munchkins, Winkies, Quadlings and Gillikins in the
Emerald City; real and modern cities stay human.

**Local colour.** Each city lists things locals eat, drink, say, root for and do (`local_color`, with
`kind` dish, drink, saying, custom, team, shop, legend, rumor or other), with the places they are easiest to find and
the seasons they belong to. `local_color` picks a few for a seed, in season on `day`, so the model can
mention crab feasts or a ventanita coffee without inventing them. Legends and rumours come back with
`hearsay: true` and reach prompts as "Local legend (hearsay locals tell, not confirmed fact): …", never as fact.

**A town's own townsfolk.** A city may add an optional `townsfolk` block with `quirks` and `goals` of its own
(Pellmouth's people keep the tide table pinned by the door); each is drawn five times as often as a single shared
one. A town goal reached makes the town paper unless it says `"news": false` (a private win, like a pilot's
licence or a family tree); shared goals make it only when marked `"news": true` in `goals.json`, and an issue
carries at most one. Residents' and regulars' jobs follow the town: a career counts more when the city lists it, when its
employers hire for it (by employer size), when a career hub matches its sector and when fitting places exist, so a
quarry town has quarry workers rather than stockbrokers. Staff titles depend on the place as well as its kind (a
soda jerk only at a soda fountain, a floorwalker only at a department store, a ticket taker at a paid attraction).
A career can `need` a place kind or an employer that hires it (casino dealers need a casino).

**Prices.** Each city with money lists typical prices for everyday things (`prices`: coffee, a pint,
a fare, a week's groceries, a night's lodging) as `low`–`high` ranges in its own currency, with a
`per` note where needed. Historical settings use their own units (shillings with pence noted,
silver pennies, 1880s dollars, groschen). `facts()` includes them and `price()` picks one amount, so
the model never has to guess what something costs. Oz has no money and no prices.

**Holidays.** Each city keeps a shared calendar chosen from its era and country (`catalog.calendar_id`):
`us` for modern US cities, `uk` for modern United Kingdom cities (England and Wales), `south-korea` and `japan` for
modern cities there, `us-1920s` for Jazz Age US cities, `us-1880s` for the frontier, `uk-victorian` for Victorian
and steampunk England, `medieval-england` for medieval settings, and none otherwise (Oz has none). A city may name
another `calendar`, `'none'`, or add its own `holidays`. A holiday has one rule: `month` and `day`, a
`month`, `weekday` (Monday 0) and `nth` (-1 for the last), `easter` (days from Western Easter), or `dates` (a "MM-DD" date per year, for lunar holidays such as Seollal,
Chuseok and Buddha's Birthday, and Japan's equinox days; listed 2024-2040, after which they drop out rather
than guess).
`kind` is `public` (most offices and schools close), `observance` (widely marked, a working day) or
`feast` (a church feast or quarter day). Moved "observed" weekdays (substitute days off) are not included.

**Notables.** A city may name people who live in it (`notables`), such as a pack's characters: `id`,
`name`, optional `given` (what people call them), `pronouns`, `age`, the `place` they belong to, `role`,
`staff` (works there and keeps shifts, or only visits), `about` (who they are, one or two sentences),
optional `temperament` and `source`. They join that place's townsfolk after the seeded ones, keyed the
same way, and live by the same rules: days, goals, quirks and flaws are drawn from their key, while the
name, age, role and temperament are the city's. They are at their place most days (a regular who is
nobody in particular comes one to three days a week), at hours of the place's own `day_parts` or at the notable's
own `day_part` (`morning`, `afternoon`, `evening` or `late`) when it gives one. The companion meets them like anyone else, and what it
knows of them always includes `about`. Notables are never on the dating app. A pack's notable placed
somewhere the city lacks is left out with a note. Notables stay in town for good unless `can_leave` is true, when
they can move away or retire like anyone else and a newcomer takes over their role. A notable may name their
`kind` (a built-in kind or one in the city's `kinds` block, see lifespans), which lets their `age` run past 120 (up to
5000) and counts their life stage in their kind's years; an unknown kind makes them human, with a note. With
`love_life: false` they get no seeded partner, engagement, wedding or baby, so their love life is only what `about`
says. A character brought in from another app never borrows a notable's life (their job, home and routine come from
a seeded townsperson). Older versions ignore both fields and hold the age to 120; before 1.6.4 they ignore `day_part`.

**The town changes hands** (`companion/world/turnover.py`). Each spot a townsperson fills is held by one person
after another: from 19 October 2026 on, people move away, take other jobs, retire (staff, from their sixties) and,
with People can pass away on, pass away, at seeded yearly chances that follow their age, Life's big turns and Loss.
A newcomer takes the spot a few weeks later, keyed by the spot's number plus 1000 for each holder before them
(`town:<city>:<place>:1003`), so a key still names one person for good and someone who left is still found. Who is
at a place or on a street depends on the day; nothing is stored. The user's own townsperson and townsfolk who
became companions never leave. The paper reports departures, arrivals and town couples' babies.

Weather here is climate, not a forecast. Real current conditions belong to the MCP context tools
(PRD X1–X3); a life event built from climate must not be presented as today's weather.

### The composer's world source

`companion/world/source.py` provides `CatalogWorld`, the default world source the app passes to the
life engine (`companion/life/world.py`). It answers the composer's place kinds (`park`, `cafe`,
`waterfront`, `college` and so on) from this data, in a stable order. A character's `home_city` may
be a city id (`baltimore`) or free text that `catalog.resolve` recognises.
`places(city, kinds, *, day_part=None, day=None)` leaves out places closed at that part of the day
(`morning`, `afternoon`, `evening`, `late`) or out of season on that date. User cities and packs are
included. With `near=` (a neighborhood id, or the character's `location` text such as "Fells Point,
Baltimore"), everyday kinds (`cafe`, `restaurant`, `bar`, `market`, `grocery`, `library`, `gym`,
`park`) keep to places within 3 km of that neighborhood, or the nearest three, closest first, when fewer than two
are that close. Museums, venues, beaches and attractions stay city-wide.

### City changes

Cities change a little over time (`companion/world/changes.py`): a new cafe opens, a restaurant shuts for a
remodel, road works dig up a neighbourhood's main street, a favourite spot closes for good. Each month a city
gets at most one change of each kind (opening, closing, renovation, road works), decided by seeds from the city
id and the month, starting in October 2026 (a city visited on earlier dates, such as London in 1895, looks
back one year). The same city therefore changes the same way on every run and nothing has to be stored. People
hear of a change a few days before it happens (two weeks before a closing). Wording and new-place names come
from `companion/world/data/changes.json`, written by `scripts/world/changes.py`, in four styles chosen by era:
modern, Victorian (also steampunk), medieval (also fantasy), frontier and Jazz Age. A new place copies the hours,
setting and price level of one of the city's places of its kind and is tagged `new`.

In a real city, seeds only close or renovate places that opened through a change: the shipped places are real
businesses, and saying one closed would be a false claim about it. The user can still close any place there.
A closing never leaves a neighbourhood without somewhere to eat or drink.

`CatalogWorld.find(city, day)` returns the city as it stands that day, and `places(..., day=)` uses it, so every
generator sees the change: a closed place drops out of outings and haunts, a new one can be picked, and
neighbourhoods under road works carry `works`, which adds the works' delay to a `commute` by road (and lists
them under `works`). Changes are dated, so events composed before a change keep the place they happened at.
`CatalogWorld.changes(city, day)` lists every change heard of by that day.

The workspace keeps what a seed can't know (tables `world_changes` and `world_change_dismissals`): changes the
user adds, seeded changes the user dismisses (they never happen), and headlines from real local-event lookups.
When the user has allowed local-event lookups for the companion's real city, up to three lines of each readable
result are kept as `news` for two weeks after the lookup goes stale, quoted with their source and date. They are
something the companion has heard about, never something they attended, and they are deleted with their
lookup. Chat context gets one section, "Changes around your city", with up to six recent, current or coming
changes; the latest fresh lookup is left out there because the real events section already quotes it whole.

## HTTP API

Reads are `GET`s and need no workspace header. The [builder](#building-a-city) endpoints write and
need `x-companion-client: workspace`. Every `{id}` may be a built-in city or one of the user's.

| Endpoint | Returns |
| --- | --- |
| `/api/world/cities` | City summaries with record counts and `data_version` |
| `/api/world/cities/{id}` | The whole city record |
| `/api/world/cities/{id}/sources` | Source, licence and retrieval date for each cited source |
| `/api/world/cities/{id}/places?kind=&neighborhood=&tag=&good_for=` | Matching places |
| `/api/world/cities/{id}/conditions?day=YYYY-MM-DD&seed=` | `{"conditions": … \| null, "annual_events": […], "holidays": […]}` |
| `/api/world/cities/{id}/local-color?seed=&day=&kind=&count=` | All local colour, or a seeded pick when `seed` is given |
| `/api/world/cities/{id}/prices?item=&seed=` | `{"currency", "prices"}`, or one `price` with an `amount` when `item` and `seed` are given |
| `/api/world/cities/{id}/holidays?start=&end=` | `{"calendar": id \| null, "holidays": [… with "date"]}` (at most 400 days) |
| `/api/world/cities/{id}/careers` | Careers this city offers |
| `/api/world/cities/{id}/commute?from=&to=&mode=&day=` | A commute estimate; with `day`, road works that day add their delay |
| `/api/world/cities/{id}/changes?day=&days=60` | `{"day", "changes": [… with "active"]}`: changes heard of by `day` (the city's today by default) that start, run or end within `days` of it |
| `POST /api/world/cities/{id}/changes` | Add a change: `kind` (`opening`, `closing`, `renovation`, `roadworks`), `starts_on`, `ends_on` (renovation and road works), `place_id` (closing, renovation), `neighborhood` (opening, road works), `name` and `place_kind` (opening), optional `summary` and `delay`. The companion's upcoming plans from that day are recomposed |
| `DELETE /api/world/cities/{id}/changes/{change_id}` | Delete a change you added, or dismiss a seeded one |
| `/api/world/cities/{id}/generate/outing?seed=&day=&day_part=&company=&neighborhood=&home=&budget=&kind=&exclude=` | `{"outing": …}`; with `day`, from the city as it stands that day |
| `/api/world/cities/{id}/generate/meal?seed=&meal=&…` | `{"outing": …}` with `meal` |
| `/api/world/cities/{id}/generate/home?seed=&bedrooms=&budget=&vibe=&near=` | A home |
| `/api/world/cities/{id}/generate/job?career=&seed=&home=&employer=` | `employer` puts the job at that record |
| `/api/world/cities/{id}/generate/circle?seed=&size=&home=&age=&career=&employer=&family=&group=` | A social circle |
| `/api/world/cities/{id}/generate/resident?seed=&role=&career=&age=&near=&employer=&family=&group=&local=` | One person |
| `/api/world/names` | The name banks and each era's default |
| `/api/world/careers` | The career catalogue |
| `/api/world/resolve?text=` | `{"match": {"city", "neighborhood"} \| null}` for a free-text location |

## Building a city

Users' own cities are stored in the workspace database (`world_cities`), so backups carry them.
They are validated by the same schema as built-in cities and work with every generator and with
the life composer. The minimum is one source, one neighbourhood and one place.

In the app, **Settings → Cities** lists built-in, pack and user cities. From there you can start a
new city from the template, open a city file someone shared, copy any city, edit or delete your own
(as JSON, with **Check** before **Save**), save a public city as a file, and reload the pack folders.

| Endpoint | Does |
| --- | --- |
| `GET /api/world/template` | The smallest valid city, to start from scratch |
| `POST /api/world/validate` (body: a city) | `{"valid": true, …}`, or 422 with `detail` naming what is wrong |
| `POST /api/world/cities` (body: a city) | Saves a new city. 409 if the id is taken or belongs to a built-in city. |
| `POST /api/world/cities/{id}/copy` `{"id", "name"}` | Copies any city (built-in or the user's) as a new city of the user's |
| `PUT /api/world/cities/{id}` `{"definition", "expected_revision"}` | Replaces a user city; 409 when the revision is stale |
| `DELETE /api/world/cities/{id}` | Deletes a user city; 409 while the companion's `home_city` is that city |

**Forgiving loading.** User cities and packs are mended before validation (`companion/world/mend.py`)
so one slightly wrong word never stops a city loading; built-in cities are not, and their tests keep
them exact. What it does:

- Place kinds, college types, transit kinds, local colour kinds and source kinds are open lists. A new
  one (`bowling-alley`, `film-school`) is kept as written in id form. A place of a new kind turns up
  in general outings, townsfolk and dates but not where a specific kind is asked for (meals look for
  restaurants and cafes), so words that plainly mean a known kind are read as it: `diner` is a
  `restaurant`, `pub` a `bar`, `Metro` a `subway`.
- A career an employer names that the app lacks is added as the city's own career, named from its id.
- Words for the closed lists the generators reason about (cost, day parts, seasons, who a place is good
  for, setting, era, schedule, size) are read as the nearest known word (`cheap` is `$`, `Autumn` is
  `fall`, `night` is `late`, `all` is every value), and left out of a list when nothing is near.
- Ids are put in id form (`Echo Park` → `echo-park`), fields the app does not use are ignored, missing
  fields get defaults, unknown sources cite the first source, references to missing transit lines or
  places are dropped, and a place whose neighbourhood is not in the city (by id or name) is left out.

Each change is a sentence in `import_notes` on the save, check and pack responses (and in
`python -m companion.world.check` output as `adjusted:`), and Settings shows them after a save. The
saved definition is the mended one. Only a file that is not JSON or lacks a neighbourhood, a place or
an id still fails.

**Ships and stations** (`companion/world/ships.py`). A city that is a ship or a station is
`enclosed`. Set `"enclosed": true` in the file, or leave it out and the app decides as the city loads:
an era of `future` whose country, region or name says ship or station ("Generation ship", "Orbital
station"), or with two or more neighbourhoods named as decks or rings, reads as one, and
`import_notes` says so. `"enclosed": false` keeps a future city with a Ring Road on the ground. The
built-in Long Meridian and Port Vesper are the examples; **Start from a ship** in Settings > Cities
(`GET /api/world/template?kind=ship`) gives a small ship of three decks that docks at Port Vesper.
Aboard there is no weather and no Earth seasons (no winter colds, no autumn coat shopping), a flat
70°F climate stands in when the city gives none, cars, rideshares and horses are dropped from
`speeds` (so nobody owns a car or pays car bills), summer barbecues are left out of friends'
gatherings, and pictures are lit by the ship ("corridor lights dimmed for ship's night") with
outdoor scenes said as indoor ones. Future cities also get their own dishes
(`kitchen/future.json`), pastimes (the `future` entries in `hobbies/catalogue.json`, beside today's;
aboard, never hiking, surfing or other pastimes that need open country or sea) and, aboard, their own
savings goals (`ship_money.json`).

**Travel within a made-up world.** A city can list `neighbours`: other built-in, pack or user cities
it travels to, with the journey's `hours` each way and, optionally, how people go (`by`, such as
`"night train"`; left out, a shuttle where a ship or station is at either end). A listing works both
ways, so a station a ship lists can visit the ship. Weekend trips and postcards use neighbours within
6 hours for two nights and 12 for three, beside the usual cities within reach; a ship or station
travels only to its neighbours, and nobody visits one that does not list them. `neighbors` is read as
`neighbours`; a neighbour that does not load is skipped.

```json
"enclosed": true,
"neighbours": [{"city": "halcyon-station", "hours": 3}]
```

Built-in cities cannot be changed or deleted, only copied. A user city's `data_version` is a hash
of its content, so editing it changes the version later events record.

## Prospero's Draft Table: a place from one line

`companion/world/draft` builds a whole place from one line, such as "a cold fishing town on a northern coast,
1920s", "an elven forest city" or "a generation ship". It is the engine of Prospero's Draft Table, the location
builder, which has a window of its own: `draft.html` on the same server (`src/features/draft`), opened from **Settings
> Cities > Prospero's Draft Table**, the Start menu entry the installer adds, `Windows\draft-table.bat`,
`Mac/draft-table.command` or `python -m companion.launch --draft`. The window draws the place on the same drawn map
as Companion's city map, with a tab for each part (neighbourhoods, places, work, getting about, events, local colour)
to rename, move, add or remove anything. **Roll again** redraws one list and keeps the user's changes everywhere else
(rolling the neighbourhoods or the name draws up the whole place again, after asking if anything was changed). The
**Check** tab shows what Companion would mend on loading it and its thin spots (`POST /api/world/draft/check` with a
definition), and **Save to my cities** saves it with the user's own cities; Companion's window, if open, lists it
straight away, and **Show in Companion** turns that window to the city's card. The table keeps the work in progress
on that device between visits, and can open any city file, or a Marinara world map (`POST /api/world/draft/marinara`,
converted as the Settings import does, without its places' notes), to change it (without Roll again, since a file has
no line). A world map has no weather, so the table picks it (from the words in its name, region, realm and summary, then
its era, then Mild) and says so; **Weather** on the Overview changes it (`GET /api/world/draft/weather` lists the
climates). **Nearby places** on the Overview links other cities of the same world with the journey there
(`neighbours`), for trips and postcards.

**Polish** on a list is the one step that uses a model, and only when the user presses it: the text model set for
drafting rewrites that list's names and summaries in the place's own voice (`POST /api/world/draft/polish`
`{"definition", "section", "line", "keep"}`, `companion/world/draft/polish.py`; `GET` says whether a model is set).
Only names and summaries of items the list already has change; ids, kinds, where things are, months, careers and links
stay the rules', and rows the user changed by hand (`keep`) are not sent. Rows it changed are tagged Polished until
they are edited or the place is saved, and **Undo polish** puts the list back until the next change. The prompt was
chosen by an A/B over 11 models.

    python -m companion.world.draft "a cold fishing town, 1920s" --seed 3 -o wareholme.json

`POST /api/world/draft` `{"line", "seed", "rolls"}` returns `{"definition", "brief", "summary", "notes",
"warnings"}` and saves nothing; save the definition with `POST /api/world/cities`.

Rules and seeds only, no model, following the guiding rule: nothing is asked, the line decides what it can and the
seed decides the rest, and the user changes anything afterwards.

- **Reading the line** (`brief.py`): the era from its words or a year (no era words means today; an empty line
  picks one), a ship or station only in the future (a railway station in 1880 stays on the ground), sea, river or
  lake, climate, size (village to great city), a name after "called" or in quotes, and the built-in city of the same
  era it sits near (one the line names by city, region or country, else the era's own: Camelot, Ellerbrück,
  London 1895, Calderwick, Whitlock, Pellmouth, Port Vesper, or Long Meridian aboard).
- **Laying it out** (`layout.py`): the heart of town, the waterside quarter its water calls for, then a market,
  homes, works, the well-off and the poor, green edges, learning and nightlife until the size; decks in a line
  aboard. The sea, river or lake goes on the drawn map.
- **Filling it** (`fill.py`): each neighbourhood's places from its bank entry, employers hiring the era's careers by
  sector, a career hub for each working quarter, a college where there is a learning quarter, transit for the era,
  yearly events, local colour and a 12-month climate (none aboard; the app gives ships their own).
- **From the city it sits near**: money, rent per tier, prices (with their sources), holidays, residents' names,
  era words and kinds of people; careers come from the era's city.
- **Same line, same place**: the same line and seed always give the same file. `rolls` (`{"places": 1}`) redraws
  one section (`name`, `hoods`, `places`, `employers`, `transit`, `events`, `colour`) and leaves the rest alone.

Banks live in `companion/world/data/draft/`: `places/` and `hoods/` by era group (old, 1800s, 1920s, modern,
future), `employers.json`, `events.json`, `colour.json`, `transit.json`, `kinds.json` (what each kind of place is
like by default) and `words.json` (inn signs, street words, town-name parts, star names, saints). Every era draws
from at least 100 places, and the other banks hold at least 100 entries each. An entry can narrow itself with
`eras`, `water` or `aboard`. Every drafted place loads with nothing to mend and no thin-spot warnings
(`tests/test_draft_table.py`).

## City packs

A city pack is one city JSON file (the same schema) dropped into a pack folder. Packs load at start,
read-only like built-in cities (copy one to edit it), and can be personal or private: a pack marked
`"distribution": "private"` is meant for its owner only, such as fan cities of settings owned by
others. Pack folders:

- `Program/private-cities/` in the checkout (gitignored, so packs there are never committed)
- `city-packs/` in the workspace data directory (`%LOCALAPPDATA%\ProsperoCompanion\city-packs` on Windows, `~/Library/Application Support/ProsperoCompanion/city-packs` on macOS)
- or the folders in `COMPANION_CITY_PACKS` (separated by `;` on Windows, `:` elsewhere), instead of both

`GET /api/world/packs` lists the folders, the packs loaded and any file that failed validation with
the reason; `POST /api/world/packs/reload` rereads them without restarting. A pack cannot reuse a
built-in city's id.

A city of your own that stops validating (saved under an older app's rules, or edited by hand in the
database) is left out of every list rather than failing them all, and is logged once.
`GET /api/world/broken-cities` returns each one with the reason and its saved definition; Settings >
Cities shows them with Save as file and Delete.

**Checking a city file.** `python -m companion.world.check [FILE_OR_FOLDER ...]` validates files
exactly as the app loads them (mending all but the built-in cities), and with no arguments checks the built-in cities and every pack
folder. Errors mean the file will not load. Warnings point out thin spots that make days there
repetitive: neighbourhoods with fewer than two places or nowhere to eat, no employers or career
hubs, or no climate. `--json` prints the results for tools. It exits 1 when any file has errors,
and CI runs it.

## Credits for shipped settings

**Grandport** (`grandport.json`, written by `scripts/world/grandport.py`) is set in **Neokosmos**, a world
by **Oak** (https://quietoak.github.io/NeokosmosWiki/). The Neokosmos wiki is licensed CC BY-NC-SA 4.0;
Prospero's Companion includes Grandport with Oak's permission (given 2026-10-10). The city, its people and
its lore are Oak's, not part of the app's AGPL-3.0 code, and are not relicensed by being shipped here.
Records citing `wiki` come from the wiki; records citing `inferred` were filled in for the app in the
setting's voice. Oak's characters appear in town as `notables`.

## Adding or refreshing a built-in city

1. Copy `scripts/world/baltimore.py`, keep its two source records, and fill in the city.
2. Run it to write `companion/world/data/cities/<id>.json`, then `python -m pytest tests/test_world.py`.
   The tests validate every reference, check every career gets a job and every generated schedule
   is a valid character routine.
3. Only add places you know are open, and prefer long-running institutions to new openings.
