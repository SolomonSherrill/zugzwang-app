/**
 * BOARD-1 screenshots (the owner's review; DESIGN.md "Owner rulings, 2026-11-29 (subagents)": visual-check compares each
 * with its mockup): the app in the harness at the mockups' size, and each mockup rendered at the same size. No builder
 * reads these images. Usage:
 *   cd desktop && node harness/board1Shots.ts <outDir> [names...]
 * Names: review-card, review-stepper (E), mockup-R8InReview, mockup-R8StepThrough.
 */
import { mkdirSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'board1'))
const want = new Set(process.argv.slice(3))
// the mockups live in the main checkout's .work/ (gitignored); from a worktree under .work/, that checkout is its parent
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const mockups = process.env.ZUGZWANG_MOCKUPS ?? resolve(main, '.work', 'design', 'mockups', 'round8-9')
mkdirSync(out, { recursive: true })

const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port: 5219, strictPort: true }, logLevel: 'silent' })
await server.listen()
const base = 'http://localhost:5219'
const browser = await chromium.launch({ headless: true })

async function cardPage(): Promise<Page> {
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + '/?screen=review&game=main&ply=1&state=cards')
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  for (let i = 0; i < 80; i++) {
    if ((await page.getByRole('button', { name: /Show the (tactic|line)/ }).count()) > 0) break
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(60)
  }
  await page.waitForTimeout(600)
  return page
}

const shots: Record<string, () => Promise<void>> = {
  'review-card': async () => {
    const page = await cardPage()
    await page.screenshot({ path: resolve(out, 'review-card.png') })
    await page.close()
  },
  'review-stepper': async () => {
    const page = await cardPage()
    await page.getByRole('button', { name: /Show the (tactic|line)/ }).first().click()
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(500)
    await page.screenshot({ path: resolve(out, 'review-stepper.png') })
    await page.close()
  },
}
async function shot(name: string, url: string, w: number, h: number, prep?: (p: Page) => Promise<void>) {
  const page = await browser.newPage({ viewport: { width: w, height: h } })
  await page.goto(base + url)
  await page.waitForTimeout(800)
  if (prep) await prep(page)
  await page.waitForTimeout(500)
  await page.screenshot({ path: resolve(out, name + '.png') })
  await page.close()
}
// BOARD-1 C: the screens drawn by Round 9
shots['play-full'] = () => shot('play-full', '/?screen=play&state=fgame-long', 1920, 1080)
shots['play-focus'] = () => shot('play-focus', '/?screen=play&state=fgame-long', 1920, 1080, async (p) => { await p.keyboard.press('z') })
shots['play-1440'] = () => shot('play-1440', '/?screen=play&state=fgame-long', 1440, 940)
shots['review-time'] = () => shot('review-time', '/?screen=review&game=main&ply=40', 1440, 940, async (p) => {
  await p.getByRole('tab', { name: 'Moves' }).click()
  await p.locator('[data-testid="list-mode"]').getByRole('radio', { name: 'Time' }).click()
})
shots['review-noclocks'] = () => shot('review-noclocks', '/?screen=review&game=main&ply=40&state=noclocks', 1440, 940, async (p) => { await p.getByRole('tab', { name: 'Moves' }).click() })
shots['review-evalbar'] = () => shot('review-evalbar', '/?screen=review&game=main&ply=66', 1440, 940)
shots['game-end'] = () => shot('game-end', '/?screen=play&state=fgame-over', 1440, 940)
shots['loading'] = () => shot('loading', '/?screen=review&game=main&latency=6000', 1440, 940, async (p) => { await p.waitForTimeout(3500) })
shots['shortcuts'] = () => shot('shortcuts', '/?screen=review&game=main', 1440, 940, async (p) => { await p.keyboard.press('?') })
for (const m of ['R8InReview', 'R8StepThrough', 'R9Clocks', 'R9PlayFull', 'R9PlayFocus', 'R9GameEnd', 'R9EvalBar', 'R9SettingsPlay', 'R9Loading']) {
  shots['mockup-' + m] = async () => {
    const page = await browser.newPage({ viewport: { width: m === 'R9PlayFull' || m === 'R9PlayFocus' ? 1920 : 1440, height: m === 'R9PlayFull' || m === 'R9PlayFocus' ? 1080 : 940 } })
    await page.goto('file://' + resolve(mockups, m + '.html'))
    await page.waitForTimeout(1500)
    await page.screenshot({ path: resolve(out, 'mockup-' + m + '.png') })
    await page.close()
  }
}
try {
  for (const [name, run] of Object.entries(shots)) if (!want.size || want.has(name)) {
    await run()
    console.log('wrote', resolve(out, name + '.png'))
  }
} finally {
  await browser.close()
  await server.close()
}
