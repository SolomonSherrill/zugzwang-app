/**
 * OPEN-6 C: Openings' two tabs in the fake sidecar. `?state=open6`: the recorded answers (open6_fixtures.json, from the real
 * sidecar on a copy of the 30 Nov backup by tools/open6/harness_fixtures.py: the lobby, Your repertoire as the drawing has it,
 * Explore with the "Your level" scores, the approved descriptions), saving and removing kept in memory. Every other scenario:
 * the two tabs worked out from that scenario's own trainer_lobby and trainer_due (each opening with a scheduled line saved in
 * that line's colour, or its side's), so the screens and tests that open an opening from Openings keep working.
 */
import { Chess } from 'chess.js'
import data from './open6_fixtures.json'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown
type Call = (method: string, params: Record<string, unknown>) => Promise<unknown>
type Color = 'white' | 'black'
type Card = Record<string, unknown> & { family: string; color: Color }
type Rep = { today: string; saved: Record<Color, Card[]>; notCovered: Record<Color, { rows: { uci: string[] }[]; more: unknown[] }>; due: unknown }
type Fam = Record<string, unknown> & { name: string; saved: Record<Color, boolean> }
type Lobby = { today?: string; due?: number; families: (Record<string, unknown> & { name: string; available?: boolean; sharedMoves?: string; sampleMoves?: string })[] }

/** The recorded scenario: Your repertoire and Explore as the sidecar answered them, with saving in memory. */
export function open6Handlers(scenario: string | undefined): Record<string, Handler> {
  if (scenario !== 'open6') return {}
  const rep = structuredClone(data.repertoire) as unknown as Rep
  const explore = structuredClone(data.openings_explore) as unknown as { families: Fam[] }
  const removed: Card[] = []
  const answers = (card: Record<string, unknown>, row: { uci: string[] }) => {
    const d = (card.uci as string[]) ?? []
    const n = Math.min(d.length, row.uci.length)
    return d.slice(0, n).every((m, i) => m === row.uci[i])
  }
  const save = (family: string, color: Color, on: boolean) => {
    const f = explore.families.find((x) => x.name === family)
    if (f) f.saved = { ...f.saved, [color]: on }
    const list = rep.saved[color]
    if (on && !list.some((c) => c.family === family)) {
      const back = removed.find((c) => c.family === family && c.color === color)
      const card: Card = back ?? {
        family, color, side: f?.side, uci: f?.uci, moves: f?.moves, games: 0, available: true, how: 'saved', addedAt: data.today,
        nextDue: null, progress: { lines: f?.lines ?? 0, learned: 0, learning: 0, due: 0, covered: 0, coveredLearning: 0 },
      }
      list.push(card)
      // saving an answer removes its row
      const nc = rep.notCovered[color]
      nc.rows = nc.rows.filter((r) => !answers(card, r))
    }
    if (!on) {
      const i = list.findIndex((c) => c.family === family)
      if (i >= 0) removed.push(...list.splice(i, 1))
    }
  }
  return {
    trainer_lobby: () => data.trainer_lobby,
    opening_descriptions: () => data.opening_descriptions,
    repertoire: () => rep,
    openings_explore: () => explore,
    repertoire_save: (p) => (save(String(p.family), p.color as Color, true), { saved: true }),
    repertoire_join: () => ({ joined: false }),
    repertoire_remove: (p) => (save(String(p.family), p.color as Color, false), { removed: true }),
    repertoire_change_color: (p) => {
      const other: Color = p.color === 'white' ? 'black' : 'white'
      save(String(p.family), p.color as Color, false)
      save(String(p.family), other, true)
      return { color: other }
    },
  }
}

/** Any other scenario: the tabs from that scenario's lobby and due queue. */
export function open6Fallback(call: Call): Record<string, Handler> {
  const saved = new Map<string, { family: string; color: Color; on: boolean }>()
  let seeded = false
  const sideOf = (name: string): Color => (/(Defen[cs]e|Countergambit)$/.test(name) ? 'black' : 'white')
  const uciOf = (moves: string): string[] => {
    const c = new Chess()
    const out: string[] = []
    for (const t of moves.replace(/\d+\.(\.\.)?/g, ' ').split(/\s+/).filter(Boolean)) {
      try {
        const m = c.move(t)
        out.push(m.from + m.to + (m.promotion ?? ''))
      } catch {
        break
      }
    }
    return out
  }
  async function state() {
    const lobby = (await call('trainer_lobby', {})) as Lobby
    const due = ((await call('trainer_due', {}).catch(() => null)) as { count: number; queue: { family: string; name: string; eco: string; color: Color }[] } | null) ?? { count: lobby.due ?? 0, queue: [] }
    if (!seeded) {
      seeded = true
      for (const q of due.queue) saved.set(`${q.family}|${q.color}`, { family: q.family, color: q.color, on: true })
      for (const f of lobby.families) {
        const p = (f.progress as Record<string, number> | null | undefined) ?? {}
        const active = Number(f.due ?? 0) + Number(f.learned ?? 0) + Number(f.learning ?? 0) + Number(p.learned ?? 0) + Number(p.learning ?? 0)
        if (active > 0 && ![...saved.values()].some((s) => s.family === f.name)) saved.set(`${f.name}|${sideOf(f.name)}`, { family: f.name, color: sideOf(f.name), on: true })
      }
    }
    return { lobby, due }
  }
  const moves = (f: Lobby['families'][number]) => String(f.sharedMoves || f.sampleMoves || '')
  return {
    // OPEN-6 D4: the background check (nothing to judge in the harness)
    trainer_background: () => ({ started: false, checked: true }),
    repertoire: async () => {
      const { lobby, due } = await state()
      const today = lobby.today ?? '2026-12-01'
      const card = (s: { family: string; color: Color }) => {
        const f = lobby.families.find((x) => x.name === s.family)
        const p = (f?.progress as Record<string, number> | null | undefined) ?? null
        return {
          family: s.family, color: s.color, side: sideOf(s.family), uci: f ? uciOf(moves(f)) : [], moves: f ? moves(f) : '',
          progress: p ?? { lines: Number(f?.distinctLines ?? f?.lineCount ?? 0), learned: Number(f?.learned ?? 0), learning: Number(f?.learning ?? 0), due: Number(f?.due ?? 0), covered: 0, coveredLearning: 0 },
          nextDue: null, games: 0, available: f?.available ?? true, how: 'trained', addedAt: today,
        }
      }
      const on = [...saved.values()].filter((s) => s.on)
      return {
        today,
        saved: { white: on.filter((s) => s.color === 'white').map(card), black: on.filter((s) => s.color === 'black').map(card) },
        notCovered: { white: { rows: [], more: [] }, black: { rows: [], more: [] } },
        due: { count: due.count, lines: due.queue.map((q) => ({ family: q.family, name: q.name, eco: q.eco, color: q.color })) },
        games: { white: 0, black: 0 },
        window: { days: 365, minGames: 50, maxRows: 6 },
      }
    },
    openings_explore: async () => {
      const { lobby } = await state()
      return {
        families: lobby.families.map((f) => ({
          name: f.name, ecoLo: f.ecoLo, ecoHi: f.ecoHi, firstMove: f.firstMove, popularity: f.popularity, available: f.available ?? true,
          side: sideOf(f.name), uci: uciOf(moves(f)), moves: moves(f), lines: f.distinctLines ?? f.lineCount ?? null, level: null,
          you: { white: { games: 0, wins: 0, draws: 0 }, black: { games: 0, wins: 0, draws: 0 } },
          saved: { white: !!saved.get(`${f.name}|white`)?.on, black: !!saved.get(`${f.name}|black`)?.on },
        })),
        levelInstalled: false, levelMissing: ['blitz-5'], placement: { label: 'Lichess blitz games 1200–1799', speed: 'blitz' },
        youMin: 30, windowDays: 365,
      }
    },
    repertoire_save: async (p) => (await state(), saved.set(`${p.family}|${p.color}`, { family: String(p.family), color: p.color as Color, on: true }), { saved: true }),
    repertoire_join: async (p) => {
      await state()
      const k = `${p.family}|${p.color}`
      if (saved.has(k)) return { joined: false }
      saved.set(k, { family: String(p.family), color: p.color as Color, on: true })
      return { joined: true }
    },
    repertoire_remove: async (p) => (await state(), saved.set(`${p.family}|${p.color}`, { family: String(p.family), color: p.color as Color, on: false }), { removed: true }),
    repertoire_change_color: async (p) => {
      await state()
      const other: Color = p.color === 'white' ? 'black' : 'white'
      saved.set(`${p.family}|${p.color}`, { family: String(p.family), color: p.color as Color, on: false })
      saved.set(`${p.family}|${other}`, { family: String(p.family), color: other, on: true })
      return { color: other }
    },
  }
}
