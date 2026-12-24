import { InfoTip } from '../../components/InfoTip'
import { ActionRow } from '../../components/Rows'
import { useCast } from '../groups/groupState'
import { MAIN_TIP, isMain, mainOf } from './mainText'
import { useMakeMain } from './useMakeMain'

/** Who the main companion is, in the same quiet tag everywhere: "Main" where there is little room (Iris). */
export function MainTag({ short }: { short?: boolean }) {
  return <span className="main-tag">{short ? 'Main' : 'Main companion'}</span>
}

/** On the Character page: whether they are the main companion, or the button that makes them it. Nothing with only one. */
export function MainRow({ id }: { id: string }) {
  const members = useCast().data?.members ?? []
  const { make, busy, said } = useMakeMain(members)
  const mine = members.find((member) => member.id === id)
  if (!mine || members.length < 2) return null
  return (<>
    {isMain(members, id)
      ? <ActionRow label="Main companion" tip={MAIN_TIP}><span className="subtle">Yes</span></ActionRow>
      : <ActionRow label="Main companion" sub={mainOf(members)?.name} tip={MAIN_TIP}>
        <button type="button" className="text-button" disabled={busy} onClick={() => void make(mine)}>Make main companion</button>
      </ActionRow>}
    <div className="main-said">{said}</div>
  </>)
}

export function MainTip({ id }: { id: string }) {
  return <InfoTip id={id} label="Main companion" text={MAIN_TIP} />
}
