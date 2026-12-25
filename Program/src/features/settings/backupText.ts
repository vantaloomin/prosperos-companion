import type { BackupEntry } from '../../types'

export function backupSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

const KINDS: Record<BackupEntry['kind'], string> = {
  backup: 'Backup', 'pre-upgrade': 'Before an upgrade', 'before-reset': 'Before starting over', 'before-delete': 'Before deleting the companion', 'before-debug': 'Before debug time', auto: 'Automatic',
}

/** What a backup is and when it was made; names the ones the app made on its own. */
export function backupTitle(entry: BackupEntry, formatDate: (iso: string) => string): string {
  if (!entry.readable) return entry.name
  return `${KINDS[entry.kind]}, ${entry.created_at ? formatDate(entry.created_at) : entry.name}`
}

/** Its size, and whether it holds the reference pictures, on the quiet line under it. */
export function backupDetails(entry: BackupEntry): string {
  if (!entry.readable) return 'Cannot be read'
  const size = backupSize(entry.bytes)
  if (entry.kind !== 'backup') return size
  return `${size}, ${entry.datasets_included ? 'with' : 'without'} reference pictures`
}
