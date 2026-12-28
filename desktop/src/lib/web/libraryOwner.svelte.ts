/** WEB-1b C2, C3: the page's one library owner (libraryOwner.ts) with the browser's Web Locks and BroadcastChannel, and the
 *  notice's state. Website only. */
import { sidecar } from '../api'
import { CHANNEL, createLibraryOwner } from './libraryOwner'
import type { BusyKind } from './webBusyModel'
import { busyNow } from './webBusy.svelte'
import { markLeftNormally } from './webEngine.svelte'

/** shown: the notice covers the page (another tab has the library); busy: what that tab said it is doing (null: no answer);
 *  asked: an answer was waited for at least once */
export const ownerNotice = $state({ shown: false, busy: null as BusyKind[] | null, asking: false, asked: false })

const session = (): Storage | null => {
  try {
    return globalThis.sessionStorage ?? null
  } catch {
    return null
  }
}

export const libraryOwner = createLibraryOwner({
  locks: (typeof navigator !== 'undefined' && (navigator.locks as unknown as import('./libraryOwner').LocksLike)) || null,
  session: session(),
  channel: () => (typeof BroadcastChannel !== 'undefined' ? (new BroadcastChannel(CHANNEL) as unknown as import('./libraryOwner').ChannelLike) : null),
  reload: () => location.reload(),
  busyNow,
  onLost: () => {
    // a hand-over is not a lost tab: the next page's engine check must not read a review cut short as the engine's crash
    markLeftNormally()
    void sidecar.stop()
    ownerNotice.busy = null
    ownerNotice.shown = true
  },
})

/** What the tab that has the library is doing: asked when the notice shows and again when "Use it here" is pressed */
export async function askOwner(): Promise<BusyKind[] | null> {
  ownerNotice.asking = true
  const busy = await libraryOwner.askBusy()
  ownerNotice.busy = busy
  ownerNotice.asking = false
  ownerNotice.asked = true
  return busy
}
