/**
 * FIX-1 E: the first impression in the harness.
 *
 *   ?state=welcome            a new install: no games until the sync brings them; Continue's sync fetches, then analyses
 *                             six games one every `?syncMs=` ms (600 by default); the main game is analysed from the second
 *                             on (list_games then returns it, analysed), and the sync ends after the sixth
 *   ?state=welcome-hold       the same, but the analysis never gets past the first game (the walkthrough's progress)
 *   ?state=welcome-empty      the sync finds no games
 *   ?state=welcome-failed     the sync stops with an error
 *   (each welcome state)      a name "nobody" is not a player on its site; "offline" is a site that cannot be reached
 *
 * ?state=backups-restart-fails: the restore is asked for, then the backend cannot be stopped (fakeSidecar.ts's kill).
 * Settings → Backups' methods, kept in memory (every state): two of the app's own and one made outside it; Back up now
 * adds one (newest first, the app's own past three removed); Restore answers with the backup it made first. Nothing is
 * written anywhere; the request log keeps the params.
 */
import { fixtureKey, type Fixtures } from './fakeSidecar'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

const EMPTY_HOME = { games: 0, analysed: 0, avgAccuracy: null, winRate: null, ratings: [], puzzles: null, recent: [] }

export function welcomeHandlers(
  fx: Fixtures,
  scenario: string | undefined,
  syncMs: number,
  /** the handlers chosen before these: practice_status is wrapped, not replaced */
  prev: Record<string, Handler> = {},
): Record<string, Handler> {
  const names: Handler = (p) =>
    new Promise((done) =>
      setTimeout(() => {
        const one = (n: unknown) =>
          typeof n !== 'string' || !n
            ? null
            : n === 'nobody'
              ? { status: 'not_found', message: null }
              : n === 'offline'
                ? { status: 'unreachable', message: 'timed out' }
                : { status: 'found', message: null }
        done({ chesscom: one(p.chesscom), lichess: one(p.lichess) })
      }, 150),
    )
  if (!scenario?.startsWith('welcome')) return {}
  const all = (fx.responses[fixtureKey('list_games', {})] as { games: Record<string, unknown>[] }).games
  const main = { ...(all.find((g) => g.id === fx.meta.mainGameId) ?? all[0]), analyzed: true }
  let have = false
  const TOTAL = 6
  return {
    check_usernames: names,
    repair_colors: () => ({ changed: 0 }),
    // a new install: nothing to practise, no friend requests (the sidebar's counts stay empty)
    ...(prev.practice_status || fixtureKey('practice_status', {}) in fx.responses
      ? {
          practice_status: async (p: Record<string, unknown>, emit: Emit) => ({
            ...((prev.practice_status ? await prev.practice_status(p, emit) : fx.responses[fixtureKey('practice_status', p)]) as object),
            due: 0,
          }),
        }
      : {}),
    friends_list: () => ({ friends: [], incoming: [], outgoing: [], blocked: [] }),
    list_games: () => ({ games: have ? [main] : [] }),
    home_summary: () => (have ? fx.responses[fixtureKey('home_summary', {})] : EMPTY_HOME),
    sync_status: () => ({ syncing: false, run: 0, chesscom: { synced: 0, pending: 0 }, lichess: { synced: 0, pending: 0 } }),
    start_sync: (p, emit) => {
      const source = p.chesscom ? 'chesscom' : 'lichess'
      const at = (ms: number, f: () => void) => setTimeout(f, ms)
      at(20, () => emit('sync_progress', { phase: 'fetching', source, done: 0, total: 0 }))
      if (scenario === 'welcome-failed') {
        at(300, () => emit('sync_error', { source, message: 'Chess.com did not answer (HTTP 503).' }))
        at(320, () => emit('sync_finished', {}))
      } else if (scenario === 'welcome-empty') {
        at(300, () => emit('sync_done', { source, new: 0, analyzed: 0 }))
        at(320, () => emit('sync_finished', {}))
      } else {
        at(300, () => emit('sync_progress', { phase: 'analyzing', source, done: 0, total: TOTAL }))
        const last = scenario === 'welcome-hold' ? 1 : TOTAL
        for (let i = 1; i <= last; i++)
          at(300 + i * syncMs, () => {
            if (i >= 2 && scenario !== 'welcome-hold') have = true
            emit('sync_progress', { phase: 'analyzing', source, done: i, total: TOTAL })
          })
        if (scenario !== 'welcome-hold') {
          at(300 + TOTAL * syncMs + 20, () => emit('sync_done', { source, new: TOTAL, analyzed: TOTAL }))
          at(300 + TOTAL * syncMs + 40, () => emit('sync_finished', {}))
        }
      }
      return { started: true, sources: [source] }
    },
  }
}

interface Backup {
  file: string
  at: string
  kind: string
  app: boolean
  bytes: number
}
/** The backups in memory, from a fixed clock (the shots' dates do not move): 2 Dec 2026 */
export function backupsHandlers(scenario: string | undefined): Record<string, Handler> {
  const mk = (stamp: string, kind: string, app = true): Backup => ({
    file: `zugzwang-${stamp.replace(/[-:]/g, '').replace('T', '-')}${app ? `-app-${kind}` : ''}.db`,
    at: stamp,
    kind: app ? kind : 'other',
    app,
    bytes: 324_325_376,
  })
  const none = scenario === 'backups-none'
  let backups: Backup[] = none
    ? []
    : [mk('2026-12-01T20:14:03', 'weekly'), mk('2026-11-24T19:02:41', 'update'), mk('2026-11-20T08:00:00', 'other', false)]
  let lastRestore: Record<string, unknown> | null =
    scenario === 'backups-restored'
      ? { ok: true, file: backups[1]?.file ?? null, before: null, error: null, at: '2026-12-02T09:30:12' }
      : scenario === 'backups-restore-failed'
        ? { ok: false, file: null, before: null, error: 'the backup did not pass its check', at: '2026-12-02T09:30:12' }
        : null
  let clock = Date.UTC(2026, 11, 2, 9, 41, 0)
  const status = () => ({ dir: '/harness/backups', keep: 3, last: backups[0] ?? null, backups, lastRestore })
  const add = (kind: string) => {
    clock += 60_000
    const d = new Date(clock)
    const p = (n: number) => String(n).padStart(2, '0')
    const b = mk(`${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}T${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:00`, kind)
    const mine = [b, ...backups.filter((x) => x.app)].slice(0, 3)
    backups = [...mine, ...backups.filter((x) => !x.app)].sort((a, c) => (a.at < c.at ? 1 : -1))
    return b
  }
  return {
    backup_status: () => status(),
    backup_now: (p) =>
      new Promise((done, fail) =>
        setTimeout(() => {
          if (scenario === 'backups-fail') return fail(new Error('disk full'))
          const b = add(String(p.kind ?? 'manual'))
          done({ backup: b, ...status() })
        }, 200),
      ),
    backup_restore: (p) =>
      new Promise((done, fail) =>
        setTimeout(() => {
          if (!backups.some((b) => b.file === p.file)) return fail(new Error(`not a backup: ${p.file}`))
          const before = add('restore')
          lastRestore = null
          done({ before, restart: true })
        }, 200),
      ),
  }
}
