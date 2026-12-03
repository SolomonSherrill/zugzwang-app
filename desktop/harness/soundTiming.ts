/**
 * FIX-1 F8: timing a move's sound against its piece's animation in the browser harness, for harness/fix1Sound.ts (the
 * measurement, review/scratch/fix1/f8_sound.out) and sound/moveSoundTiming.browser.test.ts (the test that holds it).
 * Each event carries performance.now(): the sound log's entries (sound/events.ts), chessground's "anim" class added to and
 * removed from a piece, the audio path's work (a buffer started, with its context's state; a media element played and
 * when it reported playing; a resume and when it resolved).
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import type { Page } from 'playwright'

export type Ev = { k: 'sound' | 'animStart' | 'animEnd' | 'bufStart' | 'resumed' | 'elPlay' | 'elPlaying'; t: number; e?: string; p?: string }

/** The harness serves the private fixtures as its public folder: the app's own sound files come from desktop/public here,
 *  so the player decodes them ahead and plays buffers as the app does. */
export async function serveSounds(p: Page, publicDir: string): Promise<void> {
  await p.route('**/sounds/**', (r) =>
    r.fulfill({ body: readFileSync(resolve(publicDir, new URL(r.request().url()).pathname.slice(1))), contentType: 'audio/wav' }),
  )
}

export async function instrumentSound(p: Page): Promise<void> {
  await p.addInitScript(() => {
    const w = window as unknown as { __ev: Ev[]; __soundLog?: string[] }
    type Ev = { k: string; t: number; e?: string; p?: string }
    w.__ev = []
    let hooked = false
    const hook = () => {
      const l = w.__soundLog
      if (l && !hooked) {
        const push = l.push.bind(l)
        l.push = (...a: string[]) => { for (const e of a) (w.__ev as Ev[]).push({ k: 'sound', e, t: performance.now() }); return push(...a) }
        hooked = true
      }
      if (!hooked) requestAnimationFrame(hook)
    }
    hook()
    // what the audio path does with each sound: a buffer started (and the context's state then), or a media element
    // played and when it reported playing; a suspended context's resume and when it resolved
    const AB = (globalThis as unknown as { AudioBufferSourceNode?: { prototype: { start: (...a: unknown[]) => void } } }).AudioBufferSourceNode
    if (AB) {
      const st = AB.prototype.start
      AB.prototype.start = function (this: { context: AudioContext }, ...a: unknown[]) {
        const c = this.context
        ;(w.__ev as Ev[]).push({ k: 'bufStart', t: performance.now(), e: c.state + ((globalThis as unknown as { __soundHeld?: boolean }).__soundHeld ? ' held' : ' not held') + ' ct=' + c.currentTime.toFixed(3) + ' lat=' + ((c.baseLatency ?? 0) * 1000).toFixed(0) + '+' + (((c as unknown as { outputLatency?: number }).outputLatency ?? 0) * 1000).toFixed(0) })
        return st.apply(this, a)
      }
      const AC = (globalThis as unknown as { AudioContext: { prototype: AudioContext } }).AudioContext
      // every context made, so a run can suspend the player's as an idle output would be
      const Orig = (globalThis as unknown as { AudioContext: new () => AudioContext }).AudioContext
      ;(globalThis as unknown as { AudioContext: unknown }).AudioContext = class extends Orig {
        constructor() {
          super()
          ;((w as unknown as { __ctxs: AudioContext[] }).__ctxs ??= []).push(this)
        }
      }
      const rs = AC.prototype.resume
      AC.prototype.resume = function (this: AudioContext) {
        const t0 = performance.now(), from = this.state
        const p = rs.call(this)
        p.then(() => (w.__ev as Ev[]).push({ k: 'resumed', t: performance.now(), e: from + ' -> ' + this.state + ' in ' + (performance.now() - t0).toFixed(0) + ' ms' }))
        return p
      }
    }
    const mp = HTMLMediaElement.prototype.play
    HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
      const t0 = performance.now()
      ;(w.__ev as Ev[]).push({ k: 'elPlay', t: t0, e: this.src.split('/').slice(-2).join('/') })
      this.addEventListener('playing', () => (w.__ev as Ev[]).push({ k: 'elPlaying', t: performance.now(), e: (performance.now() - t0).toFixed(0) + ' ms after play()' }), { once: true })
      return mp.call(this)
    }
    const name = (el: Element) => el.className.replace(/\banim\b/, '').trim() + '@' + ((el as unknown as { cgKey?: string }).cgKey ?? '')
    new MutationObserver((ms) => {
      const now = performance.now()
      for (const m of ms) {
        if (m.type === 'attributes' && (m.target as Element).tagName === 'PIECE') {
          const el = m.target as Element
          const has = el.classList.contains('anim')
          const had = (m.oldValue ?? '').split(/\s+/).includes('anim')
          if (has && !had) (w.__ev as Ev[]).push({ k: 'animStart', t: now, p: name(el) })
          if (!has && had) (w.__ev as Ev[]).push({ k: 'animEnd', t: now, p: name(el) })
        } else if (m.type === 'childList') {
          for (const n of m.addedNodes) if ((n as Element).tagName === 'PIECE' && (n as Element).classList.contains('anim')) (w.__ev as Ev[]).push({ k: 'animStart', t: now, p: name(n as Element) })
        }
      }
    }).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'], attributeOldValue: true })
  })
}

export const takeEvents = (p: Page): Promise<Ev[]> => p.evaluate(() => (window as unknown as { __ev: Ev[] }).__ev.splice(0))

const NOT_MOVES = ['start', 'end-win', 'end-loss', 'end-draw', 'lowtime']
export interface Paired {
  sound: string
  /** the sound's call from its piece's animation start (negative: the sound first); null with no animation (a drop) */
  fromStart: number | null
  /** the piece's travel, start to end, when its end was seen */
  travel: number | null
  /** the sound called at or after the piece landed */
  afterLanding: boolean
  piece: string
  /** the audio path's first step for this sound: a buffer started or a media element played, and how long after the call */
  audio: { k: Ev['k']; after: number; e?: string } | null
  /** every audio event within 1.5 s after the call (a resume, a media element's "playing") */
  rest: { k: Ev['k']; after: number; e?: string }[]
}
/** Each move sound paired with the piece animation that starts nearest it. */
export function pairSounds(ev: Ev[]): Paired[] {
  const starts = ev.filter((e) => e.k === 'animStart')
  return ev
    .filter((e) => e.k === 'sound' && !NOT_MOVES.includes(e.e!))
    .map((s) => {
      const a = starts.length ? starts.reduce((b, x) => (Math.abs(x.t - s.t) < Math.abs(b.t - s.t) ? x : b)) : null
      const end = a ? ev.find((e) => e.k === 'animEnd' && e.p === a.p && e.t >= a.t) : undefined
      const near = ev.filter((e) => ['bufStart', 'resumed', 'elPlay', 'elPlaying'].includes(e.k) && e.t >= s.t - 1 && e.t <= s.t + 1500)
      const first = near.find((e) => e.k === 'bufStart' || e.k === 'elPlay')
      return {
        sound: s.e!,
        fromStart: a ? s.t - a.t : null,
        travel: a && end ? end.t - a.t : null,
        afterLanding: !!end && s.t >= end.t - 1,
        piece: a ? (a.p ?? '').split('@')[0] : '',
        audio: first ? { k: first.k, after: first.t - s.t, e: first.e } : null,
        rest: near.filter((e) => e !== first).map((e) => ({ k: e.k, after: e.t - s.t, e: e.e })),
      }
    })
}
/** The measurement's lines for one side's move. */
export function describe(who: string, ps: Paired[]): string[] {
  const out: string[] = []
  for (const x of ps) {
    out.push(
      x.fromStart === null
        ? `${who}: sound "${x.sound}" with no piece animation (the piece placed, a drop)`
        : `${who}: sound "${x.sound}" ${x.fromStart.toFixed(0)} ms from the piece's start (${x.piece}), its travel ${x.travel === null ? 'no end seen' : x.travel.toFixed(0) + ' ms'}; sound ${x.afterLanding ? 'AFTER it landed' : 'while it moves or before'}`,
    )
    if (x.audio) out.push(`      audio: ${x.audio.k} +${x.audio.after.toFixed(0)} ms after the sound's call (${x.audio.e})`)
    for (const r of x.rest) if (r.k !== 'bufStart') out.push(`      audio: ${r.k} +${r.after.toFixed(0)} ms after the sound's call (${r.e})`)
  }
  return out
}
