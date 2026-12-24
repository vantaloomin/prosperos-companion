/** Settings is split into tabs; this lists them, what each holds, and the words a search finds them by. */

export type SettingsTab = 'general' | 'models' | 'realism' | 'world' | 'memory' | 'pictures' | 'devices' | 'data' | 'advanced'

/** Tabs from before 1.3 (twelve, now eight and Advanced): an old link or bookmark opens the tab that holds them now. */
const MOVED: Record<string, SettingsTab> = { life: 'world', lookups: 'world', images: 'pictures', notifications: 'devices', phone: 'devices', debug: 'data' }

export interface SettingsSection {
  /** The id of the section's heading, used to land on it from a search result. */
  heading: string
  title: string
  keywords: string
  /** Not in the user's other tab (see `mainOnly` on a tab). */
  mainOnly?: boolean
}

export interface SettingsTabInfo {
  id: SettingsTab
  label: string
  /** Shown before a companion exists. Everything else needs a workspace to change. */
  withoutCompanion?: boolean
  /** Hidden on a paired phone: the Companion only allows it from the PC (companion/phone/access.py). */
  pcOnly?: boolean
  /** Hidden in the user's other tab (two worlds open at once, companion/tabs.py): what it sets belongs to the whole
   * app, and the copy behind the other tab takes it from the main one each time its world is opened. */
  mainOnly?: boolean
  /** Listed last, under a line, for power users. */
  advanced?: boolean
  sections: SettingsSection[]
}

export const SETTINGS_TABS: SettingsTabInfo[] = [
  {
    id: 'general', label: 'General', sections: [
      { heading: 'time-heading', title: 'Your time', keywords: 'timezone time zone clock date quiet hours pc temperature celsius fahrenheit degrees units' },
      { heading: 'appearance-heading', title: 'Chat style', keywords: 'appearance layout chat style look feed bubbles texting community avatars retro im messenger visual novel portrait sounds sound volume mute weather rain snow fog wind thunder period words era letters telephone old-fashioned' },
      { heading: 'story-style-heading', title: 'Story style', keywords: 'story style look page book script play screenplay text adventure typewriter narrator' },
      { heading: 'colors-heading', title: 'Colors', keywords: 'color colors colour colours dark mode light mode night black white theme themes appearance scheme palette contrast background ink slate umber moss wine ash paper custom accent' },
      { heading: 'device-look-heading', title: 'On this device', keywords: 'font fonts text size letters bigger larger smaller zoom scale reading readable typeface dyslexia dyslexic opendyslexic atkinson accessibility appearance motion animation animations' },
      { heading: 'activity-heading', title: 'Pause', keywords: 'pause paused resume stop freeze turn off break' },
      { heading: 'background-heading', title: 'Background activity', keywords: 'background running open simulation' },
      { heading: 'ooc-heading', title: 'Out-of-character messages', keywords: 'ooc out of character out-of-character sidecar brackets parentheses markers aside' },
      { heading: 'updates-heading', title: 'Updates', mainOnly: true, keywords: 'update updates upgrade check for updates new version latest release download github about discord community help support feedback bug report contact' },
    ],
  },  {
    id: 'models', label: 'Models', withoutCompanion: true, mainOnly: true, sections: [
      { heading: 'models-heading', title: 'Your models', keywords: 'model connection provider api key openai anthropic openrouter google local kobold codex profile chat life memory drafting recall temperature password token cost price credits usage spending ai llm claude gpt gemini slow' },
      { heading: 'routes-heading', title: 'Which model does what', keywords: 'job jobs conversation life phrasing memory suggestions drafting sidecar pictures mix rotate rotation random in turn world own model' },
      { heading: 'recall-profiles-heading', title: 'Finding memories', keywords: 'recall embedding embeddings semantic memory search ollama lm studio openai nomic qwen gemma profile' },
      { heading: 'recall-heading', title: 'Finding memories, built in', keywords: 'recall embedding embeddings semantic llama.cpp llama-server gguf gemma embeddinggemma qwen local memory search' },
      { heading: 'voice-heading', title: 'Voice notes', keywords: 'voice voices voice notes audio speech tts text to speech kokoro sherpa openai elevenlabs google accent preview' },
      { heading: 'hardware-heading', title: 'This computer', keywords: 'hardware graphics card gpu vram memory ram nvidia fit warning slow local sign-in sign in account claude code codex' },
      { heading: 'local-programs-heading', title: 'Local programs', keywords: 'launch start open run lm studio ollama kobold koboldcpp comfyui local program auto start boot' },
    ],
  },  {
    // Every setting that dials real life down or off, in one place (Vanta, 2026-10-10).
    id: 'realism', label: 'Realism', sections: [
      { heading: 'presets-heading', title: 'Start from', keywords: 'realism realistic preset presets template templates difficulty easy life real life drama pull the strings control everything mode' },
      { heading: 'pace-heading', title: 'Their days', keywords: 'realism realistic their moods mood linger lingering background feelings deeply felt even pace paced replies reply typing typing dots read receipts speed faster slower delay seen right away instant busy later asleep wait wake waking woke wake up time zone night off plan day shifts late plans fall through surprise drama dramatic storylines soap opera quiet events eventful how much happens more fewer this world each world per world alone looks change hair haircut trim colour color dye nails manicure tan glasses beard shave appearance style makeover guests guest group chat drop in plus-ones visitors reading watching listening books book shows tv series songs music on repeat pastimes hobbies hobby practice skill milestones lessons classes club give up dry spell working toward towards aim aims goal goals long-term dream dreams progress stage stages setback setbacks promotion big turns life chapters back to school course degree graduate career change retrain buy a place house mortgage retire retirement pension business shop start a business health condition diagnosis check-up caring care for a parent getting together meet up meetups dates moving on second place second location next place go on somewhere drinks after dinner moments when you are out moment band starts up walks in something happens on a date when you try something story tries attempt attempts fail fails failure works dice roll odds how hard the world is difficulty weather rain snow storms stormy fog sunny gentle forecast tomorrow climate' },
      { heading: 'love-heading', title: 'Love and friendship', keywords: 'realism realistic relationship pace steps couple exclusive open relationship i love you meet their people best friends friends fall for you crush rough patches rough patch falling out fall out tense apology apologise make up breaks breakups break up split ex exes' },
      { heading: 'home-life-heading', title: 'Around the home', keywords: 'realism realistic home life upkeep housework chores laundry dishes clutter mess messy tidy tidiness clean cleaning big clean spotless pets pet dog cat vet sick ill old age die death lifespan kitchen food cooking dinner meals groceries pantry run out staples takeout life admin errands paperwork dentist taxes lease appointments bills inspection' },
      { heading: 'closeness-settings-heading', title: 'Closeness', keywords: 'realism realistic closeness close stage level relationship friends set it to step closer back keep it at hold max maximum min minimum limit ceiling never closer than slow burn cooling silence' },
      { heading: 'adult-side-heading', title: 'Adult side of life', keywords: 'realism realistic adult adults nsfw 18 sex sexual sexuality orientation gay straight bisexual kink kinks fetish deviancy adventurous drive intimacy intimate bedroom' },
      { heading: 'hidden-values-heading', title: 'Hidden values', keywords: 'realism realistic hidden values show reveal mood moods feeling feelings news word gets around odds dice why it went secret secrets slip on their mind thoughts home numbers meters housework' },
    ],
  },  {
    id: 'world', label: 'World', sections: [
      { heading: 'life-heading', title: 'Life', keywords: 'life events pace themes days routine catch up catching up messages first text texts me first check in initiate' },
      { heading: 'cities-heading', title: 'Cities', keywords: 'city cities town places location home world pack country map create custom' },
      { heading: 'world-library-heading', title: 'Library', keywords: 'library book books novel script transcript wiki tiddlywiki epub reference passages lore neokosmos' },
      { heading: 'context-heading', title: 'Real-world lookups', keywords: 'weather search web links urls mcp tools news current' },
    ],
  },
  {
    id: 'memory', label: 'Memory', sections: [
      { heading: 'memory-heading', title: 'Memory', keywords: 'memory memories remember remembers forget forgets automatic sensitive private suggestions timelines privacy people family friends look back' },
      { heading: 'own-words-heading', title: 'Their own words', keywords: 'words wording phrases phrase repeat repeating repeats repetition ai-isms aiisms slop cliches cliche stock catchphrase catchphrases drop swap replace em dash dashes ban banned list caught keep dismiss' },
    ],
  },  {
    id: 'pictures', label: 'Pictures', mainOnly: true, sections: [
      { heading: 'images-heading', title: 'Images', keywords: 'image pictures photos comfyui krea codex nsfw adult backend selfie selfies photo camera meme memes gif gifs giphy generate generation art style shape portrait landscape' },
    ],
  },  {
    id: 'devices', label: 'Devices', sections: [
      { heading: 'notifications-heading', title: 'Notifications', keywords: 'notifications notification notify alerts popup desktop sound mute silence do not disturb lock screen quiet hours' },
      { heading: 'phone-heading', title: 'Phone access', mainOnly: true, keywords: 'phone mobile tailscale network remote away pair qr code device home screen install wifi wi-fi lan local network' },
    ],
  },
  {
    id: 'data', label: 'Data', pcOnly: true, mainOnly: true, sections: [
      { heading: 'data-folder-heading', title: 'Data folder', keywords: 'data folder directory location where files saved stored storage disk drive usb portable move external' },
      { heading: 'backup-heading', title: 'Backups', keywords: 'backup backups back up restore recover undo reset save copy data export archive automatic delete' },
      { heading: 'debug-heading', title: 'Debug time', keywords: 'debug test testing time travel jump skip ahead days fast forward speed accelerate spoof date clock' },
      { heading: 'model-calls-heading', title: 'Record model calls', keywords: 'log logs logging record recording full conversation conversations chats requests responses raw sent strange reply support troubleshoot delete look back second look recall' },
      { heading: 'townsfolk-mix-heading', title: 'Townsfolk mix', keywords: 'townsfolk mix ratio ratios shares population generation generate new world reseed gender women men nonbinary height build weight beard facial hair orientation sexuality gay lesbian bisexual straight adult side adventurous drive sliders' },
      { heading: 'debug-matches-heading', title: '100% Matchlight matches', keywords: 'matchlight dating app match matches 100% always like back every swipe test' },
    ],
  },
  {
    id: 'advanced', label: 'Advanced', withoutCompanion: true, advanced: true, sections: [
      { heading: 'prompts-heading', title: 'Prompts', keywords: 'advanced prompt prompts system instructions wording chat character in character first texts check-ins life phrasing memory suggestions pictures describe drafting help me write quick start power user' },
    ],
  },]

export function availableTabs(hasCompanion: boolean, onPhone = false, otherTab = false): SettingsTabInfo[] {
  const tabs = SETTINGS_TABS.filter((tab) => (hasCompanion || tab.withoutCompanion) && !(onPhone && tab.pcOnly) && !(otherTab && tab.mainOnly))
  return otherTab ? tabs.map((tab) => ({ ...tab, sections: tab.sections.filter((section) => !section.mainOnly) })) : tabs
}

/** The tab to show for a deep link: the one asked for (or the one an old tab moved into) when it is available, else
 * the first one. */
export function pickTab(requested: string | undefined, hasCompanion: boolean, onPhone = false, otherTab = false): SettingsTab {
  const tabs = availableTabs(hasCompanion, onPhone, otherTab)
  const wanted = requested && (MOVED[requested] ?? requested)
  return (tabs.find((tab) => tab.id === wanted) ?? tabs[0]).id
}

export interface SettingsMatch { tab: SettingsTabInfo; section: SettingsSection }

/** Sections whose title, tab or keywords contain every word of the query. */
export function searchSettings(query: string, hasCompanion: boolean, onPhone = false, otherTab = false): SettingsMatch[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return []
  return availableTabs(hasCompanion, onPhone, otherTab).flatMap((tab) => tab.sections
    .filter((section) => {
      const text = `${section.title} ${tab.label} ${section.keywords}`.toLowerCase()
      return words.every((word) => text.includes(word))
    })
    .map((section) => ({ tab, section })))
}


/** Things people look for in Settings that live on another screen (the style guide's "one place per thing"), so a
 * search still leads there. */
export interface ElsewhereMatch { title: string; place: string; view: 'worlds' | 'memories'; keywords: string; needsCompanion?: boolean
  /** What the screen opens at, kept in the history entry. */
  focus?: string }

export const ELSEWHERE: ElsewhereMatch[] = [
  { title: 'You here', place: 'Worlds', view: 'worlds', focus: 'persona', keywords: 'name my name me myself who i am persona profile account age birthday gender pronouns kind about you how you look picture avatar food diet allergy pets where you live home' },
  { title: 'Your worlds', place: 'Worlds', view: 'worlds', keywords: 'world worlds delete remove erase start over reset new game rename name switch copy persona personas just watch observer' },
  { title: 'Memories', place: 'their profile', view: 'memories', needsCompanion: true, keywords: 'memory memories delete remove erase forget edit correct fix wrong remember fact facts' },
]

/** The entries on other screens whose title, place or keywords contain every word of the query. */
export function searchElsewhere(query: string, hasCompanion: boolean): ElsewhereMatch[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return []
  return ELSEWHERE.filter((item) => (hasCompanion || !item.needsCompanion)
    && words.every((word) => `${item.title} ${item.place} ${item.keywords}`.toLowerCase().includes(word)))
}

export type SettingsResult = { setting: SettingsMatch } | { elsewhere: ElsewhereMatch }

/** Everything a search finds, likeliest first: what is named like the words typed, then what lives on another screen
 * (someone typing "delete" means a world or a memory before a log file), then the other settings in page order. */
export function searchResults(query: string, hasCompanion: boolean, onPhone = false, otherTab = false): SettingsResult[] {
  const settings = searchSettings(query, hasCompanion, onPhone, otherTab)
  const typed = query.trim().toLowerCase()
  const named = (match: SettingsMatch) => match.section.title.toLowerCase().includes(typed)
  return [
    ...settings.filter(named).map((setting) => ({ setting })),
    ...searchElsewhere(query, hasCompanion).map((elsewhere) => ({ elsewhere })),
    ...settings.filter((match) => !named(match)).map((setting) => ({ setting })),
  ]
}
