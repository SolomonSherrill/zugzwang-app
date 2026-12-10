/**
 * FIX-1: the run's screenshots for the owner's review, with DOM checks (clipping: a box outside the window; overflow:
 * scrollWidth/scrollHeight past the box). Headless, over the fake sidecar; the save dialog and the clipboard answered
 * in the page (nothing written anywhere).
 *
 *   cd desktop && FIX1_OUT=<dir> node harness/fix1Shots.ts [filter]
 *   cd desktop && FIX1_OUT=<dir> ZUGZWANG_HARNESS_BROWSER=webkit node harness/fix1Shots.ts [filter]
 *
 * Writes <dir>/<browser>/<name>.png and <dir>/<browser>/checks.json. Port: ZUGZWANG_HARNESS_PORT (default 5293).
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'
import type { Page } from 'playwright'
import { harnessBrowser, harnessBrowserName } from './browser.ts'

const here = dirname(fileURLToPath(import.meta.url))
if (!process.env.FIX1_OUT) throw new Error('set FIX1_OUT')
const out = resolve(process.env.FIX1_OUT, harnessBrowserName)
mkdirSync(out, { recursive: true })
const filter = process.argv[2] ?? ''
const port = Number(process.env.ZUGZWANG_HARNESS_PORT ?? 5293)
const server = await createServer({ configFile: resolve(here, '..', 'vite.harness.config.ts'), server: { port, host: '127.0.0.1' }, logLevel: 'silent' })
await server.listen()
const base = `http://127.0.0.1:${port}`
const browser = await harnessBrowser.launch({ headless: true })

type Size = { width: number; height: number }
interface Shot {
  name: string
  path: string
  size: Size
  /** what to do before the shot */
  act?: (p: Page) => Promise<void>
  /** the elements the DOM checks cover */
  check: string[]
  /** localStorage before the page loads */
  storage?: Record<string, string>
}
const SIZES: [string, Size][] = [['1440x940', { width: 1440, height: 940 }], ['1280x720', { width: 1280, height: 720 }]]
const shareReview = async (p: Page) => {
  await p.getByRole('tab', { name: 'Report' }).waitFor()
  await p.getByRole('button', { name: 'Share', exact: true }).click()
  await p.getByRole('dialog', { name: 'Share this game' }).waitFor()
  await p.getByLabel(/Move labels as symbols/).check()
  await p.mouse.move(700, 600)                       // the resting state, not the pointer's hover on the option
}
const shareRow = async (p: Page) => {
  await p.locator('.row').nth(1).hover()
  await p.locator('.row > .share').nth(1).click()
  await p.getByRole('dialog', { name: 'Share this game' }).waitFor()
  await p.mouse.move(200, 600)
}
const hoverRow = async (p: Page) => {
  await p.locator('.row').nth(1).waitFor()
  await p.locator('.row').nth(1).hover()
}
// FIX-1 C: the Spar card's intro (C1), the end panel's own-blunders line (C1), the fallback line (C4)
const sparCard = async (p: Page) => {
  await p.getByTestId('spar-strength').filter({ hasText: '≈' }).waitFor({ timeout: 15_000 })
  await p.locator('[data-testid="spar"]').scrollIntoViewIfNeeded()
  await p.mouse.move(0, 0)
}
const sparOver = async (p: Page) => {
  await sparCard(p)
  const game = p.locator('aside[aria-label="Game"]')
  await p.locator('[data-testid="spar"]').getByRole('button', { name: /^Start a game/ }).click()
  await game.getByRole('button', { name: 'Resign' }).waitFor({ timeout: 15_000 })
  await p.waitForTimeout(600)                       // the coach's first move, as COACH-3's shot
  await game.getByRole('button', { name: 'Resign' }).click()
  await game.getByRole('button', { name: 'Confirm resign' }).click()
  await p.getByTestId('spar-blunders').waitFor()
  await p.mouse.move(0, 0)
  await p.waitForTimeout(1200)                      // the resigned king's tip and the end panel's buttons settle
}
// FIX-1 F6: Analysis after one explorer move (the move line in its own section between the engine lines and the explorer)
const ANALYSIS_PREFS = { 'zugzwang.prefs': JSON.stringify({ explorerSource: 'elite' }) }
const oneExplorerMove = async (p: Page) => {
  await p.locator('cg-board:visible').first().waitFor()
  await p.locator('[data-testid="analysis-explorer"] button.row').first().click()
  await p.locator('[data-testid="move-line"] .ml').waitFor({ timeout: 5000 })
  await p.mouse.move(0, 0)
}
// FIX-1 F7: work in progress in the accent
const ACCOUNT = { 'zugzwang-accounts': JSON.stringify({ chesscom: 'me', lichess: '' }) }
const syncNow = async (p: Page) => {
  await p.getByRole('button', { name: 'Sync now' }).click()
  await p.locator('[role=progressbar]').first().waitFor()
  await p.mouse.move(0, 0)
}
const settle = async (p: Page) => {
  await p.waitForTimeout(400)
  await p.mouse.move(0, 0)
}
const barInView = async (p: Page) => {
  // the download's job shows in the sidebar too when the jobs' poll has seen it (not always within the shot's time)
  await p.locator('[data-testid=activity]').waitFor({ timeout: 8000 }).catch(() => {})
  await p.locator('[role=progressbar]').first().scrollIntoViewIfNeeded()
  await settle(p)
}
const modelDownload = async (p: Page) => {
  await p.getByRole('button', { name: 'Download' }).first().click()
  await p.locator('[role=progressbar]').first().waitFor()
  await p.mouse.move(0, 0)
}
const playDownload = async (p: Page) => {
  const setup = p.locator('aside[aria-label="New game"]')
  await setup.getByRole('radio', { name: 'Humanlike' }).click()
  await setup.getByRole('button', { name: /^Start the game|^Download/ }).first().click()
  await p.locator('[role=progressbar][aria-label=Download]').waitFor()
  await p.mouse.move(0, 0)
}
// FIX-1 E: the welcome, the walkthrough, the wait, a hint, Settings → Backups and Getting started (filter "E_")
const welcomeForm = async (p: Page) => {
  await p.locator('[data-testid=welcome-form]').waitFor()
  await p.mouse.move(0, 0)
}
const welcomeChecked = async (p: Page) => {
  await welcomeForm(p)
  const f = p.locator('[data-testid=welcome-form]')
  await f.getByPlaceholder('Username').first().fill('nobody')
  await f.getByPlaceholder('Username').nth(1).fill('me')
  await f.getByRole('button', { name: 'Continue' }).click()
  await f.getByText('No Chess.com player named nobody').waitFor()
  await p.mouse.move(0, 0)
}
const continueAs = async (p: Page) => {
  await welcomeForm(p)
  await p.locator('[data-testid=welcome-form]').getByPlaceholder('Username').first().fill('me')
  await p.locator('[data-testid=welcome-form]').getByRole('button', { name: 'Continue' }).click()
  await p.locator('[data-testid=tour]').waitFor()
}
const tourProgress = async (p: Page) => {
  await continueAs(p)
  await p.locator('[data-testid=tour-progress] [role=progressbar]').waitFor()
  await p.waitForTimeout(500)
  await p.mouse.move(0, 0)
}
const tourReady = async (p: Page) => {
  await continueAs(p)
  await p.getByRole('button', { name: 'Open your latest game' }).waitFor({ timeout: 8000 })
  await p.locator('[data-testid=tour]').getByRole('button', { name: 'Next' }).click()
  await p.mouse.move(0, 0)
}
const tourWait = async (p: Page) => {
  await tourProgress(p)
  await p.locator('[data-testid=tour]').getByRole('button', { name: 'Skip' }).click()
  await p.locator('[data-testid=welcome-wait]').waitFor()
  await p.mouse.move(0, 0)
}
const hintOn = async (p: Page) => {
  await p.locator('[data-testid=hint]').waitFor()
  await p.waitForTimeout(600)
  await p.mouse.move(0, 0)
}
const HINTS_ON = { 'zugzwang-welcome': 'skipped', 'zugzwang-hints': JSON.stringify({ on: true, seen: [] }) }
const backupsInView = async (p: Page) => {
  await p.locator('[data-testid=backup-last]').waitFor()
  // the section with its divider and margin above it, as the page scrolls to it
  await p.locator('#s-backups').evaluate((e) => {
    e.scrollIntoView({ block: 'start' })
    const sc = e.closest('section')!.parentElement!.closest('.settings') ?? document.querySelector('main.content')!
    ;(sc.scrollHeight > sc.clientHeight ? sc : document.querySelector('main.content')!).scrollBy(0, -40)
  })
  await p.mouse.move(0, 0)
}
const restoreAsk = async (p: Page) => {
  await backupsInView(p)
  await p.locator('[data-testid=settings-backups]').getByRole('button', { name: 'Restore…' }).click()
  await p.locator('[data-testid=settings-backups] [role=alertdialog]').waitFor()
  await p.mouse.move(0, 0)
}
const commandMenu = async (p: Page) => {
  await p.locator('main.content').waitFor()
  await p.waitForTimeout(500)
  await p.keyboard.press(process.platform === 'darwin' ? 'Meta+k' : 'Control+k')
  await p.keyboard.type('Show me')
  await p.getByText('Show me around again').waitFor({ timeout: 3000 })   // the shot is of this entry: none, no shot
  await p.waitForTimeout(300)
}
const SHOTS: Shot[] = SIZES.flatMap(([s, size]) => [
  { name: `E_hint-trainer-${s}`, path: '/?screen=trainer', size, storage: HINTS_ON, act: hintOn, check: ['[data-testid=hint]'] },
  { name: `E_hint-insights-${s}`, path: '/?screen=insights', size, storage: HINTS_ON, act: hintOn, check: ['[data-testid=hint]'] },
  { name: `E_hint-puzzles-${s}`, path: '/?screen=puzzles', size, storage: HINTS_ON, act: hintOn, check: ['[data-testid=hint]'] },
  { name: `E_cmdk-${s}`, path: '/?screen=home', size, act: commandMenu, check: ['[role=dialog], [role=listbox]'] },
  { name: `E_update-backing-up-${s}`, path: '/notices.html?phase=backing-up', size, check: ['.update'] },
  { name: `E_update-backup-failed-${s}`, path: '/notices.html?phase=backup-failed', size, check: ['.update'] },
  { name: `E_welcome-${s}`, path: '/?state=welcome', size, act: welcomeForm, check: ['[data-testid=welcome-form]', '[data-testid=welcome-form] .acct', '[data-testid=welcome-form] input'] },
  { name: `E_welcome-checked-${s}`, path: '/?state=welcome', size, act: welcomeChecked, check: ['[data-testid=welcome-form]', '[data-testid=welcome-form] .state'] },
  { name: `E_tour-progress-${s}`, path: '/?state=welcome-hold&syncMs=200', size, act: tourProgress, check: ['[data-testid=tour]', '[data-testid=tour-progress]'] },
  { name: `E_tour-ready-${s}`, path: '/?state=welcome&syncMs=1500', size, act: tourReady, check: ['[data-testid=tour]', '[data-testid=tour-progress]'] },
  { name: `E_wait-${s}`, path: '/?state=welcome-hold&syncMs=200', size, act: tourWait, check: ['[data-testid=welcome-wait]'] },
  { name: `E_hint-coach-${s}`, path: '/?screen=coach', size, storage: HINTS_ON, act: hintOn, check: ['[data-testid=hint]'] },
  { name: `E_hint-analysis-${s}`, path: '/?screen=analysis', size, storage: HINTS_ON, act: hintOn, check: ['[data-testid=hint]'] },
  { name: `E_backups-${s}`, path: '/?screen=settings', size, act: backupsInView, check: ['[data-testid=settings-backups]', '[data-testid=settings-backups] select'] },
  { name: `E_restore-${s}`, path: '/?screen=settings', size, act: restoreAsk, check: ['[data-testid=settings-backups]', '[data-testid=settings-backups] [role=alertdialog]'] },

  { name: `c-card-${s}`, path: '/?screen=coach&maia=installed&spar=games', size, act: sparCard, check: ['[data-testid="spar"]', '[data-testid="spar"] .intro, [data-testid="spar"] p'] },
  { name: `c-over-${s}`, path: '/?screen=coach&maia=installed&spar=games', size, act: sparOver, check: ['aside[aria-label="Game"]', '[data-testid="spar-blunders"]', '[data-testid="spar-end"]'] },
  { name: `c-fallback-${s}`, path: '/?screen=coach&maia=unavailable&spar=games', size, act: sparCard, check: ['[data-testid="spar"]', '[data-testid="spar-card-fallback"]'] },
  { name: `d-review-share-${s}`, path: '/?screen=review&game=main', size, act: shareReview, check: ['[data-testid=share-pgn]', 'header'] },
  { name: `d-games-share-${s}`, path: '/?screen=games', size, act: shareRow, check: ['[data-testid=share-pgn]', '.row > .share'] },
  { name: `d-games-row-${s}`, path: '/?screen=games', size, act: hoverRow, check: ['.row', '.row > .share'] },
  { name: `f6-analysis-${s}`, path: '/?screen=analysis', size, storage: ANALYSIS_PREFS, act: oneExplorerMove, check: ['[data-testid="analysis-engine"]', '[data-testid="move-line"]', '[data-testid="analysis-explorer"]'] },
  { name: `f7-activity-${s}`, path: '/?screen=home&jobs=all', size, act: settle, check: ['[data-testid=activity]'] },
  { name: `f7-review-${s}`, path: '/?screen=review&game=main&jobs=all', size, act: settle, check: ['[data-testid=review-analysing]', 'header'] },
  { name: `f7-settings-sync-${s}`, path: '/?screen=settings&state=sync-running', size, storage: ACCOUNT, act: syncNow, check: ['[role=progressbar]'] },
  { name: `f7-games-sync-${s}`, path: '/?screen=games&state=sync-running', size, storage: ACCOUNT, act: syncNow, check: ['[role=progressbar]'] },
  { name: `f7-puzzles-update-${s}`, path: '/?screen=puzzles&state=puzzles-updating', size, act: barInView, check: ['[role=progressbar]'] },
  { name: `f7-model-download-${s}`, path: '/?screen=settings&maia=none', size, act: modelDownload, check: ['[role=progressbar]'] },
  { name: `f7-play-download-${s}`, path: '/?screen=play&maia=none', size, act: playDownload, check: ['[role=progressbar][aria-label=Download]'] },
])

async function domChecks(p: Page, sels: string[]) {
  return p.evaluate((sels) => {
    const fails: string[] = []
    for (const sel of sels) {
      const els = [...document.querySelectorAll(sel)].slice(0, 40) as HTMLElement[]
      if (!els.length) fails.push(`${sel}: none`)
      for (const [i, el] of els.entries()) {
        const r = el.getBoundingClientRect()
        if (r.width === 0 && r.height === 0) continue
        if (r.left < -0.5 || r.top < -0.5 || r.right > innerWidth + 0.5 || (r.bottom > innerHeight + 0.5 && !el.closest('ul, ol, [role=list]')))
          fails.push(`${sel}[${i}]: outside the window (${Math.round(r.left)},${Math.round(r.top)},${Math.round(r.right)},${Math.round(r.bottom)})`)
        if (getComputedStyle(el).overflow !== 'visible' || sel.includes('share'))
          if (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)
            if (!['auto', 'scroll'].includes(getComputedStyle(el).overflowY)) fails.push(`${sel}[${i}]: overflow ${el.scrollWidth}x${el.scrollHeight} in ${el.clientWidth}x${el.clientHeight}`)
      }
    }
    return fails
  }, sels)
}

// a filtered run keeps the other shots' checks
const checksFile = resolve(out, 'checks.json')
const results: Record<string, string[]> = existsSync(checksFile) ? JSON.parse(readFileSync(checksFile, 'utf8')) : {}
for (const s of SHOTS.filter((s) => s.name.includes(filter))) {
  const p = await browser.newPage({ viewport: s.size })
  // D's shots without motion; C's as COACH-3's were taken (the resigned king's tip is an animation)
  if (!s.name.startsWith('c-')) await p.emulateMedia({ reducedMotion: 'reduce' })
  // D's save dialog and clipboard answered in the page; C's shots run as the plain harness (as COACH-3's)
  if (s.name.startsWith('d-')) await p.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async () => {} } })
    w.__TAURI_INTERNALS__ = { invoke: async (cmd: string) => (cmd === 'plugin:dialog|save' ? '/home/demo/game.pgn' : null), transformCallback: () => 0 }
  })
  if (s.storage) await p.addInitScript((st) => {
    for (const [k, v] of Object.entries(st)) localStorage.setItem(k, v)
  }, s.storage)
  await p.goto(base + s.path)
  await p.waitForLoadState('networkidle')
  if (s.act) await s.act(p)
  await p.waitForTimeout(400)
  results[s.name] = await domChecks(p, s.check)
  await p.screenshot({ path: resolve(out, `${s.name}.png`) })
  console.log(s.name, results[s.name].length ? results[s.name].join('; ') : 'DOM checks: none failed')
  await p.close()
}
writeFileSync(checksFile, JSON.stringify(results, null, 2))
await browser.close()
await server.close()
