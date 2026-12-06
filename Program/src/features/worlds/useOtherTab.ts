import { useWorkspaceSettings } from '../../companion'

/** Whether this page is the user's other tab: a second copy of the app serves it, holding one world of its own
 * while the main tab keeps another (companion/tabs.py). */
export function useOtherTab(): boolean {
  return !!useWorkspaceSettings().data?.other_tab
}
