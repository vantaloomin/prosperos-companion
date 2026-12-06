import type { BackgroundMood, GroupMood } from '../../types'

/** The "Their moods" slider's steps (Settings > Realism > In chat, companion/moods.py `level`). */
export const MOOD_LEVELS = [
  { label: 'Off', hint: 'Always even. Nothing colors their tone.' },
  { label: 'Light', hint: 'Mild moods that clear overnight.' },
  { label: 'True to life', hint: 'Big things linger a night or two. Under the mood of the moment sits a slower one with a cause: a slammed week, a cold, a sunny spell.' },
  { label: 'Deeply felt', hint: 'Moods linger a morning longer, and the slower one underneath sets in sooner.' },
]

export const MOOD_TIP = 'The app decides every mood and its cause. Hidden values > Show how they\'re feeling puts both on Today. How much your words can upset them stays with Rough patches.'

/** "Seems sad since Tuesday: Mira was laid off." A mood that began before today says since when (companion/moods.py `view`). */
export function feelingText(feeling: GroupMood): string {
  if (feeling.feeling === 'calm') return ''
  const since = feeling.since ? ` since ${weekday(feeling.since)}` : ''
  return `${feeling.text}${since}${feeling.reason ? `: ${feeling.reason}` : ''}.`
}

/** "Underneath, worn down: a slammed week at work." Alone, with no mood of the moment over it: "Worn down lately: …"
 * (companion/life/background_mood.py). */
export function backgroundText(background: BackgroundMood | null | undefined, calm: boolean): string {
  if (!background) return ''
  const label = background.label
  return calm ? `${label.charAt(0).toUpperCase()}${label.slice(1)} lately: ${background.reason}.` : `Underneath, ${label}: ${background.reason}.`
}

/** The weekday of a local date ("2026-10-06" is a Tuesday wherever it is read). */
function weekday(day: string): string {
  return new Intl.DateTimeFormat('en-US', { weekday: 'long', timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`))
}
