/**
 * SHIP-1 Z3 (EXPLANATIONS.md "SHIP-1"; his words: "i think yellow square for what changes, and moves keep their glyph color"): Review's
 * board keeps the move's label colour on its two squares (Settings' label-colour switch) while a card's marks or a check's marks show.
 * Only a square mark on one of those two squares takes the tint away, so that square shows the mark's colour unmixed (CHECK-1 B's
 * reason for turning the tint off under marks). Pure, so it is tested apart from the screen.
 */
import type { Mark } from '../board/marks'

/** whether a drawn square mark covers one of the move's two squares (then the tint goes) */
export function tintCovered(lastMove: readonly [string, string] | null, marks: readonly Mark[]): boolean {
  if (!lastMove) return false
  return marks.some((m) => m.kind === 'square' && (m.sq === lastMove[0] || m.sq === lastMove[1]))
}
