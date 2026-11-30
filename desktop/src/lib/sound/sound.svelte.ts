/**
 * The sound player (BOARD-1 D2): the chosen set's file for each event at the chosen volume; "None" plays nothing.
 * Sets: Wood (FIX-B11 D, the default; CC0) and Piano, SFX and NES by Enigmahack (AGPLv3+); public/licenses/sounds.txt
 * lists each file's source and SHA-256.
 *
 * BOARD-2 C1 (owner, 2026-11-29 20:17: "move sounds should be played as soon as the move is played"): every file of the
 * chosen set is fetched and decoded ahead (Web Audio's decodeAudioData, off the main thread), so playing one is a buffer
 * started on the audio thread: no load, no decode and no media element when the move is made. The callers play the sound
 * in the move's own task (the drop, the click, the arrow key, a premove played, the opponent's move arriving). Until a set's
 * buffers are ready (or with no Web Audio) the old media-element path plays it.
 */
import { prefs } from '../prefs.svelte'
import { setSoundPlayer, type SoundEvent } from './events'
import { EVENT_FILE, soundFile } from './soundModel'

const cache = new Map<string, HTMLAudioElement>()

/** The media-element path (a sample in Settings before the buffers are ready, or no Web Audio). */
export function playElement(url: string, volume: number): void {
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

let ctx: AudioContext | null = null
const buffers = new Map<string, AudioBuffer>()
const loading = new Map<string, Promise<void>>()

function context(): AudioContext | null {
  if (ctx) return ctx
  try {
    const C = (globalThis as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext }).AudioContext ??
      (globalThis as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    ctx = C ? new C() : null
  } catch {
    ctx = null
  }
  return ctx
}

/** Fetch and decode one file once; never throws. */
function load(url: string): Promise<void> {
  const c = context()
  if (!c || buffers.has(url)) return Promise.resolve()
  let p = loading.get(url)
  if (!p) {
    p = fetch(url)
      .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
      .then((b) => c.decodeAudioData(b))
      .then((buf) => void buffers.set(url, buf))
      .catch(() => void loading.delete(url))
    loading.set(url, p)
  }
  return p
}

/** Every file a set plays, decoded ahead (BOARD-2 C1). */
export function preloadSet(set: string): Promise<void> {
  if (set === 'none') return Promise.resolve()
  const urls = new Set(Object.keys(EVENT_FILE).map((e) => soundFile(set, e as SoundEvent)).filter((u): u is string => !!u))
  return Promise.all([...urls].map(load)).then(() => {})
}

/** Play a file: its decoded buffer when ready (nothing to load or decode now), else the media element. */
export function playFile(url: string, volume: number): void {
  const c = ctx
  const buf = buffers.get(url)
  if (c && buf) {
    try {
      if (c.state === 'suspended') void c.resume()
      const src = c.createBufferSource()
      src.buffer = buf
      const gain = c.createGain()
      gain.gain.value = Math.min(1, Math.max(0, volume))
      src.connect(gain).connect(c.destination)
      src.start()
      return
    } catch {
      /* fall through to the element */
    }
  }
  void load(url)
  playElement(url, volume)
}

function play(e: SoundEvent): void {
  const url = soundFile(prefs.soundSet, e)
  if (url) playFile(url, prefs.volume)
}

/** Registered once at start (App); the chosen set is decoded ahead now and whenever it changes. */
export function startSound(): void {
  setSoundPlayer(play)
  $effect.root(() => {
    $effect(() => {
      void preloadSet(prefs.soundSet)
    })
  })
  // a context made before any gesture starts suspended: the first press resumes it, so the first move is heard at once
  const wake = () => {
    if (ctx && ctx.state === 'suspended') void ctx.resume()
  }
  for (const ev of ['pointerdown', 'keydown'] as const) globalThis.addEventListener?.(ev, wake, { capture: true, passive: true })
}
