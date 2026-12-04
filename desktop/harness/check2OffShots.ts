/**
 * CHECK-2 B screenshots for the owner's review: Check my line off in a packaged build. The harness built as the packaged
 * build is (`__BETA__` true), over the fake sidecar, on the boards' game (CK: check1_fixtures.json's meta keys the case):
 * Review and Analyse a position after the line's two moves (5... g2+ 6. Nxh4) and then L pressed (where a dev build asks
 * "Check this line?" and opens the card), and Settings' data section; 1440 x 940 and 1280 x 720, Chromium and WebKit.
 * DOM checks: none of Check my line's elements on the page (the question, the card, the result, Analysis's panel, the
 * kept checks), the page does not scroll. Pixel diff of "after L" against "two moves", reported as numbers, not checked: its
 * changed regions (on the board and in Analysis's engine-line strip) are what moves on those screens between two shots half a
 * second apart; that nothing of Check my line appears is the DOM checks' finding, not the diff's.
 *   cd desktop && node harness/check2OffShots.ts <outDir>
 */
import { mkdirSync, readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
mkdirSync(out, { recursive: true })
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(here, '..', '..', 'review', 'ui_fixtures')
const ck = (JSON.parse(readFileSync(resolve(fixtures, 'check1_fixtures.json'), 'utf8')).meta.cases as { name: string; gameId: number; ply: number }[]).find((c) => c.name === 'CK')!
const CK_FEN = 'rnb1kbnr/pppp1ppp/8/8/3PP2q/5Np1/PPP4P/RNBQKB1R b KQkq - 1 5'
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), define: { __BETA__: JSON.stringify(true) }, server: { port: 5312, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function move(page: Page, uci: string) {
  const board = (await page.locator('cg-board:visible').first().boundingBox())!
  const black = await page.locator('.cg-wrap:visible').first().evaluate((e) => e.classList.contains('orientation-black'))
  const s = board.width / 8
  const at = (sq: string) => {
    const f = sq.charCodeAt(0) - 97
    const r = Number(sq[1]) - 1
    return { x: board.x + (black ? 7 - f + 0.5 : f + 0.5) * s, y: board.y + (black ? r + 0.5 : 7 - r + 0.5) * s }
  }
  await page.mouse.click(at(uci.slice(0, 2)).x, at(uci.slice(0, 2)).y)
  await page.waitForTimeout(40)
  await page.mouse.click(at(uci.slice(2, 4)).x, at(uci.slice(2, 4)).y)
  await page.waitForTimeout(250)
}

async function open(page: Page, screen: 'review' | 'analysis' | 'settings') {
  if (screen === 'review') {
    await page.goto(base + `/?screen=review&game=${ck.gameId}&ply=${ck.ply}`)
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForFunction(() => /\d+ of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
    await page.getByRole('tab', { name: 'Moves' }).click()
    await page.keyboard.press('ArrowLeft')
    await page.waitForFunction(() => / 9 of \d+/.test(document.querySelector('.nav .where')?.textContent ?? ''))
  } else if (screen === 'analysis') {
    await page.goto(base + `/?screen=review&fen=${encodeURIComponent(CK_FEN)}`)
    await page.locator('cg-board:visible').first().waitFor()
  } else {
    await page.goto(base + '/?screen=settings')
    await page.getByText('Back up now').first().waitFor()
  }
  await page.waitForTimeout(600)
}

async function dom(page: Page) {
  return page.evaluate(() => {
    const de = document.documentElement
    const ids = ['check-ask', 'check-card', 'check-result', 'analysis-check']
    const found = ids.filter((id) => document.querySelector(`[data-testid="${id}"]`))
    if (document.querySelector('[data-section="line-checks"]')) found.push('line-checks')
    const text = document.body.innerText
    for (const t of ['Check this line?', 'Check my line', 'line checks kept', 'line check kept', 'Hidden while you check your line']) if (text.includes(t)) found.push(`text: ${t}`)
    return { checkMyLine: found, overflowX: de.scrollWidth - de.clientWidth, overflowY: de.scrollHeight - de.clientHeight }
  })
}

const lines: string[] = [`# CHECK-2 B shots (packaged build: __BETA__ true), ${new Date().toISOString()}`]
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  for (const [w, h] of [[1440, 940], [1280, 720]]) {
    for (const screen of ['review', 'analysis'] as const) {
      const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })
      try {
        await open(page, screen)
        await move(page, 'g3g2')
        await move(page, 'f3h4')
        await page.waitForTimeout(500)
        const a = resolve(out, `${bname}-${w}x${h}-${screen}-two-moves.png`)
        await page.screenshot({ path: a })
        lines.push(`${bname} ${w}x${h} ${screen} two-moves: ${JSON.stringify(await dom(page))}`)
        await page.keyboard.press('l')
        await page.waitForTimeout(500)
        const b = resolve(out, `${bname}-${w}x${h}-${screen}-after-L.png`)
        await page.screenshot({ path: b })
        lines.push(`${bname} ${w}x${h} ${screen} after-L: ${JSON.stringify(await dom(page))}`)
        const dp = await browser.newPage({ viewport: { width: w, height: h } })
        lines.push(`${bname} ${w}x${h} ${screen} pixel diff two-moves vs after-L: ${JSON.stringify(await pixelDiff(dp, readFileSync(a).toString('base64'), readFileSync(b).toString('base64')))}`)
        await dp.close()
      } catch (e) {
        lines.push(`${bname} ${w}x${h} ${screen}: FAILED ${e instanceof Error ? e.message.split('\n')[0] : e}`)
      }
      await page.close()
    }
    const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })
    try {
      await open(page, 'settings')
      await page.screenshot({ path: resolve(out, `${bname}-${w}x${h}-settings.png`), fullPage: true })
      lines.push(`${bname} ${w}x${h} settings: ${JSON.stringify(await dom(page))}`)
    } catch (e) {
      lines.push(`${bname} ${w}x${h} settings: FAILED ${e instanceof Error ? e.message.split('\n')[0] : e}`)
    }
    await page.close()
  }
  await browser.close()
}
await server.close()
const shotLines = lines.filter((l) => !l.includes('pixel diff') && !l.startsWith('#'))
const bad = shotLines.filter((l) => l.includes(': FAILED') || !l.includes('"checkMyLine":[]'))
lines.push(`${bad.length} FAILED of ${shotLines.length} shots (a shot fails when any of Check my line is on the page)`)
console.log(lines.join('\n'))
