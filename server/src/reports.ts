/**
 * REPORTS-1 (STATS.md "REPORTS-1", rulings R1, R2, R8; owner 2026-12-10): error reports the user chose to send.
 *
 * `POST /v1/reports`, unsigned: the body is the report exactly as the app showed it (zugzwang/core/error_report.py builds and
 * scrubs it; the user pressed Send, or turned on "Send error reports automatically"). It is checked here again: at most 8 KB
 * (413); a JSON object with only an error report's fields (R1) or a sent flag's (R2), of their types and lengths (400); one
 * holding a home folder's path is refused (400, not_scrubbed). Per address at most 20 a minute, counted by Cloudflare's
 * rate-limit binding (or this isolate's memory) under a hash of the address, never written, as the update counter's (429).
 *
 * Stored in `error_reports (day, digest, body, count)` (migrations/0005_error_reports.sql): one row per UTC day received and
 * identical body (digest: SHA-256 of the body), count adding 1 for each identical one; at most REPORTS_MAX rows in all (503
 * when full). **Nothing else: no address, no install id, no user agent, no account.** A daily scheduled cleanup (index.ts's
 * scheduled handler, wrangler.toml's cron) deletes the rows received more than 90 days before.
 */
import { MemoryLimiter, allowed, type RateLimitBinding } from './ratelimit'
import { sha256Hex } from './encoding'

export const REPORTS_PATH = '/v1/reports'
export const MAX_REPORT_BYTES = 8192
export const DEFAULT_MAX_ROWS = 5000
export const KEEP_DAYS = 90

const ERROR_KEYS = ['report', 'app', 'platform', 'os', 'where', 'error', 'message', 'frames']
const FLAG_REQUIRED = ['report', 'app', 'platform', 'os', 'flag', 'shown', 'note', 'versions']
const FLAG_OPTIONAL = ['label', 'link', 'move']

// the forms zugzwang/core/error_report.py's check_text holds a report to (its _SHORT, _WHERE, _KIND, _FRAME_OK, _OUTSIDE_OK,
// _FLAG_KIND, _LABEL, _VERSIONS); \p{L}\p{N} where Python's \w takes letters beyond ASCII
const SHORT = /^[^\n]{0,80}$/
const WHERE = /^(?:screen [a-z][a-z0-9-]{0,39}|sidecar [a-z][a-z0-9_]{0,59}|app)$/
/** R9's live check: a marked test report, only with the app version no build has */
const WHERE_LIVE = /^live-check [A-Z][A-Z0-9-]{0,19}$/
export const LIVE_APP = '0.0.0'
const KIND = /^[\p{L}_][\p{L}\p{N}_.]{0,59}$/u
const FRAME = new RegExp(
  '^(?:(?:zugzwang/[a-z0-9_/]+\\.py|sidecar/[a-z0-9_/]+\\.py|assets/[A-Za-z0-9_.-]+\\.m?js|src/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\\.(?:ts|svelte|js))' +
    ':\\d+(?::\\d+)? in [\\p{L}\\p{N}_$.<>\\[\\] ?-]{1,80})$',
  'u',
)
const OUTSIDE = /^… (?:1 frame|(?:[2-9]|[1-9]\d+) frames) outside the app$/
const FLAG_KIND = /^[a-z][a-z -]{0,39}$/
const LABEL = /^[A-Za-z][A-Za-z !?-]{0,39}$/
const VERSIONS = /^[a-z0-9 (),.-]{0,80}$/
const GAME_LINK = /^https:\/\/(?:www\.chess\.com\/game\/(?:live|daily)\/\d{1,15}|lichess\.org\/[A-Za-z0-9]{8})$/
const MOVE_NO = /^\d{1,3}\.(?:\.\.)?$/
/** a home folder's path: macOS, Linux, Windows (either separator) */
const HOME_PATH = /(?:^|[^\w])(?:\/Users\/|\/home\/|[A-Za-z]:[\\/]Users[\\/]|\\Users\\)/i

type Json = Record<string, unknown>

/** a string's length in characters (code points) */
const chars = (s: string) => [...s].length

/** The UTC day of a moment, 2026-12-10 */
export function dayOf(now: number): string {
  return new Date(now).toISOString().slice(0, 10)
}

/** null when the report is one the app builds; else why not */
export function problem(r: unknown): string | null {
  if (!r || typeof r !== 'object' || Array.isArray(r)) return 'not an object'
  const o = r as Json
  const keys = Object.keys(o)
  // lengths in characters (code points), as the app's builder counts them (Python's len), not JS's UTF-16 units
  const str = (k: string, re: RegExp | null, max: number) => typeof o[k] === 'string' && chars(o[k] as string) <= max && (!re || re.test(o[k] as string))
  for (const k of ['app', 'platform', 'os']) if (!str(k, SHORT, 80)) return 'bad ' + k
  if (o.report === 'error') {
    if (keys.length !== ERROR_KEYS.length || !ERROR_KEYS.every((k) => k in o)) return "not an error report's fields"
    const live = o.app === LIVE_APP && str('where', WHERE_LIVE, 40)
    if (!(live || str('where', WHERE, 80)) || !str('error', KIND, 60)) return 'bad where or error'
    if (!str('message', null, 300)) return 'bad message'
    const f = o.frames
    // at most 20 frames of the app's, the first line may count those outside it
    const okFrame = (x: unknown, i: number) => typeof x === 'string' && chars(x) <= 200 && (FRAME.test(x) || (i === 0 && OUTSIDE.test(x)))
    if (!Array.isArray(f) || f.length > 21 || !f.every(okFrame) || f.filter((x) => FRAME.test(String(x))).length > 20) return 'bad frames'
  } else if (o.report === 'flag') {
    if (!FLAG_REQUIRED.every((k) => k in o) || !keys.every((k) => FLAG_REQUIRED.includes(k) || FLAG_OPTIONAL.includes(k))) return "not a flag's fields"
    if (!str('flag', FLAG_KIND, 40) || !str('versions', VERSIONS, 80) || ('label' in o && !str('label', LABEL, 40))) return 'bad flag'
    if (!str('shown', null, 1000) || !str('note', null, 300)) return 'bad shown or note'
    if ('move' in o && !('link' in o)) return 'a move without the link'
    if ('link' in o && !str('link', GAME_LINK, 80)) return "not a game's link"
    if ('move' in o && !str('move', MOVE_NO, 8)) return 'bad move'
  } else {
    return 'not a report'
  }
  const strings = JSON.stringify(Object.values(o))
  const values: string[] = []
  JSON.parse(strings, (_k, v) => (typeof v === 'string' ? (values.push(v), v) : v))
  if (values.some((v) => HOME_PATH.test(v))) return 'not_scrubbed'
  return null
}

const reportsFallback = new MemoryLimiter(20, 60_000)

function answer(status: number, error: string | null, message: string): Response {
  return new Response(JSON.stringify(error ? { error, message } : { ok: true }), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
  })
}

export async function reports(
  req: Request,
  env: { DB: D1Database; ANON_LIMITER?: RateLimitBinding; REPORTS_MAX?: string },
  now: number,
): Promise<Response> {
  if (req.method !== 'POST') return answer(405, 'method_not_allowed', 'Method not allowed.')
  // per address, keyed by a hash, counted by Cloudflare's rate-limit binding (or this isolate's memory), never written
  const key = 'r:' + (await sha256Hex('zz-reports:' + (req.headers.get('CF-Connecting-IP') ?? 'local'))).slice(0, 32)
  if (!(await allowed(env.ANON_LIMITER, reportsFallback, key, now))) return answer(429, 'rate_limited', 'Too many requests. Wait a minute.')
  if (Number(req.headers.get('Content-Length') ?? '0') > MAX_REPORT_BYTES) return answer(413, 'too_large', 'The report is too large.')
  const bytes = new Uint8Array(await req.arrayBuffer())
  if (bytes.length > MAX_REPORT_BYTES) return answer(413, 'too_large', 'The report is too large.')
  let body: string
  let parsed: unknown
  try {
    body = new TextDecoder('utf-8', { fatal: true, ignoreBOM: false }).decode(bytes)
    parsed = JSON.parse(body)
  } catch {
    return answer(400, 'bad_report', 'The report is not JSON.')
  }
  const why = problem(parsed)
  if (why === 'not_scrubbed') return answer(400, 'not_scrubbed', 'The report holds a path in a home folder.')
  if (why) return answer(400, 'bad_report', 'Not a report the app makes: ' + why + '.')
  // what is stored is the object as checked, written out again (as the app writes it: two-space indent), never the raw body: a
  // key given twice in the raw body (the last one checked) cannot carry an unchecked value into the table
  body = JSON.stringify(parsed, null, 2)
  const day = dayOf(now)
  const digest = await sha256Hex(body)
  const bump = await env.DB.prepare('UPDATE error_reports SET count = count + 1 WHERE day = ? AND digest = ?').bind(day, digest).run()
  if (!bump.meta.changes) {
    const max = Number(env.REPORTS_MAX ?? DEFAULT_MAX_ROWS) || DEFAULT_MAX_ROWS
    const n = (await env.DB.prepare('SELECT COUNT(*) AS n FROM error_reports').first<{ n: number }>())?.n ?? 0
    if (n >= max) return answer(503, 'full', 'The server is not taking new reports now.')
    await env.DB.prepare(
      'INSERT INTO error_reports (day, digest, body, count) VALUES (?, ?, ?, 1) ON CONFLICT (day, digest) DO UPDATE SET count = count + 1',
    )
      .bind(day, digest, body)
      .run()
  }
  return answer(200, null, '')
}

/** The daily cleanup: the rows received more than 90 days before `now`'s day. Returns how many were deleted. */
export async function cleanup(env: { DB: D1Database }, now: number): Promise<number> {
  const cutoff = dayOf(now - KEEP_DAYS * 86_400_000)
  const r = await env.DB.prepare('DELETE FROM error_reports WHERE day < ?').bind(cutoff).run()
  return r.meta.changes ?? 0
}
