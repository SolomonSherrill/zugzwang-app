/**
 * The sound events (BOARD-1 D2): every screen names the event, the player (sound.svelte.ts) picks the file from the
 * chosen set at the chosen volume, or plays nothing with "None". Until a player is registered, events are recorded
 * only (the harness and tests read `soundLog`).
 */
export type SoundEvent =
  | 'move'
  | 'capture'
  | 'check'
  | 'castle'
  | 'promote'
  | 'start'
  | 'end-win'
  | 'end-loss'
  | 'end-draw'
  | 'lowtime'
  | 'illegal'
  | 'right'
  | 'wrong'

let player: ((e: SoundEvent) => void) | null = null
export const soundLog: SoundEvent[] = []
// the harness and the browser tests read what played
;(globalThis as unknown as { __soundLog?: SoundEvent[] }).__soundLog = soundLog

export function setSoundPlayer(p: ((e: SoundEvent) => void) | null): void {
  player = p
}

/** FIX-1 F8: what keeps the sound output ready while a game is on (sound.svelte.ts registers it); `soundHeld` is read by
 *  the browser tests. */
let holder: ((on: boolean) => void) | null = null
export function setSoundHolder(h: ((on: boolean) => void) | null): void {
  holder = h
}
let held = false
/** A game against the engine or a bot starts (true) or ends (false): the player keeps its output open between moves, so a
 *  move after a long think (C3's human move time) sounds as its piece starts, not after the audio wakes up. */
export function holdSound(on: boolean): void {
  if (on === held) return
  held = on
  ;(globalThis as unknown as { __soundHeld?: boolean }).__soundHeld = on
  try {
    holder?.(on)
  } catch {
    /* a sound never breaks a game */
  }
}

export function playSound(e: SoundEvent): void {
  soundLog.push(e)
  if (soundLog.length > 200) soundLog.splice(0, soundLog.length - 200)
  try {
    player?.(e)
  } catch {
    /* a sound never breaks a move */
  }
}

/** The sound of a move from its SAN: castle, promotion, check (and mate), capture, else a move. */
export function moveSound(san: string): SoundEvent {
  if (san.startsWith('O-O')) return 'castle'
  if (san.includes('=')) return 'promote'
  if (san.includes('+') || san.includes('#')) return 'check'
  if (san.includes('x')) return 'capture'
  return 'move'
}

/** FIX-B11 D (owner, 2026-11-30: "right 3 but it ONLY fires on the last correct move"): a correct move in a puzzle or the
 *  opening trainer plays "right" only when it is the last one (it solves the puzzle, or finishes the line); every earlier
 *  correct move plays its own move sound, once. */
export function correctMoveSound(san: string, last: boolean): SoundEvent {
  return last ? 'right' : moveSound(san)
}

/** The game-end sound, one per ending as the user saw it (D2): won, lost, drawn; a game the user did not play (no
 *  side) reads as White's. The sets have no separate sounds for mate, resignation or time (lila maps them the same). */
export function endSound(result: string, you: 'white' | 'black' | null): SoundEvent {
  if (result === '1/2-1/2') return 'end-draw'
  const won = (result === '1-0') === ((you ?? 'white') === 'white')
  return won ? 'end-win' : 'end-loss'
}
