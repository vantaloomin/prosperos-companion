import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import type { StoryAround } from '../../types'

/** Who is where in the story's city (companion/story_around.py), read while the user is looking: with the place picker
 * or People you know open. It is read again whenever the story is. */
export function useStoryAround(looking = true) {
  return useQuery({ queryKey: ['story', 'around'], queryFn: () => api<StoryAround>('/story/around'), enabled: looking })
}
