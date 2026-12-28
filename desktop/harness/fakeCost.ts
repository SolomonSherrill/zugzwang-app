/**
 * COST-3 C: the move's cost in the harness (build.SHOW_COST). `move_cost` answers from the texts the real core
 * made for the fixtures' games (review/ui_fixtures/cost3_fixtures.json, record_cost3.py: Stockfish 18's reads, private): "pending" at
 * once, then the texts as a `move_cost` event after `ms`, as the sidecar's cost runner does; a move it has nothing for, "none".
 * The packaged build answers the same (SHIP-2 C: every set is on in every build).
 * ?state=nocost answers "none" for every move (the card as today's, for the diffs). `move_cost_line` (Analysis): "none".
 */
import type { MoveCost } from '../src/lib/api'

type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

export interface CostFixtures {
  byGame: Record<string, Record<string, { sentence: string | null; line: string | null; lineBody: string | null; form: string | null; marks?: MoveCost['marks'] | null; instead?: boolean | null }>>
}

/** ?state=cost5: a middlegame mistake's sentence with its marks (COST-5 E), the same for every move asked: a constructed text, only to
 *  see the card and the board take it */
export const COST5 = {
  sentence: 'This move stops guarding d3, which allows a knight to land there, forking your queen and your rook.',
  marks: { red: ['b4', 'e1'], yellow: 'd3', check: [] as [string, string][] },
}

export function costHandlers(cfx: CostFixtures | null, scenario: string | undefined, ms = 400): Record<string, Handler> {
  return {
    move_cost: (p, emit) => {
      const key = String(p.key)
      if (scenario === 'cost5') {
        setTimeout(() => emit('move_cost', { key, sentence: COST5.sentence, line: null, lineBody: null, form: null, marks: COST5.marks }), ms)
        return { key, pending: true }
      }
      const t = scenario === 'nocost' ? undefined : cfx?.byGame[String(p.gameId)]?.[String(p.ply)]
      if (!t || (!t.sentence && !t.line)) return { key, none: true }
      setTimeout(() => emit('move_cost', { key, sentence: t.sentence, line: t.line, lineBody: t.lineBody, form: t.form, ...(t.marks ? { marks: t.marks } : {}), instead: !!t.instead }), ms)
      return { key, pending: true }
    },
    move_cost_line: (p) => ({ key: String(p.key), none: true }),
  }
}
