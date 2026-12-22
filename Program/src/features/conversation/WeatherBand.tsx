import { weatherClass, type Weather } from './weather'

/**
 * The weather at the edge of a page: a soft band under the header, and one above the message box (none on a phone).
 * It has its own room, so it is never behind or over the words. Decoration only: the weather is said in words elsewhere.
 */
export function WeatherBand({ weather, at }: { weather: Weather | null; at: 'top' | 'bottom' }) {
  const tint = weatherClass(weather)
  return tint ? <div className={`weather-band weather-${at} ${tint}`} aria-hidden="true" /> : null
}
