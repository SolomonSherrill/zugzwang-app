/** The sound sets and which file each event plays (BOARD-1 D2). Pure: tested in Node (soundModel.test.ts). */
import type { SoundEvent } from './events'

export const SOUND_SETS = [
  { id: 'piano', name: 'Piano' },
  { id: 'sfx', name: 'SFX' },
  { id: 'nes', name: 'NES' },
] as const
export type SoundSetId = (typeof SOUND_SETS)[number]['id'] | 'none'

/** Every set has these files (each a real file of that set, public/licenses/sounds.txt). */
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

/** The file an event plays in a set, or null with "None" (an unknown set falls back to the first). */
export function soundFile(set: string, e: SoundEvent): string | null {
  if (set === 'none') return null
  const s = SOUND_SETS.find((x) => x.id === set) ?? SOUND_SETS[0]
  return `/sounds/${s.id}/${EVENT_FILE[e]}.mp3`
}
