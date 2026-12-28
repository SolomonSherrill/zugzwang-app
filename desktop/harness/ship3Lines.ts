/**
 * SHIP-3 D: the phone Review's engine lines at the 20 phone sizes (ACC-FIX's 16 in portrait, WB8's 4 in landscape), in Chromium and WebKit, on a move with no
 * sentence, a book move, a move with a sentence of the fixture game, a mistake with no sentence, and the game not reviewed and in lite form (these three put in the fixture): the board's and the bottom bar's boxes, the engine rows (each one's height and
 * width, and whether a tap at its top and bottom edge lands on it), the graph, the move strip, the card's state, every text cut with no way to read the rest.
 *   cd desktop && node harness/ship3Lines.ts <out.json> [--tree <checkout>] [--shots <dir>]
 *   node harness/ship3Lines.ts --compare <before.json> <after.json>
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2)
const SIZES = '320x460,320x548,360x560,360x640,360x740,375x553,375x628,390x664,390x750,390x844,412x732,412x800,412x915,430x740,430x830,430x932,568x320,640x360,667x375,844x390'
  .split(',').map((s) => s.split('x').map(Number) as [number, number])

type Box = number[] | null
interface M { state: string | null; board: Box; bar: Box; slot: number; rows: { h: number; w: number; tap: boolean }[]; graph: number; strip: number; cut: string[]; verdictUnderBar: number }
interface Row { engine: string; at: string; size: string; m: M; errs: string[] }

if (args[0] === '--compare') {
  const [a, b] = [args[1], args[2]].map((f) => new Map((JSON.parse(readFileSync(f, 'utf8')) as Row[]).map((r) => [r.engine + ' ' + r.at + ' ' + r.size, r])))
  const count = { compared: 0, 'board size differs': 0, 'board place differs': 0, 'bottom bar differs': 0, 'graph back': 0, 'graph lost': 0, 'strip back': 0, 'strip lost': 0, 'more engine lines': 0, 'fewer engine lines': 0,
    'partway card back': 0, 'partway card lost': 0, 'text cut before': 0, 'text cut after': 0, 'verdict line under the bar': 0, 'rows under 30 px': 0, 'a row whose edge is not the row': 0, 'page errors': 0 }
  const bump = (k: keyof typeof count, on: boolean) => { if (on) count[k]++ }
  for (const [k, y] of b) {
    const x = a.get(k)
    if (!x) continue
    const [p, q] = [x.m, y.m]
    count.compared++
    bump('board size differs', p.board?.[2] !== q.board?.[2] || p.board?.[3] !== q.board?.[3])
    bump('board place differs', p.board?.[0] !== q.board?.[0] || p.board?.[1] !== q.board?.[1])
    bump('bottom bar differs', JSON.stringify(p.bar) !== JSON.stringify(q.bar))
    bump('graph back', !p.graph && q.graph > 0); bump('graph lost', p.graph > 0 && !q.graph)
    bump('strip back', !p.strip && q.strip > 0); bump('strip lost', p.strip > 0 && !q.strip)
    bump('more engine lines', q.rows.length > p.rows.length); bump('fewer engine lines', q.rows.length < p.rows.length)
    bump('partway card back', p.state === 'line' && q.state === 'part'); bump('partway card lost', p.state === 'part' && q.state === 'line')
    bump('text cut before', p.cut.length > 0); bump('text cut after', q.cut.length > 0)
    bump('verdict line under the bar', q.verdictUnderBar > 1)
    bump('rows under 30 px', q.rows.some((r) => r.h < 30)); bump('a row whose edge is not the row', q.rows.some((r) => !r.tap)); bump('page errors', y.errs.length > 0)
    const say = (m: M) => m.rows.length + ' x ' + (m.rows[0]?.h ?? 0) + ', ' + (m.graph ? 'graph ' + m.graph : 'no graph') + (m.strip ? ', strip' : '') + ', ' + m.state + ', board ' + m.board?.[2] + ' at ' + m.board?.[1]
    if (say(p) !== say(q)) console.log(k.padEnd(52) + say(p).padEnd(56) + ' -> ' + say(q) + (q.cut.length ? '  CUT ' + q.cut.join('; ') : ''))
  }
  for (const [k, n] of Object.entries(count)) console.log(k + ': ' + n)
  process.exit(0)
}

const outFile = resolve(args[0])
const opt = (k: string) => { const i = args.indexOf(k); return i >= 0 ? resolve(args[i + 1]) : null }
const tree = opt('--tree') ?? resolve(here, '..', '..'), shots = opt('--shots')
if (shots) mkdirSync(shots, { recursive: true })
const { Chess } = await import('chess.js')
const { createServer } = await import('vite')
const { chromium, webkit } = await import('playwright')
interface Fx { meta: { cases: Record<string, { gameId: number; ply: number }> } }
const cases = (JSON.parse(readFileSync(resolve(tree, 'review/ui_fixtures/ship2_fixtures.json'), 'utf8')) as Fx).meta.cases
const game = cases.C1.gameId
/** The case the move strip was lost on (390x844), which the fixture has not: the quiet ply as a mistake with its better move (two lines of verdict) and no sentence */
const patched = (ply: number): string => {
  const d = JSON.parse(readFileSync(resolve(tree, 'review/ui_fixtures/ship2_fixtures.json'), 'utf8')) as { responses: Record<string, { analysis: { moves: { ply: number; playedUci: string; bestUci: string; classification: string; lines: unknown[]; pvUci: string }[] } }> }
  const moves = d.responses[`get_game {"game_id":${game}}`].analysis.moves, b = new Chess()
  for (const m of moves.slice(0, ply)) b.move({ from: m.playedUci.slice(0, 2), to: m.playedUci.slice(2, 4), promotion: m.playedUci.slice(4) || undefined })
  const three = (not: string) => b.moves({ verbose: true }).filter((x) => x.lan !== not).slice(0, 3)
  const m = moves[ply], other = three(m.playedUci), lines = (xs: typeof other) => xs.map((x, i) => ({ cp: 40 - 10 * i, mate: null, san: [x.san], uci: [x.lan] }))
  Object.assign(m, { classification: 'mistake', bestUci: other[0].lan, pvUci: other[0].lan, lines: lines(other) })
  b.move({ from: m.playedUci.slice(0, 2), to: m.playedUci.slice(2, 4), promotion: m.playedUci.slice(4) || undefined })
  Object.assign(moves[ply + 1], { lines: lines(three('')) })          // the position on the board: three rows drawn
  return JSON.stringify(d)
}
/** The same game before its review, and after a quick engine's (its notice stands in the verdict line's place) */
const before = (lite: boolean): string => {
  const d = JSON.parse(readFileSync(resolve(tree, 'review/ui_fixtures/ship2_fixtures.json'), 'utf8')) as { responses: Record<string, Record<string, unknown>> }
  d.responses[`get_game {"game_id":${game}}`].analysis = null
  Object.assign(d.responses[`game_report {"game_id":${game}}`], { analysed: false, lite })
  return JSON.stringify(d)
}
let body: string | null = null

const MEASURE = (): M => {
  const q = (s: string) => document.querySelector<HTMLElement>(s)
  const box = (e: Element | null) => { if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map((x) => Math.round(x * 10) / 10) }
  const lines = q('[data-testid="phone-lines"]')!, bar = q('[data-testid="phone-bottom-bar"]')!.getBoundingClientRect()
  const rows = [...lines.querySelectorAll<HTMLElement>('.lrow')].map((e) => {
    const r = e.getBoundingClientRect()
    const on = (y: number) => { const t = document.elementFromPoint(r.left + r.width / 2, y); return !!t && (t === e || e.contains(t)) }
    return { h: Math.round(r.height * 10) / 10, w: Math.round(r.width), tap: on(r.top + 1) && on(r.bottom - 1) }
  })
  const tall = (s: string) => { const e = q(s); return e ? Math.round(e.getBoundingClientRect().height) : 0 }
  const cut: string[] = []
  for (const a of [q('[data-testid="phone-card"]'), lines, q('[data-testid="phone-rest"]')]) for (const e of a ? [a, ...a.querySelectorAll<HTMLElement>('*')] : []) {
    if (!e.getClientRects().length || !e.textContent?.trim() || (e.clientWidth <= 1 && e.clientHeight <= 1)) continue
    const cs = getComputedStyle(e), y = e.scrollHeight > e.clientHeight + 1
    if (y && /hidden|clip/.test(cs.overflowY)) cut.push((e.dataset.testid ?? e.className.toString().split(' ')[0]) + ' ' + e.scrollHeight + '>' + e.clientHeight + ' high')
  }
  return { state: q('[data-testid="phone-card"]')?.dataset.height ?? null, board: box(q('[data-testid="phone-board"] cg-board')), bar: box(q('[data-testid="phone-bottom-bar"]')), slot: Math.round(lines.getBoundingClientRect().height), rows,
    graph: tall('.scrub'), strip: tall('.mstrip'), cut, verdictUnderBar: Math.round((q('[data-testid="phone-verdict"]')?.getBoundingClientRect().bottom ?? 0) - bar.top) }
}

const server = await createServer({ configFile: resolve(tree, 'desktop', 'vite.harness.config.ts'), root: undefined, define: { __PLATFORM__: '"web"' }, cacheDir: resolve(tree, 'desktop', '.vite-harness', 'ship3-lines'),
  server: { port: 5361, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const rows: Row[] = []
for (const [engine, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const b = await bt.launch({ headless: true })
  const page = await b.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true })
  const errs: string[] = []
  page.on('pageerror', (e) => /^ResizeObserver loop/.test(e.message) || errs.push(e.message.slice(0, 200)))
  await page.route((u) => u.hostname !== '127.0.0.1', (r) => r.abort())
  await page.route('**/ship2_fixtures.json', (r) => (body ? r.fulfill({ contentType: 'application/json', body }) : r.continue()))
  // the plies of the game with no sentence, by the page itself: the first book move, the first later move that opens at one line, and C1's own (a sentence)
  const want: Record<string, number> = { sentence: cases.C1.ply }
  const open = async (ply: number) => {
    await page.goto(base + `/?screen=review&game=${game}&ply=${ply}`)
    await page.getByTestId('phone-review').waitFor({ timeout: 60000 })
    await page.waitForFunction(() => !['loading', undefined].includes((document.querySelector('[data-testid="phone-review"]') as HTMLElement | null)?.dataset.stage), null, { timeout: 60000 })
    await page.waitForTimeout(1500)
  }
  await open(3); want['book move'] = 3
  for (let ply = 12; ply < 60 && want.quiet === undefined; ply++) {
    await open(ply)
    if ((await page.evaluate(MEASURE)).state === 'line') want.quiet = ply
  }
  want['mistake, no sentence'] = want['not reviewed'] = want.lite = want.quiet
  for (const [name, ply] of Object.entries(want)) {
    await page.setViewportSize({ width: 390, height: 844 })
    body = name.startsWith('mistake') ? patched(ply) : name === 'not reviewed' || name === 'lite' ? before(name === 'lite') : null
    await open(ply)
    for (const [w, h] of SIZES) {
      await page.setViewportSize({ width: w, height: h })
      await page.waitForTimeout(450)
      errs.length = 0
      rows.push({ engine, at: name, size: w + 'x' + h, m: await page.evaluate(MEASURE), errs: [...errs] })
      if (shots && engine === 'chromium' && name !== 'sentence' && ['390x664', '390x844', '320x548', '844x390'].includes(w + 'x' + h)) await page.screenshot({ path: resolve(shots, `${name.replace(/\W+/g, '-')}-${w}x${h}.png`) })
    }
  }
  body = null
  console.log(engine, JSON.stringify(want))
  await b.close()
}
await server.close()
writeFileSync(outFile, JSON.stringify(rows, null, 1) + '\n')
console.log(rows.length + ' measured, ' + rows.filter((r) => r.errs.length).length + ' with page errors')
process.exit(0)
