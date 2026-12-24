import type { StoryStyle, WorkspaceSettings } from '../../types'

/** How the Story's page looks: the same lines and the same actions in each (styles.css, "Story styles"). It is picked
 * apart from the chat style, whose looks imitate messaging apps. `rows` draws its small picture. */
export const STORY_STYLES: { id: StoryStyle; label: string; description: string; rows: string[] }[] = [
  { id: 'page', label: 'Page', description: 'A book page, with your lines set to the right.', rows: ['', 'r', ''] },
  { id: 'script', label: 'Script', description: 'Names in the margin, like a play.', rows: ['m', 'm', 'm'] },
  { id: 'adventure', label: 'Text adventure', description: 'A typewriter font, with your lines after a >.', rows: ['', 'g', ''] },
]

export function storyStyleOf(settings: Pick<WorkspaceSettings, 'story_style'> | undefined): StoryStyle {
  const chosen = settings?.story_style
  return STORY_STYLES.some((style) => style.id === chosen) ? chosen! : 'page'
}
