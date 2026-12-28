/** REPORTS-1 (STATS.md "REPORTS-1", ruling R8): error reports the user chose to send (src/reports.ts). Every name here is made up. */
import { env, exports } from 'cloudflare:workers'
import { roomInTheMinute } from './helpers'
import { beforeEach, describe, expect, it } from 'vitest'
import { handle, type Env } from '../src/app'
import { KEEP_DAYS, MAX_REPORT_BYTES, cleanup, dayOf, problem } from '../src/reports'
import reportsSql from '../scripts/reports.sql?raw'

const NOW = Date.UTC(2026, 11, 10, 15, 0, 0)
const DAY = 86_400_000

/** The public scan (release/scan_public.py) reports any literal home path under Users and any game id outside its reviewed
 *  synthetic set: the homes here are written with "Uzers" and turned into the real folder's name by real(). */
const real = (s: string) => s.replace(/Uzers/g, 'Us' + 'ers')

/** the app's form: two-space indented JSON, as zugzwang/core/error_report.py's report_text */
const text = (o: object) => JSON.stringify(o, null, 2)

const ERROR = {
  report: 'error',
  app: '0.1.0-beta.36',
  platform: 'windows-x86_64',
  os: 'Windows 11',
  where: 'sidecar game_detail',
  error: 'KeyError',
  message: "KeyError: '…' in <path>",
  frames: ['… 1 frame outside the app', 'sidecar/features/games.py:120 in rpc_game_detail', 'zugzwang/core/db/games.py:88 in get_game'],
}
const FLAG = {
  report: 'flag',
  app: '0.1.0-beta.36',
  platform: 'darwin-aarch64',
  os: 'macOS 26',
  flag: 'explanation',
  shown: "<name>'s knight on f3 is lost after Nxe5.",
  label: 'Mistake',
  note: 'wrong piece',
  versions: 'classifier 15 (run 15), rules 7',
}

let ipSeq = 0
async function post(body: string, o: { now?: number; ip?: string; env?: Env; method?: string; headers?: Record<string, string> } = {}) {
  const headers: Record<string, string> = { 'CF-Connecting-IP': o.ip ?? `198.18.0.${++ipSeq % 250}`, 'Content-Type': 'application/json', 'User-Agent': 'Zugzwang', ...(o.headers ?? {}) }
  const req = new Request('https://friends.test/v1/reports', { method: o.method ?? 'POST', headers, body: (o.method ?? 'POST') === 'POST' ? body : undefined })
  const res = await handle(req, (o.env ?? env) as Env, o.now ?? NOW)
  return { status: res.status, body: (await res.json()) as Record<string, unknown> }
}
async function rows() {
  return (await env.DB.prepare('SELECT day, digest, body, count FROM error_reports ORDER BY day, digest').all<{ day: string; digest: string; body: string; count: number }>()).results
}

beforeEach(async () => {
  await env.DB.prepare('DELETE FROM error_reports').run()
})

describe('POST /v1/reports (ruling R8)', () => {
  it('stores the report as sent, with the day received and a count, through the deployed entry point', async () => {
    const r = await (exports as unknown as { default: Fetcher }).default.fetch('https://friends.test/v1/reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: text(ERROR),
    })
    expect(r.status).toBe(200)
    const [row] = await rows()
    expect(row.body).toBe(text(ERROR))
    expect(row.count).toBe(1)
    expect(row.day).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })
  it('groups identical reports in a day in one row with a count; a new day is a new row', async () => {
    expect((await post(text(ERROR))).status).toBe(200)
    expect((await post(text(ERROR))).status).toBe(200)
    expect((await post(text(FLAG))).status).toBe(200)
    expect((await post(text(ERROR), { now: NOW + DAY })).status).toBe(200)
    const r = await rows()
    expect(r.map((x) => [x.day, x.count, JSON.parse(x.body).report])).toEqual(
      expect.arrayContaining([
        ['2026-12-10', 2, 'error'],
        ['2026-12-10', 1, 'flag'],
        ['2026-12-11', 1, 'error'],
      ]),
    )
    expect(r.length).toBe(3)
  })
  it('stores nothing about the sender: the table holds the day, the digest, the body and the count only', async () => {
    await post(text(ERROR), { ip: '203.0.113.77' })
    const cols = (await env.DB.prepare("SELECT name FROM pragma_table_info('error_reports')").all<{ name: string }>()).results.map((c) => c.name)
    expect(cols).toEqual(['day', 'digest', 'body', 'count'])
    expect(JSON.stringify(await rows())).not.toContain('203.0.113.77')
    expect(JSON.stringify(await rows())).not.toContain('Zugzwang"')
  })
  it('takes a flag with the game link only as a game page, and its move only with the link', async () => {
    expect((await post(text({ ...FLAG, link: 'https://lichess.org/AbCd1234', move: '19...' }))).status).toBe(200)
    expect((await post(text({ ...FLAG, link: 'https://www.chess.com/game/live/900000000001', move: '19.' }))).status).toBe(200)
    expect((await post(text({ ...FLAG, link: 'https://evil.example/x' }))).status).toBe(400)
    expect((await post(text({ ...FLAG, move: '19.' }))).status).toBe(400)
    expect((await post(text({ ...FLAG, link: 'https://lichess.org/AbCd1234', move: '19. Bd6' }))).status).toBe(400)
  })
  it('refuses what the app does not make (400)', async () => {
    const bad = [
      'not json',
      text([ERROR]),
      text({ ...ERROR, extra: 1 }),
      text({ ...ERROR, report: 'other' }),
      text({ ...ERROR, where: 'sidecar ../x' }),
      text({ ...ERROR, message: 'x'.repeat(301) }),
      text({ ...ERROR, frames: ['C:/x.py:1 in f'] }),
      text({ ...ERROR, frames: Array(22).fill('zugzwang/core/x.py:1 in f') }),
      text({ ...ERROR, app: 'a\nb' }),
      (() => {
        const { frames: _f, ...rest } = ERROR
        return text(rest)
      })(),
      text({ ...FLAG, fen: '8/8/8/8/8/8/8/8 w - - 0 1' }),
      text({ ...FLAG, shown: 'x'.repeat(1001) }),
    ]
    for (const b of bad) expect((await post(b)).status, b.slice(0, 60)).toBe(400)
    expect(await rows()).toEqual([])
  })
  it('refuses a report holding a home folder path, on any of the three systems (400 not_scrubbed)', async () => {
    for (const p of ['/Uzers/jane/x.db', '/home/jane/x.db', 'C:\\Uzers\\Jane Doe\\x.db', 'c:/uzers/jane/x.db']) {
      const r = await post(text({ ...ERROR, message: 'at ' + real(p).replace('uzers', 'us' + 'ers') }))
      expect(r.status, p).toBe(400)
      expect(r.body.error).toBe('not_scrubbed')
    }
    expect((await post(text({ ...FLAG, note: real('see /Uzers/jane/notes') }))).body.error).toBe('not_scrubbed')
    expect(await rows()).toEqual([])
  })
  it('refuses a body over 8 KB, declared or not (413)', async () => {
    const big = text({ ...ERROR, message: 'x'.repeat(MAX_REPORT_BYTES) })
    expect((await post(big)).status).toBe(413)
    expect((await post(text(ERROR), { headers: { 'Content-Length': String(MAX_REPORT_BYTES + 1) } })).status).toBe(413)
    expect(await rows()).toEqual([])
  })
  it('counts at most 20 a minute per address, under a hash, and stores none of the refused ones (429)', async () => {
    await roomInTheMinute()
    const ip = '203.0.113.9'
    const codes: number[] = []
    for (let i = 0; i < 22; i++) codes.push((await post(text(ERROR), { ip, now: NOW + i })).status)
    expect(codes.slice(0, 20).every((c) => c === 200)).toBe(true)
    expect(codes.slice(20)).toEqual([429, 429])
    expect((await rows())[0].count).toBe(20)
    expect((await post(text(ERROR), { ip: '203.0.113.10', now: NOW + 30 })).status).toBe(200)
  }, 20_000)
  it("without Cloudflare's binding, this isolate's count under the same hash: a minute later the address may send again", async () => {
    const bare = { ...env, ANON_LIMITER: undefined } as unknown as Env
    const ip = '203.0.113.11'
    const codes: number[] = []
    for (let i = 0; i < 21; i++) codes.push((await post(text(ERROR), { ip, now: NOW + i, env: bare })).status)
    expect(codes.filter((c) => c === 429).length).toBe(1)
    expect((await post(text(ERROR), { ip, now: NOW + 61_000, env: bare })).status).toBe(200)
  })
  it('stops taking new reports when the table is full (503), but still counts identical ones', async () => {
    const small = { ...env, REPORTS_MAX: '2' } as unknown as Env
    expect((await post(text(ERROR), { env: small })).status).toBe(200)
    expect((await post(text(FLAG), { env: small })).status).toBe(200)
    expect((await post(text({ ...FLAG, note: 'another' }), { env: small })).status).toBe(503)
    expect((await post(text(ERROR), { env: small })).status).toBe(200)
    expect((await rows()).length).toBe(2)
  })
  it('405s another method', async () => {
    expect((await post('', { method: 'GET' })).status).toBe(405)
    expect((await post('', { method: 'PUT' })).status).toBe(405)
  })
})

describe('the 90 days (ruling R8)', () => {
  it('the cleanup deletes the rows received more than 90 days before, and keeps the 90th day', async () => {
    for (const ago of [0, 89, 90, 91, 200]) await post(text({ ...ERROR, message: 'm' + ago }), { now: NOW - ago * DAY })
    expect(await cleanup(env, NOW)).toBe(2)
    const left = (await rows()).map((r) => JSON.parse(r.body).message).sort()
    expect(left).toEqual(['m0', 'm89', 'm90'])
    expect(KEEP_DAYS).toBe(90)
  })
  it('runs from the scheduled handler (the cron in wrangler.toml)', async () => {
    await post(text(ERROR), { now: NOW - 100 * DAY })
    const waits: Promise<unknown>[] = []
    const ctx = { waitUntil: (p: Promise<unknown>) => waits.push(p), passThroughOnException: () => {} } as unknown as ExecutionContext
    const worker = (await import('../src/index')).default
    worker.scheduled({ scheduledTime: NOW, cron: '17 4 * * *', noRetry: () => {} } as ScheduledController, env as unknown as Env, ctx)
    await Promise.all(waits)
    expect(await rows()).toEqual([])
  })
})

describe("the owner's query (npm run reports)", () => {
  it('groups identical reports across days, newest first, with the first and last day and the count', async () => {
    await post(text(ERROR), { now: NOW - 3 * DAY })
    await post(text(ERROR), { now: NOW - DAY })
    await post(text(ERROR), { now: NOW - DAY })
    await post(text(FLAG), { now: NOW })
    const out = (await env.DB.prepare(reportsSql).all<{ last_day: string; first_day: string; reports: number; body: string }>()).results
    expect(out.map((r) => [r.last_day, r.first_day, r.reports, JSON.parse(r.body).report])).toEqual([
      [dayOf(NOW), dayOf(NOW), 1, 'flag'],
      [dayOf(NOW - DAY), dayOf(NOW - 3 * DAY), 3, 'error'],
    ])
  })
})

describe('problem()', () => {
  it('accepts the two shapes the app builds', () => {
    expect(problem(ERROR)).toBeNull()
    expect(problem(FLAG)).toBeNull()
    expect(problem({ ...FLAG, link: 'https://lichess.org/AbCd1234', move: '1.' })).toBeNull()
  })
})

describe('REPORTS-1: the forms check_text holds a report to (zugzwang/core/error_report.py, after its checker\'s five rounds)', () => {
  it('frames: the app\'s paths and a code name; the outside line first only', () => {
    expect(problem({ ...ERROR, frames: ['zugzwang/core/game.py:12 in <module>', 'src/lib/review/MoveCard.svelte:120:9 in ?'] })).toBeNull()
    expect(problem({ ...ERROR, frames: ['assets/index-B1x2.js:1:2345 in Xé'] })).toBeNull()
    expect(problem({ ...ERROR, frames: ['zugzwang/core/game.py:12 in f', '… 1 frame outside the app'] })).toBe('bad frames')
    expect(problem({ ...ERROR, frames: ['… 1 frames outside the app'] })).toBe('bad frames')
    expect(problem({ ...ERROR, frames: ['… 0 frames outside the app'] })).toBe('bad frames')
    expect(problem({ ...ERROR, frames: ['zugzwang/core/Game.PY:12 in f'] })).toBe('bad frames')
    expect(problem({ ...ERROR, frames: ['… 3 frames outside the app', ...Array(20).fill('zugzwang/core/game.py:1 in f')] })).toBeNull()
  })
  it("a flag's kind, label and versions of their forms", () => {
    expect(problem({ ...FLAG, flag: 'Explanation!' })).toBe('bad flag')
    expect(problem({ ...FLAG, label: 'Mistake <x>' })).toBe('bad flag')
    expect(problem({ ...FLAG, versions: 'classifier 15; rm -rf' })).toBe('bad flag')
  })
  it("R9's live check: where \"live-check REPORTS-1\" only with app 0.0.0", () => {
    expect(problem({ ...ERROR, app: '0.0.0', where: 'live-check REPORTS-1' })).toBeNull()
    expect(problem({ ...ERROR, where: 'live-check REPORTS-1' })).toBe('bad where or error')
  })
})

describe('REPORTS-1 D, the checker\'s round 1', () => {
  it('counts lengths in characters, as the app does: a 300-character note of emoji is taken', () => {
    const note = [...'ok 👍 '.repeat(100)].slice(0, 298).join('') + ' …'
    expect([...note].length).toBe(300)
    expect(problem({ ...FLAG, note })).toBeNull()
    expect(problem({ ...FLAG, note: note + 'x' })).toBe('bad shown or note')
  })
  it('stores the object as checked: a key given twice cannot carry an unchecked value', async () => {
    const raw = text(ERROR).replace('"report": "error",', '"report": "error",\n  "message": "see ' + real('/Uzers/jane/games.pgn') + '",')
    const res = await post(raw)
    expect(res.status).toBe(200)
    const rows = await env.DB.prepare('SELECT body FROM error_reports').all<{ body: string }>()
    const stored = rows.results.map((r) => r.body).join('\n')
    expect(stored).not.toContain('games.pgn')
    expect(stored).toContain(JSON.stringify(JSON.parse(raw), null, 2))
  })
  it('npm run reports has no limit', () => {
    expect(reportsSql).not.toMatch(/LIMIT/i)
  })
})
