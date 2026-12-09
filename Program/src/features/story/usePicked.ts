import { useState } from 'react'

/** Who is picked in the start-over checklist (StoryStartOver.tsx): nobody until the user picks them. */
export function usePicked() {
  const [picked, setPicked] = useState<string[]>([])
  const toggle = (key: string) => setPicked((now) => (now.includes(key) ? now.filter((item) => item !== key) : [...now, key]))
  return [picked, toggle] as const
}
