import type { Pin } from './mapText'

/**
 * Pin glyphs, all one size: the shape carries the meaning, never only the shade (Iris's map spec). A house is a home
 * you go to (theirs, or yours on a filled badge), a person someone else's; a star is a usual place, and the drop pin
 * is where the story is. Outline paths in a 24px box.
 */
const HOUSE = '<path d="M4 11.5 12 5l8 6.5V20h-5v-5H9v5H4z"/>'
const PERSON = '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>'
const CASE = '<rect x="4" y="8" width="16" height="11" rx="2"/><path d="M9 8V6.5A1.5 1.5 0 0 1 10.5 5h3A1.5 1.5 0 0 1 15 6.5V8"/>'
const STAR = '<path d="m12 2.5 2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z"/>'
const DROP = '<path fill-rule="evenodd" d="M12 1.5a8 8 0 0 0-8 8c0 5.6 8 13 8 13s8-7.4 8-13a8 8 0 0 0-8-8Zm0 5a3 3 0 1 1 0 6 3 3 0 0 1 0-6Z"/>'
const DOT = '<circle cx="12" cy="12" r="6"/>'

export const PIN_SHAPES: Record<Pin | 'place', string> = {
  home: HOUSE, yours: HOUSE, known: PERSON, work: CASE, usual: STAR, scene: DROP, recent: DOT, place: DOT,
}

export function pinMarkup(pin: Pin | 'place'): string {
  return `<svg viewBox="0 0 24 24" aria-hidden="true">${PIN_SHAPES[pin]}</svg>`
}
