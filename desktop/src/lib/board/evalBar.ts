/**
 * The eval bar (BOARD-1 B7, R9EvalBar): White's share from White's end (it follows Flip), the number at the winning
 * side's end in the colour of the part it sits on, mate as "M3", the tooltip "Black +4.2 at depth 14". Live analysis
 * never jumps back to a shallower depth's value (`holdDeeper`). Pure: tested in Node (evalBar.test.ts).
 */

export interface EvalValue {
  /** centipawns from White's side */
  cp?: number | null
  /** mate in N from White's side (negative: Black mates) */
  mate?: number | null
  /** White's win probability 0..1, when the caller has it (Review uses the stored curve) */
  wp?: number | null
  depth?: number | null
}

/** Lichess's curve (the one the classifier's accuracy uses), for a value with no wp of its own. */
export function winShare(cp: number): number {
  return 1 / (1 + Math.exp(-0.00368208 * cp))
}

export interface EvalBarView {
  /** White's share of the bar, 0..1 (0.5 with no value) */
  white: number
  /** the number, without sign: "4.2", "M3", or null with no value */
  text: string | null
  /** the winning side; null at 0.0 or with no value (then the number sits at White's end) */
  winner: 'white' | 'black' | null
  /** where the number sits: the bar's top or bottom, from the orientation */
  at: 'top' | 'bottom'
  /** the number's colour: on the light part (White's) or the dark part (tokens.css: #3A3B42, #C9C9CF) */
  ink: 'var(--track)' | 'var(--chart-line)'
  title: string | null
  label: string
}

export function evalBarView(v: EvalValue | null, orientation: 'white' | 'black'): EvalBarView {
  const has = !!v && (v.mate != null || v.cp != null || v.wp != null)
  let white = 0.5
  let text: string | null = null
  let winner: 'white' | 'black' | null = null
  if (has) {
    if (v!.mate != null && v!.mate !== 0) {
      winner = v!.mate > 0 ? 'white' : 'black'
      white = winner === 'white' ? 1 : 0
      text = 'M' + Math.abs(v!.mate)
    } else if (v!.cp != null) {
      const p = v!.cp / 100
      winner = Math.abs(p) < 0.05 ? null : p > 0 ? 'white' : 'black'
      white = v!.wp ?? winShare(v!.cp)
      text = Math.abs(p).toFixed(1)
    } else {
      white = v!.wp!
      winner = white > 0.5 ? 'white' : white < 0.5 ? 'black' : null
    }
  }
  white = Math.min(1, Math.max(0, white))
  const side = winner ?? 'white'
  // White's end is the bottom when White is at the bottom (orientation white)
  const at: 'top' | 'bottom' = (side === 'white') === (orientation === 'white') ? 'bottom' : 'top'
  const ink = side === 'white' ? 'var(--track)' : 'var(--chart-line)'
  const depth = v?.depth != null ? ` at depth ${v.depth}` : ''
  const who = winner === 'black' ? 'Black' : 'White'
  const title = text == null ? null : winner === null ? `Level, 0.0${depth}` : text.startsWith('M') ? `${who} mates in ${text.slice(1)}${depth}` : `${who} +${text}${depth}`
  const label = text == null ? 'No evaluation' : winner === null ? `Evaluation 0.0, level${depth}` : `Evaluation ${winner === 'black' ? '−' : '+'}${text}, ${who} is winning${depth}`
  return { white, text, winner, at, ink, title, label }
}

/** Live analysis: a new value replaces the shown one only when it is as deep or deeper, for the same position. */
export function holdDeeper(
  shown: { key: string; value: EvalValue } | null,
  next: { key: string; value: EvalValue },
): { key: string; value: EvalValue } {
  if (!shown || shown.key !== next.key) return next
  const a = shown.value.depth ?? 0
  const b = next.value.depth ?? 0
  return b >= a ? next : shown
}
