/**
 * The board's marks: every arrow and highlighted square, the app's and the user's, in one geometry (BOARD-1 B1, B2;
 * DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)"). Values from the Round 8 mockups (R8*.html, a 78 px square):
 * every arrow 13/78 of a square thick, the head 27.3/78 long and 39/78 wide, the shaft starting 14/78 from the origin
 * square's centre and the head's tip on the target square's centre; a knight move bent as an L, the long leg first; a
 * check dashed (butt caps, dash 24 / gap 12 at that stroke, fitted to the shaft from the head back: dashedShaft); a square its colour at 42 % over the square.
 * Pure: tested in Node (marks.test.ts). Board units: one square is 1, a8's top-left corner (White's view) is 0,0.
 */
import type { Key } from 'chessground/types'
import type { BoardThemeId } from './boardThemes'

export type MarkColor = 'yellow' | 'red' | 'blue' | 'green' | 'purple' | 'grey'

/** The one place the mark colours are written (UX-2 B, UX-1 marks F11): the arrows draw MARK_HEX, the square tints and the
 *  premove and check highlights read the CSS variables markVars() sets on the board's wrapper (app.css: var(--mk-*)), and the
 *  legends' swatches are swatchFill(). marks.test.ts fails if a mark's colour is written anywhere else under src/.
 *  B1's four drawing colours, purple, and grey. Round 8's grey (the move played) was retired (UX-2 B, UX-1 marks F3): no screen
 *  drew it; WHY-NOW-2 E brings grey back for one mark only, their last move in "why it works now" (EXPLANATIONS.md Y7). */
export const MARK_HEX: Record<MarkColor, string> = {
  yellow: '#FACC15',
  red: '#F87171',
  blue: '#60A5FA',
  green: '#4ADE80',
  /** Purple means "yours" on the board (UX-2, his read of UX-1 item 7, 2026-12-09): your move in Check my line (the line's
   *  move on its start position: line_check.py, CK2) and your queued premove in Play (app.css: --mk-purple-rgb). No card
   *  draws it (BOARD-2: no mark of the move played). A new use of purple on a board must be something of yours. */
  purple: '#8B8FF8',
  /** WHY-NOW-2 E (Y7; every build since SHIP-1 Z4): their last move, the arrow with the short tip, in the WHY-NOW mockups' darker grey (Round 8's
   *  #A1A1AA was faint on the stone board: checked on WN1 to WN3). No card draws a grey square. */
  grey: '#3F3F46',
}

/** UX-2 B (his read of UX-1 item 4, the narrow form): on the Blue theme the blue square ("what the explanation rests on")
 *  is a deeper blue, at the same 42 %. #60A5FA measured ΔE 6.4 against Blue's dark square (CIEDE2000; 13.4 on its light
 *  square); #1E40AF measures 11.6 and 22.0 (review/scratch/ux2/fixes-marks.md). Arrows and the other themes keep MARK_HEX. */
export const SQUARE_HEX_BY_THEME: Partial<Record<BoardThemeId, Partial<Record<MarkColor, string>>>> = {
  blue: { blue: '#1E40AF' },
}

export interface ArrowMark {
  kind: 'arrow'
  from: Key
  to: Key
  color: MarkColor
  /** a check: dashed */
  dashed?: boolean
  /** EXPLAIN-4 D: one of several arrows to the same square: its tip stops SHORT_TIP short of the square's centre, on the
   *  side it comes in by, its head SHORT_HEAD the size, so the heads of arrows converging on one piece stay apart (visual check
   *  of M4: two heads merged) */
  short?: boolean
}
export interface SquareMark {
  kind: 'square'
  sq: Key
  color: MarkColor
}
export type Mark = ArrowMark | SquareMark

export const STROKE = 13 / 78
export const HEAD_LEN = 27.3 / 78
export const HEAD_HALF = 19.5 / 78
export const START_OFFSET = 14 / 78
export const DASH = 24 / 78
export const GAP = 12 / 78
/** EXPLAIN-4 D: how far short of the target square's centre a converging arrow's tip stops, and its head's scale. Its edge
 *  (0.5) kept the heads apart but put them in the square before, read as pointing there (visual check, round 2); 0.3 keeps the
 *  tip inside the target square, and a head at 0.75 of the size keeps two heads 45 degrees apart from overlapping. */
export const SHORT_TIP = 0.3
export const SHORT_HEAD = 0.75
export const SQUARE_OPACITY = 0.42
/** The mockups' arrow opacity (a check's dashed arrow is opaque: Board.svelte). */
export const ARROW_OPACITY = 0.88
/** The legends' square swatches, stronger than the board's 42 % on the dark UI (UX-1 marks F9: kept, his read item 9). */
export const SWATCH_OPACITY = 0.72

/** "#F87171" → "248, 113, 113" */
export function rgbOf(hex: string): string {
  const h = hex.replace('#', '')
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)).join(', ')
}

/** A square mark's colour on a board theme. */
export function squareHex(c: MarkColor, theme?: BoardThemeId | null): string {
  return (theme ? SQUARE_HEX_BY_THEME[theme]?.[c] : undefined) ?? MARK_HEX[c]
}

/** The CSS variables a board's wrapper sets for the marks (app.css reads them): --mk-<colour>, the square tint at
 *  SQUARE_OPACITY, and --mk-<colour>-rgb, the plain colour for chessground's own highlights (premove, check). */
export function markVars(theme?: BoardThemeId | null): string {
  return (Object.keys(MARK_HEX) as MarkColor[])
    .map((c) => `--mk-${c}: rgba(${rgbOf(squareHex(c, theme))}, ${SQUARE_OPACITY}); --mk-${c}-rgb: ${rgbOf(MARK_HEX[c])};`)
    .join(' ')
}

/** A legend's square swatch for a mark colour. */
export function swatchFill(c: MarkColor): string {
  return `rgba(${rgbOf(MARK_HEX[c])}, ${SWATCH_OPACITY})`
}

type Pt = { x: number; y: number }

/** A square's centre in board units, from the side at the bottom. */
export function center(sq: Key, orientation: 'white' | 'black'): Pt {
  const f = sq.charCodeAt(0) - 97
  const r = sq.charCodeAt(1) - 49
  return orientation === 'white' ? { x: f + 0.5, y: 7 - r + 0.5 } : { x: 7 - f + 0.5, y: r + 0.5 }
}

export function isKnightMove(from: Key, to: Key): boolean {
  const df = Math.abs(from.charCodeAt(0) - to.charCodeAt(0))
  const dr = Math.abs(from.charCodeAt(1) - to.charCodeAt(1))
  return (df === 1 && dr === 2) || (df === 2 && dr === 1)
}

export interface ArrowGeometry {
  /** the shaft: from its start to the head's base (two points, or three for a knight's L) */
  shaft: Pt[]
  /** the head's triangle: tip, then the two base corners */
  head: [Pt, Pt, Pt]
  tip: Pt
  bent: boolean
}

function toward(a: Pt, b: Pt, d: number): Pt {
  const len = Math.hypot(b.x - a.x, b.y - a.y) || 1
  return { x: a.x + ((b.x - a.x) / len) * d, y: a.y + ((b.y - a.y) / len) * d }
}

function headAt(base: Pt, tip: Pt, scale = 1): [Pt, Pt, Pt] {
  const len = Math.hypot(tip.x - base.x, tip.y - base.y) || 1
  const nx = -(tip.y - base.y) / len
  const ny = (tip.x - base.x) / len
  const h = HEAD_HALF * scale
  return [tip, { x: base.x + nx * h, y: base.y + ny * h }, { x: base.x - nx * h, y: base.y - ny * h }]
}

/** An arrow from one square to another. A knight move is an L: along the leg that covers two squares first. `short`
 *  (EXPLAIN-4 D): the tip stops SHORT_TIP before the target square's centre, on the way the arrow comes in, its head
 *  SHORT_HEAD the size. */
export function arrowGeometry(from: Key, to: Key, orientation: 'white' | 'black', short = false): ArrowGeometry {
  const a = center(from, orientation)
  const c = center(to, orientation)
  if (isKnightMove(from, to)) {
    const filesFirst = Math.abs(from.charCodeAt(0) - to.charCodeAt(0)) === 2
    const elbow = filesFirst ? { x: c.x, y: a.y } : { x: a.x, y: c.y }
    const tip = short ? toward(c, elbow, SHORT_TIP) : c
    const start = toward(a, elbow, START_OFFSET)
    const base = toward(tip, elbow, HEAD_LEN * (short ? SHORT_HEAD : 1))
    return { shaft: [start, elbow, base], head: headAt(base, tip, short ? SHORT_HEAD : 1), tip, bent: true }
  }
  const tip = short ? toward(c, a, SHORT_TIP) : c
  const start = toward(a, c, START_OFFSET)
  const base = toward(tip, a, HEAD_LEN * (short ? SHORT_HEAD : 1))
  return { shaft: [start, base], head: headAt(base, tip, short ? SHORT_HEAD : 1), tip, bent: false }
}

export function sameSquares(a: Mark, b: Mark): boolean {
  if (a.kind === 'arrow' && b.kind === 'arrow') return a.from === b.from && a.to === b.to
  if (a.kind === 'square' && b.kind === 'square') return a.sq === b.sq
  return false
}

/** Drawing a mark (B1): the same mark in the same colour again removes it; in another colour it takes that colour. */
export function toggleMark(list: readonly Mark[], m: Mark): Mark[] {
  const i = list.findIndex((x) => sameSquares(x, m))
  if (i < 0) return [...list, m]
  if (list[i].color === m.color) return list.filter((_, j) => j !== i)
  return list.map((x, j) => (j === i ? m : x))
}

export interface Mods {
  ctrlKey: boolean
  metaKey: boolean
  altKey: boolean
  shiftKey: boolean
}

/** B1's colours, as on Chess.com: an arrow yellow and a square red; Ctrl (Cmd on macOS) swaps them; Alt blue;
 *  Shift green. On macOS Ctrl+click is the system's right-click, so Ctrl is not a modifier there. */
export function userMarkColor(kind: 'arrow' | 'square', m: Mods, mac: boolean): MarkColor {
  if (m.altKey) return 'blue'
  if (m.shiftKey) return 'green'
  const swap = mac ? m.metaKey : m.ctrlKey
  if (kind === 'arrow') return swap ? 'red' : 'yellow'
  return swap ? 'yellow' : 'red'
}

/** A press that draws: the right button, or (macOS) Ctrl with the main button, a one-button trackpad's right-click. */
export function isDrawPress(e: { button: number; ctrlKey: boolean }, mac: boolean): boolean {
  return e.button === 2 || (mac && e.button === 0 && e.ctrlKey)
}

export function isMac(): boolean {
  const nav = globalThis.navigator as (Navigator & { userAgentData?: { platform?: string } }) | undefined
  const p = nav?.userAgentData?.platform ?? nav?.platform ?? ''
  return /mac/i.test(p)
}

/** The square under a point of the board's box, or null outside it. */
export function squareAt(x: number, y: number, box: { left: number; top: number; width: number; height: number }, orientation: 'white' | 'black'): Key | null {
  const cx = Math.floor(((x - box.left) / box.width) * 8)
  const cy = Math.floor(((y - box.top) / box.height) * 8)
  if (cx < 0 || cx > 7 || cy < 0 || cy > 7) return null
  const f = orientation === 'white' ? cx : 7 - cx
  const r = orientation === 'white' ? 7 - cy : cy
  return (String.fromCharCode(97 + f) + String(r + 1)) as Key
}

/** UCI to an arrow (an app mark). */
export function uciArrow(uci: string, color: MarkColor, dashed = false): ArrowMark {
  return { kind: 'arrow', from: uci.slice(0, 2) as Key, to: uci.slice(2, 4) as Key, color, dashed }
}

/** The square highlight classes chessground draws under the pieces (`highlight.custom`), merged with the last move's. */
export function squareClasses(base: Map<Key, string>, marks: readonly Mark[]): Map<Key, string> {
  const out = new Map(base)
  for (const m of marks) {
    if (m.kind !== 'square') continue
    const prev = out.get(m.sq)
    out.set(m.sq, (prev ? prev + ' ' : '') + 'mk-' + m.color)
  }
  return out
}

/** FIX-1 G3: how far a check's dashed shaft runs on under its head, so no seam shows between the last dash's butt end and the
 *  head's base. */
export const DASH_UNDER_HEAD = 3 / 78

/** FIX-1 G3 (FIXPLAN FIX1-ARROWHEAD): a check's dashed shaft, laid out from the head back. The plain dash pattern ran from
 *  the arrow's start, so wherever the shaft's length left it, it cut a dash short at the head: a stub of a few pixels after
 *  a gap, which made the head's base read as two barbs ("drawn in slivers", EXPLAIN-4's visual checks; seen the same in
 *  Chromium and WebKit, then measured by harness/g3Arrowhead.ts; WebView2 itself not measured). Now the path runs from under the head (DASH_UNDER_HEAD past its
 *  base) back to the start, and the dash and gap are stretched together (at most half a period over a leg) so whole dashes
 *  fit: a whole dash meets the head and a whole dash starts the arrow. A knight's L gets one dash centred on its corner (a
 *  dash ending at the bend left a notch inside it, visual check of the fix, round 1) and each leg fitted on its own, as an
 *  explicit dash list. */
export function dashedShaft(g: ArrowGeometry, scale = 100): { d: string; dash: string } {
  const pts = g.shaft.map((p) => ({ ...p }))
  const n = pts.length
  pts[n - 1] = toward(pts[n - 1], g.tip, DASH_UNDER_HEAD)
  pts.reverse()
  const seg = (i: number) => Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y)
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${(p.x * scale).toFixed(2)} ${(p.y * scale).toFixed(2)}`).join(' ')
  const fmt = (v: number) => (v * scale).toFixed(2)
  if (pts.length === 2) {
    const len = seg(1)
    const k = Math.max(1, Math.round((len + GAP) / (DASH + GAP)))
    const f = len / (k * DASH + (k - 1) * GAP)
    return { d, dash: `${fmt(DASH * f)} ${fmt(GAP * f)}` }
  }
  // a knight's L, from the head: the leg into the head, the corner's dash (half on each leg), the leg from the start
  const nearHead = seg(1)
  const fromStart = seg(2)
  // the corner's dash: half a dash and half a stroke along each leg, so each arm reaches a dash's half past the other leg's
  // edge and reads as an L (at half a dash alone it read as a block with a bite: visual check of the fix, round 2)
  const half = DASH / 2 + STROKE / 2
  const list: number[] = []
  const leg = (len: number) => {
    // len - half filled with k (dash, gap) pairs, stretched to fit; none when the leg is shorter than half a period
    const room = len - half
    const k = room > 0 ? Math.round(room / (DASH + GAP)) : 0
    const f = k ? room / (k * (DASH + GAP)) : 0
    return { k, dash: DASH * f, gap: GAP * f, rest: k ? half : Math.max(len, 0) }
  }
  const a = leg(nearHead)
  for (let i = 0; i < a.k; i++) list.push(a.dash, a.gap)
  const b = leg(fromStart)
  list.push(a.rest + b.rest)
  for (let i = 0; i < b.k; i++) list.push(b.gap, b.dash)
  list.push(10) // a gap past the end (ten squares): the list never repeats
  return { d, dash: list.map(fmt).join(' ') }
}

/** The SVG path of a shaft, in units of `scale` per square. */
export function shaftPath(g: ArrowGeometry, scale = 100): string {
  return g.shaft.map((p, i) => `${i ? 'L' : 'M'}${(p.x * scale).toFixed(2)} ${(p.y * scale).toFixed(2)}`).join(' ')
}
export function headPoints(g: ArrowGeometry, scale = 100): string {
  return g.head.map((p) => `${(p.x * scale).toFixed(2)},${(p.y * scale).toFixed(2)}`).join(' ')
}
