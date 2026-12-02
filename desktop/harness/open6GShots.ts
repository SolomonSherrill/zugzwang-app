/**
 * OPEN-6 G: every screen after E, at 1440 x 940 and 1280 x 720, in Chromium and WebKit, for the owner's review and for the pixel
 * diffs against the same screens before E (harness/dirDiff.ts). The screens are part E's (harness/open6AccentChecks.ts): each
 * one's state and action, the mouse parked and focus dropped. Into <root>/<browser>/<W>x<H>/<name>.png, the root
 * review/scratch/ui/open6/g by default (ZUGZWANG_G_OUT for another, e.g. a scratch folder for the shots before E).
 *
 *   cd desktop && node harness/open6GShots.ts
 *   cd desktop && ZUGZWANG_HARNESS_BROWSER=webkit ZUGZWANG_HARNESS_PORT=5298 node harness/open6GShots.ts
 */
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
const repo = resolve(here, '..', '..')
const root = process.env.ZUGZWANG_G_OUT ?? resolve(repo, 'review', 'scratch', 'ui', 'open6', 'g')
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5297)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port }, logLevel: 'silent' })
await server.listen()
const browser = await harnessBrowser.launch({ headless: true })
const base = `http://localhost:${port}`

interface Screen { name: string; url: string; act?: (p: Page) => Promise<void> }
const SCREENS: Screen[] = [
  { name: 'home', url: '/?screen=home&state=open2' },
  { name: 'play', url: '/?screen=play' },
  { name: 'play-friend', url: '/?screen=play&state=friends-challenge', act: async (p) => { await p.getByRole('button', { name: /^A friend/ }).first().click().catch(() => {}) } },
  { name: 'play-friend-game', url: '/?screen=play&state=fgame' },
  { name: 'puzzles', url: '/?screen=puzzles' },
  { name: 'openings-repertoire', url: '/?screen=trainer&state=open6' },
  { name: 'openings-explore', url: '/?screen=trainer&state=open6', act: async (p) => { await p.getByTestId('tab-explore').click() } },
  { name: 'openings-opening', url: '/?screen=trainer&state=trainer2&descriptions=test', act: async (p) => { await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click(); await p.locator('.lines button').first().waitFor({ timeout: 15_000 }) } },
  { name: 'openings-training', url: '/?screen=trainer&state=trainer2&descriptions=test', act: async (p) => { await p.getByRole('button', { name: /^Ruy Lopez/ }).first().click(); await p.getByRole('button', { name: /^Train this opening/ }).click(); await p.locator('aside:visible .heading', { hasText: 'Your move' }).waitFor({ timeout: 10_000 }) } },
  { name: 'coach', url: '/?screen=coach' },
  { name: 'games', url: '/?screen=games', act: async (p) => { await p.keyboard.press('j'); await p.keyboard.press('j'); await p.locator('.row.sel').waitFor({ timeout: 5_000 }) } },
  { name: 'analysis', url: '/?screen=analysis' },
  { name: 'review-report', url: '/?screen=review&game=main' },
  { name: 'review-moves', url: '/?screen=review&game=main&ply=1&state=why' },
  { name: 'insights', url: '/?screen=insights' },
  { name: 'friends', url: '/?screen=friends&friends=many' },
  { name: 'friends-signup', url: '/?screen=friends&state=friends-signup' },
  { name: 'friend-profile', url: '/?screen=friend&friend=maxk' },
  { name: 'settings', url: '/?screen=settings' },
]
let failed = 0
for (const size of [{ width: 1440, height: 940 }, { width: 1280, height: 720 }]) {
  const dir = resolve(root, harnessBrowserName, `${size.width}x${size.height}`)
  mkdirSync(dir, { recursive: true })
  for (const s of SCREENS) {
    const page = await browser.newPage({ viewport: size, deviceScaleFactor: 1 })
    await page.goto(base + s.url)
    await page.waitForTimeout(1200)
    if (s.act) await s.act(page).catch((e: Error) => { failed++; console.log(`${s.name} ${size.width}: action failed: ${e.message.split('\n')[0]}`) })
    await page.mouse.move(1, size.height - 1)
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur?.())
    await page.waitForTimeout(500)
    await page.screenshot({ path: resolve(dir, `${s.name}.png`) })
    await page.close()
  }
}
console.log(`${harnessBrowserName}: ${SCREENS.length} screens at 2 sizes into ${root}; ${failed} actions failed`)
await browser.close()
await server.close()
process.exit(failed ? 1 : 0)
