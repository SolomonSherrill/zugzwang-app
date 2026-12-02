/**
 * EXPLAIN-5 F screenshots for the owner's review (the check mark on the king really in check), with DOM checks and pixel diffs
 * as numbers (DESIGN.md "Owner rulings, 2026-11-21", 1; no builder reads the images). Play against Stockfish (premoves on, the
 * engine's reply held 8 s) after 1.e4 c5 2.Nf3 d6 3.Bb5+, and a game against a friend (?state=fgame-premove) after 7.Bb5+, both
 * while the opponent is to move, at 1440 x 940, Chromium and WebKit. DOM checks: the squares marked in check (square.check), the
 * board inside the viewport, no overflow. Run once with the fix ("after") and once with main's Board.svelte in the worktree
 * ("before", label given); the pixel diff of each pair (share changed, regions) is printed by the second run.
 *   cd desktop && node harness/e5CheckShots.ts <outDir> <before|after>
 */
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, webkit, type Page } from 'playwright'
import { pixelDiff } from './pixels.ts'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2])
const label = process.argv[3] ?? 'after'
mkdirSync(out, { recursive: true })
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5298, strictPort: false, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${(server.httpServer!.address() as { port: number }).port}`

async function centre(page: Page, sq: string) {
  const box = (await page.locator('cg-board:visible').first().boundingBox())!
  const s = box.width / 8
  return { x: box.x + (sq.charCodeAt(0) - 97 + 0.5) * s, y: box.y + (8 - Number(sq[1]) + 0.5) * s }
}
async function drag(page: Page, from: string, to: string) {
  const a = await centre(page, from)
  const b = await centre(page, to)
  await page.mouse.move(a.x, a.y)
  await page.mouse.down()
  await page.mouse.move(b.x, b.y, { steps: 6 })
  await page.mouse.up()
}
async function dom(page: Page) {
  return page.evaluate(() => {
    // the board on screen (a screen can hold a hidden one first)
    const board = [...document.querySelectorAll('cg-board')].find((b) => (b as HTMLElement).getBoundingClientRect().width > 0) as HTMLElement
    const br = board.getBoundingClientRect()
    const s = br.width / 8
    const marks = [...board.querySelectorAll('square.check')].map((m) => {
      const r = (m as HTMLElement).getBoundingClientRect()
      const f = Math.floor((r.left + r.width / 2 - br.left) / s)
      const rk = 7 - Math.floor((r.top + r.height / 2 - br.top) / s)
      return String.fromCharCode(97 + f) + (rk + 1)
    })
    const de = document.documentElement
    return { checkMarks: marks, boardInsideViewport: br.left >= 0 && br.top >= 0 && br.right <= innerWidth && br.bottom <= innerHeight,
             overflowX: de.scrollWidth - de.clientWidth, overflowY: de.scrollHeight - de.clientHeight }
  })
}

const lines: string[] = [`# EXPLAIN-5 F check-mark shots (${label}), ${new Date().toISOString()}, 1440 x 940`]
for (const [bname, bt] of [['chromium', chromium], ['webkit', webkit]] as const) {
  const browser = await bt.launch({ headless: true })
  // Play against Stockfish
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => {
      localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 }))
      localStorage.setItem('zugzwang.prefs', JSON.stringify({ premoves: true }))
    })
    await page.goto(base + '/?screen=play&replyMs=2500')
    await page.locator('cg-board:visible').first().waitFor()
    await page.locator('.startbtn').click()
    await page.waitForTimeout(500)
    await drag(page, 'e2', 'e4')
    await page.waitForTimeout(3200)
    await drag(page, 'g1', 'f3')
    await page.waitForTimeout(3200)
    await drag(page, 'f1', 'b5')
    await page.waitForTimeout(600)
    const f = resolve(out, `${bname}-play-${label}.png`)
    await page.screenshot({ path: f })
    lines.push(`${bname} play (${label}): DOM ${JSON.stringify(await dom(page))}`)
    await page.close()
  }
  // a friend
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ premoves: true })))
    await page.goto(base + '/?screen=play&state=fgame-premove')
    await page.locator('cg-board:visible').first().waitFor()
    await page.waitForTimeout(500)
    await drag(page, 'f1', 'b5')
    await page.waitForTimeout(2000)
    const f = resolve(out, `${bname}-friend-${label}.png`)
    await page.screenshot({ path: f })
    lines.push(`${bname} friend (${label}): DOM ${JSON.stringify(await dom(page))}`)
    await page.close()
  }
  if (label === 'after') {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    for (const scr of ['play', 'friend']) {
      const a = resolve(out, `${bname}-${scr}-before.png`), b = resolve(out, `${bname}-${scr}-after.png`)
      if (existsSync(a)) lines.push(`${bname} ${scr} pixel diff before vs after (whole viewport): ${JSON.stringify(await pixelDiff(page, readFileSync(a).toString('base64'), readFileSync(b).toString('base64')))}`)
    }
    await page.close()
  }
  await browser.close()
}
await server.close()
console.log(lines.join('\n'))
