import { useWorkspaceSettings } from '../../companion'
import { useWhere } from './useWhere'
import { weatherOn, type Weather } from './weather'

/** The weather around the two of you right now, or null while apart, on a call, or with "Weather in chat and Story" off. */
export function useChatWeather(): Weather | null {
  const where = useWhere().data
  return useShownWeather(where?.weather)
}

/** This weather, or none with the switch off. The Story page gives its scene's. */
export function useShownWeather(weather: Weather | null | undefined): Weather | null {
  const on = weatherOn(useWorkspaceSettings().data)
  return (on && weather) || null
}
