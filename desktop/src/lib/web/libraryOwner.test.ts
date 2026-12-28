import { describe, expect, it, vi } from 'vitest'
import { createLibraryOwner, LOCK, TAKE_KEY, type ChannelLike, type LockCallback, type LocksLike, type OwnerDeps } from './libraryOwner'
import type { BusyKind } from './webBusyModel'

/** WEB-1b C2, C3: one tab owns the library (a Web Lock held for the page's life); "Use it here" takes it; the owner hears it lost
 *  it; a page left lets it go. A fake lock manager (one exclusive lock per name, ifAvailable and steal as the Web Locks API has
 *  them) and a fake BroadcastChannel shared by the tabs of one browser. */
function browser() {
  const holders = new Map<string, { release: () => void; reject: (e: Error) => void }>()
  const waiting: (() => void)[] = []
  const locks: LocksLike = {
    request(name, opts, cb: LockCallback) {
      return new Promise((resolve, reject) => {
        const grant = () => {
          const out = Promise.resolve(cb({ name }))
          holders.set(name, { release: () => {}, reject })
          out.then((v) => {
            if (holders.get(name)?.reject === reject) holders.delete(name)
            resolve(v)
            waiting.shift()?.()
          })
        }
        const held = holders.get(name)
        if (opts.steal) {
          if (held) {
            holders.delete(name)
            held.reject(Object.assign(new Error('stolen'), { name: 'AbortError' }))
          }
          grant()
        } else if (held) {
          if (opts.ifAvailable) Promise.resolve(cb(null)).then(resolve)
          else waiting.push(grant)
        } else grant()
      })
    },
  }
  const channels = new Set<ChannelLike>()
  const channel = (): ChannelLike => {
    const c: ChannelLike = {
      onmessage: null,
      postMessage: (m) => {
        for (const o of channels) if (o !== c) setTimeout(() => o.onmessage?.({ data: m }), 0)
      },
      close: () => void channels.delete(c),
    }
    channels.add(c)
    return c
  }
  return { locks, channel, holders }
}

function tab(b: ReturnType<typeof browser>, busy: BusyKind[] = [], session = new Map<string, string>()) {
  const lost = vi.fn()
  const reload = vi.fn()
  const deps: OwnerDeps = {
    locks: b.locks,
    session: { getItem: (k) => session.get(k) ?? null, setItem: (k, v) => void session.set(k, v), removeItem: (k) => void session.delete(k) },
    channel: b.channel,
    reload,
    busyNow: () => busy,
    onLost: lost,
  }
  return { owner: createLibraryOwner(deps), lost, reload, session }
}

describe('one tab owns the library', () => {
  it('the first tab owns it; a second tab does not, and starts nothing', async () => {
    const b = browser()
    const a = tab(b)
    const c = tab(b)
    expect(await a.owner.claim()).toBe('owner')
    expect(await c.owner.claim()).toBe('other')
    expect(a.owner.isOwner()).toBe(true)
    expect(c.owner.isOwner()).toBe(false)
    expect(b.holders.has(LOCK)).toBe(true)
  })

  it('"Use it here" reloads the tab, which takes the library; the first tab hears it lost it', async () => {
    const b = browser()
    const a = tab(b)
    const c = tab(b)
    await a.owner.claim()
    await c.owner.claim()
    c.owner.takeOver()
    expect(c.reload).toHaveBeenCalledTimes(1)
    expect(c.session.get(TAKE_KEY)).toBe('1')
    // the reloaded page: the same tab's session storage
    const c2 = tab(b, [], c.session)
    expect(await c2.owner.claim()).toBe('owner')
    expect(c2.owner.tookOver()).toBe(true)
    expect(c2.session.has(TAKE_KEY)).toBe(false)              // once only: a later reload asks as usual
    await vi.waitFor(() => expect(a.lost).toHaveBeenCalledTimes(1))
    expect(a.owner.isOwner()).toBe(false)
  })

  it('a page left lets the library go, so the next page owns it', async () => {
    const b = browser()
    const a = tab(b)
    await a.owner.claim()
    a.owner.release()
    await vi.waitFor(() => expect(b.holders.has(LOCK)).toBe(false))
    const next = tab(b)
    expect(await next.owner.claim()).toBe('owner')
    expect(a.lost).not.toHaveBeenCalled()
  })

  it('without Web Locks the page starts as before', async () => {
    const t = createLibraryOwner({ locks: null, session: null, channel: () => null, reload: () => {}, busyNow: () => [], onLost: () => {} })
    expect(await t.claim()).toBe('unsupported')
  })

  it('a lock request that fails (not a theft) starts the page as before', async () => {
    const locks: LocksLike = { request: () => Promise.reject(Object.assign(new Error('denied'), { name: 'SecurityError' })) }
    const t = createLibraryOwner({ locks, session: null, channel: () => null, reload: () => {}, busyNow: () => [], onLost: () => {} })
    expect(await t.claim()).toBe('unsupported')
  })
})

describe('the hand-over says what it stops', () => {
  it('the second tab asks the owner what it is doing', async () => {
    const b = browser()
    const a = tab(b, ['review', 'download'])
    const c = tab(b)
    await a.owner.claim()
    await c.owner.claim()
    expect(await c.owner.askBusy()).toEqual(['review', 'download'])
  })

  it('an owner doing nothing says so; no owner: no answer', async () => {
    const b = browser()
    const a = tab(b, [])
    const c = tab(b)
    await a.owner.claim()
    expect(await c.owner.askBusy()).toEqual([])
    a.owner.release()
    expect(await c.owner.askBusy(50)).toBe(null)
  })
})
