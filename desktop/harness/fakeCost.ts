/**
 * COST-3 C: the move's cost in the harness (dev builds show it: build.SHOW_COST). `move_cost` answers from the texts the real core
 * made for the fixtures' games (review/ui_fixtures/cost3_fixtures.json, record_cost3.py: Stockfish 18's reads, private): "pending" at
 * once, then the texts as a `move_cost` event after `ms`, as the sidecar's cost runner does; a move it has nothing for, "none".
 * ?state=nocost answers "none" for every move (the card as today's, for the diffs). `move_cost_line` (Analysis): "none".
 */
type Emit = (event: string, data: Record<string, unknown>) => void
type Handler = (params: Record<string, unknown>, emit: Emit) => unknown

export interface CostFixtures {
  byGame: Record<string, Record<string, { sentence: string | null; line: string | null; lineBody: string | null; form: string | null }>>
}

export function costHandlers(cfx: CostFixtures | null, scenario: string | undefined, ms = 400): Record<string, Handler> {
  return {
    move_cost: (p, emit) => {
      const key = String(p.key)
      const t = scenario === 'nocost' ? undefined : cfx?.byGame[String(p.gameId)]?.[String(p.ply)]
      if (!t || (!t.sentence && !t.line)) return { key, none: true }
      setTimeout(() => emit('move_cost', { key, sentence: t.sentence, line: t.line, lineBody: t.lineBody, form: t.form }), ms)
      return { key, pending: true }
    },
    move_cost_line: (p) => ({ key: String(p.key), none: true }),
  }
}
