import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import type { View } from '../../companion'
import type { Companion, Connection } from '../../types'
import { FirstText } from './FirstText'
import { howYouMet } from './howYouMet'
import { usePortrait } from './portrait'

/** Shown before the first message: who they are and how you know each other. A model to answer is the one thing a chat
 * needs, so a line says so until there is one; their home and routine are on their Character page. */
export function GettingStarted({ companion, go }: { companion: Companion; go: (view: View) => void }) {
  const portrait = usePortrait()
  // Shares the Settings cache entry, so a connection saved there takes the line away here.
  const connection = useQuery({ queryKey: ['connection'], queryFn: () => api<{ connection: Connection | null }>('/connection').then((data) => data.connection) })
  const { name, definition } = companion.version
  const about = definition.identity.trim() || definition.personality.trim()
  const met = howYouMet(definition)
  return (
    <section className="getting-started" aria-labelledby="getting-started-heading">
      {portrait ? <img className="portrait" src={portrait} alt="" /> : <span className="portrait" aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>}
      <h2 id="getting-started-heading">{name}</h2>
      {about && <p className="start-about">{about}</p>}
      {met && <p className="start-met">{met}</p>}
      <FirstText key={companion.id} companion={companion} />
      {connection.isSuccess && !connection.data && <p className="start-model">Connect a text model · <button type="button" className="text-button" onClick={() => go('settings/models')}>Open Settings</button></p>}
    </section>
  )
}
