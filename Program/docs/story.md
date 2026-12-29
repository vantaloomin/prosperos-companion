# Story

The **Story** tab is the user's own free-form story: they play themself in one of the cities, and a
narrator describes the place and voices the people there. When the story is where a companion is at
that hour, they are in the scene and speak for themselves ([Companions in the scene](#companions-in-the-scene)).
The story has its own tables (`story_scene`, `story_messages`, `story_cast`). Time spent with a companion
there counts in their life together ([Scenes count](#scenes-count)). It is one ongoing story in a world that keeps
going: it is told in chapters and is never finished ([Chapters and times](#chapters-and-times)).

## Part of every world

The Story is a normal part of the app since 1.5: its tab is always in the side rail and the phone's tab bar,
with or without a companion, and there is no switch for it. It makes a model call only when the user plays, as
chat does. A story with nothing in it yet opens on one line saying what it is and one button; the box below
takes any other first line. With no companion the line is "Your own story in Baltimore, told by a narrator."
and the button is Look around, which says "I look around." for the user. With a companion whose day has them
somewhere the story can go, the line is "Play out a scene with Mira, anywhere in Baltimore." and the button is
Find Mira: it moves the story to where they are and says "I look around for Mira." When they are at home or
asleep the line says so ("Mira isn't out right now.") and the button is Look around. The dating app is its own
feature.

## The bar and the page's style

Above the page stands one slim bar (`src/features/story/StoryBar.tsx`, v1.7.1): the place, and a line with the time,
the weather and who is here (`barText`; on a phone, and while a plan is played, who comes first). Its buttons open one
thing at a time under it (the ⋯ menu closes them): going somewhere else, the people, or with the arrow everything about the scene. Only the
arrow's state is kept, on that device. While a plan is played, Head home (Call it a night) is in the bar too, as a
picture on a phone, where going somewhere else is in the ⋯ menu. The ⋯ menu also has the map, the exports, Start a new
chapter, Clear the pages and the Story style. That the characters are AI is the page's first line, as in chats.

**Story style** (Settings > General, `workspace_settings.story_style`, `storyStyles.ts`) is how the page looks, apart
from the chat style: `page`, the default; `script`, with names in the margin (above the line on a phone); and
`adventure`, one typewriter font with the user's lines after a `>`. Each is styling over the same lines and actions.
A reading font picked for legibility wins over all three.

## Who decides what

The app decides the scene, the same way the life sim decides the companion's day
(`companion/story.py`):

- **Where:** the city and place the user picked under "Go somewhere else…", then wherever the story's
  own lines have walked them since. A new story starts in the companion's city (Baltimore without
  one) at its first cafe. Moving by the picker adds a line to the story ("You arrive at …", or
  "You're home.") that the narrator sees as a note.
- **Moves in the text:** rules read the user's and the narrator's lines since the last picked move
  (`companion/life/story_moves.py`, phrases in `companion/world/data/scene_moves.json`), one after
  another however many there are, and the scene follows: to a place the map knows ("I walk over to the
  Charles Theatre"), to a companion's own home ("I go to his place") and to the user's ("She simply
  walks home", "She drives away back to her house"). No model is asked; the header, the picker and the
  map's "story is here" pin all read the same place (`story.place_now`).
  - Only the user's own going counts. The sentence is read a part at a time, each with who does it:
    "Dana walks home", "he starts walking towards his building", "I watch them head home" and "her eyes
    move to the Great Pit" move nobody. Someone who writes as "she" or by name is the user too
    (`companion/story_voice.py`). What is only wished, planned, denied or pictured goes nowhere.
  - A place in the same part of the city goes by its kind ("the shrine") or its name; one across the
    city needs its whole name.
  - A companion in the scene comes along, unless the user's line says they part ("I say goodnight and
    walk home", "I go home alone"), which ends the time together
    ([Coming along and parting ways](#coming-along-and-parting-ways)). Places the map does not know and
    vehicles are not followed, and neither is an OOC: line or its answer.
  - **The story says so** (`companion/story_walk.py`): when the latest line or its reply took the user
    somewhere, a line of the app's own follows the narrator's ("You arrive at The Great Pit, The Pits,
    Ionia.", "You're home."), as for a picked move, so the header never changes on its own. It belongs to
    that exchange: another reply, the pager and Edit put it right.
  - **Stay:** while that line is the newest, it offers the way back ("Stay at Sett's place", "Stay at
    home"). The lines so far then move nobody (`story_scene.read_from`), the line goes, and a companion
    the move had left there is in the scene as before, with everything said to them.
- **Home:** where the user lives in this world (`companion/life/where.py`) is a place the story can
  be at, in its own city only (`story.home_place`, id `~you`, "Your home"). "Go home" is the first
  choice under "Go somewhere else…" and on their home's card on the map; the Place list names
  "Your home" only while the story is there. At home the narrator is told "Place: The user's own
  home, in Remington, Baltimore. They live here." and "Nobody else is here." instead of passers-by
  (A/B on seven models, `/mnt/project-files/companion-story-home/ab/report.md`). No townsfolk are
  placed there, and the rooms are only ones the user has named. With nobody there the screen says
  "It's just you." where a public place says "Nobody you would notice is here."
- **When:** the app clock (debug time included) in the city's own timezone.
- **Weather:** the city's typical weather for the date (`generators.conditions`).
- **Who is there:** the townsfolk rules at that moment (`encounters.present`): people seeded at the
  place and residents whose routines bring them there. These are the same people the companion's
  world has. When the story is in the companion's city, it uses the companion's own town seed and
  family names, so a name means the same person in both. Someone met keeps the full name they were met by, whichever
  companion's chat is open (`network.called`). The city's well-known people (its `notables`) and
  anyone the user has met are there wherever their day takes them, not only at their usual place. A companion's own
  people are there too ([A companion's people](#a-companions-people)).
- **Which companions are there:** each companion's own day (`companion/story_cast.py`, below). They are
  never placed by the townsfolk rules and the narrator never voices them.

The narrator model only voices the scene. Its prompt is "The Story narrator" in Settings > Advanced
(`NARRATOR`, [prompts.md](prompts.md)); a `## Scene` section with the facts above is sent as a note with
the user's latest line, so that the start of the prompt stays the same from line to line. The
narrator gets the names of the people present, with a rule not to use a name until that person
gives it. The screen lists them only as the user would see them ("the barista", "a
regular"); a well-known person is known by name ("Nocturne, a regular"), and so is a companion's own person
("Lestara, Sett's mother").

The narrator reads the whole story, wherever it was told, and voices everyone. So the last bracket after the
user's line says who here is new to the user (`story_walk.after`, `ELSEWHERE`): someone first met since the story
came to this place knows only what was said and shown here, and asks or speaks from their own life. Rules pick
them by when they met (`story_people.first_met_at`), leaving out a companion's own people, who have heard of the user; the note names nobody else, so a person or companion who came
along, or was there, keeps what they know. A companion reads the story themself, from when they joined the user.
Counted by an A/B on a player's story (2026-12-22, `/mnt/project-files/companion-dove-feedback-v164-story/ab/report.md`).

The narrator stays in the story as companions do. Sentences saying it is an AI are dropped
(`in_character.Guard`), and OOC: or ((…)) gets a plain answer. Its model is the **Story narrator**
job in Settings > Models, which is the conversation profile unless another is chosen.

## Companions in the scene

When the story is where a companion is at that hour, they are there (`companion/story_cast.py`). Rules
decide it from their own day, for the main character and for companions who stepped back alike
(`place_now`): during a shift they are at the place they work, otherwise at the city place the slot of
their agenda happens at, or one their block names ("Training yard"). Asleep, off sick, at home or anywhere
the city has no place for, they are not in the story. The user cannot summon them: the story goes to
where they are.

- **On screen:** they are named first in who is around ("Mira and the barista are here."). A line in the
  story says when one comes or goes ("Mira is here.", "Mira has gone."). The people list shows every
  companion with where they are now and "Go to Mira" when that is somewhere the story can go.
- **Who answers:** the narrator's reply comes first, then each companion in the scene in their own line,
  shown under their name. Each is one ordinary model call with the conversation's text model, the group
  chat way. The system prompt holds what stays the same from line to line: the scene rules ("Companions in
  the Story" in Settings > Advanced), then their own 1:1 sections. What changes is sent with the turn: the
  scene and the story since they came in, the same for every speaker, then their notes for this reply with
  one "This scene" section (where they are and why, who came to whom), then the ask. They talk in person: the texting
  habits go, as on an outing. A line that names only someone else in the scene ("Dana, could I get the
  bill?") is not theirs to answer, and neither is a message out of the story (OOC).
- **What they know:** a companion reads the story only from the line they came in at (`story_cast`
  keeps it), never what was said before or somewhere else. Going somewhere else or clearing the pages
  leaves them behind.
- **The narrator** is told who speaks for themself: in the scene, with a line to keep its own part
  short, and again after the user's latest line. It reads a companion's lines under their name.
- **The user is "you":** however the user writes their own lines ("I sit down", "Dana sits down", "She sits
  down"), the narrator and a companion's own line call them "you" outside of what is said out loud. The narrator's
  rules say so in one sentence; a companion is told in the scene rules and again at the end of the ask, the last
  thing they read. Wording test on Haiku and Sonnet 5.5 (2026-12-14,
  `/mnt/project-files/companion-dove-feedback-v162/ab/report.md`): a companion's line called the user "her" or by
  name in 31 of 60 replies before and 7 of 45 after (Sonnet 0 of 15; Haiku still copies a user who writes in the
  third person, 7 of 20), and the narrator mixed "you" and "Dana" in 3 of 60 before and 0 of 45 after. A first
  wording with an example ("You sit down.") made the narrator retell what the user had just done and was dropped.
- **Leaving:** when their day moves on (the shift ends) they go with the next line. Someone the user is
  in the middle of talking with stays up to 45 minutes after the scene's last line (`LINGER`); someone who came
  here with the user stays longer ([Coming along and parting ways](#coming-along-and-parting-ways)).
- **Failures:** a companion's line that fails is shown as such; Try again writes only what failed and
  keeps the rest. With nothing failed it tells the whole reply again.

## Coming along and parting ways

Whoever the user is with comes along when the story goes somewhere else, whether the user writes the move or picks
it: Go home, the place picker, a card on the map, "Go to Mira" (`companion/story_partings.py`, 1.6.1; the primary
tester asked to go home together, or to part ways with one of two and stay with the other). Rules decide it, with
no model and nothing asked first; the user can change the pick.

- **Who is with the user:** a companion in the scene the user has said a line with since they came in, one who is
  there on a plan with the user, and one who already came along from the last place. Someone in the room the user
  has not said a word to is not with them.
- **Who comes:** everyone the user is with, except someone at work at this place, who stays ("Ilex is working and
  stays here."), and someone in bed for the night, who can be brought but is not by default. Nobody comes to another
  city, and a plan played as a scene is gone to without them: it has its own people.
- **At their own home they stay** (1.6.2; the primary tester walked out of an evening at a companion's place,
  pressed Go home, and read "You and Sett arrive home."): the one who lives where the story is does not come by
  default (`host` in `with_you`, unticked in "Coming with you"), and the move reads "You and Sett part ways." and
  then "You're home." A tick takes them along. A written move leaves them too ("I pick up my coat and walk home"),
  unless the line takes them along ("we walk down to the harbour", "Sett comes with me"), and so does the narrator's
  own telling when it ends at the user's door: the move is read once the narrator has answered, and whoever was left
  takes no turn.
- **Changing it:** while someone is with the user, "Go somewhere else…" opens on one row, "Coming with you: [x] Mira
  [x] Sett", ticked as the rules picked. Unticking someone parts ways with them on this move. Each companion who is
  coming and has a home in this city has it beside Go home ("Go to Mira's place"). With nobody along the form is as
  it was. The map's cards and "Go to …" take the rules' pick (Iris, project files
  companion-design/v161-story-partings-direction.md).
- **The story's lines:** "You and Mira arrive at Lupa, Fells Point, Baltimore.", "You and Mira arrive home.", "You,
  Mira and Sett arrive at Mira's place, The Quays." Someone the user chose to leave gets "You and Sett part ways. ·
  9:41 PM · Message Sett" first. Someone left by the rules (at work, not spoken with) gets no line, as before. A
  companion reads the user's home in these lines as the user's ("[The user and Mira arrive at the user's home.]").
- **Once there:** they stay in the scene, reading on from the line they first came in at, so they remember the place
  before. They are there because the user is, not by their own day (`story_cast.along`, `place_id`): they stay while
  the scene goes on, two hours after its last line (as long as a visit lasts and a chapter runs; someone whose day
  moved on mid-talk stays 45 minutes), and at the user's own home through their night, until their day takes them
  out in the morning. The narrator reads "here with the user; the two of them came here together" (or "staying the
  night at the user's home"), and their own notes say "You and the user came here together." in place of who came to
  whom. Their time together goes on at the new place from the arrival line (`story_visits.arrived`), so their chat
  says "With you at Lupa, in Story" at once and is told "The two of you came here together."
- **Part ways and stay put:** the card of someone the user is with, in People you know, has "Part ways with Mira":
  "You and Mira part ways. · 9:41 PM · Message Mira", or for someone at work here "Ilex goes back to work." Their
  time with the user ends, and they are out of the scene at this place whatever their day says (`story_parted`),
  until the user goes somewhere else, goes to them ("Go to Mira" brings them back), or the scene has gone quiet for
  two hours. A card of someone on shift where the story is reads "Working here". No confirm and no Undo: nothing is
  lost.
- **In the user's own words:** with one companion there, a written move leaves them when the line says the two part.
  With several, it leaves the ones the parting names ("I say goodnight to Aphelios and walk home with Sett" leaves
  Aphelios), everyone when it names nobody or the user goes alone, and nobody the line takes along by name
  (`story_partings.left_by`).
- **Wording test** (project files companion-story-partings/ab, 200 replies on two models): told what anyone in a
  scene is told ("You were here first. The user has come in…"), a companion who had just arrived with the user
  greeted them as a new arrival in 22 of 40 replies, and in none told they came together; the narrator wrote the
  companion's part in 6 of 20 before and 0 of 20 after.

## Another reply and Edit

Under the story's newest reply, as under a chat's (`companion/story_again.py`, `LatestActions` in `Story.tsx`):

- **Another reply** tells the replies to the user's latest line again: the narrator's, then each companion's. It
  says **Try again** when a reply failed or never came, and then writes only what is missing.
- **Edit your line** changes the user's latest line; the replies are then written again from the new words.

A story has one course: it has no timelines, as a chat has. So both are offered only on the latest line, until
the story goes on (going somewhere else puts the story past it), and only one telling of the reply is ever in the
story. After Another reply, a **pager** in the same row ("2 of 3", as on a chat reply) goes through every telling so
far: the one paged to is back in the story as it was, with what it had done, in place of the one that was there,
and nothing is written. So a few can be tried and the favourite kept: the story goes on from the one showing when
the next line is sent, and the others go then, or when the line is edited. A telling that failed is not kept once
it is paged away from. After paging, a telling that fits between the header and the row stays at the end of
the page, so the pager is where it was; a longer one opens at its first line, just under the header
(`usePagedScroll`). (`story_messages.told_before` on the user's line holds the tellings that are not in the
story, each as `take_back` gave it, and the place of the one that is; `tell_again`, `choose`. A story from
1.5.1-1.5.3 holds there the one reply its Undo could bring back; it reads as the first of two.) What the old replies had done is taken back where rules did it: nobody in the scene learned
anything from them, someone first named in them is a stranger again and the sentences kept about anyone go
(`story_messages.met_before` on the narrator's reply holds how those people were before it), a yes to being asked
out is unsaid and their rules answer again, and what a companion said about themselves in them is off the record.
An edited line is read as a new line is by the companions there (memories, steps, secrets), counted once. How a
companion felt about the old words stays felt, a relationship step the old words settled stays settled, and a
memory they left stays until the new words correct it or the user removes it.

A telling is told how the earlier ones went, so it takes a different turn rather than the same one in other words
(Hit List #110, `companion/another_way.py`): the narrator gets a last bracket after the user's line with how each
earlier telling began (at most the newest three), and to keep the same facts and the same outcome of anything tried
(a yes to being asked out stays a yes); each companion gets their own earlier lines, quoted, before their turn. The
same is done in a chat: Another reply quotes the reply's earlier versions in this reply's notes, and another
version of a text they sent first quotes the earlier ones in its ask. No extra model call is made. Nothing of it is
sent for the first reply, for a message out of character, or once the story or the chat has gone on (A/B in
project files companion-reroll-turn-ab, 2026-12-06).

**Edit on a reply** changes the narrator's reply or a companion's own line in place, anywhere in the story, and
nothing is written again: every later reply reads the new wording. With a mouse, Edit shows under the reply while it
is hovered (and for the keyboard while it has focus); on a touch screen the reply is pressed and held for a sheet
with Copy and Edit, as a chat's messages are. The sentences kept about the people met follow the new wording, so
something cut from a reply is not remembered of them. A companion's reworded line is what they said: what it says
about themselves is noted again, and while it is part of the latest exchange, a secret it no longer gives away was
never let slip.

The wording was chosen by A/B on ten models (`/mnt/project-files/companion-story-cast-ab/report.md`):
without it the narrator wrote the companion's words in 50 of 85 replies, with it in 0 of 87.

## API

| Request | Does |
| --- | --- |
| `GET /api/story` | `{scene, messages, people, companions, to_find, ready, can_switch}` (`to_find` is how many the user could look for, see `GET /api/story/around`). `messages` each carry `chapter` (from 1) and `local_time` (when the line was written, on its city's clock, no offset); `chapters` are the chapters those lines are in with the `local_time` of each one's first line, and `next_chapter` is the one waiting for its first line (`{number, by, local_time}`, `by` 'asked' or 'time'), else null ([Chapters and times](#chapters-and-times)). `people` are those met, newest first, with `meetings`, `notes`, `doing` and `place` now, `here` (in the scene), `usual` (when and where they usually are, or null), and `chapter` (the chapter they were last met in, null when that was before the pages there are now). Each also has `matched` (they said yes to the user), `story_yes` (the yes was given in the story), `companion_id` and `ask` (`{label, line}` while they are in the scene and can be asked, else null). `companions` are every companion, the main one first, with `here` (in the scene) and `place` now (null when the story cannot go to them). `scene.plan` is the plan being played here and each companion's `plan` is theirs under way (`{outing_id, companion_id, name, what, until, place, storyline, people, long}`), else null. `scene.home` is the user's own home as somewhere to go (`{city_id, place_id, name, here}`, null when they have none) and `scene.place.home` is true while the story is there. `scene` has the city, place, `local_time` (city clock, no offset), `weather`, the city's `places`, `around` (who is there, named once met or well known; companions first), `usually` (the well-known people who come here and are not here now, `{name, usual}`), `companions` (those in the scene) and `with_you`, the companions the user is with (`{id, name, coming, working, host, home}`: `coming` is the rules' pick for a move, `working` someone at work here, who stays, `host` someone whose own home the story is at, who stays unless ticked, `home` their own home as somewhere to go, or null; [Coming along and parting ways](#coming-along-and-parting-ways)). `scene.stay` is where the user can still stay when the latest exchange took the story on (`{line, name, home}`: `line` is the id of the story's line that says where they arrived), else null. A companion in `companions` has `with_you` true while the user can part ways with them. A message's `role` is `user`, `narrator`, `scene`, `companion` (with `speaker` and `name`) or `cast`. A `cast` line with no `speaker` says how asking someone out went. One whose `speaker` is `~place` says where the lines took the user. `ready` is false without a model. |
| `GET /api/story/around` | Who is where in the story's city now ([Finding people](#finding-people)): `{places, find}`. `places` is `{names, others}` by place id, places with nobody left out. `find` is who the user could look for: `{key, name, first, role, doing, place, usual}`, `place` null while the story cannot go to them and `usual` (`{place, days, start, end}`, days from 0 for Monday) null for a companion's own person. |
| `GET /api/story/visits` | `{visits}`: the main companion's finished visits with something said to them, oldest first (the latest 60), each `{id, at, place, from, until, chapter}` for a line in their chat. `at` places it in the history, `from` and `until` are when it began and when the last thing was said, `chapter` is the chapter it can be read in or null. Empty while Story scenes count is off. |
| `PUT /api/story/scene` `{city_id, place_id?, coming?}` | Moves there; a city alone means its opening place. `place_id` `~you` is the user's own home, in the city they live in. `coming` is the companion ids who come along, when the user chose; left out, rules pick ([Coming along and parting ways](#coming-along-and-parting-ways)). 404 for an unknown city or place. |
| `POST /api/story/stay` | Takes back where the latest exchange took the story: the user stays where they were (`scene.stay`), returning what `GET /api/story` does. 409 when nothing did, or once the story has gone on. |
| `POST /api/story/part` `{companion_id}` | Parts ways with a companion the user is with and stays put, returning what `GET /api/story` does. 409 when they are not here with the user. |
| `POST /api/story/messages` `{text, client_id}` | Saves the user's line once per `client_id` and returns `{message, reply, replies}`: `reply` is the narrator's, `replies` all of them in order, a companion's own lines after it. A failed reply is saved with `status: failed` and its `error`. Sending the same `client_id` again returns the saved replies and writes only what is missing. 409 `no_connection` without a model; the line stays saved. |
| `POST /api/story/find` `{key}` | Moves the story to where someone the user has met or could look for is now, or a companion (`companion:<id>`); a companion the user parted ways with is in the scene again. 404 if not met, 409 if they are nowhere the story can go. |
| `POST /api/story/plan` `{outing_id}` | Plays a plan under way as a scene: moves the story to where the plan is ([Playing a plan](#playing-a-plan)). 404 for an unknown outing, 409 when it is not under way or is somewhere the story cannot go. |
| `POST /api/story/plan/home` | Ends the plan being played here and heads home ([Playing a plan](#playing-a-plan)), returning what `GET /api/story` does. 409 when no plan is under way in the scene. |
| `POST /api/story/begin` `{client_id}` | Starts the scene with a companion who is here, with no line from the user: saves a hidden user line ("I turn to Mira.") once per `client_id` and returns what `POST /api/story/messages` does. It turns to the companion whose plan is played here, else the first companion in the scene. 409 with no companion here. `POST /api/story/plan/begin` is the same call under its old name. |
| `POST /api/story/retry` | Writes again what failed in the replies to the latest user line; with nothing failed, tells them all again in their place ([Another reply and Edit](#another-reply-and-edit)). 409 once the story has gone on. |
| `POST /api/story/retry/version` `{version}` | The pager on Another reply: the telling at `version` (from 0) is back in the story in place of the one that was there, returning what `GET /api/story` does. Nothing is written; the one already showing changes nothing. 409 for a telling that is not kept, or once the story has gone on. The user's latest line carries `versions` (how many tellings) and `version` (the one in the story). |
| `PUT /api/story/messages/{id}` `{text}` | Edit. On the user's latest line: says it differently and answers it anew, returning what `POST /api/story/messages` does; 409 for an earlier line, or once the story has gone on. On the narrator's reply or a companion's line, anywhere in the story: the new wording in place, returning `{message}`. 409 for any other line, 404 for one that is gone. |
| `POST /api/story/chapter` | Starts a new chapter: the next line begins it. Nothing is cleared. 409 with nothing in the story yet. Returns what `GET /api/story` does. |
| `DELETE /api/story/chapter` | Takes back a chapter the user started, while nothing has been said in it. |
| `DELETE /api/story` | Clears the pages: the lines and the chapters go. The people met, whoever said yes and the scene stay. |
| `POST /api/story/forget` `{keys}` | Starts over with these people met ([Starting over with someone](#starting-over-with-someone)): they are strangers again. A key not met changes nothing; 409 for someone who is a companion now. Returns what `GET /api/story` does, with them under `forgotten` (`[{key, name}]`) while it can be taken back. |
| `DELETE /api/story/forget` | Takes that back while the story has not gone on. Later it changes nothing. |

Start over and Delete character keep the story (it is in `start_over.WORKSPACE`).

## Chapters and times

The Story is one story that goes on as long as the world does. Nothing has to be finished or cleared to go on with
it, and the page says so in two ways (`companion/story_chapters.py`). Both are for the page and the export only: no
model reads a chapter or a line's time, and the narrator reads the story across chapters as before.

- **The time on a line:** the user's own lines and the app's lines ("Mira is here. · 8:06 PM") show the hour they
  were written, on the city's own clock, the same clock the scene's time is on (the companion's own clock in their
  city). It is read from the line's `created_at`, so nothing new is stored. A line written on a later day than its
  chapter began (played past midnight) says the day too ("Fri 12:10 AM"). A reply comes moments after its line, so
  it shows no time of its own on the reading page; pointing at it says when (Iris).
- **Chapters:** rules decide them from the lines' own times. A line that comes two hours or more after the one before
  it starts a new chapter (`GAP`, the stretch a visit with a companion ends at). A reply never starts one, so a reply
  told again the next day stays with its line. Each chapter has a heading above its first line: "Chapter 2" and
  "Tuesday, October 6 · 7:50 AM". A story with one chapter shows no heading: "Chapter 1" appears once there is a
  second, written or waiting. A story written before chapters existed is read the same way, so it has them too.
- **Coming back:** when the story is opened two hours or more after its last line, the next chapter's heading is
  already at the end, with "The same story goes on. Everything before it still happened." The next line
  begins it.
- **Start a new chapter:** the link under the box starts one now (`story_chapters`: the next line after `after_seq`
  begins it). Nothing is cleared. Until something is said in it, Undo takes it back. Asked for and then left a
  while, it is still one chapter.
- **Clear the pages…:** the one thing that removes anything, and only the writing: the lines and the chapters. The
  people met still know the user, whoever said yes still has, time with companions still counts and the scene stays
  where it is. They are the world's, not the page's. The dialog says so and offers the export first. Folded inside
  it, and where a chapter ends, the user can choose to start over with some of the people met
  ([Starting over with someone](#starting-over-with-someone)); nobody is picked for them.
- **Exports:** the story's HTML and Markdown are in chapters ("Chapter 2 · Tuesday, October 6, 2026") with each
  line's time on its city's clock ("Times are each city's own.").

## People you've met

Someone present in the scene is met once their name comes up, either because the narrator voices them
giving it or because the user uses it (`companion/story_people.py`, table `story_people`). Each local day
they come up counts as one meeting, and an evening that runs past midnight is still the one it began as
(up to six hours between mentions; evenings counted twice before 1.7.1 are put right at start). Up to eight sentences of narration that name them are kept as
notes. The next time they are in the scene, the narrator is told the user has met them, how often and
when, along with the latest notes, so they remember the user however far back the story has been
trimmed. The screen then shows their given name ("Dana, the barista").

While a companion is in the scene, the narrator only sets the place around the two of them, so someone it
merely names ("At the far end, Dana nurses a drink") is a bystander and has met nobody. There a person is
met once the user uses their name, or a sentence of the narration that names them has speech in it
(`story_people.voiced`). Whoever the user does meet with a companion in the scene has met that companion
too: Who knows who links them ("met at Club Charles"), read from when the first and the latest meeting
were and when the companion was there (`story_people.along`, `story_visits`), with nothing more kept. It
needs "Story scenes count" on, since that is what keeps a companion's time in the scene.

The list is the user's alone. It is not the companion's `townsfolk_encounters`, and a townsperson keeps no
memories of their own. Under "People you've met" each person shows how often the user has met them and
what their rules have them doing now. "Go to …" moves the story to where they are (refused while they
are at home, at work elsewhere or on their street). "Start talking to …" makes them a companion with a chat of their own
(`companion/cast.py`). `cast.townsperson` accepts anyone met in the story, in any city, and their
profile says "Has met the user in person …".

Other features that put the user with someone (a date, say) record the meeting with
`story_people.meet(connection, sheet, city_id, now, local_day, notes)`.

Clearing the story's pages keeps the people met: they are part of the world, and they still know the user
([Chapters and times](#chapters-and-times)). Companions are not in this list's table: they are listed above it from
their own days.

### Finding people

The user can go anywhere at once, so going everywhere to see whether anyone is there would only be a chore
(tester, 2026-12-22). `companion/story_around.py` says who is where before the user goes, by the same rules
that decide who is in the scene, reading the whole city in one pass. Nothing is asked of a model.

- **The place picker** says who is at each place: "The Blossom Glade (garden) · Kindred and 3 others". The
  companions, people the user has met, the city's well-known people and the companions' own people are named;
  anyone else is counted, since who they are is found out by going. One name at most goes with a count, so a phone
  does not cut it off.
- **"People you could meet"**, under People you know, lists the well-known people and the companions' own people the user
  has not met, those out somewhere first, with "Go to …". Someone who is not out shows when they usually are:
  "Usually at the Scarred Wall Mon and Wed, 9:00 PM–11:30 PM" (`townsfolk.usual`). So does anyone met.
- **At a place** whose well-known person is not there, the open bar says when they usually are.

### A companion's people

The people in a companion's circle who live in the city and are grown are in the Story by their own day
(`companion/story_family.py`): while the agenda the life sim keeps for them has them out at a place the city
has, they are in the scene there. At work, at home or asleep they are nowhere the story can go. The narrator
is told who they are to the companion, their age, kind and job, the note on their page (or how others see them),
and whether they know the user already. They are met and kept as anyone else is, under their person key, and the
user cannot ask them out here. A companion in the scene reads them as theirs ("Lestara, your mother"). The pair's own
grown children are left out while the adult side is on, as in a group chat.

**Talking to them privately.** Someone from a companion's circle whom the user has met here can become a companion
of their own ("Start talking to Lestara", or "Read their profile first";
`companion/family_companion.py`), through the same draft and switch as a townsperson. They start one step closer to
the user than the meetings alone would make them. Who they are, their age, kind, job and hours are what their page in the circle
says, with the note on it as their personality; only what the page leaves out is drawn. The two of them start as close
as they are in the circle, and know what they are to each other. The companion they come from keeps them in their
circle and keeps their own chat. In the Story and among group guests they are one person from then on, the companion.

**Written in by name.** When the user's own lines name one of these people, or a well-known one, who is not there,
and the narrator then has that person do or say something, they are there: they have met the user, and they stay in
the scene while one of the narrator's last three replies has them do something, until they leave, the story goes
somewhere else or two hours pass. Being talked about is not being there, a name only the narrator brought up counts
for nothing, and a first name shared with someone else the user knows brings nobody. Telling the reply again takes the
meeting back. Pages written before 1.6.4 are read for such meetings once (`story_scene.looked_back`).

### Starting over with someone

Everyone met stays unless the user says otherwise (`companion/story_forget.py`). Nothing asks: the choice is one
quiet link in the two places a story is put down. Under the heading of a chapter waiting for its first line (one the
user started, or one that is there when the story is picked up later) the link is "Start over with someone…". In the
Clear the pages dialog it is folded under "Also start over with some people…", and the button then says how many.
Both show the same checklist with nobody picked: the people last met in the chapter that just ended first ("Met in
chapter 2", each person's `chapter` in `GET /api/story`), then everyone met earlier. A companion is never in it.

Starting over with someone makes the two of them strangers again. Their `story_people` row goes (their name, the
meetings and the sentences kept), and with it a yes they gave in the story (`story_yes`; a match from the dating app
is the app's own and stays). The next time they are in a scene the narrator is told nothing of the user and the
screen shows no name. They still live in town with the same day and the same life, and what a companion remembers
of time spent around them is the companion's and stays. Meeting them again is a first meeting.

It can be taken back until the story goes on. What went is kept whole in `story_forgotten` with the story's latest
line at that moment (`after_id`, a line that is not a reply, or '' with no pages), and a notice under the story says
who and offers Undo ("You're strangers again with Dana and Tom.") for as long as that line is still the latest. A
reply told again in that time does not bring them back (`still_met`). Once a line is said or the story moves, the
choice stands, and the next choice lets the old rows go. Clearing the pages and starting over with people in one go
clears first, so that Undo still brings the people back afterward (the pages are gone for good either way).

## Scenes count

Time the user spends with a companion in the Story is part of their life together (`companion/story_visits.py`,
table `story_visits`). A visit is one stretch of the story with a companion in the scene. It opens with the
user's first line while they are there. It ends when the user goes somewhere else or clears the pages, when the
companion's day takes them away, or when nothing has been said for two hours. Everything here is rules, with no
model call:

- **Closeness:** a day the user talked with them in person counts as a day talked, the same as a day of texting
  (`closeness.talk_days`). A day with both still counts once.
- **A shared moment:** a visit with a real exchange (two of the user's lines to them and one of their own) leaves
  one memory, "In person at Club Charles: Mira and you spent time together at Club Charles." There is at most one
  a day for each companion, and one for each place: time at the same place again is the same moment. Its card on
  Memories says "In Story" and the date (`in_story` on `GET /api/memories`). It also shows in the scrapbook and in
  "Our history", and counts toward closeness as any shared moment does.
- **Relationship steps:** what the user says to them is read by the step rules chat uses
  (`steps.said_in_person`). The user can bring a step up ("I think we should be exclusive") or answer one the
  companion brought up. The words in quotation marks are the speech. With no chat turn to go by, an answer counts
  only when it names the step, or is a plain yes or no right after the companion's own line named it. The
  companion's line in the scene is written knowing the answer. Starting a family and separating stay with chat.
- **What the user tells them:** facts said to a companion face to face become their memories, by the rules a chat
  message goes through (`companion/story_said.py`), read from the words said out loud (in quotation marks when the
  line has any, so "I take off my jacket" is not a fact). Every companion the line is said to hears it. This follows
  automatic memory; a sensitive fact is kept only while sensitive memory is on. The card on Memories says "Said in
  Story:" with the words said, or the whole line when nothing is quoted (`story_line` on `GET /api/memories`, table `story_memories`).
  What the rules miss, the background model reads a couple of minutes later, as it does with texts: the same prompt and
  the same checks, and only while model memory is on (`companion/memory/story_suggest.py`, table `story_reads`). It is
  sent the words said, never what is done, and a line said differently is read as it now stands. A scene has no message
  to offer a suggestion from, so what a text would only suggest is not kept.
- **How they feel:** the user's words move the mood and rough patches of the companion the line is meant for, as a
  text does: words that sting, an apology, kindness, a gesture (read from the whole line, "I hand Mira the
  flowers"), with a grin or a nudge making it teasing. A promise said in person stays with chat. Their own line can
  make up ("We're good"). Their line in the scene is written knowing their mood and any rough patch with the user
  (`story_said.feeling_lines`; A/B in project files companion-story-stick/ab: shown 20/117 before, 97/117 after).
- **Their chat afterward:** once the visit is over, for a day and a half, the 'where' section of their 1:1 chat
  says when and where they were together, who came to whom, and the last eight lines the two of them said
  (`story_visits.context_lines`). Every visit of that day and a half is told, oldest first: the latest whole and
  up to two before it by their last four lines, so a short second scene does not put the first out of mind. A
  line over 300 characters is told by what was said out loud in it, so a paragraph of what someone did no longer
  cuts off the words that mattered (`story_visits.clipped`). After that it is the memory and recall (below). While the visit is still going on the chat is face
  to face instead ([Between the Story and the chat](#between-the-story-and-the-chat)).
- **Recall, however long ago:** what was said in a scene is found again when the talk touches on it, as an old chat
  message is, by its words and by meaning (`companion/story_recall.py`; [memory.md](memory.md#recall-finding-the-right-older-memories)).
  One line of the user's and the companion's own answer to it is one passage: "In person at Club Charles (when), what
  was really said: The user: … You: …". It is told in their chat and in later scenes, where the visits of the last day
  and a half that were over before they came in are also in their notes (`story_visits.scene_lines`). A line out of the
  story, or said privately to someone else, is not theirs to remember, and leaving out the memory that came from a line
  leaves the line out too. Asked about an evening five days back, they had it right in every reply of the wording test (in none before).
- **Someone met in the Story who becomes a companion** brings the real scenes with them: the user's lines while they
  were there and what the narrator told of them, for those the reply had them in (`met` on `story_messages`, found by
  name for replies older than 1.7.2). Until the chat is ten messages old the last three are told whatever is said, so
  "remember me?" is answered; after that they come back by recall. "Start over with" someone starts this over too.
- **Keeping a line:** a reply in the Story has "Keep as a shared moment" beside Edit (on a touch screen, in the
  sheet a press and hold opens), as a chat message has. It is kept with the companions who were there for it,
  whoever is open in Chat: `there` on each reply (`story_visits.there`) is whoever was in the scene for the user's
  line it answers, and only the one it was for when that line was private. A small window in the Story
  (`KeepMoment.tsx`) has the words, for the user to put their own way, and says whose moment it is: with several
  companions there, a companion's own line has that one ticked and the narrator's has everyone, and the user can
  change it. Each one ticked gets the memory, on the day it was written, and a line under the story says who will
  remember it, with Undo. With no companion there, there is nobody to
  share it with and no button. Nothing is stored until the user presses Keep, and the memory has no source message: a
  Story line is not a chat message.
- **A line in their chat:** a finished visit with something said to them shows as one of the app's own lines in
  their 1:1 chat, at the point it happened: "In Story at Club Charles · 2:06 to 2:31 PM · Read it"
  (`story_visits.chat_lines`, `GET /api/story/visits`). The times are on the clock the chat's own stamps are on
  (the PC's, `clockRange` in `src/when.ts`), with the date first once it is not today ("Nov 16, 2:06 to 2:31 PM"):
  the line sits between those stamps, so it reads on their clock, while "their time" stays in the header and the
  city's clock in the Story. So the chat shows what their next text may refer to. "Read it" opens the Story at the chapter
  the visit is in ([Chapters and times](#chapters-and-times)); it is left out once those pages are cleared or are
  further back than the Story shows. The line is in every chat style, as the look-change lines are. It is shown, not
  stored: no model reads it, and it is in no export.

A line to someone else in the scene, or one out of the story (OOC: or ((...))), counts for nothing. Clearing the
pages clears the lines but not the time spent: visits are settled before the lines go. Nor does it make anyone forget:
what each companion and each person met could recall is copied to `story_passages` first (`story_recall.keep`). Pages
cleared before 1.7.2 are gone.

Settings > Realism > "Story scenes count" (`life_settings.story_counts`, on by default) turns all of it off. The
story is then apart from the companion's life, as it was before 1.5.

## Between the Story and the chat

The Story and a companion's 1:1 chat point at each other, so neither is a dead end (Iris's 1.5.1 handoff spec).
The links are rules; the one thing a model is told is that the two are together while a visit goes on.

- **Their chat while you are with them:** while a visit with them is going on ([Scenes count](#scenes-count)),
  their 1:1 chat is face to face, as it is on an outing. Its where strip says "With you at Club Charles, in Story"
  with "Back to the story", the header and the chat list say "Together at Club Charles" with the book where an
  outing has the pin (`status.where`, kind `story`; on a phone just "Club Charles" beside the icon and no time, as for
  an outing), and the box to write in says "Talk to Mira". Their reply is told "Right now you are with
  the user at Club Charles, in person. They came by while you were at work there. Talk as if you are there
  together, face to face, not texting…" with the latest eight lines said in the scene (`story_visits.now_text`), after any earlier visit of the day, in
  place of "You are apart again now, texting". A/B on ten models, 300 replies
  (`/mnt/project-files/companion-story-together/ab/report.md`): told they were apart, the reply treated the two as
  together in 33 of 100 and spoke from somewhere else in 42; told this, 99 and 0. By rules, as on an outing (`together.in_person`): the reply is read
  at once and never held for their shift, their texting habits stop, they do not text or call first (nor write to a group), nobody else knocks, and a picture is of the
  scene. One test decides all of it and the strip (`story_visits.going`): the user has said something in the scene
  while they were there, they are still in it, and the last line is under two hours old. Two things start sooner, as soon
  as they are in the scene: they text nobody first (`story_visits.beside`), and a reply to an earlier text that was
  still held (they were at work, out or asleep) shows as sent the minute before (`story_visits.texts_first`), so that
  it never lands while the two are side by side.
- **How that ends:** the user goes somewhere else in the Story, the companion's day takes them away, nothing is
  said for two hours, or the user says goodbye in the chat ("I should head home"), which ends it as it ends an
  outing (`together.story_goodbye`). The story itself stays where it is. From then on their chat is told what the
  next section says ("Their chat afterward"). An outing, a call or a visit in chat keeps its own strip, and a plan
  played in the Story is an outing already (`story` on `GET /api/life/where`, `story.for_chat`).
- **From the Story to their chat:** a companion who is not in the scene has "Message Mira" beside "Go to Mira" on
  their card in People you know (the era's own word: "Write to Gwen"). One who is here has neither. When they
  leave, the story's line reads "Mira has gone. · 4:39 PM · Message Mira", the time before the link.
- **From their chat to the Story:** the chat's "…" menu has "Meet Mira in Story" while their day has them somewhere
  the story can go and no visit or plan is on. It moves the story there, as "Go to Mira" does, and only opens the
  Story when it is there already. While a plan is under way somewhere the story can go, the outing's strip ends
  "· play it out in Story" ([Playing a plan](#playing-a-plan)), or "· Back to the story" once it is being played.
  There is no tab or header button: the app does not push the user into the Story.
- **What they know of their chat:** a companion's own notes for a scene carry the latest of their 1:1 chat with the
  user: at most eight lines from the last 24 hours, each cut at 300 characters, under "Earlier today, around 18:10,
  you and the user were texting. It really happened, and you remember it. The latest of it:"
  (`companion/story_chat.py`; rules only). Lines the user took out of memory, redacted or wrote out of character
  are left out, and the narrator and anyone else in the scene never read them. With such a note, "you did not know
  they were coming" is no longer said: the texts say whether they did. Before 1.6.2 a companion read nothing of the
  chat in a scene, and a dinner for two promised by text an hour before was news to them at their own door.
  Wording test on Haiku and Sonnet 5.5 (2026-12-14, `/mnt/project-files/companion-dove-feedback-v162/ab/report.md`):
  surprised to see the user 12 of 20 before and 0 of 20 after, knew what was texted 2 and 18; after a falling-out
  talked through by text, 10 and 16. A further sentence ("What the two of you settled there still holds.") bought
  nothing and was dropped.
- **Already here:** when a companion is in the scene and nothing has been said, the Story opens with one button,
  Start the scene, as a plan does (`POST /api/story/begin`). It never offers "Find Mira" for someone who is here.

`story` on `GET /api/life/where` is `{with, meet, plan}`: `with` is `{place}` while a visit with them is open;
`meet` is `{place, here}` when the story can go to them and nothing is on (`here` when it is there already);
`plan` is the outing's id while a plan of theirs under way can be played.

## Playing a plan

A plan with a companion that is under way can be played in the Story, at its place, with the people it is with
(`companion/story_plans.py`). A plan is an outing (`companion/life/outings.py`): a date or anything else the two
settled in chat, drinks with their friends, a big day, or the plan a storyline the user is part of booked. Rules
decide all of it and nothing new is stored.

- **Where they are:** while a plan is under way the companion is where the plan is, not where the rest of their day
  would have them (the second place once they moved on, or where their chat took them). At their place, the
  user's, their family's or on the move, the story cannot go there and the plan stays in the chat.
- **Getting there:** Today's "Out together" card says "Talk face to face or play it out in Story" while the plan is
  under way somewhere the story can go (`story` on `GET /api/life/outings`). The Story's first open and its
  people list offer it too. The app never moves the story by itself, and the chat stays face to face as before.
- **On screen:** the story's line reads "Mira is here with you, for dinner." The scene says "Here with Mira for
  dinner, until 9:00 PM." (and "Part of a storyline." when a storyline booked it). Until something is said, one
  button, Start the scene, has the narrator open it and the companion speak. It adds no line of the user's: the models
  read "I turn to Mira." said for them (`story_messages.hidden`), which the screen, exports and their chat never show.
  From anywhere else the Story's first open says "Go to Lupa", which only goes there.
- **Who is there:** the people the plan is with are in the scene ("Mira and their mom Ana are here."), voiced by the narrator, who is
  told who they are to the companion, whether they have met the user and how they are with them
  (`people_impressions`).
- **What is told:** the narrator's scene says the two came together on a plan and did not meet by chance. The
  companion's own notes say what the plan is, until when, that they came together, who else is there, what is on the
  menu and how long they have been at it, in place of who came to whom.
- **What it leaves:** the plan's own memory, bill and storyline beat, as when it is played in chat. The time counts
  as a day talked, and their chat is told what was said (`story_visits.outing_id`), but the visit leaves no shared
  moment of its own. While the plan is still going on their chat is not told they are apart.
- **Ending it:** while a plan is played, the scene has one more button beside Map: **Head home** ("Call it a night"
  for a wedding or a long big day, `scene.plan.long`), the chat's own words for it (`POST /api/story/plan/home`).
  It ends the plan as the chat's button does (`outings.head_home`), parts ways with them and takes the story to
  the user's home; with no home in this city, or already there, the story stays where it is. Parting any other way
  ends the plan too: Part ways on their card, going somewhere without them, or leaving them in the user's own
  words. Taking them along somewhere else keeps the plan going.

The wording was chosen by A/B on ten models (`/mnt/project-files/companion-story-plans/ab/report.md`): without it
the companion acted as if they had not expected the user in 52 of 85 replies, with it in 4 of 88, and a friend
along spoke in 1 of 28 of the narrator's replies against 24 of 29.

### Asking a companion to join you

Out somewhere in the Story, the user can ask a companion to come to them there, in their chat
(`companion/life/joining.py`, rules only): "come join me here", "meet me here when you finish work". Where the user is
is where the Story is while its last line is under 3 hours old, or the place they name ("I'm at Lupa, come join
me"). It books a meet-up at that place, a plan like any other: from now, from the end of their shift or at the time
said, and with the reason in the reply when they can't. What the companion says counts too ("ok, I'm here in 15",
`companion/life/coming_over.py`), also when they leave work for it. "Come over" is still the user's home.

The Story's time runs ahead of the clock, so someone at most 45 minutes away walks in on the user's next line there:
"Mira joins you." The narrator and the companion are told the user was here first and asked them to come.
"Invite Mira here" on the map (the place the story is at) and on their card in People you know puts the invitation in
their composer, worded for after their shift while they work; it is "Invite Mira over" with the story at home.

### Writing a companion in

The user can also just write that a companion comes, with nothing agreed in the chat (`companion/story_arrivals.py`,
rules only): "Mira shows up", "in walks Mira", "I hug Mira", "I text Mira. They come over". Mira is in the scene from
that line on, whatever their own day says: "Mira joins you." They speak for themself, remember it, and stay as someone
who came along does. Someone the user's last 8 lines have named and the narrator then brings in is in the scene from
the user's next line. Being thought of, waited for, phoned, planned with, or somewhere else is not being there, and
nobody comes who is away on a trip or lives in another city. Change the line, and whoever only the old words brought in
was never there.

## Asking someone out

Someone in the scene can be pursued (`companion/story_pursuit.py`). When the user's line asks them out, their own
rules answer, the same ones the dating app reads (`companion/world/dating.py`). No model decides it.

- **What counts as asking:** a plain phrase in the user's line ("I ask Dana out", "would you go out with me",
  "can I have your number", "may I call on you"), aimed at the person it names, or at the only person there. A
  message out of the story (OOC) asks nobody. While someone the user has met is in the scene, their card in the
  people list has **Ask Dana out** ("Ask to call on Dana" in older eras), which says the line for the user.
- **How they answer:** never anyone under 18 on either side, and never a pack's character marked as having no
  love life. Someone seeing someone or married says so. Someone not drawn to the user's gender, or for whom the
  age gap is too wide, turns it down. Anyone else says yes by the dating app's chance (`dating.likes`: pickier
  people less often), plus `WARMTH` (0.2) for every day the user has met them after the first. So a stranger
  asked cold says yes about as often as a like on the app is returned, and someone the user keeps coming back to
  comes round within a few visits. The roll is fixed per person, so asking twice on one day changes nothing.
  The user is read from their dating profile when they have one, else from who they are in this world (the
  Persona page); what is not known is not held against them, and no profile has to be filled in first.
  Settings > Data > 100% Matchlight matches makes everyone who could say yes do so.
- **The narrator** is told the answer in one bracketed line after the user's line and plays it out (`NOTES`). It
  was tested on ten models (`/mnt/project-files/companion-story-pursuit/ab/report.md`): told nothing, the
  narrator's answer matched the person's rules in 24 of 85 replies; with the line, in 85 of 89, and it never went
  the other way.
- **In the story:** once the narrator has told it, a line says how it went ("Dana said yes.", "Dana didn't say yes
  this time.", "Dana said no."). From then on the narrator knows who has said yes.
- **A yes is a match**, kept where the dating app keeps its own (`dating_swipes` with `source` 'story'), so it
  uses the same path: the people list shows "said yes" with **Start talking to Dana** and "Read their profile
  first" (`#match/<key>`), and Matchlight lists them under Your matches as "Met in your story", with Meet in your
  story and Unmatch. They become a companion as a match does (`companion/cast.py`): a romance, in the town they
  were met in, starting as close as the times the user has met them, with a profile that says they met in person.
  The companion already there stays, and stays the main companion.
- Someone who said yes stays a match when the story's pages are cleared, and when the dating profile is deleted:
  they were never the page's or the app's.

## When you try something

Not everything the user tries works (`companion/story_attempts.py`, Hit List #111). When the user's line tries
something that might not work, rules roll how it goes, and the narrator only plays it out, as it does an ask.

- **What counts as a try:** said plainly, only things that are a try in themselves ("I pick the lock", "I haggle
  with the stallholder", "I sneak past the guard", "I bet ten dollars on the grey horse"); with "I try to",
  "attempt", "trying to" or "see if I can", anything but the user's own thoughts and feelings ("I try to relax" is
  not a try). Everyday doings said plainly are not ("I climb the stairs", "I order a coffee"), and words in quotes
  are talk, not the try. A try is the user's own: "…, and try to" or "…, trying to" with no "I" of its own counts
  only when it carries on what the user was doing ("I stand up and try to…"), read back a clause at a time
  (`story_attempts.mine`). What someone else tries is not rolled ("she growls and tries to bite", "Minie starts
  wriggling and tries to escape"; before 1.6.2 a pet's wriggling was told "It didn't work."), and a sentence that
  names nobody is left to the narrator.
- **However the user writes themself:** not everyone writes "I pick the lock". How a user writes their own lines
  is read from their own typing, by rules (`companion/story_voice.py`), and a try is read the same way in each:
  - *Where the doing is.* A line that keeps what is done between asterisks ("\*she looks at the tins\* I only know
    he asked for the strongest.") has its tries read from there, and the rest is talk; otherwise the whole line is
    read, less what is in quotes. A stressed word ("I \*really\* try") is not something done, unless two of the
    user's last thirty lines keep their doing between asterisks: then even "\*she nods\*" is read so.
  - *Who the user is.* "I" always. Their Persona's name whenever it is the one trying ("Luna tries to climb the
    fence", "Luna picks the lock"). And "she", "he" or "they", by the gender on their Persona page, once the
    user's own lines are mostly written that way (at least two of the last thirty, and more than are written as
    "I"), when nobody else who could be meant has been named since the user last was: someone in the scene who
    goes by another pronoun cannot be the "she", anyone else can ("Luna takes Chacha in her arms and she tries to
    bite" is not rolled). With no gender on the Persona page, only the name is read.
  - The phrases that are a try in themselves are read with their "s" and "her" ("she picks the lock", "talks her
    way past the bouncer"). When it is unclear whose try it is, nothing is rolled and the narrator decides, as
    with the setting off: a roll left out is quiet, a wrong "It didn't work." is not. The phrases are in `world/data/story_attempts.json`, in five kinds (something physical,
  something sneaky, talking someone round, something that takes skill, a matter of luck), 98 to 145 each. Asking
  someone out is answered by their own rules (above), out-of-character lines try nothing, and talking a companion
  round is theirs to answer in their own line.
- **The odds:** Settings > Realism > Their days > **When you try something** (`life_settings.story_odds`): Off (the
  narrator decides, as before 1.6), Forgiving (70% it works, 20% half works), True to life (50/25, the default)
  and Hard (35/25); what is left does not work. Luck is 10 points less likely and sneaking 5. Each word that makes
  it harder ("locked", "heavy", "in one go", "without anyone noticing") takes 15 points off and each that makes it
  easier ("carefully", "slowly") adds 10, two of each at most; the Persona page naming the thing (a climber
  climbing) adds 20, and talking round someone the user has met adds 10 for each day after the first, 30 at most.
  Never under 5% or over 95%. Presets: real life and I pull the strings true to life, drama hard, an easy life
  forgiving.
- **The dice are the line's own** (its id and words): Another reply tells the same outcome another way (the reroll
  note from Hit List #110 keeps it), and an edited line is a new try.
- **The narrator** is told the outcome in one bracketed line after the user's line (`NOTES`): it works, with no
  twist that takes it back; it only half works, at the kind's cost (a little hurt, being noticed, only part of it);
  or it does not work, with what stops it and what happens next, no lucky rescue, and nothing said of how the user
  feels. Its own rules say a note settles it, and that it tells only what the user could see and hear, never
  someone's private thoughts. Tested on Claude Haiku, Sonnet and Opus 5.5
  (`/mnt/project-files/companion-story-attempts/ab/report.md`): told nothing, the reply left the try unresolved in
  18 of 48; with the note and the rules, the reply's outcome matched the roll in 124 of 144, and private thoughts
  fell from 12 to 4.
- **In the story:** when it did not quite work, a line says so after the reply ("It only half worked.", "It
  didn't work."). With Hidden values > odds on, every try has its line, with the chance ("It worked. The chance it
  would work was 60%.").

## Secrets and news in a scene

Everyone in the scene hears what is said there, by the group chat's rules (`companion/story_secrets.py`, with
`companion/secrets.py` and `companion/news.py`; see docs/group-chat.md, "Secrets"). Rules only. "Everyone in the
scene" is the companions there and the people a plan under way is with; townsfolk the narrator voices are in neither
ledger.

- **What they are told:** with someone else there, a companion's own notes say each secret they know, who there
  must not find out ("never say it or hint at it here"), and news they heard that someone there hasn't.
- **Their line is checked:** a line that gives away a secret someone there must not find out is written once more
  with a private reminder ("Write Mira's turn again so it neither says it nor hints at it."). If that still gives it
  away, it stays as a slip only at the soap opera drama setting, with the note "Mira let a secret slip. Everyone
  here knows it now."; below that, they think better of it, and their line says only that (one of three wordings,
  `HELD`). Iris approved both (project files companion-design/v150-story-secrets-review.md).
- **Who heard:** a finished line, the user's or a companion's, is witnessed as a group message is: everyone there
  learns a secret it gives away (via witness, slip or reveal) and hears news it tells (via `group`), from whoever
  said it. The holder row points at the story line, so the Secrets page says "in Story" and their chat says "told
  you in person". Only while Story scenes count; the check above runs either way. Out of character and the app's
  hidden line are not said in the scene; the narrator holds no secrets, so its lines are not read. Telling a reply
  again takes back what its lines let people learn.
- **A/B** (project files companion-story-secrets/ab, ten models): with no scene line, a sheet secret was told in
  front of the person it is kept from in 3 of 29 replies, 0 of 28 with it. The redraft worded "turn" gave nothing
  away in 56 replies; worded "message" (the group chat's), 1 away and 5 muddled.

## Private moments

What the user whispers, shows or passes to one person is for that person alone (`companion/story_private.py`).
Rules only, no model call. The narrator voices everyone in the room from the user's whole line, so before 1.5.1 a
regular across the room could answer a name the user had written down and shown only to the server.

- **What counts:** plain words in the user's line, read as written (`PRIVATE`): a whisper, something said under
  their breath, in someone's ear, quietly or in a low voice, a note slipped or passed, something shown "only to"
  someone or "so nobody else sees", taking someone aside. Anything else is said in the open, and so is a line that
  also says it is out loud (`OPEN`: "loud enough", "announce", a stage whisper). Out of character is never private.
- **Who it was for:** the person in the scene the line names, by name or by what the screen calls them ("the
  server", or another word for the same job: "waitress"), the one nearest the private words when it names several;
  with nobody named, the only other person there. Otherwise the moment is private but for nobody the rules can
  tell.
- **Who answers:** only the one it was for. The narrator is told so right after the user's line ("[Private: that
  was for Ahmad Wallace alone. Nobody else here saw or heard what it was. Only Ahmad Wallace answers it, quietly.
  Everyone else carries on as if nothing was said.]"). A companion it was not for takes no turn; one it was for
  is the only one who does, with "The user meant that for you alone. Nobody else here caught it. Keep your answer
  just as quiet." in their own notes. When the rules can't tell who it was for, companions answer as for any line.
- **It stays marked:** for as long as the story stays at the place, the line carries "[Private: only the server saw
  or heard this.]" in what the narrator and the one it was for read, and a companion's answer to one that was theirs
  carries "[Private: only the user heard this.]".
- **A companion it was not for never reads the words** (1.5.2). In their scene so far the line is "[The user says or
  shows something to Mira, for Mira alone. You did not see or hear what it was.]" and Mira's answer is "[Mira
  answers the user too quietly for you to hear.]". The line keeps who it was for, so this holds after the story
  moves somewhere else. With only the tag, a companion asked about it directly gave the words away in 11 of 68
  replies across 12 models; with the words gone, in none (A/B 2026-11-27). A line the rules can't place stays as it
  was, tagged, since the one it was for may be that companion.
- **Who heard:** in the secrets and news ledgers a private line is heard only by the one it was for, and a
  companion's answer to one only by the user. Townsfolk are in neither ledger, so what is whispered to one goes no
  further. A line it was not for is not said to a companion either: no relationship step, nothing remembered from
  it (`story_cast.speakers`, read by `companion/story_visits.py`).
- **Their chat afterwards:** a companion's own chat is told how the time together went in the words that were said
  ("Scenes count"). A line that was for someone else alone is left out of that, during the visit and after it:
  the line keeps who it was for (`story_messages.private_for`, set when it is saved or reworded) and
  `story_visits.lines_of` reads past it. Before 1.5.2 a bet whispered to a stagehand came back in the companion's
  texts that night. A line the rules can't place is theirs only when they answered it.
- **The narrator's own wording** has one standing line for what the phrases miss: "People know only what they
  could see or hear from where they are. ..." Someone who reworded the narrator keeps their wording; everything
  above is code and works either way.
- Not done: nobody overhears a whisper at any drama setting, and the narrator still reads the private words
  (marked), so what it writes about the answer is read by everyone.
- **A/B (2026-11-26, ten models, two runs each, a blind judge):** over four private scenes (the notepad, a whisper,
  a slipped note, a question asked later) someone it was not for showed they knew it in 15 of 79 replies before
  and 0 of 80 with the note, the tag and the standing line; the standing line alone gave 1 of 80. The one it was
  for answered in 59 of 60, and a line said out loud was still reacted to by the room (17 of 18 against 18 of 20).
  A tighter note ("... quietly, without saying it out loud") was no better and was dropped.
