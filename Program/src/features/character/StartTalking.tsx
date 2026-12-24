import type { View } from '../../companion'
import { Notice } from '../../components/Feedback'
import { useStartWith } from './useSwitchBack'

interface Props {
  townKey: string
  /** Their first name, as the server gives it: "Miss Fortune" is not "Miss". */
  name: string
  go: (view: View) => void
  /** Where their profile opens: a match's page, else the page for anyone met. */
  page?: 'match' | 'cast'
  quiet?: boolean
}

/** The one way to start talking to someone who is not a companion yet, the same wherever they come up: one tap makes
 * them a companion and opens their chat, where it can be undone. Whoever is the main companion stays the main one
 * (Vanta, 2026-12-24), so nothing is asked; their profile can be read and changed first, or later. */
export function StartTalking({ townKey, name, go, page = 'cast', quiet = false }: Props) {
  const { startWith, busy, error } = useStartWith(go)
  return (<>
    <button type="button" className={quiet ? 'text-button' : 'button primary'} disabled={busy !== null} onClick={() => void startWith(townKey)}>{busy ? 'Starting…' : `Start talking to ${name}`}</button>
    <button type="button" className="text-button" disabled={busy !== null} onClick={() => go(`${page}/${encodeURIComponent(townKey)}`)}>Read their profile first</button>
    {error && <Notice tone="error">{error}</Notice>}
  </>)
}
