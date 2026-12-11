/**
 * FIX-1 E4 (APPROVED 2026-12-02): the database is backed up before every update installs. The order, apart from the
 * updater plugin so it runs in a test: the backup first; the download and install only once it answered. A backup that
 * fails stops there and says so; the user may then update anyway (decided for the owner: an update a failed backup
 * would block forever is worse than one installed after a warning).
 */
export type UpdatePhase =
  | 'offer'
  | 'backing-up'
  | 'backup-failed'
  | 'downloading'
  | 'installing'
  | 'error'
  | 'hidden'
  /** UPDATE-1 U16: downloaded in the background; it installs when the window closes */
  | 'ready'
  /** UPDATE-1 U9: a required update could not be made; the app opened with Sync off */
  | 'required-failed'

export async function installAfterBackup(o: {
  backup: () => Promise<unknown>
  install: () => Promise<void>
  phase: (p: UpdatePhase, error?: string) => void
}): Promise<'installing' | 'backup-failed'> {
  o.phase('backing-up')
  try {
    await o.backup()
  } catch (e) {
    o.phase('backup-failed', e instanceof Error ? e.message : String(e))
    return 'backup-failed'
  }
  await o.install()
  return 'installing'
}
