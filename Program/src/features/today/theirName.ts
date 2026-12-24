import { createContext, useContext } from 'react'
import { byFirstName } from './todayText'

/** The companion's full name, while Today is on screen. */
export const TheirName = createContext('')

/** Turns the app's own sentences ("Maya Brooks is planning to…") into ones that use the first name, as the rest of
 * Today does (Iris, 1.7.1). Diary lines are kept with the full name, which the models and the exports read. */
export function useFirstNames(): (text: string) => string {
  const name = useContext(TheirName)
  return (text) => byFirstName(text, name)
}
