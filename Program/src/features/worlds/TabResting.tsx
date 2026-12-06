import { useState } from 'react'
import { showTab } from './tabs'
import { MAIN_LINK, RESTING_LINE, restingTitle } from './tabsText'

/** The other tab once the copy of the app behind it has stopped (useResting): one line and the way back, under a
 * heading only a screen reader meets (Iris). */
export function TabResting({ main, world }: { main: string | null; world: string | null }) {
  const [blocked, setBlocked] = useState(false)
  return (
    <main id="main" className="welcome tab-resting">
      <h1 className="visually-hidden">{restingTitle(world)}</h1>
      <p role="status">{RESTING_LINE}</p>
      {main && (blocked
        ? <a className="text-button welcome-link" href={main}>{MAIN_LINK}</a>
        : <button type="button" className="text-button welcome-link" onClick={() => setBlocked(showTab(main, true).blocked)}>{MAIN_LINK}</button>)}
    </main>
  )
}
