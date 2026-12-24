import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { QrCode, RefreshCw } from 'lucide-react'
import { api } from '../../api'
import { useWorkspaceSettings } from '../../companion'
import { Notice } from '../../components/Feedback'
import { ActionRow, RowGroup, RowNote, SwitchRow, TitledRows } from '../../components/Rows'
import { SectionPending } from '../../components/SectionPending'
import { linkParts } from '../phone/pairing'
import { PHONE_ACCESS_KEY, PHONE_STATUS_KEY, usePhoneStatus, type PhoneAccess, type PhonePairing, type TailnetPhone } from '../phone/phoneAccess'

const formatDate = (iso: string | null) => iso ? new Date(iso).toLocaleString() : 'never'

const ABOUT = 'Use your companion from your phone, at home or away. Your PC has to be on for the phone to reach it, and nothing is opened to the internet or your router.'

/** Settings > Devices: share the Companion privately over Tailscale and pair phones (companion/phone/). */
export function PhoneSettings() {
  const status = usePhoneStatus()
  return status.data?.remote ? <ThisPhone /> : <OnThePc />
}

function ThisPhone() {
  const loraMaker = useWorkspaceSettings().data?.lora_maker
  const status = usePhoneStatus()
  const client = useQueryClient()
  const [error, setError] = useState('')
  const signOut = async () => {
    try {
      await api('/phone/sign-out', {})
      await client.invalidateQueries({ queryKey: PHONE_STATUS_KEY })
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'Signing out did not work.') }
  }
  return (
    <TitledRows id="phone-heading" title="Phone access" tip={`${pcOnly(loraMaker)} can only be changed on your PC. To keep the Companion on your home screen, use your browser’s Add to Home Screen.`}
      after={error && <Notice tone="error">{error}</Notice>}>
      <ActionRow label={`Paired as ${status.data?.device?.name ?? 'this phone'}`}><button type="button" className="text-button" onClick={() => void signOut()}>Sign out</button></ActionRow>
    </TitledRows>
  )
}

function OnThePc() {
  const client = useQueryClient()
  const access = useQuery({ queryKey: PHONE_ACCESS_KEY, queryFn: () => api<PhoneAccess>('/phone') })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pairing, setPairing] = useState<PhonePairing | null>(null)
  // Busy controls are marked, not disabled: disabling the focused control would drop keyboard focus.
  const run = async (action: () => Promise<void>) => {
    if (busy) return
    setBusy(true)
    setError('')
    try { await action() } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'That did not work. Try again.')
    } finally { setBusy(false) }
  }
  const change = (path: string) => run(async () => {
    client.setQueryData(PHONE_ACCESS_KEY, await api<PhoneAccess>(path, {}))
    setPairing(null)
  })
  const pair = () => run(async () => setPairing(await api<PhonePairing>('/phone/pairings', {})))
  const remove = (id: string) => run(async () => {
    const { devices } = await api<{ devices: PhoneAccess['devices'] }>(`/phone/devices/${encodeURIComponent(id)}`, undefined, 'DELETE')
    client.setQueryData<PhoneAccess>(PHONE_ACCESS_KEY, (old) => old && { ...old, devices })
  })
  if (!access.data) return <SectionPending queries={[access]} heading="phone-heading" title="Phone access" />
  const { enabled, devices, tailscale, lan } = access.data
  const canPair = (enabled && tailscale.running) || lan.enabled
  return (
    <TitledRows id="phone-heading" title="Phone access" tip={ABOUT} after={<>
      {error && <Notice tone="error"><Linked text={error} /></Notice>}
      {pairing && <PairingCode pairing={pairing} />}
      {devices.length > 0 && <PairedPhones devices={devices} busy={busy} remove={(id) => void remove(id)} />}
    </>}>
      <Anywhere access={access.data} busy={busy} onChange={(on) => void change(on ? '/phone/enable' : '/phone/disable')} check={() => void access.refetch()} />
      <HomeWifi lan={lan} busy={busy} onChange={(on) => void change(on ? '/phone/lan/enable' : '/phone/lan/disable')} />
      {canPair && <ActionRow label="Pair a phone"><button type="button" className="button" aria-disabled={busy} onClick={() => void pair()}><QrCode aria-hidden="true" />Show a code</button></ActionRow>}
    </TitledRows>
  )
}

/** Over Tailscale, at home or away, with the next step in view until it works. */
function Anywhere({ access, busy, onChange, check }: { access: PhoneAccess; busy: boolean; onChange: (on: boolean) => void; check: () => void }) {
  const waiting = !access.enabled && !access.tailscale.running
  return <>
    <SwitchRow label="At home or away" checked={access.enabled} disabled={waiting || busy} onChange={onChange}
      extra={waiting ? <button type="button" className="text-button row-link" aria-disabled={busy} onClick={check}><RefreshCw aria-hidden="true" />Check again</button> : undefined}
      tip="Tailscale gives the Companion a private https address that only your own devices can open." />
    <RowNote><Explanation access={access} /></RowNote>
  </>
}

function PairedPhones({ devices, busy, remove }: { devices: PhoneAccess['devices']; busy: boolean; remove: (id: string) => void }) {
  return (
    <RowGroup label="Paired phones">
      {devices.map((device) => (
        <ActionRow key={device.id} label={device.name} sub={`Paired ${formatDate(device.created_at)}, last used ${formatDate(device.last_seen_at)}`}>
          <button type="button" className="text-button" aria-disabled={busy} aria-label={`Remove ${device.name}`} onClick={() => remove(device.id)}>Remove</button>
        </ActionRow>
      ))}
    </RowGroup>
  )
}

/** The opt-in home-network listener: no Tailscale needed, but plain http, so only for a network you trust. The
 * warning stays in view, since it is what the choice is about. */
function HomeWifi({ lan, busy, onChange }: { lan: PhoneAccess['lan']; busy: boolean; onChange: (on: boolean) => void }) {
  return <>
    <SwitchRow label="On your home Wi-Fi" checked={lan.enabled} disabled={busy} onChange={onChange}
      tip={`Lets a paired phone on the same network open the Companion without Tailscale, on port ${lan.port}. Phones still need to pair, and the PC-only settings stay on this PC. Notifications need Tailscale.`} />
    <RowNote>
      <p>Only turn this on at home, on a network you trust. It is not encrypted, so anyone else on the same Wi-Fi could read your chats or copy a phone’s sign-in.</p>
      {lan.enabled && (lan.addresses.length > 0
        ? <p>The phone opens <strong>{lan.addresses[0]}</strong>{lan.addresses.length > 1 && <> (or {lan.addresses.slice(1).join(', ')})</>}. If your PC asks whether to let the Companion accept connections, allow it on private networks.</p>
        : <p>This PC does not seem to be on a home network right now. Connect it to your Wi-Fi or router, then open this page again.</p>)}
      {lan.enabled && !lan.running && <Notice tone="error">Home Wi-Fi access is switched on but not listening. Turn it off and on again; if it still fails, the message says why.</Notice>}
    </RowNote>
  </>
}

/** What only the PC can change; LoRA training is named only while the LoRA creator is switched on. */
function pcOnly(loraMaker?: boolean) {
  return `Models, backups, imports, ComfyUI and Codex image backends${loraMaker ? ', real-world lookup tools and LoRA training' : ' and real-world lookup tools'}`
}

function Explanation({ access: { enabled, address, tailscale } }: { access: PhoneAccess }) {
  const loraMaker = useWorkspaceSettings().data?.lora_maker
  if (!tailscale.installed) {
    return <p>First, install Tailscale on this PC and on your phone, and sign in to both with the same account. It is free for personal use. <a className="text-button" href={tailscale.install_url} target="_blank" rel="noreferrer">Get Tailscale</a></p>
  }
  if (!tailscale.running) return <p>Tailscale is installed but not connected. Open it on this PC and sign in, then check again.</p>
  if (!enabled) return <p>Tailscale is connected as <strong>{tailscale.name}</strong>. Turning this on asks Tailscale to share the Companion at https://{tailscale.name}.</p>
  return (
    <>
      <p>Your phone opens the Companion at <strong>{address}</strong>.{!tailscale.serving && ' Tailscale is not sharing it right now; turn this off and on again.'}</p>
      <PhonesOnTailnet phones={tailscale.phones} />
      {!tailscale.magic_dns && <Notice tone="warning"><Linked text={`MagicDNS is off for your tailnet, so a phone cannot find ${tailscale.name}. Turn it on under DNS in the Tailscale admin console, https://login.tailscale.com/admin/dns, or use the backup address when you pair.`} /></Notice>}
      <p>A paired phone can chat and use Today, the Feed, Memories and Character. {pcOnly(loraMaker)} stay on this PC.</p>
    </>
  )
}

/** The usual reason a phone opens the link and nothing loads: Tailscale is not on it, or is switched off. */
function PhonesOnTailnet({ phones }: { phones: TailnetPhone[] }) {
  if (phones.length === 0) {
    return <Notice tone="warning">No phone is signed in to your Tailscale account yet. Install the Tailscale app on your phone, sign in with the same account as this PC and switch it on. Without it, the phone cannot open the address.</Notice>
  }
  const names = (list: TailnetPhone[]) => list.map((phone) => phone.name).join(', ')
  const online = phones.filter((phone) => phone.online)
  if (online.length === 0) {
    return <Notice tone="warning">Tailscale is switched off on {names(phones)}. Open the Tailscale app on the phone and switch it on before you scan the code.</Notice>
  }
  const offline = phones.filter((phone) => !phone.online)
  return <p>Connected to Tailscale now: {names(online)}.{offline.length > 0 && ` Not connected: ${names(offline)}.`}</p>
}

function PairingCode({ pairing }: { pairing: PhonePairing }) {
  const tailnet = pairing.link !== pairing.lan_link
  return (
    <div className="phone-pairing" role="group" aria-label="Pairing code">
      {/* The QR code is drawn by the Companion itself (segno) from the link below. */}
      <div className="phone-qr" aria-hidden="true" dangerouslySetInnerHTML={{ __html: pairing.qr_svg }} />
      <div className="form-stack">
        <p>Scan this with your phone’s camera, or open <strong>{pairing.link}</strong> on the phone.</p>
        <p>Code: <strong className="phone-code">{pairing.code}</strong></p>
        <p className="subtle">It works once, until {new Date(pairing.expires_at).toLocaleTimeString()}.</p>
        <details className="phone-help">
          <summary>If nothing opens on the phone</summary>
          {tailnet ? (
            <ol>
              <li>Open the Tailscale app on the phone and check it is switched on and signed in to the same account as this PC.</li>
              <li>The first visit can take up to a minute while Tailscale sets up the secure address. Wait, then reload the page.</li>
              {pairing.backup_link && <li>Still nothing? Open <strong>{pairing.backup_link}</strong> on the phone instead. It skips the name lookup and works the same, except that phone notifications need the first address.</li>}
              <li>If only that backup address works, the phone looks up names without Tailscale. On Android, set Settings &gt; Network &amp; internet &gt; Private DNS to Automatic or Off. In the Tailscale app, keep Use Tailscale DNS on.</li>
              {pairing.lan_link && <li>At home, on the same Wi-Fi as this PC, the phone can also open <strong>{pairing.lan_link}</strong>.</li>}
            </ol>
          ) : <HomeWifiHelp />}
        </details>
      </div>
    </div>
  )
}

function HomeWifiHelp() {
  return (
    <ol>
      <li>Check the phone is on the same Wi-Fi as this PC, not on mobile data or a guest network.</li>
      <li>When the Companion started listening, Windows or macOS may have asked whether to allow it. Allow it on private networks, in Windows Security &gt; Firewall or macOS System Settings &gt; Network &gt; Firewall.</li>
      <li>Some routers keep devices on the Wi-Fi apart (often called AP or client isolation). Tailscale works there instead.</li>
    </ol>
  )
}

function Linked({ text }: { text: string }) {
  return <>{linkParts(text).map((part, index) => part.link ? <a key={index} className="text-button" href={part.text} target="_blank" rel="noreferrer">{part.text}</a> : <span key={index}>{part.text}</span>)}</>
}
