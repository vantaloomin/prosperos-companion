import { movingOf, type Weather } from './weather'

/** Two sparse layers of rain, snow or fog drifting at their own pace (styles.css, "Weather that moves"). Drawn by the
 * style sheet alone, so a hidden tab or less motion stops it with nothing left running here. */
export function WeatherMotion({ weather }: { weather: Weather | null }) {
  const moving = movingOf(weather)
  return moving ? <div className={`weather-motion moving-${moving}`}><i /><i /></div> : null
}

/** The same in the empty margins on each side of a reading column, on a screen wide enough to have them. It hangs from
 * the band under the header, and is never over or behind the column. */
export function WeatherSides({ weather }: { weather: Weather | null }) {
  if (!movingOf(weather)) return null
  return <div className="weather-sides"><div><WeatherMotion weather={weather} /></div><div><WeatherMotion weather={weather} /></div></div>
}
