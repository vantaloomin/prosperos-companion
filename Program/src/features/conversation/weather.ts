import type { WorkspaceSettings } from '../../types'

/** The weather around the two of them while together in person (companion/life/sky.py): its sky, whether they are
 * indoors (it is outside the window, so fainter and still), and whether it is evening. */
export type Sky = 'clear' | 'cloudy' | 'overcast' | 'fog' | 'rain' | 'storm' | 'snow'
export interface Weather { sky: Sky; indoors: boolean; evening: boolean }

/** What the edges show: a tint for rain, storms, snow, fog, a grey sky or a clear evening. A clear day or a little
 * cloud is plain, as it should be. */
export type Tint = 'rain' | 'storm' | 'snow' | 'fog' | 'overcast' | 'clear-evening'

/** "Weather in chat and Story" (Settings > General): on unless turned off. */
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

/** "With sound", nested under it: off unless turned on, and off with it. */
export function weatherSoundOn(settings: Pick<WorkspaceSettings, 'show_weather' | 'weather_sound'> | undefined): boolean {
  return weatherOn(settings) && !!settings?.weather_sound
}

/** The two switches as they are set, for Settings. */
export function weatherChoices(settings: Pick<WorkspaceSettings, 'show_weather' | 'weather_sound'> | undefined) {
  return { weather: weatherOn(settings), weatherSound: !!settings?.weather_sound }
}

/** What the weather sounds like: how much rain and how much wind (0 to 1), whether it thunders, and whether it is
 * heard through a wall. Fog, cloud and clear skies are quiet. */
export interface Heard { rain: number; wind: number; thunder: boolean; muffled: boolean }

export function heardOf(weather: Weather | null | undefined): Heard | null {
  if (!weather) return null
  const muffled = weather.indoors
  if (weather.sky === 'rain') return { rain: 0.8, wind: 0.15, thunder: false, muffled }
  if (weather.sky === 'storm') return { rain: 1, wind: 0.6, thunder: true, muffled }
  if (weather.sky === 'snow') return { rain: 0, wind: 0.35, thunder: false, muffled }
  return null
}

const WORDS: Record<Tint, string> = { rain: 'raining', storm: 'storming', snow: 'snowing', fog: 'foggy', overcast: 'overcast', 'clear-evening': 'clear evening' }

/** Retro IM's word in the title bar, the way an away message would say it. */
export function weatherWord(weather: Weather | null | undefined): string {
  const tint = tintOf(weather)
  return tint ? WORDS[tint] : ''
}
