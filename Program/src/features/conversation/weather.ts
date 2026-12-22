import type { WorkspaceSettings } from '../../types'

/** The weather around the two of them while together in person (companion/life/sky.py): its sky, whether they are
 * indoors (it is outside the window, so fainter and still), and whether it is evening. */
export type Sky = 'clear' | 'cloudy' | 'overcast' | 'fog' | 'rain' | 'storm' | 'snow'
export interface Weather { sky: Sky; indoors: boolean; evening: boolean }

/** What the edges show: a tint for rain, storms, snow, fog, a grey sky or a clear evening. A clear day or a little
 * cloud is plain, as it should be. */
export type Tint = 'rain' | 'storm' | 'snow' | 'fog' | 'overcast' | 'clear-evening'

/** "Weather in chat" (Settings > General): on unless turned off. */
export function weatherOn(settings: Pick<WorkspaceSettings, 'show_weather'> | undefined): boolean {
  return settings?.show_weather !== false
}

export function tintOf(weather: Weather | null | undefined): Tint | null {
  if (!weather) return null
  if (weather.sky === 'clear') return weather.evening ? 'clear-evening' : null
  return weather.sky === 'cloudy' ? null : weather.sky
}

/** The classes of anything tinted for the weather (styles.css, "Weather at the edges"). */
export function weatherClass(weather: Weather | null | undefined): string {
  const tint = tintOf(weather)
  return tint ? `weather-${tint}${weather?.indoors ? ' weather-indoors' : ''}` : ''
}

/** What moves, outdoors only: from indoors the weather is the other side of the window, and still. */
export type Moving = 'rain' | 'storm' | 'snow' | 'fog'

export function movingOf(weather: Weather | null | undefined): Moving | null {
  const tint = tintOf(weather)
  return !tint || weather?.indoors || tint === 'overcast' || tint === 'clear-evening' ? null : tint
}

const WORDS: Record<Tint, string> = { rain: 'raining', storm: 'storming', snow: 'snowing', fog: 'foggy', overcast: 'overcast', 'clear-evening': 'clear evening' }

/** Retro IM's word in the title bar, the way an away message would say it. */
export function weatherWord(weather: Weather | null | undefined): string {
  const tint = tintOf(weather)
  return tint ? WORDS[tint] : ''
}
