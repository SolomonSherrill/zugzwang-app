/**
 * Exploring in the harness (UI-BUILD-3 C/D): `probe_move` over chess.js (the sidecar's is
 * python-chess; both answer legality, SAN and the FEN after), and `analyze_fen` answered with
 * canned lines: three legal lines of six moves from the position, captures and checks first,
 * with fixed scores. A stand-in for the engine so the screens render; not an evaluation.
 */
import { Chess, type Move } from 'chess.js'

type Emit = (event: string, data: Record<string, unknown>) => void

export function probeMove(p: Record<string, unknown>): unknown {
  const c = new Chess(String(p.fen))
  const uci = String(p.uci)
  try {
    const m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] })
    return { legal: true, fen: c.fen(), san: m.san, check: c.inCheck(), gameOver: c.isGameOver() }
  } catch {
    return { legal: false }
  }
}

const rank = (m: Move) => (m.san.includes('#') ? 0 : m.san.includes('+') ? 1 : m.captured ? 2 : 3)
const ordered = (c: Chess) => c.moves({ verbose: true }).sort((a, b) => rank(a) - rank(b) || a.san.localeCompare(b.san))

/** Three lines of six moves: the i-th move by the order above, then each side's first. */
export function cannedLines(fen: string) {
  const firsts = ordered(new Chess(fen)).slice(0, 3)
  const scores = [34, 12, -21]
  return firsts.map((first, i) => {
    const c = new Chess(fen)
    const uci: string[] = []
    const san: string[] = []
    let m: Move | undefined = first
    while (m && uci.length < 6) {
      c.move(m)
      uci.push(m.from + m.to + (m.promotion ?? ''))
      san.push(m.san)
      m = ordered(c)[0]
    }
    return { cp: scores[i], mate: null, uci, san }
  })
}

/** analyze_fen: refuses an unreadable FEN as the sidecar does, then answers after `ms`. */
export function analyzeFen(ms = 120) {
  return (p: Record<string, unknown>, emit: Emit) => {
    const fen = String(p.fen)
    try {
      new Chess(fen)
    } catch (e) {
      throw new Error(`Illegal position: ${(e as Error).message}`)
    }
    const lines = cannedLines(fen)
    setTimeout(
      () => emit('fen_analyzed', { fen, bestUci: lines[0]?.uci[0] ?? null, cp: lines[0]?.cp ?? null, mate: null, lines, depth: 18 }),
      ms,
    )
    return { ok: true }
  }
}

/** analysis_live (ANALYSIS-1 C): the analysis board's lines, one shallower depth then the maximum (final), from the same
 *  canned lines as analyze_fen; analysis_live_stop answers ok and nothing more arrives for the position in flight. */
export function analysisLive(ms = 60) {
  let gen = 0
  const live = (p: Record<string, unknown>, emit: Emit) => {
    const fen = String(p.fen)
    try {
      new Chess(fen)
    } catch (e) {
      throw new Error(`Illegal position: ${(e as Error).message}`)
    }
    const my = ++gen
    const max = Number(p.maxDepth ?? 24)
    const lines = cannedLines(fen)
    const ev = (depth: number, final: boolean) => ({ fen, depth, final, lines, bestUci: lines[0]?.uci[0] ?? null, cp: lines[0]?.cp ?? null, mate: null })
    setTimeout(() => my === gen && emit('analysis_live', ev(Math.min(12, max), false)), ms)
    setTimeout(() => my === gen && emit('analysis_live', ev(max, true)), ms * 2)
    return { generation: my }
  }
  const stop = () => {
    gen++
    return { ok: true }
  }
  return { live, stop }
}

/** threat (BOARD-1 B8): the opponent's first move by the order above, from the position with the turn passed; nothing
 *  in check. A stand-in for the null-move search, not an evaluation. */
export function threatFor() {
  let token = 0
  return (p: Record<string, unknown>, emit: Emit) => {
    const fen = String(p.fen)
    const t = ++token
    const c = new Chess(fen)
    let uci: string | null = null
    let san: string | undefined
    if (!c.inCheck()) {
      const parts = fen.split(' ')
      parts[1] = parts[1] === 'w' ? 'b' : 'w'
      parts[3] = '-'
      try {
        const m = ordered(new Chess(parts.join(' ')))[0]
        if (m) {
          uci = m.from + m.to + (m.promotion ?? '')
          san = m.san
        }
      } catch {
        /* an illegal pass: no threat */
      }
    }
    setTimeout(() => emit('threat_found', { token: t, fen, uci, san, reason: uci ? undefined : c.inCheck() ? 'check' : 'none' }), 40)
    return { token: t }
  }
}

/** label_line (ANALYSIS-2 C): a stand-in for the label worker, not an evaluation. After `ms` every move but the line's
 *  last is labelled (the last still "searched"), after 2 x `ms` all of them: a capture is "best" and checking, then
 *  "brilliant" once its check has run (after 4 x `ms`); a check is "great"; anything else "good". */
export function labelLine(ms = 250) {
  return (p: Record<string, unknown>, emit: Emit) => {
    const key = String(p.key)
    const moves = (p.moves as string[]) ?? []
    const from = Number(p.fromIndex ?? 0)
    const c = new Chess(String(p.startFen))
    const kinds: string[] = []
    for (const u of moves) {
      const m = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] })
      kinds.push(m.captured ? 'capture' : m.san.includes('+') ? 'check' : 'quiet')
    }
    const labels = (upto: number, checked: boolean) =>
      kinds
        .map((k, i) => ({ index: i, k }))
        .filter(({ index }) => index >= from && index < upto)
        .map(({ index, k }) =>
          k === 'capture'
            ? { index, label: checked ? 'brilliant' : 'best', checking: !checked }
            : { index, label: k === 'check' ? 'great' : 'good', checking: false },
        )
    setTimeout(() => emit('move_labels', { key, labels: labels(moves.length - 1, false), done: false }), ms)
    setTimeout(() => emit('move_labels', { key, labels: labels(moves.length, false), done: true }), ms * 2)
    if (kinds.slice(from).includes('capture')) setTimeout(() => emit('move_labels', { key, labels: labels(moves.length, true), done: true }), ms * 4)
    return { ok: true }
  }
}
