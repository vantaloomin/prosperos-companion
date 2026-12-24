import { Secrets } from './Secrets'

/** Secrets as a page of its own, opened from the Chats list's + and from Today's header. */
export function SecretsPage({ onBack }: { onBack: () => void }) {
  return <div className="secrets-page"><Secrets onBack={onBack} /></div>
}
