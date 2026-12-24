import { useEffect, useState } from 'react'
import { weatherClass, type Weather } from './weather'
import { WeatherSides } from './WeatherMotion'

const LEAVING_MS = 2000

/** The last tint, for as long as it takes to fade once the sky is plain again. */
function useLeaving(tint: string): string {
  const [last, setLast] = useState(tint)
  if (tint && tint !== last) setLast(tint)
  useEffect(() => {
    if (tint || !last) return
    const timer = window.setTimeout(() => setLast(''), LEAVING_MS)
    return () => window.clearTimeout(timer)
  }, [tint, last])
  return tint ? '' : last
}

/**
 * The weather at the edge of a page: a soft band under the header.
 * It carries what moves in the margins beside the words, where there are any.
 * It has its own room, so it is never behind or over the words. Decoration only: the weather is said in words elsewhere.
 */
export function WeatherBand({ weather }: { weather: Weather | null }) {
  const tint = weatherClass(weather)
  const leaving = useLeaving(tint)
  if (leaving) return <div className={`weather-band ${leaving} weather-leaving`} aria-hidden="true" />
  return tint ? <div className={`weather-band ${tint}`} aria-hidden="true"><WeatherSides weather={weather} /></div> : null
}
