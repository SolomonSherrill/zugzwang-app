/**
 * The analysis board's study (ANALYSIS-1, DESIGN.md rulings 6 and 7; ANALYSIS-2 B): the move line's words, the
 * annotations (a glyph and a short comment on any move, main line or variation), Copy PGN with the variations, glyphs
 * (as NAGs) and comments, and keeping the board between visits. Pure: tested in Node (study.test.ts).
 *
 * **How long annotations are kept (the run's call, recorded in DESIGN.md "ANALYSIS-1 as built"):** with the board they are
 * on. The Analysis section keeps its last board (the position, the moves and variations, the annotations) in this
 * install's local storage, with its labels and the live searches they rest on (ANALYSIS-2 B4), restored when Analysis is
 * opened again; opening another position or game in Analysis asks before it replaces a board with moves or annotations.
 * Copy PGN takes them out.
 */
import type { AnalysisLiveEvent } from '../api'
import type { SavedMoveLabels } from '../moveLabels.svelte'
import type { MainMove } from '../review/explore'
import { childrenOf, type NodeId, type VarNode, type VarTree } from '../variations'

export const GLYPHS = ['!', '?', '!!', '??', '!?', '?!'] as const
export type Glyph = (typeof GLYPHS)[number]
/** PGN's numeric annotation glyphs for the six */
export const NAG: Record<Glyph, string> = { '!': '$1', '?': '$2', '!!': '$3', '??': '$4', '!?': '$5', '?!': '$6' }
export const COMMENT_MAX = 140

export interface Note {
  glyph: Glyph | null
  comment: string
}
export type Notes = Record<string, Note>

/** A move's key: a main-line ply, or a variation node. */
export const mainKey = (ply: number) => `m${ply}`
export const nodeKey = (id: NodeId) => `n${id}`

/** The glyph's colour, as the label it reads like. */
export function glyphClass(g: Glyph): string {
  return { '!!': 'brilliant', '!': 'great', '!?': 'good', '?!': 'inaccuracy', '?': 'mistake', '??': 'blunder' }[g]
}

// ── labels (ANALYSIS-2 B2, B3; the label worker, C) ─────────────────────────────

/** The move line's words after the move: "is a book move", "is best", "is a mistake" (as Review's move names them). */
export function labelPhrase(cls: string): string {
  const name: Record<string, string> = {
    book: 'a book move', brilliant: 'a brilliant move', great: 'a great move', best: 'best', excellent: 'excellent',
    good: 'good', inaccuracy: 'an inaccuracy', mistake: 'a mistake', miss: 'a miss', blunder: 'a blunder',
  }
  return `is ${name[cls] ?? cls}`
}

/** The labels kept with the board: per line asked for, what was asked and what came back. */
export type SavedLabels = SavedMoveLabels

// ── Copy PGN ─────────────────────────────────────────────────────────────────

export const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

function cleanComment(c: string): string {
  return c.replace(/[{}]/g, '').replace(/\s+/g, ' ').trim()
}

/** The board as PGN: the main line, every variation in parentheses, glyphs as NAGs, comments in braces. */
export function toPgn(startFen: string, main: MainMove[], tree: VarTree, notes: Notes, date = new Date()): string {
  const parts = startFen.split(' ')
  const blackFirst = parts[1] === 'b'
  const fullmove = Number(parts[5]) || 1
  /** absolute half-move index of ply 0 */
  const base = (fullmove - 1) * 2 + (blackFirst ? 1 : 0)
  const out: string[] = []
  const move = (abs: number, san: string, key: string, force: boolean): boolean => {
    const n = Math.floor(abs / 2) + 1
    out.push(abs % 2 === 0 ? `${n}. ${san}` : force ? `${n}... ${san}` : san)
    const note = notes[key]
    if (note?.glyph) out.push(NAG[note.glyph])
    const c = note ? cleanComment(note.comment) : ''
    if (c) out.push(`{ ${c} }`)
    return !!c
  }
  const line = (start: VarNode, abs: number) => {
    let node = start
    let ply = abs
    let force = move(ply, node.san, nodeKey(node.id), true)
    for (;;) {
      const kids = childrenOf(tree, node.id, node.rootPly)
      if (!kids.length) break
      const [first, ...alts] = kids
      force = move(ply + 1, first.san, nodeKey(first.id), force)
      for (const alt of alts) {
        out.push('(')
        line(alt, ply + 1)
        out.push(')')
        force = true
      }
      node = first
      ply++
    }
  }
  let force = true
  for (let p = 0; p <= main.length; p++) {
    const vars = childrenOf(tree, null, p)
    if (p < main.length) force = move(base + p, main[p].san, mainKey(p), force)
    for (const v of vars) {
      out.push('(')
      line(v, base + p)
      out.push(')')
      force = true
    }
  }
  const d = `${date.getFullYear()}.${String(date.getMonth() + 1).padStart(2, '0')}.${String(date.getDate()).padStart(2, '0')}`
  // the players unknown, as PGN writes them ("?")
  const unknown = ['White', 'Black'].map((side) => `[${side} "${'?'}"]`)
  const head = ['[Event "Analysis"]', '[Site "Zugzwang"]', `[Date "${d}"]`, ...unknown, '[Result "*"]']
  if (startFen.trim() !== START_FEN) head.push('[SetUp "1"]', `[FEN "${startFen.trim()}"]`)
  const body = [...out, '*'].join(' ').replace(/\( /g, '(').replace(/ \)/g, ')')
  return `${head.join('\n')}\n\n${wrap(body)}\n`
}

function wrap(s: string, width = 79): string {
  const lines: string[] = []
  let cur = ''
  for (const w of s.split(' ')) {
    if (cur && cur.length + 1 + w.length > width) {
      lines.push(cur)
      cur = w
    } else cur = cur ? `${cur} ${w}` : w
  }
  if (cur) lines.push(cur)
  return lines.join('\n')
}

// ── keeping the board between visits ─────────────────────────────────────────

export interface Study {
  fen: string
  main: MainMove[]
  nodes: VarNode[]
  nextId: number
  notes: Notes
  cur: number
  /** ANALYSIS-2 B4: the labels and the live searches they and the evals rest on, kept with the board */
  labels?: SavedLabels
  searches?: Record<string, AnalysisLiveEvent>
}

export const STUDY_KEY = 'zugzwang.analysis.board'

export function packStudy(
  fen: string,
  main: MainMove[],
  tree: VarTree,
  notes: Notes,
  cur: number,
  extra: { labels?: SavedLabels; searches?: Record<string, AnalysisLiveEvent> } = {},
): Study {
  return { fen, main, nodes: [...tree.nodes.values()], nextId: tree.nextId, notes, cur, ...extra }
}

/** A kept board a reset or a replacement would lose something of: moves, variations or annotations. */
export function hasContent(s: { main: MainMove[]; tree: VarTree; notes: Notes }): boolean {
  return s.main.length > 0 || s.tree.nodes.size > 0 || Object.keys(s.notes).length > 0
}

/** The board asked for is the kept one: the same start and its moves a prefix of the kept main line. */
export function sameBoard(s: { fen: string; main: MainMove[] }, fen: string, moves: string[]): boolean {
  // a position asked for with no moves is the kept board only when that has none either (check-B round 1)
  if (!moves.length && s.main.length) return false
  return s.fen.trim() === fen.trim() && moves.length <= s.main.length && moves.every((u, i) => s.main[i].uci === u)
}

/** A stored study read back, or null when it is missing or malformed. */
export function unpackStudy(raw: string | null): {
  fen: string
  main: MainMove[]
  tree: VarTree
  notes: Notes
  cur: number
  labels: SavedLabels | null
  searches: Record<string, AnalysisLiveEvent> | null
} | null {
  if (!raw) return null
  try {
    const s = JSON.parse(raw) as Study
    if (typeof s.fen !== 'string' || !Array.isArray(s.main) || !Array.isArray(s.nodes)) return null
    const nodes = new Map<NodeId, VarNode>(s.nodes.map((n) => [n.id, n]))
    const notes: Notes = {}
    for (const [k, v] of Object.entries(s.notes ?? {})) {
      const glyph = (GLYPHS as readonly string[]).includes(v?.glyph as string) ? (v.glyph as Glyph) : null
      const comment = typeof v?.comment === 'string' ? v.comment.slice(0, COMMENT_MAX) : ''
      if (glyph || comment) notes[k] = { glyph, comment }
    }
    const cur = Number.isInteger(s.cur) && s.cur >= 0 && s.cur <= s.main.length ? s.cur : 0
    const labels = s.labels && typeof s.labels === 'object' ? s.labels : null
    const searches = s.searches && typeof s.searches === 'object' ? s.searches : null
    return { fen: s.fen, main: s.main, tree: { nodes, nextId: Number(s.nextId) || nodes.size + 1 }, notes, cur, labels, searches }
  } catch {
    return null
  }
}
