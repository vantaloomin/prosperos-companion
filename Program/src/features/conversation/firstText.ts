import type { FirstWord } from '../../types'

/** Whose the first text is, and the button that makes it the other's. */
export function firstText({ who, chosen, no_number }: FirstWord, name: string): { line: string; swap: string; to: FirstWord['who'] } {
  if (who === 'you') {
    return { line: no_number ? `${name} doesn't have your number yet, so you text first.` : 'You text first.', swap: no_number ? `Give ${name} your number` : `Let ${name} text first`, to: 'them' }
  }
  return { line: chosen ? `${name} will text first, once they have a moment.` : `${name} may text first.`, swap: "I'll text first", to: 'you' }
}
