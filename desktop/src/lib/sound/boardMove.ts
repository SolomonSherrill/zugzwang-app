/**
 * BOARD-2 C1: the sound of a move made on a board that waits for the sidecar to place it (Review's exploring, Analyse a
 * position), played in the move's own task from the position on the board (chess.js), not when the answer comes back.
 */
import { Chess } from 'chess.js'
import { moveSound, playSound } from './events'

export function soundMove(fen: string, orig: string, dest: string, promo?: string): void {
  try {
    const mv = new Chess(fen).move({ from: orig, to: dest, promotion: promo as 'q' | 'n' | 'r' | 'b' | undefined })
    playSound(moveSound(mv.san))
  } catch {
    /* not a legal move here: the sidecar refuses it, no sound */
  }
}
