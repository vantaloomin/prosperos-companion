import assert from 'node:assert/strict'
import { test } from 'node:test'
import { backupDetails, backupSize, backupTitle } from '../../src/features/settings/backupText.ts'

const iso = (value: string) => value.slice(0, 10)

test('sizes read in the largest sensible unit', () => {
  assert.equal(backupSize(200), '1 KB')
  assert.equal(backupSize(5 * 1024 * 1024), '5.0 MB')
  assert.equal(backupSize(3 * 1024 * 1024 * 1024), '3.00 GB')
})

test('a backup says what it is and what it holds, and marks the ones the app made', () => {
  const backup = { name: 'companion-1.zip', bytes: 2048, kind: 'backup', readable: true, created_at: '2026-10-05T08:00:00Z', datasets_included: false } as const
  assert.equal(backupTitle(backup, iso), 'Backup, 2026-10-05')
  assert.equal(backupDetails(backup), '2 KB, without reference pictures')
  const upgrade = { name: 'pre-upgrade-1.zip', bytes: 2048, kind: 'pre-upgrade', readable: true, created_at: '2026-10-04T08:00:00Z' } as const
  assert.equal(backupTitle(upgrade, iso), 'Before an upgrade, 2026-10-04')
  assert.equal(backupDetails(upgrade), '2 KB')
  const deleted = { name: 'before-delete-1.zip', bytes: 2048, kind: 'before-delete', readable: true, created_at: '2026-10-06T08:00:00Z', datasets_included: true } as const
  assert.equal(backupTitle(deleted, iso), 'Before deleting the companion, 2026-10-06')
  assert.equal(backupDetails(deleted), '2 KB')
  const broken = { name: 'broken.zip', bytes: 9, kind: 'backup', readable: false } as const
  assert.equal(backupTitle(broken, iso), 'broken.zip')
  assert.equal(backupDetails(broken), 'Cannot be read')
})
