import { useWorkspaceSettings } from '../../companion'
import { useWhere } from './useWhere'
import { weatherOn, type Weather } from './weather'

/** The weather around the two of you right now, or null while apart, on a call, or with "Weather in chat" off. */
export function useChatWeather(): Weather | null {
  const where = useWhere().data
  const on = weatherOn(useWorkspaceSettings().data)
  return (on && where?.weather) || null
}
