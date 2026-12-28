/**
 * DESIGN-1b B4: the phone Review's card with SHIP-2's longest texts at the 20 phone sizes (ACC-FIX's 16 in portrait, WB8's 4 in landscape), in Chromium
 * and WebKit. Each case at each size: as it opens, then the whole card (a tap on the verdict line). Measured: the board's and the bottom bar's boxes, the
 * engine rows, whether the sentence is cut where it opens, and in the whole card every text that is cut with no way to read the rest (a box that hides its
 * overflow and does not scroll). No picture is read; --shots keeps a few. (WebKit's "ResizeObserver loop" notice is left out: the card measures itself, before and after.)
 *   cd desktop && node harness/design1bLongest.ts <out.json> [--shots <dir>]
 * The texts: C1 (what a move allowed, three pieces named), a brilliant's sentence, and, put in C1's and C7's place on the page only, the longest cost
 * sentence and the longest card the app has (SHIP-2's study of the owner's half B, 2026-12-27: 193 and 216 characters).
 */
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Browser } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const outFile = resolve(process.argv[2])
const shots = process.argv[3] === '--shots' ? resolve(process.argv[4]) : null
if (shots) mkdirSync(shots, { recursive: true })
const SIZES = '320x460,320x548,360x560,360x640,360x740,375x553,375x628,390x664,390x750,390x844,412x732,412x800,412x915,430x740,430x830,430x932,568x320,640x360,667x375,844x390'
  .split(',').map((s) => s.split('x').map(Number) as [number, number])
const LONG_COST = '29. Rxe3 lets Black take your loose rook on e3 (29... Rxe3+). Their 28... Ne3 was a blunder: 29. Rxe8+ would have forked their king and knight: it would have won a rook and a knight (30. Rxe3).'
const LONG_CARD = "Black does not stop you winning a queen and a pawn for a rook and a bishop, starting with 19.Bxc7+ — a discovered attack: Bxc7+ opens the rook on a1's line to the queen on a8, though the position was lost either way."
const raw = readFileSync(resolve(here, '../../review/ui_fixtures/ship2_fixtures.json'), 'utf8')
interface Fx { meta: { cases: Record<string, { gameId: number; ply: number }> }; byGame: Record<string, Record<string, { sentence: string | null }>>; responses: Record<string, { card?: { sentence: string | null } }> }
const cases = (JSON.parse(raw) as Fx).meta.cases
const patched = (f: (d: Fx) => void) => { const d = JSON.parse(raw) as Fx; f(d); return JSON.stringify(d) }
const at = (c: string) => cases[c]
const card = (d: Fx, c: string, s: string) => { const e = d.responses[`explain_move {"game_id":${at(c).gameId},"ply":${at(c).ply}}`]; if (!e?.card) throw new Error('no card for ' + c); e.card.sentence = s }
const CASES: { name: string; at: string; body: string }[] = [
  { name: 'allowed, three pieces', at: 'C1', body: raw },
  { name: 'brilliant', at: 'brilliant', body: raw },
  { name: 'longest cost', at: 'C1', body: patched((d) => { d.byGame[String(at('C1').gameId)][String(at('C1').ply)].sentence = LONG_COST }) },
  { name: 'longest card', at: 'brilliant', body: patched((d) => card(d, 'brilliant', LONG_CARD)) },
]

const MEASURE = () => {
  const q = (s: string) => document.querySelector<HTMLElement>(s)
  const box = (e: Element | null) => { if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map((x) => Math.round(x * 10) / 10) }
  const card = q('[data-testid="phone-card"]')!
  const bar = q('[data-testid="phone-bottom-bar"]')!.getBoundingClientRect()
  const s = q('[data-testid="phone-card"] [data-testid="card-sentence"]')
  const cut: string[] = []
  const area = [card, q('[data-testid="phone-lines"]')!]
  for (const a of area) for (const e of [a, ...a.querySelectorAll<HTMLElement>('*')]) {
    if (!e.getClientRects().length || !e.textContent?.trim() || (e.clientWidth <= 1 && e.clientHeight <= 1)) continue
    const cs = getComputedStyle(e)
    const y = e.scrollHeight > e.clientHeight + 1, x = e.scrollWidth > e.clientWidth + 1
    const name = (e.dataset.testid ?? e.className.toString().split(' ').filter((c) => !c.startsWith('svelte-')).join('.')) || e.tagName
    if (y && /hidden|clip/.test(cs.overflowY)) cut.push(name + ' ' + e.scrollHeight + '>' + e.clientHeight + ' high')
    if (x && /hidden|clip/.test(cs.overflowX)) cut.push(name + ' ' + e.scrollWidth + '>' + e.clientWidth + ' wide')
  }
  const body = q('[data-testid="phone-card"] .cbody')
  return {
    state: card.dataset.height, board: box(q('[data-testid="phone-board"] cg-board')), bar: box(q('[data-testid="phone-bottom-bar"]')), rows: q('[data-testid="phone-lines"]')!.getBoundingClientRect().height,
    sentence: s?.textContent?.trim() ?? null, clamped: !!s && s.scrollHeight > s.clientHeight + 1, cut,
    scrolls: !!body && body.scrollHeight > body.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(body).overflowY) ? body.scrollHeight + '>' + body.clientHeight : null,
    underBar: card.getBoundingClientRect().bottom > bar.top + 1,
    // the verdict line opens the whole card: covered by the bottom bar, the rest of the sentence cannot be reached
    verdictUnderBar: Math.round(q('[data-testid="phone-verdict"]')!.getBoundingClientRect().bottom - bar.top),
  }
}

const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), define: { __PLATFORM__: '"web"' }, cacheDir: resolve(here, '..', '.vite-harness', 'd1b-web'),
  server: { port: 5347, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`
const rows: Record<string, unknown>[] = []
async function one(b: Browser, engine: string, c: (typeof CASES)[number], [w, h]: [number, number]) {
  const page = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 2, hasTouch: true })
  const errs: string[] = []
  page.on('pageerror', (e) => /^ResizeObserver loop/.test(e.message) || errs.push(e.message.slice(0, 200)))
  await page.route((u) => u.hostname !== '127.0.0.1', (r) => r.abort())
  await page.route('**/ship2_fixtures.json', (r) => r.fulfill({ contentType: 'application/json', body: c.body }))
  const { gameId, ply } = at(c.at)
  await page.goto(base + `/?screen=review&game=${gameId}&ply=${ply}`)
  await page.getByTestId('phone-review').waitFor({ timeout: 60000 })
  await page.waitForFunction(() => !['loading', undefined].includes((document.querySelector('[data-testid="phone-review"]') as HTMLElement | null)?.dataset.stage), null, { timeout: 60000 })
  await page.waitForTimeout(2200)                                             // the stand-in's cost comes after 400 ms
  const opens = await page.evaluate(MEASURE)
  let tapFailed = false
  if (opens.state !== 'full') await page.getByTestId('phone-verdict').click({ timeout: 4000 }).catch(async () => { tapFailed = true; await page.getByTestId('phone-verdict').evaluate((e) => (e as HTMLElement).click()) })
  await page.waitForTimeout(500)
  const whole = await page.evaluate(MEASURE)
  // the end of a card that scrolls is reached, over the bottom bar
  const end = await page.evaluate(() => { const b = document.querySelector<HTMLElement>('[data-testid="phone-card"] .cbody'); if (!b) return null; b.scrollTop = b.scrollHeight; const l = [...b.querySelectorAll<HTMLElement>('*')].filter((e) => e.getClientRects().length && e.textContent?.trim()).map((e) => e.getBoundingClientRect().bottom); return Math.round(Math.max(...l) - b.getBoundingClientRect().bottom) })
  if (shots && engine === 'chromium' && ['320x548', '360x740', '390x844', '844x390'].includes(w + 'x' + h)) await page.screenshot({ path: resolve(shots, `${c.name.replace(/\W+/g, '-')}-${w}x${h}.png`) })
  rows.push({ engine, case: c.name, size: w + 'x' + h, opens, whole, end, tapFailed, errs })
  await page.close()
}
for (const [engine, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const b = await bt.launch({ headless: true })
  const todo = CASES.flatMap((c) => SIZES.map((s) => [c, s] as const))
  await Promise.all([0, 1, 2].map(async () => { for (let t = todo.shift(); t; t = todo.shift()) await one(b, engine, t[0], t[1]) }))
  await b.close()
}
// Try it on C8's moment (his own blunder: only his moves can be tried) at every size: the panel over the bottom bar, its text whole or scrolling to its end, as it opens and with a judged
// move's longest kind of answer in its place (the stand-in judges no move, so the text is put in on the page)
let tryBad = 0, tried = 0
for (const [engine, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const b = await bt.launch({ headless: true })
  const page = await b.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, hasTouch: true })
  await page.route((u) => u.hostname !== '127.0.0.1', (r) => r.abort())
  await page.goto(base + `/?screen=review&game=${at('C8').gameId}&ply=${at('C8').ply}`)
  await page.getByTestId('phone-verdict').waitFor({ timeout: 60000 })
  await page.waitForTimeout(2200)
  const button = page.getByTestId('phone-review').getByRole('button', { name: 'Try it', exact: true })
  if (!(await button.isVisible().catch(() => false))) { await page.getByTestId('phone-verdict').click(); await page.waitForTimeout(600) }
  await button.click({ timeout: 10000 })
  for (const judged of [false, true]) {
    await page.waitForTimeout(500)
    if (judged) await page.evaluate(() => { document.querySelector('[data-testid="phone-try"] .tp2')!.textContent = 'Not it: 19... Qh4 leaves you worse than before, by a rook for a knight, after 20. Nd6. Try another move, or see the one the engine chose.' })
    for (const [w, h] of SIZES) {
      await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(300)
      const m = await page.evaluate(() => { const e = document.querySelector<HTMLElement>('[data-testid="phone-try"]')!, bar = document.querySelector('[data-testid="phone-bottom-bar"]')!.getBoundingClientRect().top; return { under: Math.round(e.getBoundingClientRect().bottom - bar), over: e.scrollHeight - e.clientHeight, scrolls: /auto|scroll/.test(getComputedStyle(e).overflowY) } })
      const bad = m.under > 1 || (m.over > 1 && !m.scrolls)
      tried++; if (bad) tryBad++
      if (bad || m.over > 1) console.log(engine.slice(0, 2) + ' try it' + (judged ? ', judged' : '') + ' ' + w + 'x' + h + ': ' + (m.over > 1 ? m.over + ' px more, ' + (m.scrolls ? 'scrolls' : 'does not scroll') : 'whole') + (m.under > 1 ? ', ' + m.under + ' px under the bottom bar' : '') + (bad ? ' FAIL' : ''))
    }
  }
  await b.close()
}
console.log(tried + ' Try it panels, ' + tryBad + ' with a text out of reach')
await server.close()
const order = (r: Record<string, unknown>) => CASES.findIndex((c) => c.name === r.case) * 1000 + SIZES.findIndex((s) => s.join('x') === r.size)
rows.sort((a, b) => String(a.engine).localeCompare(String(b.engine)) || order(a) - order(b))
writeFileSync(outFile, JSON.stringify(rows, null, 1) + '\n')
type M = ReturnType<typeof MEASURE>
let bad = 0
for (const r of rows) {
  const o = r.opens as M, f = r.whole as M
  const fails = [...f.cut, ...(f.clamped ? ['the whole card cuts the sentence'] : []), ...(f.underBar ? ['under the bottom bar'] : []), ...((r.end as number) > 1 ? ['its end stays ' + r.end + ' px out of reach'] : []), ...(r.tapFailed ? ['a tap does not open it: the verdict line runs ' + o.verdictUnderBar + ' px under the bottom bar'] : []), ...(r.errs as string[])]
  if (fails.length) bad++
  console.log(`${String(r.engine).slice(0, 2)} ${r.case} ${r.size}: opens ${o.state}${o.clamped ? ', three lines of the sentence' : ''}; board ${o.board?.slice(2).join('x')} at ${o.board?.[1]}; rows ${o.rows}; whole card ${f.state}${f.scrolls ? ' scrolls ' + f.scrolls : ' fits'}; ${fails.length ? 'FAIL ' + fails.join('; ') : 'ok'}`)
}
console.log(`${rows.length} cards, ${bad} with a text cut or out of reach`)
process.exit(0)
