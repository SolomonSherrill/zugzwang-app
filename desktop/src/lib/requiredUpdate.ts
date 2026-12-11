/**
 * UPDATE-1 D (UPDATES.md U9; APPROVED 2026-12-10): the required update, apart from the updater plugin so its order and its limits run
 * in a test. A beta build below the rules file's minimum version backs up (FIX-1 E4's order: the backup first), downloads, installs and
 * restarts before it opens. Every step has a time limit and a download that stops moving is given up on, so the app never waits
 * indefinitely: a failure opens the app with Sync off (the sidecar refuses Sync below the minimum: zugzwang/core/rules.py) and says why.
 */
export type RequiredPhase = 'checking' | 'backing-up' | 'downloading' | 'installing' | 'restarting'
export type RequiredStep = 'check' | 'none' | 'backup' | 'download' | 'install'

export interface RequiredOutcome {
  ok: boolean
  /** the step that failed */
  step?: RequiredStep
  /** why, in words */
  reason?: string
}

/** the limits, in milliseconds: the update check, the backup, a download with no progress, the install */
export const REQUIRED_LIMITS = { check: 45_000, backup: 180_000, stall: 60_000, install: 180_000 }

/** the sentence shown when the rules file gives no banner */
export const REQUIRED_DEFAULT_REASON =
  'This version of Zugzwang is too old to keep syncing your games safely, so it is updating to the newest version. ' +
  'Your games are backed up first, and Zugzwang reopens by itself when it is done.'

export class StepTimeout extends Error {}

export function withLimit<T>(p: Promise<T>, ms: number, what: string): Promise<T> {
  return new Promise<T>((ok, fail) => {
    const t = setTimeout(() => fail(new StepTimeout(`${what} took longer than ${Math.round(ms / 1000)} s`)), ms)
    p.then(
      (v) => {
        clearTimeout(t)
        ok(v)
      },
      (e) => {
        clearTimeout(t)
        fail(e)
      },
    )
  })
}

/** a download whose progress stops for `stall` ms is given up on (the plugin's own download may go on; its result is ignored) */
export function withStall(start: (progress: () => void) => Promise<void>, stall: number): Promise<void> {
  return new Promise<void>((ok, fail) => {
    let t = setTimeout(() => fail(new StepTimeout(`the download stopped moving for ${Math.round(stall / 1000)} s`)), stall)
    const progress = () => {
      clearTimeout(t)
      t = setTimeout(() => fail(new StepTimeout(`the download stopped moving for ${Math.round(stall / 1000)} s`)), stall)
    }
    start(progress).then(
      () => {
        clearTimeout(t)
        ok()
      },
      (e) => {
        clearTimeout(t)
        fail(e)
      },
    )
  })
}

const why = (e: unknown) => (e instanceof Error ? e.message : String(e))

export async function runRequired(o: {
  /** the update check; null when no newer version is offered */
  check: () => Promise<{ version: string } | null>
  backup: () => Promise<unknown>
  /** the download; calls progress(got, total) as bytes arrive */
  download: (progress: (got: number, total: number) => void) => Promise<void>
  install: () => Promise<void>
  relaunch: () => Promise<void>
  phase: (p: RequiredPhase, got?: number, total?: number) => void
  limits?: Partial<typeof REQUIRED_LIMITS>
  /** the user chose to update without the backup (it failed) */
  skipBackup?: boolean
}): Promise<RequiredOutcome> {
  const lim = { ...REQUIRED_LIMITS, ...(o.limits ?? {}) }
  o.phase('checking')
  let found: { version: string } | null
  try {
    found = await withLimit(o.check(), lim.check, 'the update check')
  } catch (e) {
    return { ok: false, step: 'check', reason: `Zugzwang could not reach its update server (${why(e)}).` }
  }
  if (!found) return { ok: false, step: 'none', reason: 'No newer version of Zugzwang was offered.' }
  if (!o.skipBackup) {
    o.phase('backing-up')
    try {
      await withLimit(Promise.resolve(o.backup()), lim.backup, 'the backup')
    } catch (e) {
      return { ok: false, step: 'backup', reason: `The backup before the update failed (${why(e)}).` }
    }
  }
  o.phase('downloading', 0, 0)
  try {
    await withStall((tick) => o.download((got, total) => {
      tick()
      o.phase('downloading', got, total)
    }), lim.stall)
  } catch (e) {
    return { ok: false, step: 'download', reason: `The download of ${found.version} failed (${why(e)}).` }
  }
  o.phase('installing')
  try {
    await withLimit(o.install(), lim.install, 'the install')
  } catch (e) {
    return { ok: false, step: 'install', reason: `Installing ${found.version} failed (${why(e)}).` }
  }
  o.phase('restarting')
  try {
    await o.relaunch()
  } catch (e) {
    return { ok: false, step: 'install', reason: `${found.version} is installed but Zugzwang could not restart (${why(e)}): close it and open it again.` }
  }
  return { ok: true }
}

/** U16: the release's notes for the offer: the first sentence of each of its first two lines (packaging/make_latest_json.py writes
 *  What's new's bullets one per line), plain text, at most `max` characters, Markdown marks dropped */
export function notesLine(body: string | null | undefined, max = 200): string {
  const lines = (body ?? '')
    .split(/\r?\n/)
    .map((l) => l.replace(/^\s*(?:[-*+]\s+|#+\s*|\d+\.\s+)/, '').replace(/[*_`]/g, '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').trim())
    .filter((l) => l && !/^what'?s new/i.test(l))
  let out = ''
  for (const l of lines.slice(0, 2)) {
    const first = l.split(/(?<=[.!?])\s/)[0]
    out = out ? `${out} ${first}` : first
  }
  return out.length > max ? out.slice(0, max - 1).trimEnd() + '…' : out
}

/** U16: how often the check runs again while the app stays open */
export const CHECK_EVERY_MS = 4 * 60 * 60 * 1000
