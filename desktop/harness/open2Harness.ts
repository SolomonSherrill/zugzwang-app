/**
 * OPEN-2 (DESIGN.md "OPEN-2"): the opening trainer's review schedule in the fake sidecar. A port of the rule in
 * zugzwang/core/open_schedule.py (version 1: ladder 1, 3, 7, 14, 30, 60, 120 days; a clean Test or Review run on or after
 * its date climbs a step; a miss returns to 1 day; Learn never lengthens and never moves a date later; Learned at 14
 * days), kept in memory for the page's life, on a fixed day (TODAY), so the screens and their checks are repeatable. The
 * rule itself is tested in Python (tests/test_open_schedule.py); this only lets the screens be driven.
 *
 *   (every scenario)  an empty schedule: every line New, nothing due; trainer_run moves it by the rule
 *   ?state=open2      the recorded Scandinavian lines seeded: three due (one since 28 Nov), two learning, two learned
 */
import { fixtureKey, type Fixtures } from './fakeSidecar'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

export const OPEN2_TODAY = '2026-12-01'
const LADDER = [1, 3, 7, 14, 30, 60, 120]
const LEARNED_DAYS = 14

interface Entry { step: number; interval: number; due: string; state: 'learning' | 'learned'; lastRunAt: string | null }

const dayMs = 86_400_000
const toUtc = (s: string) => {
  const [y, m, d] = s.split('-').map(Number)
  return Date.UTC(y, m - 1, d)
}
const addDays = (s: string, n: number) => new Date(toUtc(s) + n * dayMs).toISOString().slice(0, 10)
const days = (from: string, to: string) => Math.round((toUtc(to) - toUtc(from)) / dayMs)
const at = (step: number, lastRunAt: string | null): Entry => {
  const interval = LADDER[step]
  return { step, interval, due: addDays(OPEN2_TODAY, interval), state: interval >= LEARNED_DAYS ? 'learned' : 'learning', lastRunAt }
}

export function open2Handlers(fx: Fixtures, scenario: string | undefined): Record<string, Handler> {
  const sched = new Map<string, Entry>()
  const key = (eco: unknown, name: unknown, color: unknown) => `${eco}|${name}|${color}`
  const fixture = (method: string, p: Record<string, unknown>) => {
    const k = fixtureKey(method, p)
    if (!(k in fx.responses)) throw new Error(`harness: no fixture for ${k}`)
    return fx.responses[k] as Record<string, unknown>
  }
  type Line = { eco: string; name: string; fen: string; uci: string[] }
  const scandi = (): Line[] => {
    const k = fixtureKey('trainer_family', { name: 'Scandinavian Defense' })
    return k in fx.responses ? ((fx.responses[k] as { lines: Line[] }).lines ?? []) : []
  }
  if (scenario === 'open2') {
    const L = scandi()
    const seed = (i: number, color: string, step: number, due: string, state: Entry['state'], ran: string) => {
      if (L[i]) sched.set(key(L[i].eco, L[i].name, color), { step, interval: LADDER[step], due, state, lastRunAt: ran })
    }
    seed(0, 'black', 1, '2026-11-28', 'learning', '2026-11-25T18:00:00Z')
    seed(1, 'black', 2, '2026-12-01', 'learning', '2026-11-24T18:00:00Z')
    seed(2, 'white', 0, '2026-12-01', 'learning', '2026-11-30T18:00:00Z')
    seed(3, 'black', 1, '2026-12-04', 'learning', '2026-12-01T09:00:00Z')
    seed(4, 'black', 3, '2026-12-15', 'learned', '2026-12-01T09:00:00Z')
    seed(5, 'black', 4, '2027-01-05', 'learned', '2026-12-06T09:00:00Z')
    seed(6, 'black', 0, '2026-12-02', 'learning', '2026-12-01T09:00:00Z')
  }
  const view = (e: Entry | undefined) =>
    e
      ? { state: days(OPEN2_TODAY, e.due) <= 0 ? 'due' : e.state, dueOn: e.due, intervalDays: e.interval, dueInDays: days(OPEN2_TODAY, e.due) }
      : { state: 'new', dueOn: null, intervalDays: null, dueInDays: null }
  const lineSchedule = (eco: unknown, name: unknown) => ({ white: view(sched.get(key(eco, name, 'white'))), black: view(sched.get(key(eco, name, 'black'))) })
  const queue = () => {
    const where = new Map(scandi().map((l) => [`${l.eco}|${l.name}`, l]))
    return [...sched.entries()]
      .filter(([k, e]) => days(OPEN2_TODAY, e.due) <= 0 && where.has(k.split('|').slice(0, 2).join('|')))
      .map(([k, e]) => {
        const [eco, name, color] = k.split('|')
        const l = where.get(`${eco}|${name}`)!
        return { family: 'Scandinavian Defense', eco, name, color, fen: l.fen, uci: l.uci, dueOn: e.due, state: 'due', intervalDays: e.interval, lastRunAt: e.lastRunAt }
      })
      .sort((a, b) => a.dueOn.localeCompare(b.dueOn) || (a.lastRunAt ?? '').localeCompare(b.lastRunAt ?? '') || a.name.localeCompare(b.name))
  }
  return {
    // OPEN-2 E4: "Train this opening" from Analysis asks which opening a position is; ?state=open2 names the recorded family
    ...(scenario === 'open2' ? { opening_at: () => ({ opening: { eco: 'B01', name: 'Scandinavian Defense' } }) } : {}),
    trainer_lobby: (p) => {
      const lobby = fixture('trainer_lobby', p) as { families: { name: string }[] }
      const states = scandi().flatMap((l) => (['white', 'black'] as const).map((c) => view(sched.get(key(l.eco, l.name, c))).state))
      const count = (s: string) => states.filter((x) => x === s).length
      return {
        ...lobby,
        today: OPEN2_TODAY,
        due: queue().length,
        families: lobby.families.map((f) =>
          f.name === 'Scandinavian Defense' ? { ...f, due: count('due'), learned: count('learned'), learning: count('learning') } : f,
        ),
      }
    },
    trainer_family: (p) => {
      // TRAINER-2: the request names a colour; the recorded fixture is the family's (one set of lines)
      const fam = fixture('trainer_family', { name: p.name }) as { lines: Line[] }
      return { ...fam, today: OPEN2_TODAY, lines: fam.lines.map((l) => ({ ...l, schedule: lineSchedule(l.eco, l.name) })) }
    },
    trainer_due: () => {
      const q = queue()
      return { today: OPEN2_TODAY, count: q.length, queue: q }
    },
    trainer_run: (p) => {
      const k = key(p.eco, p.name, p.color)
      const before = sched.get(k)
      const clean = p.errors === 0 && p.hints === 0
      const now = new Date().toISOString()
      let after: Entry
      const hard = Number(p.errors) === 0 && Number(p.hints) > 0      // TRAINER-2 E1 (version 2): a hint alone is "hard"
      if (p.mode === 'learn') after = before ? { ...before, due: before.due < addDays(OPEN2_TODAY, 1) ? before.due : addDays(OPEN2_TODAY, 1) } : at(0, now)
      else if (hard && before && days(OPEN2_TODAY, before.due) > 0) after = { ...before, lastRunAt: now }
      else if (hard && before) after = { ...at(before.step, now) }
      else if (hard) after = at(0, now)
      else if (!clean) after = at(0, now)
      else if (!before) after = at(0, now)
      else if (days(OPEN2_TODAY, before.due) > 0) after = { ...before, lastRunAt: now }
      else after = at(Math.min(before.step + 1, LADDER.length - 1), now)
      sched.set(k, { ...after, lastRunAt: now })
      const moves = Number(p.moves)
      return {
        schedule: lineSchedule(p.eco, p.name),
        today: OPEN2_TODAY,
        run: { result: p.mode === 'learn' ? 'learned' : clean ? 'clean' : hard ? 'hard' : 'miss', accuracy: p.mode === 'learn' || !moves ? null : Math.max(0, (moves - Number(p.errors) - Number(p.hints)) / moves) },
      }
    },
  }
}
