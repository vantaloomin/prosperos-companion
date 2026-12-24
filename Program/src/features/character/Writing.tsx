import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { LoaderCircle } from 'lucide-react'
import { api } from '../../api'
import type { Connection } from '../../types'
import { runsHere, waited } from './drafting'

/** A wait on the text model: something that moves, how long it has been, and Cancel. The count is for the eye only. */
export function Writing({ label, onCancel }: { label: string; onCancel: () => void }) {
  const connection = useQuery({ queryKey: ['connection'], queryFn: () => api<{ connection: Connection | null }>('/connection').then((data) => data.connection) })
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const from = Date.now()
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - from) / 1000)), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const local = connection.data ? runsHere(connection.data.base_url) : false
  return (
    <div className="notice writing">
      <LoaderCircle aria-hidden="true" />
      <span><span role="status">{label}</span> <span className="subtle" aria-hidden="true">{waited(seconds)}</span>
        <br /><small className="subtle">{local ? 'A model on this computer can take a minute or two.' : 'This usually takes under a minute.'}</small></span>
      <button type="button" className="text-button" onClick={onCancel}>Cancel</button>
    </div>
  )
}
