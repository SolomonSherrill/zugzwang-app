/**
 * UPDATE-1 C (UPDATES.md U8, U15, U17; owner's go 2026-12-10): the rules file.
 *
 * `GET /v1/rules` serves the signed file tools/rules.py published (one row of `rules_file`), exactly as stored: the app checks its
 * signature, schema, serial and expiry itself (zugzwang/core/rules.py), so this route needs no key and never changes the bytes. It is
 * read from D1 at most once a minute per Worker instance and cached a minute by whoever caches it; nothing is logged and nothing
 * is written when it is read. No file yet: 404, and the app keeps the rules it has.
 *
 * The update route reads the same file's `channels.beta` (U15, U17): `offer` (the version offered instead of GitHub's latest) and
 * `withdrawn` (versions never offered). The file is the owner's own, signed and published by him; the route reads it without the
 * signature check (it only narrows what is offered), and anything it cannot read leaves the feed as it was.
 */
export const RULES_PATH = '/v1/rules'
/** how long one Worker instance keeps the row before reading D1 again, and how long a response may be cached */
export const RULES_TTL_MS = 60_000

let memo: { at: number; body: string | null } | null = null

/** the stored envelope, or null (the tests reset the memo) */
export async function storedRules(env: { DB: D1Database }, now: number): Promise<string | null> {
  if (memo && now - memo.at < RULES_TTL_MS) return memo.body
  const row = await env.DB.prepare('SELECT body FROM rules_file WHERE id = 1').first<{ body: string }>()
  memo = { at: now, body: row?.body ?? null }
  return memo.body
}

export function forgetRules(): void {
  memo = null
}

export async function rules(req: Request, env: { DB: D1Database }, now: number): Promise<Response> {
  if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('method not allowed', { status: 405 })
  const body = await storedRules(env, now)
  if (body === null) return new Response('no rules file', { status: 404, headers: { 'Cache-Control': 'no-store' } })
  return new Response(req.method === 'HEAD' ? null : body, {
    status: 200,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': `public, max-age=${RULES_TTL_MS / 1000}` },
  })
}

export interface Channel {
  offer: string | null
  withdrawn: string[]
}

const VERSION = /^\d{1,3}\.\d{1,3}\.\d{1,3}(-beta\.\d{1,4})?$/

/** `channels.<name>` of the stored file, or null when there is none or it cannot be read (the feed then stays as it was) */
export async function channel(env: { DB: D1Database }, now: number, name = 'beta'): Promise<Channel | null> {
  try {
    const body = await storedRules(env, now)
    if (!body) return null
    const doc = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(JSON.parse(body).rules), (c) => c.charCodeAt(0))))
    const ch = doc?.channels?.[name]
    if (!ch) return null
    const offer = typeof ch.offer === 'string' && VERSION.test(ch.offer) ? ch.offer : null
    const withdrawn = Array.isArray(ch.withdrawn) ? ch.withdrawn.filter((v: unknown) => typeof v === 'string' && VERSION.test(v)) : []
    return { offer, withdrawn }
  } catch {
    return null
  }
}
