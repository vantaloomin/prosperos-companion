import { useState } from 'react'
import { showTab } from './tabs'
import { MAIN_LINK, RESTING_LINE } from './tabsText'

/** The other tab once the copy of the app behind it has stopped (useResting): one line and the way back (Iris). */
export function TabResting({ main }: { main: string | null }) {
  const [blocked, setBlocked] = useState(false)
  return (
    <main id="main" className="welcome tab-resting">
      <p role="status">{RESTING_LINE}</p>
      {main && (blocked
        ? <a className="text-button welcome-link" href={main}>{MAIN_LINK}</a>
        : <button type="button" className="text-button welcome-link" onClick={() => setBlocked(showTab(main, true).blocked)}>{MAIN_LINK}</button>)}
    </main>
  )
}
