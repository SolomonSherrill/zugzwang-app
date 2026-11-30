/**
 * The sound player (BOARD-1 D2): the chosen set's file for each event at the chosen volume; "None" plays nothing.
 * Sets: Piano, SFX and NES by Enigmahack (AGPLv3+; public/licenses/sounds.txt lists each file's source and SHA-256).
 */
import { prefs } from '../prefs.svelte'
import { setSoundPlayer, type SoundEvent } from './events'
import { soundFile } from './soundModel'

const cache = new Map<string, HTMLAudioElement>()

export function playFile(url: string, volume: number): void {
  try {
    let a = cache.get(url)
    if (!a) {
      a = new Audio(url)
      a.preload = 'auto'
      cache.set(url, a)
    }
    const b = a.paused ? a : (a.cloneNode(true) as HTMLAudioElement)
    b.volume = Math.min(1, Math.max(0, volume))
    b.currentTime = 0
    void b.play().catch(() => {})
  } catch {
    /* no audio (a test, or the system refused) */
  }
}

function play(e: SoundEvent): void {
  const url = soundFile(prefs.soundSet, e)
  if (url) playFile(url, prefs.volume)
}

/** Registered once at start (App). */
export function startSound(): void {
  setSoundPlayer(play)
}
