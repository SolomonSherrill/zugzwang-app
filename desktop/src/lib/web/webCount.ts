/**
 * WEB-1 F (WEB.md Y13; STATS-1's way): the website's anonymous visit count. On the first visit of a calendar day, an ISO week
 * and a month, by this device's own calendar, the site posts the periods not yet sent and its version to Zugzwang's server
 * (server/src/updates.ts, POST /v1/count/web), which adds 1 per period to the (version, "web") row. Nothing else is sent: no
 * identifier, no cookie (credentials omitted). The periods are recorded as sent as the post goes out, whatever its outcome (the
 * app's rule, installCount.ts). Never with Settings → About's switch off (prefs.countInstall, on by default), never from another
 * address than the site's production one (zugzwangapp.com, www. too: a preview on pages.dev, a local build, the screenshots and the
 * tests count nothing), never with a version that is not a release's ("dev").
 */
import { localPeriods, markerHeader, readSent, type CountStore } from '../installCount'

export const WEB_COUNT_URL = 'https://api.zugzwangapp.com/v1/count/web'
/** localStorage: the periods last sent from this browser */
export const WEB_SENT_KEY = 'zugzwang.webCount'
/** the site's addresses (server/src/updates.ts SITE_ORIGIN is the same rule) */
export const SITE_ORIGIN = /^https:\/\/(?:(?:www\.)?zugzwangapp\.com|(?:[a-z0-9-]+\.)?zugzwang-site\.pages\.dev)$/
/** where a visit is counted: the production site only (WEB-1 F; previews are reached through SITE_ORIGIN but not counted) */
export const COUNT_ORIGIN = /^https:\/\/(?:www\.)?zugzwangapp\.com$/
const VERSION = /^\d{1,3}\.\d{1,3}\.\d{1,3}(-beta\.\d{1,4})?$/

export const webStore: CountStore = {
  get: () => {
    try {
      return globalThis.localStorage?.getItem(WEB_SENT_KEY) ?? null
    } catch {
      return null
    }
  },
  set: (v) => {
    try {
      globalThis.localStorage?.setItem(WEB_SENT_KEY, v)
    } catch {
      /* private mode: sent again next visit */
    }
  },
}

/** The body to post, or null (switch off, another address, not a release, nothing due) */
export function webCountBody(o: { on: boolean; origin: string; version: string | null | undefined; now: Date; sent: string | null }): string | null {
  if (!o.on || !COUNT_ORIGIN.test(o.origin) || !o.version || !VERSION.test(o.version)) return null
  const count = markerHeader({ beta: true, on: true, now: o.now, sent: readSent(o.sent) })
  return count ? JSON.stringify({ version: o.version, count }) : null
}

/** One visit's count: posted as plain text (the browser sends it without asking first), the periods recorded as sent first.
 *  Returns what was posted, or null. Never throws. */
export async function sendWebCount(o: {
  on: boolean
  origin: string
  version: string | null | undefined
  now: Date
  store?: CountStore
  post?: (body: string) => Promise<unknown>
}): Promise<string | null> {
  const store = o.store ?? webStore
  const body = webCountBody({ on: o.on, origin: o.origin, version: o.version, now: o.now, sent: store.get() })
  if (!body) return null
  store.set(JSON.stringify(localPeriods(o.now)))
  const post =
    o.post ??
    ((b: string) =>
      fetch(WEB_COUNT_URL, { method: 'POST', body: b, headers: { 'Content-Type': 'text/plain' }, mode: 'cors', credentials: 'omit', keepalive: true }))
  try {
    await post(body)
  } catch {
    /* uncounted this period: never sent again (installCount.ts's rule) */
  }
  return body
}
