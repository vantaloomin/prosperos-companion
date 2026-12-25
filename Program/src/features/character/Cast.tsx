import type { View } from '../../companion'
import type { CastMember } from '../../types'
import { Notice } from '../../components/Feedback'
import { useCast } from '../groups/groupState'
import { MainTag, MainTip } from './MainCompanion'
import { useMakeMain } from './useMakeMain'
import { useSwitchBack } from './useSwitchBack'
import { SectionFold } from './SectionFold'

/** Everyone in this world the user talks to: who the main companion is, a way to change it, and each one's chat. */
export function Cast({ go }: { go: (view: View) => void }) {
  const members = useCast().data?.members ?? []
  const { switchTo, busy, error } = useSwitchBack(go)
  const { make, busy: making, said } = useMakeMain(members)
  if (members.length < 2) return null
  const row = (member: CastMember) => (
    <li key={member.id} className="cast-row">
      <strong>{member.name}</strong>
      {member.main ? <span><MainTag /><MainTip id="main-companion-tip" /></span>
        : <button type="button" className="text-button" disabled={making} onClick={() => void make(member)}>Make main companion</button>}
      <button type="button" className="text-button" disabled={busy !== null} onClick={() => void switchTo(member.id)}>{busy === member.id ? 'Opening…' : 'Open chat'}</button>
    </li>
  )
  return (
    <SectionFold title="Your companions" className="form-stack">
      {said}
      <ul className="network-list">{members.map(row)}</ul>
      {error && <Notice tone="error">{error}</Notice>}
    </SectionFold>
  )
}
