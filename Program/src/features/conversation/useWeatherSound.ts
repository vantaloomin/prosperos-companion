import { useEffect } from 'react'
import { useWorkspaceSettings } from '../../companion'
import { heardOf, weatherSoundOn, type Weather } from './weather'
import { playWeather } from './weatherSound'

/** The sound of the weather around the two of you, with "With sound" on: it changes with the sky and with going in or
 * out, one fading as the next comes, and ends as you leave. */
export function useWeatherSound(weather: Weather | null) {
  const on = weatherSoundOn(useWorkspaceSettings().data)
  const sky = weather?.sky
  const indoors = !!weather?.indoors
  useEffect(() => {
    const heard = on && sky ? heardOf({ sky, indoors, evening: false }) : null
    return heard ? playWeather(heard) : undefined
  }, [on, sky, indoors])
}
