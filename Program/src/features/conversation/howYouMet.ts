import type { CharacterDefinition } from '../../types'
import { givenName } from '../character/castText.ts'
import { stageNames } from '../character/definition.ts'

const CROSSED = /\bHas crossed paths with (.+?) ((?:once|twice|\d+ times)[^.,]*)(, and has heard about the user through \1)?/

/**
 * How the two of you know each other, for the start of a chat. The text saved for a companion speaks of "the user"
 * (companion/cast.py met_text, companion/back_when_rollback.py), so it is turned to speak to you. With none, how close
 * you start: "Just met".
 */
export function howYouMet(definition: Pick<CharacterDefinition, 'history_together' | 'relationship' | 'starting_closeness'>): string {
  const told = (definition.history_together ?? '').trim()
  if (!told) return stageNames(definition.relationship)[(definition.starting_closeness ?? 1) - 1] ?? ''
  return told
    // First names in the app's own line, and each name once (Iris).
    .replace(CROSSED, (_all, name: string, when: string, heard?: string) => `Has crossed paths with ${givenName(name)} ${when}${heard ? ', and has heard about the user through them' : ''}`)
    .replace(/\byou and the user\b/gi, 'The two of you')
    .replace(/\bnever met the user\b/gi, 'never met')
    .replace(/\bHas met the user\b/g, 'You have met')
    .replace(/\bthe user\b/gi, 'you')
    .replace(/\bthe two of them\b/gi, 'the two of you')
    .replace(/(^|[.] )Has /g, '$1They have ')
    .replace(/, and has heard\b/g, ', and have heard')
}
