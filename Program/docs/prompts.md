# Editable prompts

Power users can reword the core prompts the Companion sends to their models. In Settings, the
**Show advanced settings** switch under the tab list adds an **Advanced** tab. It is off by default
and remembered by the browser. Searching Settings for "prompt" finds the tab and turns the switch on.

The Advanced tab lists each prompt with what it is for, an edit box, the placeholders it must
keep, and **Reset to default**. Once a prompt is reworded, its default wording is shown under it
for comparison.

| Prompt | Used for | Default lives in |
| --- | --- | --- |
| Who the companion is | The opening of every chat reply and first text, before the character sheet | `GUIDANCE` in `companion/memory/context.py` |
| How the companion acts | After the character sheet: one behaviour line per personality slider away from the middle ([character-drafting.md](character-drafting.md#personality-sliders)) | `PERSONALITY` in `companion/memory/context.py` |
| Your history together | Opens the line-a-week (then month, then year) record of the whole relationship in every chat reply, built from what happened and the user's corrections in the scrapbook's "All of it" view | `INTRO` in `companion/memory/history.py` |
| How they sound | Opens up to three short excerpts of the companion's own earlier replies in every chat reply (two each in a group chat), so they keep their voice when the model changes. The app picks them from replies the user kept; "Pin their voice" in a reply's menu pins one | `INTRO` in `companion/memory/voice.py` |
| Texting first | Added when the companion writes first | `INSTRUCTION` in `companion/life/openers.py` |
| Voice notes | Added to a first text the app sends as a voice note ([voice-notes.md](voice-notes.md)) | `INSTRUCTION` in `companion/voice/notes.py` |
| Phrasing life events | Life sim moments into a sentence and a caption | `RULES` in `companion/life/synthesis.py` |
| Suggesting memories | The memory model's fact suggestions | `RULES` in `companion/memory/suggest.py` |
| Noting the companion's own facts | The memory model reading its replies for their people, team, work | `RULES` in `companion/memory/self_suggest.py` |
| Describing your pictures | The "Seeing pictures" model | `DESCRIBE` in `companion/pictures.py` |
| The Story narrator | Every reply in the Story tab, before the scene ([story.md](story.md)) | `NARRATOR` in `companion/story.py` |
| Companions in the Story | A companion's own line when the Story is where they are, before the scene and the story since they came in ([story.md](story.md#companions-in-the-scene)) | `RULES` in `companion/story_cast.py` |
| Group chats | Every group chat reply, before who is in the group and the chat so far ([group-chat.md](group-chat.md)) | `RULES` in `companion/groups.py` |
| Groups starting a conversation | Someone in a group shares something from their day on their own ([group-chat.md](group-chat.md)) | `INSTRUCTION` in `companion/group_openers.py` |
| Guests in group chats | Who a guest is, in their own reply: someone from a member's circle or around town ([group-chat.md](group-chat.md#guests)) | `SHEET` in `companion/group_guests.py` |
| Character drafting (5) | The quick start, "Help me write" and the paste box | `companion/prompts/character-*.md` ([character-drafting.md](character-drafting.md)) |
| Sidecar | The sidecar's replies and proposed changes ([sidecar.md](sidecar.md)) | `companion/prompts/sidecar.md` |
| Pictures: What pictures leave out | The negative prompt of every picture a model makes | `NEGATIVE` in `companion/images/prompts.py` |
| Pictures: How a picture opens | After the style line: a plain moment, a selfie, a view, an in-person scene | `OPENINGS` (`MOMENT` and `FRAMINGS`) in `companion/images/prompts.py` |
| Pictures: Camera details | The camera line that ends a photographic picture, per kind of shot | `CAMERAS` in `companion/images/prompts.py` |
| Pictures: Faces for each mood | "Her face shows ..." for the moment's mood | `EXPRESSIONS` in `companion/images/prompts.py` |
| Pictures: What each activity looks like | What they are doing in a picture of a moment of their day | `PICTURES` in `companion/images/prompts.py` |

The Pictures entries are pieces, not whole prompts: the rule-based picture prompt builder strings them
together with the style line (Settings > Pictures), the looks and the moment. The lists are one
`name: words` line per entry; every name stays, a line's words may be left empty, and a line may use any
of the list's placeholders or none. A name a newer default adds uses its default words until the user
saves the list again. The builders read the user's wording while they build a request
(`prompt_library.reading`), so outside one the pieces are the defaults. A world set in a past decade
keeps that decade's own opening and camera (`companion/world/decades.py`).

`companion/prompt_library.py` is the list. Defaults are read from the constants above when needed,
so changing one in code is the new default at once. The constants are written for `str.format`;
the library shows and fills them in the `{{placeholder}}` form the drafting files already use.

## How a chat reply's prompt is laid out

Every chat reply, first text and group chat reply is built so that most of it is the same as the request
before it. Local servers (llama.cpp, LM Studio, Ollama, KoboldCpp) and hosted providers can then reuse the work
they already did on that part (prompt caching), so a reply starts sooner and costs less. It is also easier on
small local models, which follow facts best when they sit right next to the message they answer.

1. **The system prompt**: who the companion is (the prompt above; in their own chat, while Settings > Realism >
   Adult side of life is on and they read as an adult, followed by the adults-only setting line `SETTING` in
   `companion/world/intimacy.py`), then the sections that change rarely, in
   `HEADINGS` in `companion/memory/context.py`: the user's persona, always-on lore, home, the circle, how close you are and your history together (a line a week lately, a month or a year further back; it changes once a week), the year in a world that runs in a past year (the month and how people keep in touch then; it changes once a month), today's calendar, weather, money and housework, then what
   grows during a chat: a few lines of their own earlier replies, from before the conversation sent with the reply
   (`companion/memory/voice.py`; the pick only changes when the conversation's first message moves or a pin
   changes), then memories, what they have said about themselves, plans, recent life.
2. **The conversation**: at least the last 20 messages. Its first message moves forward 12 messages at a time,
   not one, so the start of the conversation stays the same for several replies; older messages stay recallable.
3. **The notes for this reply**, in front of the latest message (`NOW` in `context.py`), between two lines in
   square brackets: the time and what the companion is doing right now, what the people in their life are up
   to, what they have on, how this reply is written (their texting habits, or out loud on a call and in person: the
   system prompt stays the same between the two), lorebook entries whose keywords just came up, the "you keep repeating" nudge, recalled memories, lookups, and anything saved since
   the conversation's first message (marked "new in this conversation"; it joins the system prompt when that
   first message moves on). A busy note, an out-of-character note or a reminder for a redraft is added here too.

The notes are never saved with the message. A new section belongs in the system prompt only if it stays the same
from one reply to the next; anything that changes with the time of day or with the message goes in `NOW`.

Claude (Anthropic, or `anthropic/` models on OpenRouter) caches only what a request marks, so those requests mark
the system prompt and the message before the latest one. A companion's own system prompt is marked in up to three
pieces (`companion/prompt_pieces.py`): who they are, their daily life, and what a chat adds to, so a new memory makes
only the last piece new. Those pieces are kept for an hour, everything else for five minutes. OpenAI's models from
GPT-5.6 on get the same pieces as a developer message with marks of their own, and marks on the user's last two turns
before the latest one. Other providers cache on their own.

A companion's reply in a group chat ([group-chat.md](group-chat.md#building-one-speakers-prompt)) on
a hosted model opens with the same character and sections as their own chat, so the two share that part; the group's
rules come after it, and what was said goes with the turn. In the Story the scene's rules stay in front: with them
after the character, a small model gave away what it was told to keep from someone there more often (13 of 150 turns
against 4 of 150, A/B 2026-12-24).

Story follows the same rule (`companion/story.py`, `companion/story_cast.py`). The narrator's system prompt is its
rules alone; the scene (the place, the clock, who is here) is a note with the user's latest line, so the story so far
reads the same as it did a line ago. A companion's system prompt is the scene rules and their own sections; the scene
and what has been said so far come with their turn. On a long world this took a Story line with a companion there
from about 8.5 cents to about 2.5 on Claude Sonnet (A/B 2026-11-27).

The "Right now you are" line names bedtime when it is within 30 minutes ("free, until you go to bed at 01:30") and says
so when they are still up past it because the two of you are talking (`right_now_text` in `context.py`,
`companion/life/waking.py`). Wording test on Claude Haiku 5.5 and Sonnet 5.6 (2026-12-22, 240 replies, five late-night
scenes): outside the scene where the user is upset, they showed they were about to sleep in 55 of 64 texts, 41 before,
and in all 16 a minute before bedtime, 10 before. Adding "say goodnight before you go" made them end the talk in 47 of
64, against 21, so the line gives only the fact.

## Storage and updates

A rewording is kept in `prompt_overrides` (name, text, the default it replaced, time), so it
travels with backups and survives updates. Saving the default wording unchanged removes the row.
When an update changes a default the user had reworded, their wording stays in use and the prompt
is marked **New default** with a note, until they reset or save again.

## What a rewording cannot break

Saving is refused, with a message naming the problem, when the wording:

- drops a placeholder the app fills in,
- uses a `{{placeholder}}` the app does not fill in (a typo such as `{{nmae}}`), or
- writes a placeholder with single braces, such as `{name}`.

Only the wording is editable. These stay code and run whatever a prompt says: the in-character
sentence filter and retry (`companion/in_character.py`), OOC handling, the NSFW check before
image generation, and the validation of every model reply (drafts, life phrasing and memory
suggestions in the wrong shape are discarded as before). Image generation prompts and the
in-character retry reminder are not editable.
