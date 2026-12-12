/** The sound sets and which file each event plays (BOARD-1 D2; FIX-B11 D: Wood). Pure: tested in Node (soundModel.test.ts). */
import type { SoundEvent } from './events'

/** Wood first: the default (FIX-B11 D, owner 2026-11-30); Piano, SFX and NES by Enigmahack (BOARD-1 D2). */
export const SOUND_SETS = [
  { id: 'wood', name: 'Wood' },
  { id: 'piano', name: 'Piano' },
  { id: 'sfx', name: 'SFX' },
  { id: 'nes', name: 'NES' },
] as const
export type SoundSetId = (typeof SOUND_SETS)[number]['id'] | 'none'

/** Piano, SFX and NES: each has these files (each a real file of that set, public/licenses/sounds.txt). */
export const EVENT_FILE: Record<SoundEvent, string> = {
  move: 'Move',
  castle: 'Move',
  capture: 'Capture',
  check: 'Check',
  promote: 'NewPM',
  start: 'NewChallenge',
  'end-win': 'Victory',
  'end-loss': 'Defeat',
  'end-draw': 'Draw',
  lowtime: 'LowTime',
  illegal: 'Berserk',
  right: 'GenericNotify',
  wrong: 'Explosion',
}

/** Wood (the owner's picks, 2026-11-30; DESIGN.md "Owner rulings, 2026-11-30"): the files as picked, under their
 *  candidate names, and no sound for a game's start. public/licenses/sounds.txt lists each file's source and SHA-256. */
export const WOOD_FILE: Record<SoundEvent, string | null> = {
  move: 'move-3.wav',
  capture: 'capture-3.wav',
  castle: 'castle-c.wav',
  promote: 'promote-c.wav',
  check: 'check-b.wav',
  start: null,
  'end-win': 'end-win-1.wav',
  'end-loss': 'end-loss-1.wav',
  'end-draw': 'end-draw-1.wav',
  lowtime: 'lowtime-2.wav',
  illegal: 'illegal-e.wav',
  right: 'right-3.wav',
  wrong: 'wrong-1.wav',
}

/** The file an event plays in a set, or null with "None" or an event the set has no sound for (Wood's start). An
 *  unknown set falls back to the first (Wood). */
export function soundFile(set: string, e: SoundEvent): string | null {
  if (set === 'none') return null
  const s = SOUND_SETS.find((x) => x.id === set) ?? SOUND_SETS[0]
  if (s.id === 'wood') {
    const f = WOOD_FILE[e]
    return f ? `${import.meta.env.BASE_URL}sounds/wood/${f}` : null   // WEB-0: the site serves the app under its own path
  }
  return `${import.meta.env.BASE_URL}sounds/${s.id}/${EVENT_FILE[e]}.mp3`
}
