/**
 * TRAINER-2 F: the opening trainer's TRAINER-2 screens in the fake sidecar (?state=trainer2), from real data: the lobby, the
 * Ruy Lopez as White and as Black and the Queen's Gambit Declined as White, as the sidecar built them on a copy of the newest
 * backup with the hosted books and the explorer's level files (tools/trainer2/harness_fixtures.py; trainer2_fixtures.json),
 * on the harness's fixed day. The schedule is kept in memory from the fixtures' rows, the Berlin Defense as White seeded due
 * since 30 Nov as the mockups draw it (T2Lobby, T2Opening, T2Train); trainer_run moves it by the rule (version 2).
 */
import data from './trainer2_fixtures.json'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown
type Sched = { state: string; dueOn: string | null; intervalDays: number | null; dueInDays: number | null }
type Line = { eco: string; name: string; fen: string; uci: string[]; weight?: number; schedule?: { white: Sched; black: Sched } }
type Fam = { label: string; lines: Line[]; progress?: Record<string, number>; color?: string }

const TODAY = '2026-12-01'
const LADDER = [1, 3, 7, 14, 30, 60, 120]
const toUtc = (s: string) => { const [y, m, d] = s.split('-').map(Number); return Date.UTC(y, m - 1, d) }
const addDays = (s: string, n: number) => new Date(toUtc(s) + n * 86_400_000).toISOString().slice(0, 10)
const days = (from: string, to: string) => Math.round((toUtc(to) - toUtc(from)) / 86_400_000)

export function trainer2Handlers(scenario: string | undefined): Record<string, Handler> {
  if (scenario !== 'trainer2') return {}
  const lineCheck = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('linecheck') : null
  const fams = data.trainer_family as unknown as Record<string, Fam>
  const sched = new Map<string, { interval: number; due: string; state: string }>()
  const key = (eco: unknown, name: unknown, color: unknown) => `${eco}|${name}|${color}`
  for (const f of Object.values(fams))
    for (const l of f.lines)
      for (const c of ['white', 'black'] as const) {
        const s = l.schedule?.[c]
        if (s && s.state !== 'new' && s.dueOn) sched.set(key(l.eco, l.name, c), { interval: s.intervalDays ?? 1, due: s.dueOn, state: (s.intervalDays ?? 1) >= 14 ? 'learned' : 'learning' })
      }
  sched.set(key('C65', 'Ruy Lopez: Berlin Defense', 'white'), { interval: 1, due: '2026-11-30', state: 'learning' })
  const view = (e?: { interval: number; due: string; state: string }): Sched =>
    e ? { state: days(TODAY, e.due) <= 0 ? 'due' : e.state, dueOn: e.due, intervalDays: e.interval, dueInDays: days(TODAY, e.due) }
      : { state: 'new', dueOn: null, intervalDays: null, dueInDays: null }
  const family = (name: unknown, color: unknown): Fam => {
    const f = fams[`${name}|${color}`] ?? fams[`${name}|white`]
    if (!f) throw new Error(`harness: no trainer2 fixture for ${name}`)
    const lines = f.lines.map((l) => ({ ...l, schedule: { white: view(sched.get(key(l.eco, l.name, 'white'))), black: view(sched.get(key(l.eco, l.name, 'black'))) } }))
    const c = (color as 'white' | 'black') ?? 'white'
    const st = lines.map((l) => l.schedule[c].state)
    return { ...f, today: TODAY, lines, progress: { ...(f.progress ?? {}), due: st.filter((s) => s === 'due').length } } as Fam
  }
  const queue = () => {
    const out: Record<string, unknown>[] = []
    for (const [k, e] of sched) {
      if (days(TODAY, e.due) > 0) continue
      const [eco, name, color] = k.split('|')
      const f = fams[`Ruy Lopez|${color}`]
      const l = f?.lines.find((x) => x.eco === eco && x.name === name)
      if (!l) continue
      out.push({ family: 'Ruy Lopez', eco, name, color, fen: l.fen, uci: l.uci, dueOn: e.due, state: 'due', intervalDays: e.interval, lastRunAt: null })
    }
    return out
  }
  return {
    trainer_lobby: () => {
      const lobby = data.trainer_lobby as unknown as { families: { name: string; progress?: Record<string, number> | null }[] }
      return {
        ...lobby, today: TODAY, due: queue().length,
        families: lobby.families.map((f) => (f.name === 'Ruy Lopez' && f.progress ? { ...f, due: 1, progress: { ...f.progress, due: 1 } } : f)),
      }
    },
    trainer_family: (p) => family(p.name, p.color ?? (fams[`${p.name}|white`] as Fam | undefined)?.color ?? 'white'),
    trainer_due: () => { const q = queue(); return { today: TODAY, count: q.length, queue: q } },
    trainer_check: () => ({ started: false, checked: true }),
    // OPEN-5 F1: the picked line's check. ?linecheck=slow: it runs (progress at 150 ms, done at 900 ms); else nothing to judge
    trainer_check_line: (p, emit) => {
      if (lineCheck !== 'slow') return { started: false, checked: true }
      const ev = { family: p.family, color: p.color, eco: p.eco, name: p.name }
      setTimeout(() => emit('trainer_check_line_progress', { ...ev, done: 3, total: 12 }), 150)
      setTimeout(() => emit('trainer_check_line_done', { ...ev, positions: 12, ms: 900 }), 900)
      return { started: true }
    },
    trainer_replies: (p) => family(p.family, p.color),
    trainer_choose: (p) => ({ ...family(p.family, p.color), reset: [] }),
    trainer_run: (p) => {
      const k = key(p.eco, p.name, p.color)
      const before = sched.get(k)
      const errors = Number(p.errors), hints = Number(p.hints)
      let after: { interval: number; due: string; state: string }
      if (p.mode === 'learn') after = before ? { ...before, due: before.due < addDays(TODAY, 1) ? before.due : addDays(TODAY, 1) } : { interval: 1, due: addDays(TODAY, 1), state: 'learning' }
      else if (errors > 0 || !before) after = { interval: 1, due: addDays(TODAY, 1), state: 'learning' }
      else if (days(TODAY, before.due) > 0) after = before
      else {
        const i = hints > 0 ? LADDER.indexOf(before.interval) : Math.min(LADDER.indexOf(before.interval) + 1, LADDER.length - 1)
        const n = LADDER[Math.max(0, i)]
        after = { interval: n, due: addDays(TODAY, n), state: n >= 14 ? 'learned' : 'learning' }
      }
      sched.set(k, after)
      return {
        schedule: { white: view(sched.get(key(p.eco, p.name, 'white'))), black: view(sched.get(key(p.eco, p.name, 'black'))) },
        today: TODAY,
        run: { result: p.mode === 'learn' ? 'learned' : errors ? 'miss' : hints ? 'hard' : 'clean', accuracy: null },
      }
    },
  }
}
