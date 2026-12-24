import type { View } from '../../companion'
import type { Connection } from '../../types'

export const WELCOME_LEDE = 'Someone with a home, a job, friends and days that go on without you. You text them, and they text you.'

/** The one main button says what happens next. `connection` is undefined while it is still loading; while a model
 * downloads, creating them is what comes next. */
export function nextStep(connection: Connection | null | undefined, downloading: boolean): { label: string; view: View; modelLess: boolean } | null {
  if (connection || downloading) return { label: 'Create your companion', view: 'character', modelLess: false }
  return connection === null ? { label: 'Get started', view: 'setup', modelLess: true } : null
}

/** Who writes their replies, in the user's words: the built-in model by its name, others by their profile's name. */
export const writesLine = (connection: Connection, builtin = '') => `${builtin || connection.name || connection.model} writes their replies`
