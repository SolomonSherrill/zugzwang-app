/**
 * BOARD-2 screenshots (the owner's review; visual-check compares each with its mockup, the skill's section 4): the six
 * cards S1–S6 in the harness at 1440 x 940 on their real cards (review/ui_fixtures/board2_fixtures.json), and each F11
 * mockup rendered at the same size. No builder reads these images. Usage:
 *   cd desktop && node harness/board2Shots.ts <outDir> [names...]
 * Names: s1 … s6, san, mockup-F11Drops, mockup-F11Allows, mockup-F11Mate, mockup-F11Missed, mockup-F11MissedShown,
 * mockup-F11Stepper.
 */
import { mkdirSync, readFileSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import { chromium, type Page } from 'playwright'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(process.argv[2] ?? resolve(here, '..', '..', 'review', 'scratch', 'ui', 'board2'))
const want = new Set(process.argv.slice(3))
const root = resolve(here, '..', '..')
const main = root.includes('/.work/') ? root.slice(0, root.indexOf('/.work/')) : root
const mockups = process.env.ZUGZWANG_MOCKUPS ?? resolve(main, '.work', 'design', 'mockups', 'fixb11')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(root, 'review', 'ui_fixtures')
const cases = Object.fromEntries(
  (JSON.parse(readFileSync(resolve(fixtures, 'board2_fixtures.json'), 'utf8')).meta.cases as { name: string; ply: number; gameId: number }[]).map((c) => [c.name, c]),
)
mkdirSync(out, { recursive: true })

const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5229)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, strictPort: true }, logLevel: 'silent' })
await server.listen()
const base = `http://localhost:${port}`
const browser = await chromium.launch({ headless: true })

async function open(name: string): Promise<Page> {
  const c = cases[name]
  const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
  await page.goto(base + `/?screen=review&game=${c.gameId}&ply=${c.ply}`)
  await page.locator('cg-board:visible').first().waitFor()
  await page.getByRole('tab', { name: 'Moves' }).click()
  await page.locator('[data-testid="move-card"][data-has-card="1"]').waitFor()
  await page.waitForTimeout(700)
  return page
}
async function snap(page: Page, name: string) {
  await page.mouse.move(1, 1)
  await page.waitForTimeout(500)
  await page.screenshot({ path: resolve(out, name + '.png') })
  await page.close()
}
const show = async (page: Page, steps = 0) => {
  await page.locator('[data-testid="card-show"]').click()
  await page.waitForTimeout(400)
  for (let i = 0; i < steps; i++) {
    await page.keyboard.press('ArrowRight')
    await page.waitForTimeout(300)
  }
}

const shots: Record<string, () => Promise<void>> = {
  s1: async () => snap(await open('S1'), 'review-s1-drops'),
  s2: async () => snap(await open('S2'), 'review-s2-allows'),
  s3: async () => snap(await open('S3'), 'review-s3-mate'),
  s4: async () => snap(await open('S4'), 'review-s4-missed'),
  s5: async () => {
    const p = await open('S4')
    await show(p)
    await snap(p, 'review-s5-missed-shown')
  },
  s6: async () => {
    const p = await open('S4')
    await show(p, 2)
    await snap(p, 'review-s6-stepper')
  },
  san: async () => {
    const p = await open('SAN')
    await show(p)
    await snap(p, 'review-show-san')
  },
}
for (const m of ['F11Drops', 'F11Allows', 'F11Mate', 'F11Missed', 'F11MissedShown', 'F11Stepper']) {
  shots['mockup-' + m] = async () => {
    const page = await browser.newPage({ viewport: { width: 1440, height: 940 } })
    await page.goto('file://' + resolve(mockups, m + '.html'))
    await page.waitForTimeout(1500)
    await page.screenshot({ path: resolve(out, 'mockup-' + m + '.png') })
    await page.close()
  }
}
try {
  for (const [name, run] of Object.entries(shots)) if (!want.size || want.has(name)) {
    await run()
    console.log('wrote', name)
  }
} finally {
  await browser.close()
  await server.close()
}
