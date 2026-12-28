/** WEB-1b C2, C3 (WEB.md "WEB-1b", Z3, Z4): one tab owns the website's library. The library's storage (SQLite's SAH pool in the
 *  browser's private file system) has one holder at a time, so a second tab that started its core failed ("the engine backend
 *  stopped"). Now the page holds the Web Lock LOCK for its life: a page that cannot take it starts no core and shows "Zugzwang is
 *  open in another tab." with "Use it here"; the button reloads the page, which then takes the lock from the owner (steal). The
 *  owner hears that it lost the lock (its request rejects), stops its core and shows the same notice. Before the button, the
 *  notice asks the owner what it is doing (a BroadcastChannel), so it can say what the hand-over stops. Where the browser has no
 *  Web Locks the page starts as before, and the core's wait (libraryWait.mjs) is what remains.
 *
 *  A factory over its dependencies, so the tests drive it with a fake lock manager and channel (libraryOwner.test.ts). */
import type { BusyKind } from './webBusyModel'

export const LOCK = 'zugzwang-library'
export const CHANNEL = 'zugzwang-library'
/** set by "Use it here" for the reload that follows: that page takes the lock (steal) instead of asking for it */
export const TAKE_KEY = 'zz.web.take'

export type LockCallback = (lock: unknown) => unknown
export interface LocksLike {
  request(name: string, options: { ifAvailable?: boolean; steal?: boolean }, callback: LockCallback): Promise<unknown>
}
export interface ChannelLike {
  postMessage(m: unknown): void
  onmessage: ((e: { data: unknown }) => void) | null
  close(): void
}
export interface OwnerDeps {
  locks: LocksLike | null
  session: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | null
  channel: () => ChannelLike | null
  reload: () => void
  busyNow: () => BusyKind[]
  /** another tab took the library: stop the core, show the notice */
  onLost: () => void
}
/** owner: this page has the library; other: another tab has it; unsupported: no Web Locks here (the page starts as before) */
export type Claim = 'owner' | 'other' | 'unsupported'

export function createLibraryOwner(d: OwnerDeps) {
  let owner = false
  let letGo: (() => void) | null = null
  let ch: ChannelLike | null = null
  let took = false

  function answerAsks() {
    ch = d.channel()
    if (!ch) return
    const c = ch
    c.onmessage = (e) => {
      const m = e.data as { ask?: string } | null
      if (m && typeof m.ask === 'string' && owner) c.postMessage({ answer: m.ask, busy: d.busyNow() })
    }
  }

  /** Take the library if it is free (or, after "Use it here", take it from its owner) */
  function claim(): Promise<Claim> {
    const locks = d.locks
    if (!locks) return Promise.resolve('unsupported')
    let steal = false
    try {
      steal = d.session?.getItem(TAKE_KEY) === '1'
      d.session?.removeItem(TAKE_KEY)
    } catch {
      /* storage refused: ask as usual */
    }
    took = steal
    return new Promise<Claim>((resolve) => {
      let settled = false
      const done = (c: Claim) => {
        if (!settled) {
          settled = true
          resolve(c)
        }
      }
      locks
        .request(LOCK, steal ? { steal: true } : { ifAvailable: true }, (lock) => {
          if (!lock) {
            done('other')
            return null
          }
          owner = true
          answerAsks()
          done('owner')
          return new Promise<void>((r) => (letGo = r))
        })
        .then(
          () => {},
          () => {
            // the lock was taken by another tab ("Use it here" there: AbortError), or the request failed (then: as before the lock)
            const was = owner
            owner = false
            letGo = null
            ch?.close()
            ch = null
            if (was) d.onLost()
            else done('unsupported')
          },
        )
    })
  }

  /** Let the library go (the page is left: pagehide) */
  function release(): void {
    owner = false
    ch?.close()
    ch = null
    const r = letGo
    letGo = null
    r?.()
  }

  /** "Use it here": the page reloads and takes the library from the tab that has it */
  function takeOver(): void {
    try {
      d.session?.setItem(TAKE_KEY, '1')
    } catch {
      /* storage refused: the reload asks as usual */
    }
    d.reload()
  }

  /** What the owner is doing (null: no answer in time, or no channel here) */
  function askBusy(ms = 800): Promise<BusyKind[] | null> {
    const c = d.channel()
    if (!c) return Promise.resolve(null)
    const id = Math.random().toString(36).slice(2)
    return new Promise((resolve) => {
      const t = setTimeout(() => {
        c.close()
        resolve(null)
      }, ms)
      c.onmessage = (e) => {
        const m = e.data as { answer?: string; busy?: BusyKind[] } | null
        if (m && m.answer === id) {
          clearTimeout(t)
          c.close()
          resolve(Array.isArray(m.busy) ? m.busy : [])
        }
      }
      c.postMessage({ ask: id })
    })
  }

  return { claim, release, takeOver, askBusy, isOwner: () => owner, tookOver: () => took }
}
