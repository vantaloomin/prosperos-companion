import { readyModel } from './justReady'

/** "Claude Sonnet 5.6 is ready", over the create page right after the model is set up. */
export function ReadyLine() {
  const name = readyModel()
  return name ? <p className="ready-line subtle" role="status">{name} is ready</p> : null
}
