import type { View } from '../../companion'
import { Notice } from '../../components/Feedback'
import type { SameAs } from '../../types'
import { useJoin, useStartWith } from './useSwitchBack'

interface Props {
  townKey: string
  /** Their first name, as the server gives it: "Miss Fortune" is not "Miss". */
  name: string
  go: (view: View) => void
  /** Where their profile opens: a match's page, else the page for anyone met. */
  page?: 'match' | 'cast'
  quiet?: boolean
  /** A companion who may be the same person: one button says so, instead of a second companion by that name. */
  sameAs?: SameAs | null
}

/** The one way to start talking to someone who is not a companion yet, the same wherever they come up: one tap makes
 * them a companion and opens their chat, where it can be undone. Whoever is the main companion stays the main one
 * (Vanta, 2026-12-24), so nothing is asked; their profile can be read and changed first, or later. */
export function StartTalking({ sameAs, ...props }: Props) {
  return sameAs ? <SamePerson {...props} sameAs={sameAs} /> : <Start {...props} />
}

type StartProps = Omit<Props, 'sameAs'>
const buttonClass = (quiet: boolean) => quiet ? 'text-button' : 'button primary'

function Start({ townKey, name, go, page = 'cast', quiet = false }: StartProps) {
  const { startWith, busy, error } = useStartWith(go)
  return (<>
    <button type="button" className={buttonClass(quiet)} disabled={busy !== null} onClick={() => void startWith(townKey)}>{busy ? 'Starting…' : `Start talking to ${name}`}</button>
    <button type="button" className="text-button" disabled={busy !== null} onClick={() => go(`${page}/${encodeURIComponent(townKey)}`)}>Read their profile first</button>
    {error && <Notice tone="error">{error}</Notice>}
  </>)
}

/** Someone met who shares a name with a companion made apart from them: one tap says they are the same person. Only the
 * user can know, so until then they are two. */
function SamePerson({ townKey, name, go, quiet = false, sameAs }: StartProps & { sameAs: SameAs }) {
  const { startWith, busy, error } = useStartWith(go)
  const { join, busy: joining, error: failed } = useJoin(go)
  const working = joining || busy !== null
  return (<>
    <button type="button" className={buttonClass(quiet)} disabled={working} onClick={() => void join(townKey, sameAs, name)}>{joining ? 'Joining…' : `Same person as your companion ${name}`}</button>
    <button type="button" className="text-button" disabled={working} onClick={() => void startWith(townKey)}>{busy ? 'Starting…' : `Start talking to this ${name}`}</button>
    {(error || failed) && <Notice tone="error">{error || failed}</Notice>}
  </>)
}
