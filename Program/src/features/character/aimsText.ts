/** What they're working toward (companion/life/aims.py): one long aim per companion that moves in stages. */
import type { Aim, AimStep, AimsView, PastAim } from '../../types'

export const AIMS_KEY = ['working-toward']
/** The longest aim the player can write (companion/life/aim_changes.py MOST_WORDS). */
export const AIM_LENGTH = 120

/** Settings > Realism > Their life > What they're working toward: how its progress goes. */
export const AIM_LEVELS = [
  { value: 0, label: 'Off', hint: 'Nobody is working toward anything in particular.' },
  { value: 1, label: 'Light', hint: 'Steady progress, no setbacks, never given up.' },
  { value: 2, label: 'True to life', hint: 'Progress comes in spurts with slow stretches, and now and then a setback holds it in place.' },
  { value: 3, label: 'Dramatic', hint: 'Bigger swings. A setback can cost a stage, and they may give it up for something else.' },
]

/** A capital for a line of its own: "A place of their own", "Halfway there". */
export function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** The fold row's value: how far along they are, or that nothing is on their mind. */
export function aimValue(view: AimsView): string {
  return view.aim ? capital(view.aim.stage_text) : 'Nothing right now'
}

/** "October 2026" for when they set their mind on it. */
export function aimMonth(value: string): string {
  return new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
}

/** Short dates for the Lately list: "Oct 5". */
export function aimDate(value: string): string {
  return new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** Under the aim: its kind, since when, and a setback holding it. */
export function aimMeta(aim: Aim): string[] {
  const parts = [aim.kind_label, `since ${aimMonth(aim.since)}`]
  return aim.on_hold ? [...parts, 'held up for now'] : parts
}

/** Why the stage is where it is: a rule the player can't see, so it is the row's tip. */
export function stageTip(aim: Aim): string {
  return aim.moves
    ? 'It moves when something real in their life helps it along. You can set it yourself, but they only bring up a stage they reached on their own.'
    : 'Nothing in their days moves this one on, so it stays where you set it.'
}

/** A line of the Lately list, on their own page so without their name: "Wrapped up the ward audit, and it went
 * well." or "You set it to halfway there." */
export function latelyLine(step: AimStep): string {
  if (step.by_you) return `You set it to ${step.text}.`
  const text = step.text.trim()
  return `${capital(text)}${/[.!?]$/.test(text) ? '' : '.'}`
}

const ENDINGS: Record<PastAim['status'], string> = { achieved: 'Got there', ended: 'Let go', given_up: 'Gave it up', cleared: 'Cleared' }

/** How an earlier aim ended, with its month: "Got there · March 2026". */
export function pastMeta(past: PastAim): string {
  return `${ENDINGS[past.status]} · ${aimMonth(past.ended_on)}`
}

/** What the Undo line says of the aim the player just ended, or null when there is nothing to undo. */
export function undoLine(view: AimsView): string | null {
  const ended = view.past.find((past) => past.id === view.undo)
  if (!ended) return null
  if (view.aim) return `Picked in place of ${ended.text}.`
  return ended.status === 'achieved' ? `They got there: ${ended.text}.` : `They let go of ${ended.text}.`
}

/** The earlier aims listed under the fold: not the one the Undo line is about. */
export function earlier(view: AimsView): PastAim[] {
  return view.past.filter((past) => past.id !== view.undo)
}
