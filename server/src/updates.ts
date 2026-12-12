/**
 * STATS-1 (STATS.md, rulings S2, S3; owner 2026-12-09): the update feed with an anonymous count of active installs.
 *
 * `GET /v1/updates/<target>/<arch>/<version>/latest.json` (the updater's `{{target}}`, `{{arch}}` and `{{current_version}}`)
 * answers with GitHub's current `latest.json`, the body itself (the updater follows the address it is given and reads the JSON;
 * serving the body means the request's count header never travels on to GitHub). When the request carries the app's period
 * markers, the header `Zugzwang-Count: day=2026-12-09, week=2026-W50, month=2026-12` (only the periods this install has not yet
 * been counted in), 1 is added to the row (period, version, platform) of each, in `install_counts`. **Nothing else is
 * stored: no address, no install id, no user agent, no account** (a marker carries a date, not an identifier). The
 * connecting address is read only as the other unsigned routes read it: hashed, as the key of the per-address rate limit
 * (Cloudflare's binding, or this isolate's memory), never written.
 *
 * The count never stands in the update's way: a marker that does not parse is ignored, a failed write is ignored, and a feed
 * GitHub does not answer is a 502, so the updater goes on to its next endpoint, GitHub's own feed (ruling S3). An address
 * over the limit (more than 20 requests a minute: one install sends one at launch and one per "Check now") gets a 429,
 * counts nothing, and the updater goes on to GitHub the same way.
 */
import { MemoryLimiter, allowed, type RateLimitBinding } from './ratelimit'
import { sha256Hex } from './encoding'
import { channel, type Channel } from './rules'

/** the fixed update address compiled into every beta (`.claude/rules/release.md`): the counter serves what it serves */
export const FEED_URL = 'https://github.com/SolomonSherrill/zugzwang-app/releases/latest/download/latest.json'
export const COUNT_HEADER = 'Zugzwang-Count'
export const UPDATES_PATH = /^\/v1\/updates\/([a-z]+)\/([a-z0-9_]+)\/([^/]+)\/latest\.json$/

/** the updater's `{{target}}` and `{{arch}}` values a Zugzwang build can send (tauri-plugin-updater 2.14) */
const TARGETS = new Set(['darwin', 'windows', 'linux'])
const ARCHES = new Set(['aarch64', 'x86_64', 'i686', 'armv7'])
/** a released version: 0.1.0-beta.32, or one with no pre-release part */
const VERSION = /^\d{1,3}\.\d{1,3}\.\d{1,3}(-beta\.\d{1,4})?$/

export type PeriodKind = 'day' | 'week' | 'month'
const KINDS: PeriodKind[] = ['day', 'week', 'month']
const FORMS: Record<PeriodKind, RegExp> = {
  day: /^\d{4}-\d{2}-\d{2}$/,
  week: /^\d{4}-W\d{2}$/,
  month: /^\d{4}-\d{2}$/,
}

const pad = (n: number) => String(n).padStart(2, '0')

/** the ISO week of a calendar date (Monday first; week 1 holds the year's first Thursday), as 2026-W50 */
export function isoWeek(y: number, m: number, d: number): string {
  const t = new Date(Date.UTC(y, m - 1, d))
  const dow = (t.getUTCDay() + 6) % 7 // Monday 0
  t.setUTCDate(t.getUTCDate() - dow + 3) // that week's Thursday
  const wy = t.getUTCFullYear()
  const week = 1 + Math.floor((t.getTime() - Date.UTC(wy, 0, 1)) / 86_400_000 / 7)
  return `${wy}-W${pad(week)}`
}

/** a calendar date's three periods */
export function periodsOf(y: number, m: number, d: number): Record<PeriodKind, string> {
  return { day: `${y}-${pad(m)}-${pad(d)}`, week: isoWeek(y, m, d), month: `${y}-${pad(m)}` }
}

/** The periods a marker may name at this moment: the app keeps its own calendar (its local time), which is between
 *  UTC-12 and UTC+14, so any period of a local date that is "now" somewhere. Anything else is ignored. */
export function acceptedPeriods(now: number): Record<PeriodKind, Set<string>> {
  const out: Record<PeriodKind, Set<string>> = { day: new Set(), week: new Set(), month: new Set() }
  for (const offset of [-12, 0, 14]) {
    const t = new Date(now + offset * 3_600_000)
    const p = periodsOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate())
    for (const k of KINDS) out[k].add(p[k])
  }
  return out
}

/** The header's periods, each kind at most once and each one that could be "now" for the app; otherwise none of it. */
export function parseMarkers(header: string | null, now: number): string[] {
  if (!header || header.length > 100) return []
  const ok = acceptedPeriods(now)
  const seen = new Set<string>()
  const out: string[] = []
  for (const part of header.split(',')) {
    const m = part.trim().match(/^(day|week|month)=(\S+)$/)
    if (!m) return []
    const kind = m[1] as PeriodKind
    if (seen.has(kind)) return []
    seen.add(kind)
    if (!FORMS[kind].test(m[2]) || !ok[kind].has(m[2])) return []
    out.push(m[2])
  }
  return out
}

const counterFallback = new MemoryLimiter(20, 60_000)

async function count(env: { DB: D1Database }, periods: string[], version: string, platform: string): Promise<void> {
  if (periods.length === 0) return
  const add = env.DB.prepare(
    'INSERT INTO install_counts (period, version, platform, count) VALUES (?, ?, ?, 1) ' +
      'ON CONFLICT (period, version, platform) DO UPDATE SET count = count + 1',
  )
  await env.DB.batch(periods.map((p) => add.bind(p, version, platform)))
}

/** a release's own description (GitHub keeps each release's latest.json among its files): UPDATE-1 U15's `offer` */
export const releaseFeedUrl = (version: string) =>
  `https://github.com/SolomonSherrill/zugzwang-app/releases/download/v${version}/latest.json`

async function feed(ch: Channel | null = null): Promise<Response> {
  // UPDATE-1 U15: the rules' offer replaces GitHub's latest; a withdrawn latest with no offer is "no update" (204: the updater
  // ends that check and asks again at the next one)
  const res = await fetch(ch?.offer ? releaseFeedUrl(ch.offer) : FEED_URL, {
    headers: { Accept: 'application/json' },
    // Cloudflare's cache keeps GitHub's answer five minutes: a new release reaches the apps within five minutes
    cf: { cacheTtl: 300, cacheEverything: true },
  } as RequestInit)
  if (!res.ok) return new Response('the update feed is unavailable', { status: 502 })
  const text = await res.text()
  let version: unknown
  try {
    version = JSON.parse(text)?.version
  } catch {
    return new Response('the update feed is unavailable', { status: 502 })
  }
  if (ch && typeof version === 'string' && ch.withdrawn.includes(version)) return new Response(null, { status: 204 })
  return new Response(text, { status: 200, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } })
}

/** The route; `null` when the path is not this route's. */
export async function updates(
  req: Request,
  env: { DB: D1Database; ANON_LIMITER?: RateLimitBinding },
  now: number,
): Promise<Response | null> {
  const m = new URL(req.url).pathname.match(UPDATES_PATH)
  if (!m) return null
  if (req.method !== 'GET') return new Response('method not allowed', { status: 405 })
  const [, target, arch, version] = m
  // per address, keyed by a hash, counted by Cloudflare's rate-limit binding (or this isolate's memory), never written
  const key = 'u:' + (await sha256Hex('zz-updates:' + (req.headers.get('CF-Connecting-IP') ?? 'local'))).slice(0, 32)
  if (!(await allowed(env.ANON_LIMITER, counterFallback, key, now))) return new Response('too many requests', { status: 429 })
  const known = TARGETS.has(target) && ARCHES.has(arch) && VERSION.test(version)
  const periods = known ? parseMarkers(req.headers.get(COUNT_HEADER), now) : []
  const [served] = await Promise.all([
    channel(env, now)
      .then((ch) => feed(ch))
      .catch(() => new Response('the update feed is unavailable', { status: 502 })),
    count(env, periods, version, `${target}-${arch}`).catch((e) => {
      // the route and the message only (V4)
      console.error('error', 'count', e instanceof Error ? e.message : 'unknown')
    }),
  ])
  return served
}

// ── WEB-1 F (WEB.md Y13): the website's visit count ──────────────────────────────────────────────────────────────────────────

/**
 * `POST /v1/count/web`, unsigned: the website's anonymous visit count, STATS-1's way. The body is a short JSON object sent as plain
 * text (so the browser sends it without asking first), `{"version": "0.1.0-beta.38", "count": "day=2026-12-12, week=2026-W50,
 * month=2026-12"}`: the site's version and the periods this browser has not been counted in yet (the same markers as the app's
 * header, the same checks). 1 is added to each period's row for (version, platform "web"). **Nothing else is stored: no address,
 * no identifier, no user agent, no cookie.** The address is read only as the update route reads it, hashed, as the rate limit's key.
 * Answers 204 (counted or not: a marker that does not parse counts nothing), 429 over the limit, 413 over 200 bytes.
 */
export const WEB_COUNT_PATH = '/v1/count/web'
const webFallback = new MemoryLimiter(20, 60_000)

export async function webCount(req: Request, env: { DB: D1Database; ANON_LIMITER?: RateLimitBinding }, now: number): Promise<Response> {
  if (req.method !== 'POST') return new Response('method not allowed', { status: 405 })
  const key = 'w:' + (await sha256Hex('zz-web-count:' + (req.headers.get('CF-Connecting-IP') ?? 'local'))).slice(0, 32)
  if (!(await allowed(env.ANON_LIMITER, webFallback, key, now))) return new Response('too many requests', { status: 429 })
  const bytes = new Uint8Array(await req.arrayBuffer())
  if (bytes.length > 200) return new Response('too large', { status: 413 })
  let version = ''
  let periods: string[] = []
  try {
    const o = JSON.parse(new TextDecoder().decode(bytes))
    if (o && typeof o === 'object' && typeof o.version === 'string' && VERSION.test(o.version) && typeof o.count === 'string') {
      version = o.version
      periods = parseMarkers(o.count, now)
    }
  } catch {
    periods = []
  }
  await count(env, periods, version, 'web').catch((e) => {
    console.error('error', 'web count', e instanceof Error ? e.message : 'unknown')
  })
  return new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } })
}

/** The website's addresses (production, www, and the Pages project's previews), the only origins the browser routes answer */
export const SITE_ORIGIN = /^https:\/\/(?:(?:www\.)?zugzwangapp\.com|(?:[a-z0-9-]+\.)?zugzwang-site\.pages\.dev)$/

/** The website may read these routes' answers (the visit count, the rules file, an error report): CORS for its origins only, and
 *  Cross-Origin-Resource-Policy so the site's cross-origin isolation (COEP require-corp) lets the answer in. */
export function withSiteCors(req: Request, res: Response): Response {
  const origin = req.headers.get('Origin')
  if (!origin || !SITE_ORIGIN.test(origin)) return res
  const out = new Response(res.body, res)
  out.headers.set('Access-Control-Allow-Origin', origin)
  out.headers.append('Vary', 'Origin')
  out.headers.set('Cross-Origin-Resource-Policy', 'cross-origin')
  return out
}

/** The browser's question before a request it does not send outright (a report's JSON): allowed from the website only */
export function sitePreflight(req: Request): Response {
  const origin = req.headers.get('Origin')
  if (!origin || !SITE_ORIGIN.test(origin)) return new Response(null, { status: 403 })
  return new Response(null, {
    status: 204,
    headers: {
      'Access-Control-Allow-Origin': origin,
      'Access-Control-Allow-Methods': 'GET, POST',
      'Access-Control-Allow-Headers': 'Content-Type',
      'Access-Control-Max-Age': '86400',
      Vary: 'Origin',
    },
  })
}
