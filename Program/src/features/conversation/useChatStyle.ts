import { useQueryClient } from '@tanstack/react-query'
import { api } from '../../api'
import { COMPANION_KEY, SETTINGS_KEY, useWorkspaceSettings } from '../../companion'
import type { WorkspaceSettings } from '../../types'
import { chatStyleOf, keepsMyColours, retroDarkOn, soundsOn } from './chatStyles'
import { weatherChoices } from './weather'
import { storyStyleOf } from '../story/storyStyles'
import { ERA_WORDS_KEY } from '../world/eraWords'

/** The saved style, and a save that shows the change at once and puts the saved state back if it is refused. */
export function useChatStyle() {
  const client = useQueryClient()
  const settings = useWorkspaceSettings()
  const save = async (change: Partial<Pick<WorkspaceSettings, 'chat_style' | 'story_style' | 'chat_sounds' | 'chat_retro_dark' | 'color_scheme' | 'custom_palette' | 'theme' | 'period_words' | 'keep_my_colours' | 'show_weather' | 'weather_sound'>>) => {
    const before = client.getQueryData<WorkspaceSettings>(SETTINGS_KEY)
    if (before) client.setQueryData(SETTINGS_KEY, { ...before, ...change })
    try {
      client.setQueryData(SETTINGS_KEY, await api<WorkspaceSettings>('/settings', change, 'PUT'))
      // Retro IM has its own 2000s status lines (companion/life/status.py), so statuses are fetched again.
      if (change.chat_style) {
        void client.invalidateQueries({ queryKey: COMPANION_KEY })
        void client.invalidateQueries({ queryKey: ['chats'] })
      }
      // Period words change what the chat, posts and calls say (src/features/world/eraWords.ts).
      if (change.period_words !== undefined) {
        void client.invalidateQueries({ queryKey: ERA_WORDS_KEY })
        void client.invalidateQueries({ queryKey: COMPANION_KEY })
        void client.invalidateQueries({ queryKey: ['chats'] })
      }
      if (change.keep_my_colours !== undefined) void client.invalidateQueries({ queryKey: ['their-look'] })
      return null
    } catch (error) {
      if (before) client.setQueryData(SETTINGS_KEY, before)
      return error instanceof Error ? error.message : 'That setting was not saved.'
    }
  }
  return { style: chatStyleOf(settings.data), storyStyle: storyStyleOf(settings.data), scheme: settings.data?.color_scheme ?? 'ink', theme: settings.data?.theme ?? 'system', palette: settings.data?.custom_palette ?? null, sounds: soundsOn(settings.data), soundsSetting: !!settings.data?.chat_sounds,
    retroDark: retroDarkOn(settings.data), retroDarkSetting: !!settings.data?.chat_retro_dark, periodWords: settings.data?.period_words !== false,
    keepMyColours: keepsMyColours(settings.data), ...weatherChoices(settings.data), save }
}
