/** WEB-1b C5 (WEB.md "WEB-1b", Z6): a tab on an old version updates itself (owner's go, 2026-12-13). The build writes its id into
 *  the page (<meta name="zugzwang-build">) and into version.json beside it (tools/web1/site_sw.py); the page reads version.json,
 *  not cached, when the tab comes back into view and every CHECK_EVERY_MS, and when a file of its own build is missing. A newer
 *  build reloads the page when nothing is running, else the bar "A new version of Zugzwang is ready." with Reload. Pure. */
import type { BusyKind } from './webBusyModel'

/** Ten minutes: a deploy is rare (days apart) and a tab that comes back into view checks at once, so the timer is only for a tab
 *  left in view; a read of a 60-byte file every ten minutes per open tab costs nothing against Pages, and an old tab in view
 *  runs on for at most ten minutes, during which its own files are still served by its service worker's cache. */
export const CHECK_EVERY_MS = 10 * 60 * 1000

/** The page's own build id, or null (a development page has none: no checks) */
export function readBuild(doc: Pick<Document, 'querySelector'>): string | null {
  const v = doc.querySelector('meta[name="zugzwang-build"]')?.getAttribute('content') ?? ''
  return /^[0-9a-f]{8,64}$/.test(v) ? v : null
}

/** version.json's build id, or null when the answer is not the file (offline, or a page answered in its place) */
export function parseDeployed(contentType: string | null, body: string): string | null {
  if (!(contentType ?? '').includes('json')) return null
  try {
    const j = JSON.parse(body) as { build?: unknown }
    return typeof j.build === 'string' && /^[0-9a-f]{8,64}$/.test(j.build) ? j.build : null
  } catch {
    return null
  }
}

export function newer(current: string | null, deployed: string | null): boolean {
  return !!current && !!deployed && current !== deployed
}

export type UpdateStep = 'none' | 'reload' | 'bar'

export function decide(current: string | null, deployed: string | null, busy: BusyKind[]): UpdateStep {
  if (!newer(current, deployed)) return 'none'
  return busy.length ? 'bar' : 'reload'
}
