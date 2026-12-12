/**
 * WEB-1 F (WEB.md Y13): the rules file on the website. The page fetches it from Zugzwang's server (CORS for the site's addresses,
 * server/src/app.ts), 5 seconds at most, and hands it to the core, which checks it as the app does (signature, schema, serial,
 * expiry: zugzwang/core/rules.py) before it keeps it; the core's answer feeds the notices (the banner, a site whose Sync is off, a
 * page older than the web's minimum version). A fetch that fails leaves the rules the core holds (its shipped copy, or the last good
 * file). Nothing about the user is sent.
 */
import { api, type RulesStatus } from '../api'
import { rulesState } from '../rulesState.svelte'

export const RULES_URL = 'https://api.zugzwangapp.com/v1/rules'
export const RULES_TIMEOUT_MS = 5_000

export async function fetchRules(get: typeof fetch = fetch): Promise<string | null> {
  const ctl = new AbortController()
  const t = setTimeout(() => ctl.abort(), RULES_TIMEOUT_MS)
  try {
    const r = await get(RULES_URL, { mode: 'cors', credentials: 'omit', cache: 'no-cache', signal: ctl.signal })
    return r.ok ? await r.text() : null
  } catch {
    return null
  } finally {
    clearTimeout(t)
  }
}

/** The rules read at the visit's start: the file fetched and handed in, else the core's own */
export async function readWebRules(o: { get?: typeof fetch; status?: (raw?: string) => Promise<RulesStatus> } = {}): Promise<RulesStatus | null> {
  const status = o.status ?? ((raw?: string) => api.rulesStatus(false, raw))
  try {
    const raw = await fetchRules(o.get)
    const s = await status(raw ?? undefined)
    rulesState.status = s
    return s
  } catch {
    return null
  }
}
