# Changelog

## Unreleased

- **Comment on posts:** "Talk about this" under a post looked like it would let you comment, but it sent a chat
  message. Posts now have a Comment button: your comment goes under the post, and whoever posted answers you there,
  your companion on their own posts and a friend on theirs, once they would have seen it (sooner or later by
  Settings > Realism > "How quickly they read your texts", and after work or sleep). You can keep the thread going.
  "Message them instead" next to Comment still takes the post to chat.
- **Books, shows and songs from their own world:** a companion in a made-up world used to read, watch and hum the
  same generic made-up titles whether they lived in Camelot, Oz or a fan-made world of your own. Now the titles come
  from their world: a city can list its own books, shows and songs (`media` in the city file, see Making a city),
  and one without a list gets titles built from its own places, people, festivals, food and lore ("A History of the
  Emerald City", "Last Round at the Blue Cloth"), mixed with the shared ones. What they are on today changes over.
- **Post something of your own:** the top of the Posts page has a box to share something with everyone. All your
  companions see it, and so do their friends, so it is how you get to know friends of friends. They like and
  comment on it in their own time: the closer you are to a companion, the likelier they and their circle join
  in. The You filter shows only your posts.
- **Companions who know each other join in on the Feed:** other companions a companion knows (from how
  they know each other, a group chat, or running into each other in town) now like and comment on their posts,
  more often the closer they are. A reserved one, like a Vulcan, likes now and then and says little; a warm one
  joins in more.
- **Built-in voice on Windows 11:** the built-in voice could fail with "The requested API version is not available"
  when Windows loaded its own older copy of onnxruntime instead of the voice's. The voice now puts its own copy
  back beside its program before each note and runs from its own folder, and if it still happens, Settings >
  Models > Voice notes explains it and offers Repair the built-in voice, which downloads only the program again.
- **Take a companion to another world:** the Character page can save a companion to a file with everything that
  happened between you: chats, memories, Closeness, kids, home, look and voice. Open it under Bring your
  characters in another world and they arrive there with all of it, moving to that world's city if it is another
  one. Opening an updated city file for one of your own cities now updates it in place, so a world in it keeps
  its companions.
- **Memories stay in the right chat:** a memory found in one companion's chat could be saved to whichever
  companion was open when the app got round to it, for example after you switched chats or opened another one
  on your phone. Memories, things they say about themselves, and Remember this now always go to the companion
  whose chat it was, a reply keeps being written when you open another chat meanwhile, and a message sent from
  a window still showing a chat goes to that chat.
- **Edit a reply you stopped:** a reply you stopped (or one the model cut short) now has Edit. Finish it or keep
  it as it is, and the conversation goes on from it.
- **Add image APIs from your phone:** on a paired phone, Settings > Images can now add OpenRouter, Google, the
  OpenAI API or NanoGPT with a key typed on the phone, and turn backends on or off, reorder or remove them. A
  ComfyUI server, Codex, or an image API at an address of your own is still added on the PC, since those name
  addresses and programs on it, and the phone says so. Keys are only typed over Tailscale, never over the
  unencrypted home Wi-Fi option.

- **Phone access that tells you why it isn't loading:** Settings > Phone access now shows which phones are
  signed in to your Tailscale account and warns when there are none, or when Tailscale is switched off on
  them, the usual reason the pairing link opens and nothing loads. Under the QR code, "If nothing opens on
  the phone" walks through the fixes, including a backup address that works without Tailscale's name lookup.
- **Use on home Wi-Fi:** a new switch in Settings > Phone access lets a paired phone on the same network open
  the Companion without Tailscale. It is off by default and only meant for a network you trust, as the
  connection is not encrypted; notifications still need Tailscale.
- **Always know what the chat is doing:** a small line above the message box says when a reply is
  being got ready, waiting for the model or being written, or simply "Delivered" while your companion
  gets to it in their own time. A reply that times out or fails now shows straight away with Retry, even while your companion
  is busy, instead of staying hidden until they would have answered. While a reply waits for later you
  can keep writing.
- **Photos load like photos:** while a picture is being made, the chat holds its space with a blurry
  photo filling in, like one coming through on a slow connection, and the real picture fades in without
  moving anything, in chat and in Posts. A picture that fails or times out says why and has a Try again
  button.

- **Running from an external drive on a Mac:** macOS leaves a hidden `._` file beside every file copied
  to a drive formatted for Windows, and the app read those as cities. Matchlight, the city pickers and
  Today's local news then failed with "Something went wrong". Those files are skipped now.
- **Easier to report a problem:** when something goes wrong, the message gives the log file's full
  path, and on the PC an "Open the log folder" button shows it.
- **Posts opens again after Debug time:** keeping what happened in Debug time could leave the Posts tab
  (and Today) failing with "The request could not be completed". It opens now, a failed load says what
  went wrong with a Try again button, and the profile card has a Message button back to the chat.
- **Recall has its own profiles:** embedding models moved out of text model profiles into a Recall
  section of Settings > Models, beside Built-in recall. A recall profile is just a service and an
  embedding model, so recall can use a different service from the one that writes replies (for example
  Claude for chat and Ollama on this PC for embeddings). Existing embedding models move into recall
  profiles on their own, sharing the saved key, and recall keeps working as before.
- **Duplicate a model profile:** each profile in Settings > Models has a Duplicate button that copies
  its provider, model, settings and saved key into "… copy". Jobs stay with the original, and a new
  key on either one leaves the other's alone. Profile buttons also wrap on narrow windows now.

## v1.7.4 (2026-12-29)

- **Plans move from chat (#792):** `companion/life/moving_plans.py` moves a booked outing when the user names another day or
  time, by rules, before the reply is written. New columns `outings.moved_by` and `outings.moved_from`. A/B-tested.
- **Photos of the right companion (#791):** a reply's picture is drawn for the companion whose reply it is, and feed
  pictures, outing photos and postcards for the companion they were picked for, whoever's chat is open.
- **Story moments go to who was there (#790):** "Keep as a shared moment" opens in the Story, with the companions who were in
  the scene for that line, and Undo after it.
- **No texts from someone beside you (#789):** a reply still waiting when they come into the Story scene shows as sent before it,
  and nobody in the scene sends a first text or opens a group chat.
- **Matchlight per world (#788):** two worlds in the same city no longer share who is on the app.
- **Townsfolk kept between uses (#787):** `companion/world/remembered.py`. Matchlight's first look in Baltimore went from 8.8 s
  to 3.3 s, and a repeat look at who is at a place from about 105 ms to 5 to 9 ms.
- **Faster, repeatable tests (#786):** test worlds are copied from one the app built, and ids come from the test's name.

## v1.7.3 (2026-12-26)

- **Starting over keeps who a companion is (#782):** `companion/kept_life.py` moves their home, belongings, pets, wardrobe,
  pastimes, job, family and friends to the fresh timeline as they are, instead of rolling them again. Shared homes and
  children go with the history. New column `timelines.rolls_as` keeps the shifts and vacation days ahead.
- **Pastimes as typed (#782):** a pastime keeps the user's words, and follows the catalogue only when it says no more than
  the entry does.
- **One personality for a companion (#783, #784):** their profile in Around town, and other companions' chat notes on them,
  follow their Character page instead of what the town had drawn. A/B-tested.

## v1.7.2 (2026-12-25)

- **Companions remember Story scenes (#777):** `companion/story_recall.py` recalls what was said in a scene in the
  companion's chat and in later scenes, and someone met in Story who becomes a companion brings the real scenes.
  `companion/memory/story_suggest.py` reads the words said for facts, as texts are read. Clearing the pages copies them
  to `story_passages` first. New tables `story_passages` and `story_reads`, new column `story_messages.met`. A/B-tested.
- **Who sends the first text (#779):** `companion/first_word.py` decides by rules; someone met in person waits for the
  user unless they have a way to text them. The empty chat says which it is and can change it. New columns
  `companions.first_word` and `companions.has_number`.
- **Replies in a small context (#780):** leftover notes are ranked only within their own section, so a lore entry's score
  is no longer compared with a plan's date, which failed every reply.
- **"See it" on a storyline's plan (#778):** the storyline is found from its own beats on the current timeline, so the link
  works after an edit and is left out once the storyline is off Today.

## v1.7.1 (2026-12-24)

- **"Start talking to …" and a main companion (#767):** one name everywhere, with Undo (`cast.undo_start`) until the user
  writes. `companions.slot = 1` is whose chat is open; the main companion is its own row in the new table
  `main_companion`, changed only by `POST /companion/cast/main`.
- **One person, not two (#772):** someone met who became a companion is listed once; `companions.joined` (new, nullable)
  joins a companion and the person met, by hand and with Undo, or on creation with the exact full name.
- **A card imported onto someone known (#768):** `companion/imports/known.py`, and `pick.who` on
  `POST /api/import/character`. A card for a companion already here updates them as a new version.
- **A card about someone not met yet (#775):** a card for a city's well-known person, someone in a companion's circle or
  someone another companion has met makes that person the companion too, and someone met in Story keeps the surname they
  were met by.
- **Anyone met can be part of a companion's life (#771):** new table `known_people` and `companion/life/known_people.py`
  hold who knows whom and as what; the person is never copied.
- **First run and models (#755, #764):** Welcome asks for a name, "Choose who writes for them" replaces the trip to
  Settings, refused keys are checked and named on every service, and Settings > Models is simple rows.
- **Creating a companion (#758):** one column, pronouns, Cancel that stops the call on the server, a person made up by
  rules without a model (`companion/dealt.py`), and a Sidecar that says what a change would do. A/B-tested.
- **Chat (#752, #759):** the phone's first tap on Send, one message menu shared with press-and-hold, a real empty chat, a
  smaller strip of chats in the Feed style, and "Delivered" for a waiting message.
- **Story bar and styles (#756):** one slim header, and Page, Script or Text adventure
  (`workspace_settings.story_style`, default `page`).
- **Story evenings past midnight (#748):** one evening is one meeting, and evenings certainly counted twice are put right
  at start.
- **Posts, Today, Secrets, map and Matchlight (#751, #760):** one React button, places under posts, one line per person,
  a shorter Matchlight set-up and a match moment.
- **Character page and Worlds (#763):** the page is grouped into rows, and what is about the whole world is in Worlds >
  Who lives here.
- **Settings (#750, #754, #762, #765):** search by everyday words, Memory, Devices and Data as rows, You here saves as it
  goes, and 44 px touch areas on touch screens.
- **A world that agrees with itself (#753):** `life/out_by_day.py`, `life/said_hours.py` and `life/elders.py`. Existing
  companions keep their hours and home.
- **A new companion's first day (#769):** what they start with follows them to an earlier time zone (`life/first_day.py`).
- **Sunrise in made-up cities (#774):** the chat's Daylight line follows the clock the companion keeps, and is left out
  aboard ships. A/B-tested.
- **Small fixes (#766):** no repeated takeout within a week, aunts and uncles older than the companion, commas inside an
  interest, 151 Matchlight standout details.
- **Prompt caching (#749, #757, #761):** the companion's prompt is marked in pieces, stays the same on calls and in
  person, and comes first in a group chat on hosted models. The last two are A/B-tested.
- **Tests (#766, #770):** five tests that failed by chance are steadied.

## v1.7.0 "Calm Seas, Auspicious Gales" (2026-12-24)

- **Weather in chat and Story (#733, #735, #736, #737):** `companion/life/sky.py` is the one sky for the chat notes,
  outings, moments when you're out and Story (the recorded day, else the simulated one), with `{sky, indoors, evening}`
  as `weather` in `GET /api/life/where` and `scene.sky` in `GET /api/story`. The page draws bands at the chat's and
  Story's edges, movement outdoors on the Visual novel stage and in wide margins (none with reduced motion), and sound
  made with Web Audio. `workspace_settings.show_weather` (on) and `weather_sound` (off).
- **Companions join you in Story (#744, #746):** asked in chat, from the map or from People you know, a companion comes
  to where the user is in the Story, now or after work; one the user writes into a scene is there in their own right
  instead of being voiced by the narrator.
- **First and last times (#734):** `memory/first_last.py` reads by rule whether a question is about a first or last time
  and what it is about, then puts at most three dated lines ahead of ranked recall: events first, then a memory that
  calls itself the first, then talk. No model call. A/B-tested.
- **Best-fitting lore first (#732):** with more than eight entries mentioned, `lore.fit` ranks them against the last
  four messages with memory search's word scoring, and packing drops in the same order. With eight or fewer the prompt
  is unchanged.
- **Context size starts at 32K (#745):** choosing a model sets 32K or the model's own limit if smaller, not the full
  maximum (16K before for models that report no limit). Testing again keeps the chosen size; saved profiles are
  unchanged.

## v1.6.5 (2026-12-23)

- **A visit agreed in the chat happens (#739):** `companion/life/coming_over.py` (rules only) books a visit to the
  user's place from the companion's own words, or from the user's yes to their offer; "after your shift", and "tonight"
  on a working evening, start when the shift ends. Leaving mid-shift is kept as `left_work` on the visit's place, read by
  `pacing.block_now` and `day_blocks`. The map's Your home card has "Invite … over", and a tip in a card that scrolls is
  no longer cut off.
- **Visits run past midnight (#740):** an `until_time` earlier than its `at_time` is the next day, for visits at either
  home only (`outings.past_midnight`). No migration.
- **Tests (#738):** a diet test no longer trips on a favourite in the user's own words.
- **Docs:** Bring your characters names Settings > World > Cities.

## v1.6.4 (2026-12-22)

- **No upper age is no limit (#721):** `life_details.fits` read a missing `max_age` as 200, so an ageless person had no
  origin and Story failed wherever they were.
- **A visit talked about, a side task and a late chat are what they are (#722):** `together.invites_over` tells an ask
  from talk of a visit; `composer.side_task` tells a short named work block beside real shifts as its label says;
  `work.job_of` reads the words of a job the user wrote in; a photo text says what the photo shows
  (`photos.photo_text`); `waking.still_up` keeps a companion awake in the middle of a chat. Rules only.
- **What the user eats (#723):** `companion/life/your_food.py` reads the user's diet and what they avoid from their own
  words until they pick on the Persona page. Dinners at a companion's are drawn from what both can eat, and the chat
  always says it. "Only animal products" joins the diets (`kitchen/animal.json`). A/B-tested.
- **Who is where in Story (#724):** `story_around.py` and `GET /api/story/around` read the whole city in one pass for
  the place picker and "People you could meet"; `story_family.py` puts a companion's own people in the scene and keeps
  them. A pack's well-known people can have a `day_part`.
- **Story goes only where the user goes (#725):** `companion/life/story_moves.py` reads each move with who makes it;
  `companion/story_walk.py` says where the lines took the user, and `POST /api/story/stay` takes it back. New column
  `story_scene.read_from`.
- **Someone met at a new place knows nothing of the last one (#727):** `story_walk.after` ends the narrator's prompt
  with who here is new to the user. A/B-tested.
- **A couple, with the steps in any order (#728):** "Exclusive" becomes "A couple" (the saved key is unchanged), and
  seeing only each other is `step_settings.only_us`. "I love you", their people and a key come in any order and can be
  taken back. A/B-tested.
- **They know when bedtime is close (#729):** the chat's "Right now you are" line names a bedtime within 30 minutes, and
  says when they are up past it. A/B-tested.
- **Talk privately with a companion's own people (#730):** `family_companion.py` makes a companion of someone from the
  circle. `pairs.circle_person` reads the timeline being lived.
- **Tests (#726):** the example Claude model is Sonnet 5.6.

## v1.6.3 (2026-12-17)

- **Another reply is written from the world as it is now (#718):** `companion/life/first_text_reason.py` reads the
  reason of a text they sent first again from what it came from (a storyline's beat, a chapter, the day's moment, a
  plan's memory, a reminder, settled news): the kept reason while it stands, written from it as it reads now when it
  changed, and an ordinary check-in (`openers.CASUAL`) once it is gone. `another_way.holds` quotes an earlier version
  only while its telling still holds: written as the character is now, with nothing its receipt names corrected,
  ended or removed since. No new prompt wording.
- **A habit of texting ahead of a plan is a first text of its own (#719):** `companion/life/flirty_texts.py` (rules
  only) finds one more reason to text first for a companion with that entry: a couple, a plan with the user later
  today and an hour or more off, a seeded half of such days from a seeded minute after 10:00, at a moment they could
  pick up their phone. Everything that holds a first text back holds it, and nothing is sent without a model.
  A/B-tested. The other entries stay tastes.
- **Tests (#716):** the Feed's branch test reads what the parent held at the split, so a rare seed no longer fails it.

## v1.6.2 (2026-12-15)

- **A plan a first text booked holds through another version (#705):** `outings.in_force` keeps a plan booked by a
  first text (`openers.settle`) while any version of that text is shown, also on a timeline branched later; index on
  `messages.version_of`. Plans read from the words of a reply still belong to that reply alone. The plan row was
  never removed, so worlds that lost one get it back.
- **Story: a companion knows the latest of their chat (#709):** `story_chat.py` (rules only) puts at most eight
  lines from the last 24 hours of their 1:1 chat into that companion's own notes for a scene; lines out of memory,
  redacted, held or out of character are left out, and the narrator and others never read them. "You did not know
  they were coming" is dropped when there are texts. A/B-tested.
- **Their chat is told every Story visit of the day (#711):** `story_visits` tells every visit of the 36 hours a
  visit is told for, oldest first: the latest whole (eight lines) and up to two before it by their last four lines.
  A line over 300 characters is told by what was said out loud in it (`story_visits.clipped`).
- **Story: the user is always "you" (#710):** one sentence in the narrator's first rule (`story.NARRATOR`), a rule
  in `story_cast.RULES` and a sentence at the end of `story_cast.TURN`, for users who write their own lines by name
  or as "she", "he" or "they". A/B-tested.
- **Story: someone at their own home stays (#706):** `story_partings.with_you` marks a `host` who is not `coming`
  by default; their tick under "Coming with you" starts unticked. A written move or the narrator's own telling
  leaves them too unless the line takes them along, and whoever was left takes no turn.
- **Story: Head home ends a plan (#708):** `story_plans.end`, `story.head_home`, `POST /api/story/plan/home` (409
  with no plan under way), `long` on the plan view for "Call it a night". Parting any way ends the plan as the
  chat's button does (`outings.head_home`); taking them along keeps it going.
- **Story: keep a reply as a shared moment (#712):** front end only. "Keep as a shared moment" on the narrator's
  replies and the main companion's own lines (`momentRequest` in `storyText.ts`) opens the Memories form with the
  line, on Shared moments. The form is scrolled into view with its first field in focus, from a chat message too.
- **Story: only the user's own try is rolled (#713, #714):** `story_attempts.mine` reads a try with no "I" of its
  own back a clause at a time, so what a pet, a companion or "you" tries is not rolled, and a sentence that names
  nobody is left to the narrator. `story_voice.py` (rules only) reads how the user writes themself from their own
  lines: the doing between asterisks, their Persona's name, and "she", "he" or "they" by the Persona's gender once
  most of their lines are written so. Unclear means no roll.
- **The Author's note closes again (#707):** the tray closes with its button pressed again, Done (now on desktop
  too), Escape or a press outside it (`AuthorsNote.tsx`, `Composer.tsx`). Since 1.3 it only ever opened.

## v1.6.1 (2026-12-10)

- **Story at a companion's home (#697):** `story_homes.py` makes a companion's current home a Story place
  (`~companion:<id>`, "Mira's place"). Rules decide who is in: at home, staying over (the user there before their
  sleep block, through their night), woken (asleep, the user holds the `key` step or later) or nobody answering. Place
  picker group "Homes", map card "Go there in Story", written moves, and a planned visit played as a scene.
  A/B-tested.
- **Story: coming along and parting ways (#701):** `story_partings.py`. On a picked move (`PUT /api/story/scene`,
  optional `coming`) whoever is with the user comes; someone at work there stays and nobody comes to another city.
  `story_cast.place_id` / `along`, `story_visits.along`; came-along companions stay through their night at the user's
  home. `POST /api/story/part` and table `story_parted` for parting ways and staying put. A written parting with
  several companions leaves the ones it names. A/B-tested.
- **Story: start over with someone (#702):** `story_forget.py`, table `story_forgotten`, `POST` / `DELETE
  /api/story/forget`. A checklist under a waiting chapter's heading and inside Clear the pages; nobody ticked, and
  companions never listed. Removes the `story_people` row and a Story yes (app matches stay), with Undo until the
  story goes on.
- **A first kiss and becoming a couple are noticed (#698):** `life/firsts.py` (rules, no model) keeps "First kiss
  with X" once, with the place, from a line in person in chat or in Story. `steps.other_turns` lets a "Something
  else" companion become a romance by what is said (`steps:friend_answer`; a yes outright after a kiss), and
  "Became a couple with X" is kept. One new line for a no, A/B-tested.
- **A romance set weeks in, step dates, time off, own facts (#696):** `steps.turned` starts a romance the user sets
  after talking as another type that day, at exclusive at most; `steps.mend` redates 1.6.0 ladders once. `PUT
  /api/life/steps {dated, on}` and a pencil per step. `work.time_off` counts days out of an allowance
  (`money.vacation`, Vacation days picker; owners take their own time). `self_facts` drops "Likes: to hear" and
  details that only repeat their subject.
- **A picture made again goes to the main image service (#699):** `images/jobs.retry` no longer passes the old job's
  backend, so a retry is routed like a new request. Content routing and a world's own picked backends are unchanged.
- **Tokens by each model's own count (#700):** `memory/budget.py` learns bytes per token per provider and model from
  the usage each reply reports (table `token_rates`; lowest of the last 20 less 5%, moved only past a 2% change so
  the system prompt stays byte-identical). Chat, group, Story scenes and the narrator all size through
  `budget.counting`; headings are counted. Three bytes a token until a model has reported.
- **Memory housekeeping (#703):** `memory/housekeeping.py`, run with the world's rule-built upkeep. A current
  circumstance with no end lapses 14 days after it was last said ("No longer current"); two current facts about the
  user under the same subject in nearly the same words become one (`merged_into_id`). Pins and end days set by the
  user are kept.

## v1.6.0 "Sounds and Sweet Airs" (2026-12-07)

- **What they're working toward (#681, #683, #684, #688):** one long aim per companion (`life/aims.py`, tables
  `aims`, `aim_log`, `aim_days`, `GET`/`PUT /api/life/working-toward`). Picked by rule: card words, then a running big
  turn or the user's savings goal, then a seeded pick from `world/data/aims.json` (739 aims, 100+ in each of six kinds,
  era and ship versions). Five stages moved only by real events; tilts on the next chapter, review odds, pastime
  sessions and saving. Chat section "What you are working toward" and first text `aim_news` (`aim_words.py`);
  Character row with Rewrite / Pick another / stage / Clear it / Undo (`aim_changes.py`, changes by hand are never
  news); Our year so far lines and a Feed post on the day. Slider `life_settings.aims_realism`.
- **Moments when you're out (#678, #685, #686, #687):** `life/out_moments.py` deals a moment from
  `world/data/out_moments.json` (988, eight place families) into in-person time by a per-exchange pressure roll, at
  most one an hour; fits place, era, hour, season, real weather and who could be there. Saved in `outing_moments`,
  shown as a scene line in every chat style, told to the reply with the A/B wording, "Remove what happened" with Undo
  (`POST /api/life/moments/{id}/remove|restore`). The outing's memory, Feed post and meetings carry it
  (`moment_marks.py`); Story plans get them through `story_moments.py` (`story_moments` table). Slider
  `life_settings.moments_out`.
- **Deeper moods (#677, #679, #682):** big events linger a night or two (`life/lingering.py`, `moods.since`), a
  background mood with a cause from the last eight days (`life/background_mood.py`), five new feelings (lonely, proud,
  nervous, content, wistful; `life/shades.py`, content is never sent to chat), the background mood as a second chat
  line, and `moods.landing` soft / plain / hard by stress slider, closeness and Deeply felt (`moods.weight`). The
  Rough patches cap is unchanged. Slider `life_settings.moods_realism`; older worlds move by their preset.
- **Two worlds open at once (#676, #680):** world locks (`world_locks.py`, `held.json` with heartbeat, `409
  world_held`, `worlds.changing` file lock) and "Open in a new tab" (`tabs.py`, `POST /api/worlds/{id}/tab`): a
  second copy of the app with `--follower` on its own port and the same data folder, stopping after ten minutes with
  no page or when the main copy is gone. Its Settings hides Models, Pictures, Data, Updates and Phone access.
- **Story tries can fail (#690):** `story_attempts.py` with `world/data/story_attempts.json` rolls works / partly /
  fails on the line's own dice and settles it in a note after the user's line; a cast line says when it did not
  quite work. Slider `life_settings.story_odds` ("When you try something").
- **Another reply, another way (#689):** `another_way.py` quotes the newest three earlier versions to chat, first-text
  versions and a companion's Story line, and tells the narrator how each earlier telling began, keeping facts and
  outcomes.
- **First texts and posts keep to the day (#692):** `storylines.news_reason` names the day of a beat from an earlier
  day ("yesterday ... (not today)"), A/B-tested; `social.apart` holds the companion's own status and question posts
  until 25 minutes after a plan together or a Story visit ends; `texting.unquoted` strips only a pair of quote marks
  around the whole message.
- **A small context keeps what matters (#695):** `memory/packing.py` fills a full context by importance (who you are to
  each other, plans ahead, their people and townsfolk, then recalled memories and the newest turns); a prompt that fits
  is unchanged byte for byte. Story and group lines fit in an 8K context, and someone met in the block still under way
  is in the notes. A/B-tested. At 8K a chat keeps about 5 to 9 turns instead of 20.
- **A text and its quick correction get one reply (#694):** at work or out, a second text before a held reply shows
  drops that reply unseen (`pacing`), so one reply answers both at the time the first would have shown, and it can be
  rerolled; replies still being written are stopped.
- **No lunch break in an evening shift (#693):** `composer.over_lunch` lets the `lunch-out` choice land only in a work
  block that runs over noon, so a 4 PM to 00:30 shift no longer takes a lunch out and meets someone there.
- **Story bystanders (#674):** with a companion in the scene, people the narrator only names are not met
  (`story_people.voiced`), and people met during a visit are linked to the companion (`story_people.along`).

## v1.5.4 (2026-12-05)

- **Story keeps every reroll (#672):** every telling of the replies to the latest line is kept until the next line is
  sent or the line is edited (`story_messages.told_before`: the tellings not in the story and the place of the one
  that is). A pager in the row under the newest reply ("2 of 3") replaces Undo, and the story goes on from the telling
  showing. `story_again.tell_again` / `choose`; `POST /api/story/retry/version {version}` replaces `/retry/undo`. Only
  the telling in the story has done anything. A 1.5.1-1.5.3 story holding one reply for Undo reads it as the first of
  two.
- **A day that came up between them is not "you never mentioned it" (#668):** `reactions.talked_about` counts a
  birthday, anniversary or first-talk milestone as mentioned when the user said it ("one month", "a hundred days",
  "since we met") or the companion did and the user wrote back, in chat or in that day's Story visits. The old check
  read only "birthday" / "anniversary" in the user's lines. `reactions.take_back` removes wrong outcomes of the last
  30 days and the rough patch they rolled, unless the user changed, apologised for or made up the outcome.
- **Recall by meaning about four times faster, same list (#669):** `memory/vectors.closest` gives every stored vector
  a quick score (`math.sumprod`, lengths kept in process) and runs the exact `cosine` only on those near the cut, so
  the list and its order are unchanged. 1,251 vectors: 110 ms to 28 ms; 20,000: 1,778 ms to 341 ms. No new dependency.
- **No second Maria (#670):** `generators.name(..., taken=)` with `naming.Taken`. The names a companion is handed for
  someone new avoid the companion's own name, their circle, their sheet and the conversation in context, the same or
  one letter apart; a quick-start draft's name choices avoid the user's words. Without `taken` a seed's name is
  unchanged, so nobody in an existing world is renamed.
- **Around town (#671):** with Hidden values > "Show townsfolk's adult side" on, the line is behind a per-person
  Show / Hide button, folded each time the row opens. The intro names the companion once.

## v1.5.3 (2026-11-27)

- **A full context never leaves out where the companion is right now (#665):** `memory/context.py fill` offered
  the "right now" lines (visit, outing, call, trip, plans agreed with the user) after the conversation, memories and
  the companion's own life, so on a world at its context limit they were the ones dropped, and a companion at the
  user's place took the room for their own. `offer_together` now runs right after the time lines. The written order
  is unchanged, so a prompt that fits is byte for byte the same.
- **Out with the user, dinner at home is told by the clock (#666):** `kitchen.out_now` and `kitchen.tonight_text`.
  Out since after dinner time: "Dinner tonight, at home before you came out: you made X." Out since before it: "X,
  which you will cook once you are back home. Nothing is cooking now." A/B on five models, 360 replies: the dish was
  cooking right then in 6 of 120 replies with the old line and 0 of 120 with the new one.
- **Fixes:** the Story whisper test no longer fails on a random character sheet that holds the word "whisper" (#666).

## v1.5.2 (2026-11-27)

- **Chat is face to face during a Story visit (#653 #654):** while a visit is going on the companion's 1:1 chat is
  told the two are together in person (`together.in_person`): read at once, no texting habits, openers, calls or
  drop-bys. A goodbye in chat ends the visit. "Talk to Mira" in the box, "Together at Club Charles" in the header
  and chat list; on a phone the header shows the place alone. A/B on ten models: the chat treated the two as
  together in 33 of 100 replies before and 99 after.
- **A whisper stays out of the companion's chat (#656):** the user's line keeps who it was for
  (`story_messages.private_for`), and `story_visits.lines_of` leaves out a line that was for someone else alone.
- **A companion who did not hear a whisper no longer reads its words (#663):** in their scene so far the line is a
  note that something passed (`story_private.unheard`), and it holds after the story moves. A/B on 12 models: knew
  what was whispered in 11 of 68 replies with the tag, 1 of 68 with the stand-in.
- **A cut Story reply ends on a full sentence and says so (#660):** story_cut.py trims a reply stopped at "Longest
  reply" to its last full sentence; `story_messages.cut`; "Cut short at the longest reply limit" under the newest
  exchange.
- **A model that thinks past the reply limit is remembered across restarts (#659):** `thinks_past_limit` on the
  model's profile, so the first reply after a restart already asks for low effort.
- **Story prompts keep what stays the same first (#662):** a companion's system prompt is the scene rules and their
  own sections, and the narrator's is its rules; the scene and the story so far are sent with the turn. On Claude's
  API a companion's turn after the first went from about 5 cents to about 1.5 on a long-running world. A/B on 12
  models, 408 replies: level or a little better on every count.
- **"Reminded of" first texts (#661):** a day event joins a memory on two telling words or the word the memory is
  named for, names do not count, the reason line says how long ago the memory is from, and a used memory rests for a
  week. A/B on 12 models: texts that told the memory as today's fell from 41% to 13%.
- **A plan asked after "but" (#657):** `outings.asking_clause` starts the ask after "but", "though" or "so" when a
  question follows, comma or not.
- **A work project already said to be done is read back before the first reply (#658):** the read-back runs in
  agenda.extend, before anything is written on a new version.
- **Fixes:** steadier kids test (#655).

## v1.5.1 (2026-11-27)

- **Story: another reply, Undo and Edit (#645):** story_again.py; Another reply (Try again after a failure), Undo
  for one step back, Edit your line, and Edit on the narrator's reply or a companion's line anywhere in the story.
  What an old reply had done is taken back by rules and comes back with Undo. POST /api/story/retry/undo,
  PUT /api/story/messages/{id}.
- **Story chapters and times (#646):** story_chapters.py; a line two hours or more after the one before starts a
  chapter, "Start a new chapter" starts one when asked, the user's lines show their time on the city's clock, and
  "Start a new story" became "Clear the pages…", which keeps the people met, matches and time spent. Exports are in
  chapters.
- **A line in their chat for each finished Story visit (#647):** "In Story at Club Charles · 2:06 to 2:31 PM ·
  Read it" (story_visits.chat_lines, GET /api/story/visits); shown, not stored, and only while Story scenes count.
- **Private moments in Story (#648):** story_private.py; what the user whispers, shows or passes to one person is
  for that person alone: only they answer, only they hear it in the secrets and news ledgers, and the line stays
  tagged while the story is at the place. A/B on ten models: someone it was not for showed they knew it in 15 of 79
  replies before and 0 of 80 after.
- **Story follows you home (#649):** the user's home is a Story place ("Go home" in the picker and on the map), and
  rules read moves in the story's own lines (scene_now.story_place, a `home` list in scene_moves.json). A companion
  in the scene comes along unless the line says they part.
- **Story and chat point at each other (#650):** the chat's where strip says "With you at …, in Story" with "Back to
  the story"; "Message" on a not-here companion's Story card and on their leaving line; "Meet in Story" in the chat
  menu; "Start the scene" when a companion is already here (POST /api/story/begin). `story` on GET /api/life/where.
- **Fixes:** steadier observer test (#651).

## v1.5.0 "A Most Majestic Vision" (2026-11-26)

- **Storylines you are part of (#616 #621 #624 #625 #627):** life/shared_storylines.py runs storylines with the user
  in the cast (world/data/shared_storylines.json, 110 stories in seven families), one at a time, reaching the user by
  a first text or an invitation that books a plan; nothing waits, and only what the app can detect for sure (answered,
  said yes or no, went, called off, passed) turns them, through the consequence engine. Per-world slider
  life_settings.shared_storylines ("Things that involve you", default True to life). Their own chat section with the
  user's part; Today's "Things that involve you" section, "Part of a storyline" on plan cards, and the scrapbook page
  "Things you were part of". A skipped plan the companion keeps (`kept`) is held in their day.
- **Storyline bank over a hundred (#617, also in 1.4.2 as #618):** life/storyline_bank.py adds 116 stories, new
  single casts (friend, sibling, grandparent, neighbor) and 'self'.
- **Story in every world (#615):** no switch; tab between Matchlight and Today; map "Go there in your story".
- **Companions in the scene (#622):** life/story_cast.py places companions by their own day; they speak for
  themselves after the narrator (prompt 'story-companion').
- **Scenes count (#623):** story_visits counts days talked, one shared moment per visit, steps said in person and a
  chat 'where' line; switch life_settings.story_counts.
- **Scenes stick (#636 #637):** story_said.py turns scene lines into memories (story_memories) and self facts, and
  feeds moods and rough patches.
- **Secrets in scenes (#639):** story_secrets.py tells the scene who is there, guards a companion line that gives a
  secret away (redraft, then a held line, or a slip at Soap opera) and records witnesses; tests/test_who_may_know.py
  sweeps every channel.
- **Ask someone out in Story (#628):** story_pursuit.py answers by the person's own life; a yes is a dating match
  with `source` 'story'.
- **Play a plan as a scene (#631):** story_plans.py; POST /api/story/plan and /api/story/plan/begin.
- **Job positions (#635 #638 #640 #641):** life/position.py reads owner / lead / staff; work stories gated by
  position, owner and lead stories, a good or flat year, chat position line, Position picker on the character form.
- **Fixes:** plans a week late (#634); 1.5 proof-run fixes: the day in the asking clause wins, Story on the
  companion's clock in their city, stale remote-hours line (#643); CI split and lighter PR runs (#619 #632); steadier
  media test (#629).
- **1.4.2, folded in (#642):** plans said in chat skip meetups and junk words (#609); trips only from what was said,
  "Never planned" (#610); work said done ends the project (#611); who in a circle knows you (#612); feed pictures
  follow the moment (#613); townsfolk meetings for companions who mostly work and stay in (#614, #626).

## v1.4.1 (2026-11-12)

- **Places you name join the map (#602):** a place the user names that the city lacks is added per world
  (added_places), filled in by rules (kind, neighborhood, hours, prices) and merged wherever the world reads the
  city. The map card edits or removes it, with Undo.
- **Away together keeps what was agreed (#608):** a weekday is never the place, a one-day walk or meal is an
  outing not a trip, a named day starts the trip; Change place is a picker of reachable, affordable places with
  the first plan offered back (GET /api/life/trips/{id}/places), replacing the cycling pin.
- **Hospital stays fit the cause (#601):** a health change said in chat keeps the person out of their days for a
  seeded length the words suggest (overnight, days, weeks, until said); "recovered" or Undo ends it.
- **Out together card follows the scene (#600):** Today's card shows the scene_now spot under way, with Back to.
- **Celsius or Fahrenheit (#598):** temperatures in the city's unit; Settings > General > Temperature overrides.
- **Town paper goal stories (#599):** one an issue, public wins only ("news" flag in goals), real lengths, four
  sentence shapes.
- **Characters made in Prospero's Dramatis arrive as written (#604):** a card exported from Dramatis for the Prospero apps
  carries Companion's own shape of the character. Bring your characters now uses it word for word (their routine,
  week, texting habits, emotional edges and personality sliders as you kept them there) instead of reading the
  description and borrowing a townsperson's life. The town still gives them a home: their city, neighborhood, clock
  and money. A card from a Dramatis this version can't read comes in the old way.
- **Fixes:** time recall ranks Earlier-in-this-talk lines (KeyError 'earlier', #606); own words never catch names
  in any case (#597); the Home card, chat and lease errand follow an owned home (#603); week lines pick outings,
  firsts and dates and the most telling quote (#605).

## v1.4.0 "Another Storm Brewing" (2026-11-11)

- **Weather that settles in (#88):** world/skies.py keeps yesterday's sky ~45% of days and draws from the month's mix
  otherwise (spells, same wet-day count), temperatures wander and lean with the sky, snow only when cold. Per-world
  Weather step on Realism (world_life.weather: Gentle / True to life / Stormy; hidden where there is no weather).
  "Tomorrow:" on the Now card and inside the existing weather context section; the weather server asks for 2 days.
  Snow, fog and storms reach picture light, lore moments and the paper's outlook.
- **Earlier in this talk (#99):** memory/earlier.py builds a rule-made bridge (~350 tokens) of turns that left the
  window, stepping with the window; extra lines go to recall; wider look-back gate with Debug counts.
- **The scene keeps up (#100):** life/scene_now.py reads meetup and Story action lines (world/data/scene_moves.json)
  for place and clothes; Where strip "Back to" undo for 2 minutes; Second location wins when it fires.
- **Their own words (#97):** world/data/ai_isms.json and memory/own_words.py, a 3-step ladder worked out from the
  transcript; word_rules table (drop / swap / keep / dismiss, 50 max, per world or everyone); Settings > Memory list.
- **Gestures by personality (#96):** rough patches roll big/small gestures against who the companion is.
- **Home ownership:** life/owning.py picks renting, a mortgage or owned at home assembly; Home choice in Money.
- **World consistency, parts 3 to 6:** storyline beats pinned in plans (agenda.pinned_plans, joint.py); news.subjects;
  coworkers, friend weddings, marriages and widowhood as happenings; Their love life in Edit person (life/love_pick.py).
- **Goals that fit (#101), dating app keeps up (#102), said events (#103):** goals.json `needs` + casting checks;
  dating status follows world/couples.py; life/said_events.py records family news said in chat as happenings with
  undo (world/data/said_changes.json), user edits and recent events win.
- **Bounds (#98):** Feb 29 rollover, weather readings, ages, pet ages and message indexes kept in range;
  drafting.DRAFT_FLOOR; saved prompt edits are refused when a kept JSON example no longer parses.
- **Fixes:** a short dinner ask with a time and named place books; "Your mom" reads as the user's in Earlier in this
  talk; steadier lone-storylines test.

## v1.3.4 (2026-11-11)

- **Named free blocks:** a leisure, social or rest block whose label names its activity is composed as that activity
  ("as usual: Bathhouse and cards"); pinned plan entries (errands, late nights, big days, babysitting) are marked
  planned so pastimes and grooming never replace them; a named block resumes after an admin entry that ends early;
  upcoming entries drawn the old way in named blocks are redrawn.
- **Storyline casting:** new life/casting.py checks each cast against the record (confidants are friends or family who
  know the companion, never a rival or ex; promotions need an employer; breakups need a partner; work stories need an
  employed companion); self-employed parents get parent_big_order.
- **Storyline happenings:** one love life of record per circle person (life/circle_love.py); new person_events table and
  life/happenings.py write a diary line and the record change (employer, partner to ex, engaged, separated, not
  speaking) with undo when a storyline ends or changes; beats from before 1.3.4 within the settled window are filled
  in; Their people lists partner first, exes last. Forks copy person_events; start over and Back when roll them back.
  Pinned beats, news subjects, other sources and a Relationship control follow in 1.4.0.

## v1.3.3 (2026-11-09)

- **Moods:** stinging words build up by the Rough patches slider (True to life: a warning first, hurt on the second);
  teasing, emoji winks and shared jokes never sting; "I don't care" only on its own or about them. The companion's
  own "we're okay" after talking it through calms a mood about the user for the day; more apologies are heard.
- **Long dates:** in person, the date's opening turns stay in context beside the latest ones; from 30 minutes in a
  line says how long they have been out and where; memories and recalled turns carry the time of day.
- **Day so far:** chat replies and first texts see today's slots that have begun and today's sent photos.
- **Errands:** calendar entries keep their whole length clear of work, class and sleep, and of "Seeing people" time
  when anything else is free; existing clashes move on the next plan-ahead.
- **Said photos:** a reply that says what its photo shows ("quick photo: ...") gets a picture drawn from those words
  (snapshot, or a selfie when they are in it) on its own post that never joins the feed.
- **Posts:** Posts (in the era's words) is back on the desktop rail under Chats; the profile tab opens on their own posts.
- **Status lines:** storyline beats show as a vague line by tone, never naming anyone.
- **Day posts:** a lone companion's "he"/"she" reads "I"; late starts and changed plans read as sentences.
- **Memories:** saved memories call the user "you", never "the user" or the companion's pronoun (prompt
  memory-suggest-8 plus a code rewrite); existing automatic memories are repaired once.
- **On their mind:** a thought about a Life deck moment that was drawn again is written again.
- **Money:** the costs line names its period; rent is set at move-in and kept through pay changes; pay picks how roomy
  a place is.

## v1.3.2 (2026-11-04)

- **Another reply on texts they send first:** a companion's own text (a check-in, a plan follow-up) takes Another
  reply while it is their newest message.
- **Their own birthday:** the companion's birthday is in their prompt every day, so they stop inventing one.
- **Money:** Today's budget works in cities written in the app and in imported world maps; edited rents are read
  afresh.
- **Dreams:** odd touches and things come from the world's era group (modern, historical, fantasy, future).
- **Little things:** Life deck cards cast only people who know the companion both ways; old photos and old jokes
  need someone known for years; a drawn moment whose person no longer fits is drawn again.

## v1.3.1 (2026-11-04)

- **Drop by:** Map home and workplace cards have Drop by; the outcome comes from their day (let in, nobody home,
  asleep, not now, a short visit at work).
- **Memories:** fewer throwaway memories (pronoun likes, clauses as looks, "Ma" as a name, meals and chores as
  plans); a plan needs a day or an event and closes the day after it, or after 7 quiet days with no day.
- **Money and work:** city packs written without money get a currency and rents by rule, modern pack cities outside
  the US use their country's money, made-up coins are said by name; Work and money has Something else (write it in) and
  a Pay box.
- **Pausing worlds:** each world keeps its own pause across a switch; a left world isn't marked Paused; Pause and
  Resume in every world's menu.
- **Pictures:** looks said once per prompt; errand pictures show the things, not a person; picture prompt pieces
  editable in Settings > Advanced > Prompts > Pictures.
- **Fixes:** Realism step words open their explanation reliably (hover, tap, keyboard); asking about a nickname no
  longer starts a call.

## v1.3.0 "A Sea-Change" (2026-11-03)

- **A simpler look:** every screen cleared of taglines and helper lines, with labels beside their controls and
  empty sections hidden; a quieter Paper cream; Chats, Today, Matchlight and Settings on the rail; the chat list
  beside the chat (hide it with **[**); a four-button chat header with the rest under ⋯; their profile opens from
  their name; Today's Now card; Worlds as a list; Settings in eight groups laid out as rows, model profiles too.
- **Away together:** ask your companion away for a long weekend or a week, or let them suggest it; places fit
  their world and era, each pays their own way, and a week away uses their vacation days.
- **Second location:** a date or meetup in town can move on to a nearby second place, picked by the app, with
  Somewhere else, Stay longer and Back to on the Where strip and Today, and a Moving on slider in Realism.
- **Fixes (1.2.3):** a date is remembered the same evening; memories name your companion and say who did what;
  "new in Feed" goes to the new post; the message box shrinks after sending; Claude Code and Codex profiles can
  pick an account found on this computer.

## v1.2.2 (2026-11-02)

- **Meeting up in person:** the plan card says how meetups work; Go now and Stay longer; a date runs on an hour
  by itself when you're still talking and they're free; afterwards they head home and text from the road;
  *actions* show in italics.
- **You in the pictures:** How you look and Your picture on the persona; shared moments show you beside your
  companion (per-world switch in Settings > Images); in-person pictures are the scene as you see it, not a
  selfie; pictures show their place; promised photos follow the scene, not the profile picture.
- **The feed:** no repeated questions, far bigger era-fitting question and thought banks, one catch-up post per
  moment, reactions by who knows the poster with a Trolls and snark slider, and never a day with no circle posts.
- **Worlds:** Drama is set per world; storyline moments at their own times; Paused badge and Resume on the
  Worlds page; rename and delete forked timelines; shared outings show in both people's days.
- **Fixes:** late nights name the current project, ending a storyline clears what it put on their mind, and
  background failures are logged.

## v1.2.1 (2026-10-30)

- **People in your life:** each person has Tell more (a note or a topic like work, age or likes) and one card
  with what's known about them, plus Edit details, Rename and Forget.
- **Plans close on their own:** past plans, and undated ones not mentioned for two weeks, are taken as done and
  fold under Done and cancelled; Assumed done offers It happened, It didn't happen and It moved.
- **Work projects:** seasonal projects only when due; a job the city doesn't list is read from who they are.
- **Fixes:** no claimed photos that never come, and asking for one sends it; small talk about the world is no
  longer saved as memories, and older strays are cleared.

## v1.2.0 "The Dark Backward" (2026-10-29)

- **Back when:** go back with a companion to a year in the past, back to 1990, from a new section on the Character
  page. A new world opens in that year in the same town, everyone younger, as strangers by default or worked out
  from your history; what hadn't happened yet hasn't, and jobs fit the year. New worlds can start in a past year,
  and past-year worlds show their year.
- **The decade around them:** real cities in a past year take on the 1990s, 2000s or 2010s: how people keep in
  touch, the app's words, books, shows and songs, jobs, pastimes, memes and Matchlight, with nothing from later.
  Companions know the year and haven't heard of anything newer.
- **Posts and people:** comments on posts that whoever posted answers; one-sided ties (a fan, a singer); the
  Watching page says why each person is there and adds the companions' people in town; Try life as.
- **Voices:** no texting habits in person or on calls; a companion's own storyline news says whose it is; a
  declined call is remembered as theirs.
- **Pictures:** NovelAI; booru tags for Illustrious, NoobAI and Pony; graphics-card fit for Qwen Image, Z-Image
  and Anima; a saved model file stays pickable.
- **Fixes:** reply versions stay chosen and rerolls work while busy; Work life projects say where they come from
  and their due date can move; posts stay in the companion's own voice; same-sex parents in past years are
  partners until they could marry.

## v1.1.9 (2026-10-28)

- **Talk of the town:** every city has local issues and era questions that move from whispers to settled,
  factions that back sides and gain or lose pull, and everyone's view on them; all editable. Chat, the town paper
  and Today know about it, Settings > Realism has a Local politics slider, and an opt-in switch reads a real
  city's political headlines.
- **Pictures:** every OpenRouter image model; your own picture as a companion's reference picture, followed on
  every backend that takes one; New picture and Remove picture in chat; Krea 2 files that fit the graphics card
  (NVFP4, GGUF); card words win over drawn looks; a per-character name switch; clearer errors and a local
  fallback when a hosted image API fails.
- **Each world its own way:** a world can have its own drama level, image backends and text models.
- **Homes and the map:** homes sit where their words say, can be moved on the map, show for everyone in the city,
  and have editable insides and quirks.
- **Their people:** hand-added people start where their words say, family keeps out of chance friendships, links
  between circle people are editable, and circle closeness counts on your posts.
- **Fixes:** held replies show when they arrived; the app's own suggestion lists replace the browser's popups.

## v1.1.8 (2026-10-27)

- **Families that look like real families:** a new companion's family is planned at true-to-life rates for their
  era (divorce, remarriage, step and half family, adoption, two moms or two dads, only children, family long gone
  or out of touch); Today > People groups them, and Settings > Realism has a Family shapes slider.
- **One saved key for everything:** a key saved for a service is used by every profile on that service, and image
  services without a key borrow the one saved for the same service's text models.
- **Switch models fast, or mix them:** Add another model on a profile, a Model choice in the chat's More menu,
  Try with another model on a failed reply, and Mix models in chat (in turn or at random).
- **Tester fixes:** name styles fit who they are; Work lists a made-up city's own jobs; books, shows and songs
  come from their own world; a city's well-known people stand out around town; a notification no longer opens
  a blank message; other tabs follow a world switch; whole group names in the phone message box; strangers
  start at Just met; pastimes you add read as long-standing; no browser autofill in text boxes.
- **Found before testers did:** no second mom when you add one; jobs and money in written fantasy cities; ship
  and era-fitting pets, clothes and posts; tips and menus stay on a phone screen.

## v1.1.7 (2026-10-26)

- **People your companions both know:** someone in one companion's circle can be added to another companion's life
  too (Today > Add someone another companion knows); they stay one person, both chats know them, and the app-made
  mom, dad or spouse they replace steps aside until they're taken out.
- **Your own posts:** a box at the top of Posts shares a post of your own, seen on every companion's feed; companions
  and their circles like and comment by how close you are, and a You filter shows just yours.
- **Companions react to each other's posts:** companions who know each other like and comment on each other's posts
  by closeness and manner.

## v1.1.6 (2026-10-26)

- **They take a moment to read your texts:** a free companion waits a seeded little while before answering and
  answers texts in a row together; Settings > Realism > How quickly they read your texts, and a per-companion
  Quick to reply switch.
- **Check for updates:** a button in Settings > General that compares this copy with the latest release.
- **Pets in the circle:** edit, remove and add circle pets; fewer pets, and only cabin-sized ones aboard.
- **A resizable chat box:** a grip on its top edge, a fold-to-one-line button, and the newest message stays in view.
- **Fixes:** circle "Where they live" says aboard and off the ship on ships and stations; circle ages spread per
  relation, and people the city names take its age and role.

## v1.1.5 (2026-10-26)

- **What's on their mind this week:** an opt-in Settings > Life switch that has the model add a few lines on the open
  companion's mind once a week.
- **Matchlight answers every like:** a like that isn't returned says so, and a yes comes after three misses in a row.
- **Find your chats:** the desktop rail's Profile button is now Chats; the sidecar has a lightbulb icon.
- **Fixes:** a reply stuck on "…" after its connection dropped, and Getting started hidden behind Visual novel's stage.

## v1.1.0 (2026-10-26)

- **Prospero's Draft Table:** a window that draws up a whole place from one line, to change, check, polish and save
  with your cities, with nearby places and Marinara maps as a start.
- **People of other kinds:** elves, fae, dwarves and the peoples of Oz live in town by a share per kind, and pack
  characters can be another kind.
- **Their look in chat:** each companion's own name color and font, picked by the app, easy to read on every style.
- **On your clock:** wake a sleeping companion, hours fitted to your evenings, and Live on my clock.
- **Take a companion to another world** with their whole history, in a `.companion` file.
- **Who they know:** the Character page and one-on-one chats know the other companions someone knows.
- **Their circle and their work:** edit and add people in the circle, jobs and ages from the description, and students
  working in their own field.
- **Family, personas and cities:** add children by hand, copy a persona to a new world, and update a city from a newer file.
- **Fixes:** the built-in voice on some Windows 11 PCs, and a message box that refilled after editing a message.

## v1.0.1 (2026-10-25)

- **Choose what to import from a file:** a preview of a character, lorebook or world map file with every part ticked;
  untick to bring in only the lorebook, some entries, or the character without their lore or picture.
- **Create another companion:** a button on the Character page makes a new companion from scratch.
- **Remember something, back when it happened:** a memory added by hand can carry the day it happened.
- **Your own words on the adult side:** Also into and Not into in your own words, and What draws them in.
- **Fixes:** your own cities and packs in Where you live, an imported character lives in the world's city, a new
  companion's picks survive a trip to Settings, and a refused reasoning level falls back to the nearest one.

## v1.0.0 (2026-10-22)

- **Words that fit the era:** period cities use period words in the chat, Today, Watching, the circle, the matchmaker,
  the feed and notifications, with each city's own words and a switch in Settings > Appearance.
- **Their voice stays theirs:** companions hear a few lines they said before, picked from kept replies, and Pin their
  voice keeps up to three.
- **A reference library:** books, scripts, transcripts and wikis for a companion or the world, with up to three
  matching passages per reply, and Oak's Neokosmos wiki one click away in Grandport.
- **Lore that fits the moment:** lore entries for weather, seasons, times of day, holidays, places and work, rule-read
  from imported lorebooks, and in thirteen built-in cities.
- **Love life in the Watching feed:** steps, breaks, breakups and making up told on the day, with the line under a
  name following how things stand.
- **Fixes:** no phones in period cities, and a link to the Discord in Settings.

## v0.16.0 (2026-10-21)

- **Just watch:** a switch on any world and a Watch a city option, where your persona sits out and a Watching feed
  tells the day of whoever you follow, with a Focus picker, Step in and an Inner voice slider.
- **Ships and stations:** a city can be a ship or a station, with no weather or Earth seasons, ship lighting in
  pictures, more than 120 future-era jobs and travel by shuttle between made-up places.
- **The Long Meridian:** a built-in generation ship with its station Port Vesper, Start from a ship in Settings >
  Cities, and Featured in v0.16 with Baltimore, Grandport and Osaka.
- **Memes and GIFs:** memes without a picture model from a starter pack, classic formats and your own folder,
  reaction GIFs with your own GIPHY key, and a Memes and GIFs slider.
- **Visits with the other parent:** planned stays on the calendar and Today with Move and Skip this one, and stays in
  another city that work like trips.
- **Fixes:** mum in UK cities, jobs that fit the era and age, the 1895 polling station, baby things when adopting or
  fostering, and "you" in the Backstories box.

## v0.15.0 (2026-10-20)

- **Wanting children:** every companion wants children, wants them someday or doesn't, shown on a new Family panel, and
  a romance can reach Starting a family once you live together, asked and answered in chat.
- **Expecting or adopting together:** a pregnancy, a surrogate, adoption, fostering or an older city's ward, with
  appointments in Life admin, a nursery, a baby shower and a name the companion suggests.
- **Our child:** a child who grows up in real time with milestones, care that changes work and money, family days out,
  another child later, and a Family life slider.
- **Companions' own babies:** friends start families with their partners, with a naming day, a godparent and babysitting.
- **Companions who already have kids:** kids from descriptions or seeded, a co-parent with custody, and step-parenting
  after moving in.
- **When families change:** custody after a breakup, with whose week it is on Today and weekend visits across cities.
- **Lifespans:** kinds such as Elf, Dwarf and Doesn't age with their own lifespans and ages in human terms, including
  for your persona.
- **Fixes:** truer death rates and a grandparent for younger companions, era words and jobs in older cities, mother and
  father before about 1920, child costs that fit the city and era, and baby odds under Hidden values.

## v0.14.0 (2026-10-19)

- **Everyone gets older:** companions, their circle and townsfolk age from today one birthday at a time, with milestone
  birthday parties, looks that change slowly with age, and a Keeps their age switch.
- **Bigger life chapters:** back to school, career changes, buying a place, retirement, and on Real life and Drama a
  business, a health turn or caring for a parent, each running over months with a life lately panel.
- **Big days in the circle:** weddings, graduations, retirement parties and milestone birthdays as outings with gifts,
  outfits and you as the plus-one, and a friend who asks you to stand up at their wedding.
- **Growing families:** pregnancies and babies in the circle who grow up, with companions as aunts, uncles and
  godparents. Children appear only in words.
- **Loss and grief:** an opt-in People can pass away switch with a Loss slider, funerals by the city's customs,
  obituaries, anniversaries and grief that lifts over weeks. Never a companion, a partner or a child.
- **The town changes hands:** townsfolk move away, retire and are replaced by newcomers, and the paper reports it.
- **More Realism settings:** Life's big turns and Growing families sliders, People can pass away and Loss.
- **Fixes:** meeting their people and proposals on long-distance stays, impressions that cool after a breakup, a plain
  "sorry" as an apology, closer-to-real modern pay, and shared memories newest first.

## v0.13.0 (2026-10-17)

- **Next steps:** romances move from dating through exclusive, "I love you", meeting their people and a key to their
  place; friendships through best friends and a first trip. Either of you can ask, your answer in chat counts, and
  now and then a friend falls for you.
- **Meeting their people:** dinner with their family or drinks with their friends, with first impressions that change
  over time and people who remember you.
- **Moving in together:** the app picks whose place, sets a moving day, splits rent and chores, and asks everyone
  before a second partner moves in.
- **Rough patches and making up:** hurtful words, missed plans and broken promises on either side, colder contact while
  it lasts, and apologies, gestures, good plans or calm days to mend it.
- **Breaks and breakups:** on Real life and Drama, strain with warnings first, breaks that end in trying again or
  ending things, friendships that fall out, and exes who may reach out.
- **Their own love life:** friends date and split, romances see others only when open or in secret on Drama, and the
  town paper reports townsfolk engagements and weddings.
- **Engagement and wedding:** proposals on an evening out, wedding planning on the Character page following city
  customs, and a big day out with guests, a photo and a notice in the paper.
- **Clearer odds:** Hidden values groups reasons as "More likely because..." and "Less likely because...".
- **More Realism settings:** Relationship pace, Rough patches and Their love life sliders, and Friends can fall for you
  and Breaks and breakups switches, set by the presets.
- **Fixes:** fewer misread hurtful words, era-fitting reasons for called-off plans, friends moving to cities of their
  own time, and visit memories worded the right way round.

## v0.12.0 (2026-10-16)

- **A home of your own:** your persona lives in a city and neighborhood in each world, changeable on the persona
  form, and Matchlight looks there and moves with you.
- **Together or apart:** visits both ways, close companions who sometimes knock, suggestions to get together, chats
  written in person while together, and a where-you-are strip with Head home, Say goodbye and Not now.
- **Long distance:** the city and time difference on the chat list and Character page, weekend visits both ways
  (rarer for faraway cities), asked for in chat and called off on Today.
- **Phone calls:** a Call button and "Can I call you?", companions who call now and then, Answer and Decline on the
  strip, spoken replies read aloud with a voice set up, and calls that end on a goodbye or when it goes quiet.
- **Shifts and gigs:** weekly rotas for service and shift jobs and freelance gigs in busy and dry spells, with pay
  following the work and plans with you kept.
- **More Realism sliders:** Getting together, set by the presets.
- **Fixes:** phone-width lookup buttons and the running-joke picker no longer scroll sideways.

## v0.11.0 (2026-10-14)

- **Work life:** slammed, ordinary and slow weeks with a project deadline, a yearly review with raises by country and
  era, vacation days, late nights that can move dinner plans, layoffs on Drama, and a Work life panel.
- **Hobbies that progress:** up to three pastimes (yours first) with practice, milestones, gear and class costs,
  invitations along, and a pastimes panel.
- **Reading, watching and listening:** a book, a show and a song they're in the middle of, era-fitting titles,
  verdicts when they finish, and your own picks on their Character page.
- **Group chat guests:** companions bring in people they know, **Add someone**, regulars and **Keep in group**, and
  guests who sound like themselves.
- **Our history at a glance:** weekly, monthly and yearly lines about your whole time together, with an **All of it**
  scrapbook view you can correct.
- **Personality sliders:** five plain-word sliders for every companion and townsperson, set by the app, tunable in
  **Show details**.
- **Swipe in Matchlight:** drag or flick through profile cards, with **Undo** for the last answer.
- **More Realism sliders:** work life, pastimes, reading and watching, and guests, set by the presets.
- **Fixes:** "I'll cook" invitations become dinner plans, looks with each companion's pronouns, era-fitting topics,
  old errand prices re-priced once, and first names in panel headings.

## v0.10.0 (2026-10-13)

- **Pets with lives of their own:** off days, vet visits, checkups and old age (a rare death on Real life and Drama,
  never on Easy life, with a switch); a Pets panel; sitters and dogs on trips; pet photos; everyone can have pets, and
  your persona can list yours.
- **Home upkeep:** laundry, dishes and clutter build through their week, a neat, average or messy habit, big cleans on
  days off, and a Home panel with Set it.
- **Kitchen and food:** diets, cooking skill, favorite dishes, nightly dinners, staples and grocery runs, a kitchen
  panel with Change how they eat, and dinner at their place both ways.
- **Looks that change:** hair, nails and tans drift, with a bold new look every few months; looks you wrote stay put.
- **Life admin calendar:** appointments, bills, errands and paperwork by country and era, on Today and a Life admin
  panel, movable, never cancelling plans with you.
- **Author's note:** a note per chat, group chat and Story that steers every reply while it's on.
- **Around the home:** a Realism slider per home feature, set by the presets; numbers behind a Hidden values switch.
- **Also:** full-size picture viewer, replies through Claude Code on your Claude plan, a city picker for new personas
  and worlds, the built-in model's recommended settings, a ComfyUI model family picker with built-in workflows,
  clearer lookup settings, and adult careers with Adult side of life on.
- **Fixes:** character sheet people and pets kept, posts in the poster's voice, every picture in the chats list,
  camera-friendly picture wording, Matchlight profiles and photos, "next Thursday" plans, Today times in their time
  zone, US spelling in US cities, and roomier cards.

## v0.9.0 (2026-10-12)

- **Ready on first launch:** Set it up for me picks, downloads (pause, resume, checked) and runs a chat model that fits
  your graphics card, with nothing downloaded until you confirm; a companion made meanwhile is finished afterwards.
- **Look and accessibility:** Paper light profile, Match my computer for new installs, and per-device text size
  (85-200%), reading fonts (Atkinson Hyperlegible, OpenDyslexic) and motion.
- **Photos that fit them:** an editable In photos line on the character form.
- **Bring your old chats:** SillyTavern JSONL and role/content JSON become earlier shared history.
- **Export a chat or story** as a web page or Markdown.
- **Bring your Marinara world:** Marinara Engine characters, lorebooks and world maps.
- **Also:** Retro IM away messages, credits and usage on model profiles, editable ComfyUI workflows, and a Codex
  character reference sheet for steadier pictures.
- **Fixes:** home cities and key facts kept, she/he where set, month-first dates, US spelling in US towns, plans
  mentioned in replies, trips from invented towns, steadier life events, map labels, the voice download waits for its
  button, ComfyUI on its own Python, backups keep profile pictures, proxy settings honored, and copy fixes.

## v0.8.1 (2026-10-11)

- **Going out together:** staying in, a call or a story no longer counts as an outing; a vague "sometime" stays a
  wish; dates like "Saturday, November 14" land on the right day; the named place is the place, free places are
  free, and undo or a work shift can't double up a day.
- **Trips and traditions:** trips avoid planned days and traditions and check the real budget; postcards arrive on
  their own; Christmas Eve and New Year's Eve are days off; reworded traditions keep their voice.
- **Maps and Who knows who:** plans don't count as visits, New York 1925 gets a drawn map, no modern spots in
  period places, a stalled street map falls back to the drawn one, keyboard pins, and the close-circle filter works.
- **Chats:** chats open at the newest message, a held reply no longer shows "Delivered", and narrow-window message
  buttons no longer cover text.
- **Also:** pack characters can't become a starter companion, Looks says "none" for blanks, and a new day is about
  twice as fast.

## v0.8.0 (2026-10-11)

- **Maps:** street maps for real cities and drawn maps (districts, streets, parks, water) for the rest; place cards
  show who goes there, with Suggest going together and, in Story mode, Go there.
- **Who knows who:** a draggable web of everyone you've met or heard about, with search, filters and a list view.
- **Status messages:** an AIM-style status line for every companion, away lines while they sleep, work or go out,
  and editable on the profile card. Still no presence dots.
- **Spots inside places:** named spots in places and homes for life events and Story scenes.
- **Go somewhere together:** ask a companion out and it really happens, at a real place in town, and the outing
  shows up in their day and their memories.
- **Trips and postcards:** companions take trips of their own and send postcards while they're away.
- **Family traditions:** their families keep their own holidays and traditions through the year.
- **Our year so far:** a scrapbook that looks back on your year together.
- **Eight new cities and the Jazz Age:** Chicago, New Orleans, London today, Jeju, Osaka, New York 1925, Haddon
  Harbor and Pellmouth, plus a 1920s era; townsfolk jobs fit their town.
- **Grandport** from Oak's Neokosmos, with its named characters in town; any city pack can place named characters.
- **Featured and sorted cities:** Real / Modern, Other Eras, Fictional and Custom shelves with search, and a
  Featured strip (Baltimore, Grandport, Pellmouth, Osaka).
- **Townsfolk with a past** and **Looks** sheets for everyone, so pictures stay one person.
- **Phone tab bar:** five tabs (Chats, Today, Story, Matchlight, Settings).
- **Adult side of life:** an opt-in Realism switch, off by default, adults only.
- **Fixes:** no duplicate Today plans, no repeated unnamed locals in Story, no blank gaps in phone chats, and
  message buttons in one row in narrow windows.

## v0.7.1 (2026-10-10)

- **Livelier replies:** companions skip recaps and filler questions, replies are about a quarter shorter, and an
  upset mood shows in how they write.
- **Less stereotyped characters:** drafting no longer defaults to the cool, in-control type for a job, and
  contradictions vary.

## v0.7.0 (2026-10-10)

- **Life deck:** a small moment drawn into each day with the seeded dice; the companion knows it, Today lists the
  week's Little things, and with odds shown you can draw another card.
- **Dreams:** some nights the day turns into a short, odd dream the companion remembers the morning after.
- **Become a townsperson:** start a new world as someone you met around town, in the same town.
- **They can ask to remember more:** a wider look back for messages about the past, and one hidden request to
  look again.
- **OOC to the sidecar:** out-of-character asides go to the helper, never into the story; the sidecar can pop out
  into its own window.
- **Realism in one place:** a new Realism tab in Settings gathers everything that makes the world feel like
  real life. Start from one of four presets (I want real life, Bring on the drama, I want an easy life, I pull
  the strings), picked on the welcome screen or at the top of the tab, then dial anything up or down: how close you get with each companion (step it closer, set it,
  keep it there, never closer than, gentle cooling), whether they reply at their own pace, whether their days
  go off plan, how much drama there is, and Hidden values. Closeness can now be changed there for any
  companion, not only the one that's open.

## v0.6.1 (2026-10-10)

- **On their mind:** companions are "they" in the app's wording unless a character's own pronouns say otherwise.
- **ComfyUI launch scripts:** the launch button can run your own .bat/.cmd/.sh script as it is; plainer launch
  errors.
- **Faster catch-ups:** a month away with 25 companions catches up in about 3 s instead of 11, without "database
  is locked" errors meanwhile.
- **Service default:** blank model settings say the service you connect to picks the value.
- **Fixes:** memories kept when you switch worlds, evening-made companions get a home straight away, instant local
  replies retry a server that was still loading, profile tabs stay at the top, feed pictures keep faces in frame,
  friends' posts say whose friend they are, weekly backups start right away, the phone bottom bar fits.

## v0.6.0 (2026-10-09)

- **Worlds and personas:** each persona has worlds of their own, each with its own companions, town, chats
  and memories; existing data becomes the first world.
- **Bring your characters:** character cards (V1-V3 JSON/PNG, CHARX, Backyard, Pygmalion) and lorebooks
  (card, SillyTavern, NovelAI, Agnai, RisuAI) become a companion and keyword lore.
- **While you were away:** a rule-based catch-up after a few days away.
- **Launch your local models:** LM Studio, Ollama, KoboldCpp and ComfyUI from Settings, optionally at start.
- **Instant local replies** with llama-server slot saving; **automatic backups** of every world.
- **Remember this** on companion replies keeps what they said about themselves.

## v0.5.1 (2026-10-09)

- **Color schemes** from Prospero's Study (Ink, Slate, Umber, Moss, Wine, Ash) and a custom palette.
- **Number settings** use steppers, sliders and presets, save on change and stay within their limits.
- **Check for models** and rescans on return to the app; home folder shown as `~` in paths.
- **Paired phones** can add and manage hosted image services (keys only over Tailscale).
- Fixed: memories filed under the wrong companion after switching chats; stopped replies can be edited;
  PC-only messages say where to make the change.

## v0.5.0 (2026-10-09)

- **News travels:** news spreads one person a day; companions can text "Did you hear about…?"; Today
  shows who has heard.
- **Moods** for every companion, by rules; the cold shoulder in groups and an opt-in "People can walk out".
- **On their mind:** one private thought a day on Today.
- **Hidden values** in Settings > Life: moods, who heard the news and the odds stay hidden by default.
- **AI notices and crisis help:** first-run notice with an 18+ checkbox, an "AI can make mistakes" line
  in every chat, an app note with crisis lines when a message sounds like self-harm.
- **Record model calls** (Settings > Debug, off by default) with "Save for support".
- Release names carry a title (this one: "Word Gets Around"); a roadmap in the README.

## v0.4.0 (2026-10-09)

- **Everyone keeps living:** every companion lives their days; group chats start conversations.
- **Small world:** companions meet where their days take them; a weekly town paper on Today.
- **Consequence engine:** turnings decided from state with "Why it went this way" and a way to change
  them, lasting marks, user-action consequences, OOC odds; Life chapters every few months.
- **Voice notes:** built-in offline voice (about 378 MB on first use), or OpenAI, ElevenLabs, Google.
- **Sensible defaults:** everyday life events on, corrections apply at once, running jokes and circle
  fill themselves, rule-only background life, restores keep current settings.
- **Prompt caching** and small-model prompts; local background work waits for a pause in chat.

## v0.3.0 (2026-10-08)

- **Group chats:** several companions in one chat, each answering from what they know; secrets kept
  from those who mustn't know (set up from memories, editable, optional slip note); "how others see
  them" lines; two-way closeness between companions, their circle and townsfolk.
- **Every companion texts first** with one shared daily cap, a Chats list with unread counts per chat
  style, and openers at the times you usually show up.
- **Closeness controls:** step, set, cap and pre-set stages, shared moments, optional gentle cooling.
- **Branch from and edit any message;** the app's own notes get a box of their own.
- **Phone:** opt-in home Wi-Fi access, Tailscale checks and a backup address, press-and-hold actions.
- **Cities and errors:** Los Angeles built in, a city guide, plain-language errors, image model lists.

## v0.2.1 (2026-10-08)

- **Portable data:** Settings > Data shows where data lives and can move it into a Data folder beside
  the app.
- **Hardware check:** reads the graphics card and memory, says what local models fit, and warns about
  setups that will run badly (Settings, welcome screen, installer).
- **Chat status:** a line above the message box says what the reply is waiting on; failed or
  timed-out replies show at once with Retry; photos load with a blurry preview and Try again.
- **Timestamps** on messages and posts in every chat style.
- **NanoGPT** for chat models and pictures; image backends get an editable Connection panel.
- **Forgiving city import:** shared city files load despite small mistakes and keep new kinds of
  places, schools and jobs.
- **Fixes:** macOS "._" files on external drives broke the city catalog; reinstall rebuilds a broken
  .venv; errors name the log file. CI runs faster.

## v0.2.0 (2026-10-08)

- **Matchlight:** a dating app in the sidebar for meeting townsfolk and app-only singles; a match can
  become your companion. Personal ads or the town matchmaker in older eras.
- **Easier start:** model setup first, a quick start of name, age and where and when, character paste
  or card import, and life details behind Show details.
- **Helper sidecar:** an app-wide helper that proposes edits to character fields, replies and memories.
- **Profile** page with Messages, Posts and Character tabs, and a Message button.
- **Realism:** tracked wardrobe, consistent self-facts over months, corrections that stick everywhere,
  conflicts waiting in Character Studio, memory on by default, a daily sense of what's out and trending.
- **Townsfolk and names:** seed new townsfolk; about 100 names per decade for every culture and era.
- **Story mode** (optional, Settings > Advanced): a narrator for your own story, people-met list, dates.
- **Pictures:** Krea 2 prompt shaping, per-backend prompt style, NSFW switch for OpenRouter-style image
  APIs, ComfyUI model pickers, style LoRAs and sampler settings.
- **Models:** recall profiles of their own, Duplicate profile, Codex model list on Test connection.
- **Fixes:** Posts tab after Debug time, Home City showing only None, updating a ZIP copy, blank replies
  from thinking models, chat hover jump, panel spacing, and more. Scale results in docs/scale.md.

## v0.1.4 (2026-10-07)

- **Editable prompts:** Settings > Show advanced settings adds an Advanced tab to reword the core
  prompts, with defaults, placeholder checks and Reset to default.
- **Fixes from real-AI and browser test runs:** plain answers to OOC questions; no ((asides)) or
  "no real-time data" lines in character; OpenRouter 429 retried once; ESPN schedules and away games;
  more jobs and people details remembered; Help me write never writes JSON into a field; drafted homes
  match where they live and their rent; lowercase first texts; switching companions keeps the page;
  smaller Feed, Start over and life-event fixes.

## v0.1.3 (2026-10-07)

- **Fix:** every chat reply failed in v0.1.0 to v0.1.2 (a townsfolk lookup in the reply context).
  Unexpected reply failures are now logged.
- **Built-in recall:** the first model file found is preselected, a newly added model file shows up
  when you return to the window, the status reads "Loading the model…" right after you switch it on,
  and a model llama.cpp cannot load shows llama.cpp's reason.

## v0.1.2 (2026-10-07)

- **Send pictures in chat:** attach, paste or drop up to four pictures with a message, or send one on
  its own. They are shrunk and stripped of location data first. The model for **Seeing pictures** in
  Settings > Models (the conversation model unless you pick another) describes each picture once, so
  the companion sees it and remembers it later. A model that cannot look at pictures leaves it unseen:
  the companion says it would not load, and the real reason shows under the picture.
- **Built-in recall:** Settings > Models can run an embedding model on this PC with llama.cpp, apart
  from LM Studio, Kobold or Ollama, so recall finds related memories without an embeddings service. You
  download the model file (EmbeddingGemma 2 or Qwen3 Embedding 0.6B are suggested); llama.cpp
  downloads on request and is checked against a pinned checksum. It runs on the processor only and
  stops with the Companion. **Test recall** checks whatever does recall now.
- **Better recall with instruction-trained embedding models:** EmbeddingGemma, Qwen3 Embedding,
  nomic-embed-text, mxbai and Arctic now get the search instructions they were trained with. Their
  stored vectors are re-made once in the background.

## v0.1.1 (2026-10-07)

- **Form help:** plain-language helper text under fields whose effect is not obvious, and "?" tips
  next to technical ones (model sampling, MCP services, image backends). Tips open on hover, keyboard
  focus or tap, close with Escape, and are read out with their field by screen readers.
- **Accessibility:** a test now fails the build if an input, select, textarea or icon-only button has
  no label.

## v0.1.0 (2026-10-06), early beta

The first public release of Prospero's Companion: a companion with a simulated life of their own,
running on your own computer with the models you choose.

- **Conversation:** streaming replies, five chat styles (Feed, Bubbles, Community, Retro IM, Visual
  novel), search, retry and alternatives, timelines that branch from any message, pasted-link reading,
  web search on request, and staying in character (with `OOC:` for plain answers).
- **A simulated life:** weekly routine, hidden week-ahead plans, plans from chat that happen, weather,
  holidays, birthdays, money and budgets, home and belongings, a body that carries over, storylines
  with a drama slider, and days that go off plan. Built from data and templates; the model only
  phrases it.
- **People:** a family, friends, coworkers and friends of friends, ordinary townsfolk met around town,
  switching the main character to someone they've met, and a private social Feed.
- **Texting first:** check-ins, follow-ups and unprompted photos within daily limits and quiet hours;
  availability is never shown.
- **Memory:** opt-in automatic capture, a Memories page showing what the next reply uses, approvals for
  sensitive facts, conflicts that ask, closeness stages, and the people in your life.
- **Pictures:** selfies, photos, views and memes through Codex, ComfyUI or hosted APIs, with on-PC
  content routing that fails closed. Onboarding profile pictures.
- **Cities:** built-in real, public-domain and original cities, your own cities, private city packs,
  and cities that change over time.
- **Real-world context:** weather, a calendar of observances and seasons, and optional Local Pulse and
  Culture Pulse lookups.
- **Characters:** guided creation, a full editor, opt-in emotional traits, realistic names, import from
  Prospero's Study, Start over and Delete.
- **Setup:** a model per job, tabbed Settings, phone access over Tailscale with Web Push, backups and
  restore, safe upgrades, Debug time, Windows scripts and installer, Mac scripts.
