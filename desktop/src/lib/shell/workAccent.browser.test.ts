/**
 * FIX-1 F7 (owner, 2026-12-02: "reinstate things in progress like syncing etc to have the purple highlight instead of the
 * new grey"): every bar and ring showing a running job draws in the accent token (--yours, #8B8FF8), in the harness
 * browser (Chromium, or WebKit with ZUGZWANG_HARNESS_BROWSER=webkit): the activity line's ring and bar (and the icon rail's
 * arc below 1440 wide), Review's header progress, the download and sync bars (the shared EmptyState: books, puzzles, the
 * humanlike model, the sync, the trainer's downloads, a review's run; the puzzle lobby's own bar; Play's first-game
 * download). Each element's computed colour is read and must be the token's. Skipped without the private fixtures.
 */
import { existsSync } from 'node:fs'
import { createServer as netServer } from 'node:net'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import type { Browser, Page } from 'playwright'
import { harnessBrowser, harnessBrowserInstalled, harnessBrowserName } from '../../../harness/browser'
import { createServer, type ViteDevServer } from 'vite'

const here = dirname(fileURLToPath(import.meta.url))
const desktop = resolve(here, '..', '..', '..')
const fixtures = process.env.ZUGZWANG_UI_FIXTURES ?? resolve(desktop, '..', 'review', 'ui_fixtures')
const ready = harnessBrowserInstalled() && existsSync(resolve(fixtures, 'fixtures.json'))
const ACCENT = 'rgb(139, 143, 248)'

function freePort(): Promise<number> {
  return new Promise((ok, fail) => {
    const s = netServer()
    s.once('error', fail)
    s.listen(0, '127.0.0.1', () => {
      const p = (s.address() as { port: number }).port
      s.close(() => ok(p))
    })
  })
}
let server: ViteDevServer | null = null
let browser: Browser | null = null
let base = ''

type Prop = 'backgroundColor' | 'borderTopColor' | 'stroke'
interface Case {
  name: string
  url: string
  size?: { width: number; height: number }
  /** localStorage before the page loads (a sync needs an account) */
  storage?: Record<string, string>
  prepare?: (p: Page) => Promise<void>
  /** the element and the property that carries its colour; the first match outside the sidebar's activity line unless
   *  the selector names the activity line itself (the activity line's bar comes first in the DOM on every screen with a job) */
  sel: string
  prop: Prop
}
const ACCOUNT = { 'zugzwang-accounts': JSON.stringify({ chesscom: 'me', lichess: '' }) }
const syncNow = async (p: Page) => {
  await p.getByRole('button', { name: 'Sync now' }).click()
}
const CASES: Case[] = [
  { name: "the activity line's ring", url: '/?screen=home&jobs=all', sel: '[data-testid=activity] .ring', prop: 'borderTopColor' },
  { name: "the activity line's bar", url: '/?screen=home&jobs=all', sel: '[data-testid=activity] [role=progressbar] > span', prop: 'backgroundColor' },
  { name: "the icon rail's arc (below 1440 wide)", url: '/?screen=home&jobs=all', size: { width: 1280, height: 720 }, sel: '[data-testid=activity] svg circle:nth-of-type(2)', prop: 'stroke' },
  { name: "Review's header progress", url: '/?screen=review&game=main&jobs=all', sel: '[data-testid=review-analysing] .bgbar > span', prop: 'backgroundColor' },
  { name: "Settings' sync bar", url: '/?screen=settings&state=sync-running', storage: ACCOUNT, prepare: syncNow, sel: '[role=progressbar] > span', prop: 'backgroundColor' },
  { name: "Games' sync bar", url: '/?screen=games&state=sync-running', storage: ACCOUNT, prepare: syncNow, sel: '[role=progressbar] > span', prop: 'backgroundColor' },
  { name: "the puzzles' download bar", url: '/?screen=puzzles&state=puzzles-importing', sel: '[role=progressbar] > span', prop: 'backgroundColor' },
  { name: "the puzzle lobby's update bar", url: '/?screen=puzzles&state=puzzles-updating', sel: '[role=progressbar] > span', prop: 'backgroundColor' },
  {
    name: "the explorer's download bar",
    url: '/?screen=analysis&state=explorer-download-held',
    storage: { 'zugzwang.prefs': JSON.stringify({ explorerSource: 'elite' }) },
    prepare: async (p) => {
      await p.locator('[data-testid="analysis-explorer"]').getByRole('button', { name: 'Download' }).click()
    },
    sel: '[data-testid="analysis-explorer"] .prog > span',
    prop: 'backgroundColor',
  },
  {
    name: "Play's first-game download of the humanlike model",
    url: '/?screen=play&maia=none',
    prepare: async (p) => {
      const setup = p.locator('aside[aria-label="New game"]')
      await setup.getByRole('radio', { name: 'Humanlike' }).click()
      await setup.getByRole('button', { name: /^Start the game|^Download/ }).first().click()
    },
    sel: '[role=progressbar][aria-label=Download] > span',
    prop: 'backgroundColor',
  },
  {
    name: "the humanlike model's download bar (Settings)",
    url: '/?screen=settings&maia=none',
    prepare: async (p) => {
      await p.locator('[data-maia-id="23m"], [data-model="23m"]').first().getByRole('button', { name: 'Download' }).click().catch(async () => {
        await p.getByRole('button', { name: 'Download' }).first().click()
      })
    },
    sel: '[role=progressbar] > span',
    prop: 'backgroundColor',
  },
]

describe.skipIf(!ready)(`work in progress in the accent (FIX-1 F7) [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({
      configFile: resolve(desktop, 'vite.harness.config.ts'),
      server: { port, strictPort: true, host: '127.0.0.1' },
      logLevel: 'silent',
    })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  for (const c of CASES) {
    it(c.name, async () => {
      const page = await browser!.newPage({ viewport: c.size ?? { width: 1440, height: 900 } })
      if (c.storage) {
        await page.addInitScript((s) => {
          for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v)
        }, c.storage)
      }
      await page.goto(base + c.url)
      await c.prepare?.(page)
      const activity = c.sel.includes('data-testid=activity')
      const el = page.locator(activity ? c.sel : `:is(${c.sel}):not([data-testid=activity] *)`).first()
      await el.waitFor({ state: 'attached', timeout: 15_000 })
      const found = await el.evaluate((e, prop) => ({ colour: getComputedStyle(e)[prop as 'color'], inActivity: !!e.closest('[data-testid=activity]') }), c.prop)
      expect(found.inActivity, `${c.name}: the screen's own element, not the activity line's`).toBe(activity)
      expect(found.colour, `${c.name}: ${c.sel} ${c.prop}`).toBe(ACCENT)
      await page.close()
    }, 60_000)
  }
})
