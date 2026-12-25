import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../../api'
import type { Discovery } from './discovery'
import type { ModelProfile, ProfileConfig } from './types'

/** The connection test: lists a service's models without generating anything. What is wrong with the key comes back
 * apart (`keyError`), to be said under the key box. */
export function useDiscovery(profile?: ModelProfile) {
  const [result, setResult] = useState<Discovery | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ text: string; key: boolean } | null>(null)
  const sequence = useRef(0)
  useEffect(() => () => { sequence.current++ }, [])
  const reset = () => { sequence.current++; setResult(null); setError(null); setBusy(false) }
  /** What the service listed, or null when the test failed or something changed meanwhile. */
  const connect = async (config: ProfileConfig, key: string): Promise<Discovery | null> => {
    const request = ++sequence.current
    setBusy(true); setError(null); setResult(null)
    try {
      const value = await api<Discovery>('/models/discover', { config, api_key: key.trim() || null, profile_id: profile?.id ?? null })
      if (request !== sequence.current) return null
      setResult(value)
      return value
    } catch (problem) {
      if (request === sequence.current) setError({ text: problem instanceof Error ? problem.message : 'The connection test failed.', key: problem instanceof ApiError && problem.code === 'key' })
      return null
    } finally { if (request === sequence.current) setBusy(false) }
  }
  return { result, busy, error: error && !error.key ? error.text : '', keyError: error?.key ? error.text : '', reset, connect }
}
