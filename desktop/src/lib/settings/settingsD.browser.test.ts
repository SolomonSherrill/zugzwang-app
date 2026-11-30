/**
 * BOARD-1 D (DESIGN.md "Owner rulings, 2026-11-29 (BOARD-1)", D): Settings' "Board and play", "Review" and "Sound"
 * (R9SettingsPlay): every option saved at once and kept across a restart (a reload), with the drawn defaults; the effect of
 * the options this part wires (the board's own are tested in board1.browser.test.ts); DOM checks at 1440 x 940.
 * Chromium by default, WebKit with ZUGZWANG_HARNESS_BROWSER=webkit.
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
const prefsOf = (page: Page) => page.evaluate(() => JSON.parse(localStorage.getItem('zugzwang.prefs') ?? '{}'))

async function settings(prefs?: Record<string, unknown>): Promise<Page> {
  const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
  if (prefs) await page.addInitScript((p) => { if (!sessionStorage.getItem('seeded')) { localStorage.setItem('zugzwang.prefs', JSON.stringify(p)); sessionStorage.setItem('seeded', '1') } }, prefs)
  await page.goto(base + '/?screen=settings')
  await page.locator('[data-testid="settings-board-play"]').waitFor()
  return page
}

describe.skipIf(!ready)(`BOARD-1 D, Settings and sound [${harnessBrowserName}]`, () => {
  beforeAll(async () => {
    const port = await freePort()
    server = await createServer({ configFile: resolve(desktop, 'vite.harness.config.ts'), server: { port, strictPort: true, host: '127.0.0.1' }, logLevel: 'silent' })
    await server.listen()
    base = `http://127.0.0.1:${port}`
    browser = await harnessBrowser.launch({ headless: true })
  }, 60_000)
  afterAll(async () => {
    await browser?.close()
    await server?.close()
  })

  it('the defaults are the options R9SettingsPlay draws selected', async () => {
    const page = await settings()
    const checked = async (group: string) => page.getByRole('radiogroup', { name: group }).locator('[aria-checked="true"]').textContent()
    expect(await checked('Promotion')).toBe('Queen when premoving')
    expect(await checked('Moving pieces')).toBe('Both')
    expect(await checked('Coordinates')).toBe('Inside')
    expect(await checked('Piece animation')).toBe('Normal')
    expect(await checked('Game end')).toBe('Badges and king tips over')
    expect(await checked('Low-time warning')).toBe('20 s')
    // BOARD-2 C3 (owner, 2026-11-29 20:30, row 6): no sound by default until the new set lands; FIX-B11 D: Wood landed
    expect(await checked('Sound set')).toBe('Wood')
    const sw = async (name: string) => page.getByRole('switch', { name: new RegExp('^' + name) }).getAttribute('aria-checked')
    for (const on of ['Premoves', 'Show legal moves', 'Confirm resigning', 'Draw arrows and highlight squares', 'Tenths of a second', 'Follow the system', 'Eval bar', 'Colour the last move'])
      expect(await sw(on), on).toBe('true')
    for (const off of ['Zen mode', 'Guess first']) expect(await sw(off), off).toBe('false')
    await page.close()
  }, 60_000)

  it('every option is saved at once and kept across a restart', async () => {
    const page = await settings()
    const pick = (group: string, label: string) => page.getByRole('radiogroup', { name: group }).getByRole('radio', { name: label }).click()
    await pick('Promotion', 'Ask')
    await pick('Moving pieces', 'Click')
    await pick('Coordinates', 'Outside')
    await pick('Piece animation', 'Fast')
    await pick('Game end', 'Off')
    await pick('Low-time warning', '30 s')
    await pick('Sound set', 'NES')
    for (const name of ['Premoves', 'Show legal moves', 'Confirm resigning', 'Draw arrows and highlight squares', 'Tenths of a second', 'Zen mode', 'Follow the system', 'Eval bar', 'Colour the last move', 'Guess first'])
      await page.getByRole('switch', { name: new RegExp('^' + name) }).click()
    await page.getByRole('slider', { name: 'Volume' }).fill('0.35')
    const expected = {
      promotion: 'ask', moveInput: 'click', coordinates: 'outside', animation: 'fast', gameEnd: 'off', lowTime: true, lowTimeSeconds: 30,
      soundSet: 'nes', soundChosen: true, premoves: false, legalMoves: false, confirmResign: false, drawing: false, tenths: false, zen: true,
      followReducedMotion: false, evalBar: false, labelColour: false, guessFirst: true, volume: 0.35,
    }
    expect(await prefsOf(page)).toMatchObject(expected)
    await page.reload()
    await page.locator('[data-testid="settings-board-play"]').waitFor()
    expect(await prefsOf(page)).toMatchObject(expected)
    expect(await page.getByRole('radiogroup', { name: 'Sound set' }).locator('[aria-checked="true"]').textContent()).toBe('NES')
    expect(await page.getByRole('switch', { name: /^Zen mode/ }).getAttribute('aria-checked')).toBe('true')
    await page.getByRole('radiogroup', { name: 'Low-time warning' }).getByRole('radio', { name: 'Off' }).click()
    expect((await prefsOf(page)).lowTime).toBe(false)
    await page.close()
  }, 60_000)

  it('DOM: at 1440 x 940 the three sections fit their column: nothing overflows sideways or leaves the page', async () => {
    const page = await settings()
    for (const id of ['settings-board-play', 'settings-review', 'settings-sound']) {
      const el = page.locator(`[data-testid="${id}"]`)
      const o = await el.evaluate((e) => ({ x: e.scrollWidth - e.clientWidth, w: e.getBoundingClientRect().right }))
      expect(o.x, id).toBeLessThanOrEqual(0)
      expect(o.w, id).toBeLessThanOrEqual(1440)
      for (const rg of await el.locator('[role="radiogroup"]').all()) {
        const b = (await rg.boundingBox())!
        expect(b.x + b.width, id).toBeLessThanOrEqual(1440)
      }
    }
    expect(await page.getByText('Each set’s source and licence are listed under About.').count()).toBe(1)
    await page.close()
  }, 60_000)

  it('Sound: a move plays the chosen set\'s file; None plays nothing; the sample plays the set', async () => {
    // FIX-B11 D: Wood (the default); a None the user picked (soundChosen) stays silent
    for (const [set, want] of [['sfx', '/sounds/sfx/Move.mp3'], ['wood', '/sounds/wood/move-3.wav'], ['none', null]] as const) {
      const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
      const got: string[] = []
      page.on('request', (r) => { if (r.url().includes('/sounds/')) got.push(new URL(r.url()).pathname) })
      await page.addInitScript((s) => {
        localStorage.setItem('zugzwang.prefs', JSON.stringify({ soundSet: s, soundChosen: true }))
        localStorage.setItem('zugzwang-play-prefs', JSON.stringify({ color: 'white', skill: 3, tc: 0 }))
      }, set)
      await page.goto(base + '/?screen=review&fen=' + encodeURIComponent('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'))
      await page.locator('cg-board:visible').first().waitFor()
      // Play: start a game, make a move
      await page.goto(base + '/?screen=play')
      await page.locator('.startbtn').click()
      await page.waitForTimeout(400)
      const b = (await page.locator('cg-board:visible').first().boundingBox())!
      const s = b.width / 8
      await page.mouse.move(b.x + 4.5 * s, b.y + 6.5 * s)
      await page.mouse.down()
      await page.mouse.move(b.x + 4.5 * s, b.y + 4.5 * s, { steps: 4 })
      await page.mouse.up()
      await page.waitForTimeout(900)
      if (want) expect(got).toContain(want)
      else expect(got).toEqual([])
      await page.close()
    }
  }, 60_000)

  it('Confirm off: one click resigns a friend game; Zen hides the names and ratings while you play', async () => {
    const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
    await page.addInitScript(() => localStorage.setItem('zugzwang.prefs', JSON.stringify({ confirmResign: false, zen: true })))
    await page.goto(base + '/?screen=play&state=fgame')
    await page.getByRole('button', { name: /^Resign$/ }).waitFor()
    const strips = await page.locator('.strip, [class*="strip"]').allTextContents()
    const text = strips.join(' ')
    expect(text).toContain('Opponent')
    expect(text).not.toContain('maxk')
    await page.getByRole('button', { name: /^Resign$/ }).click()
    const sent = await page.evaluate(() => ((window as unknown as { __harness: { requestLog: { method: string; params: { msg?: { t: string } } }[] } }).__harness.requestLog.filter((r) => r.method === 'friends_game_send').map((r) => r.params.msg?.t)))
    expect(sent).toContain('resign')
    await page.close()
  }, 60_000)

  it('Low-time warning: one sound when your clock is under the threshold (20 s by default); none when it is off', async () => {
    for (const [prefs, want] of [[{}, true], [{ lowTime: false }, false], [{ lowTimeSeconds: 10 }, false]] as const) {
      const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
      await page.addInitScript((p) => localStorage.setItem('zugzwang.prefs', JSON.stringify(p)), prefs)
      await page.goto(base + '/?screen=play&state=fgame-lowtime')
      await page.getByRole('button', { name: /^Resign$/ }).waitFor()
      await page.waitForTimeout(800)
      const log = await page.evaluate(() => [...((window as unknown as { __soundLog?: string[] }).__soundLog ?? [])])
      expect(log.filter((e) => e === 'lowtime').length, JSON.stringify(prefs)).toBe(want ? 1 : 0)
      await page.close()
    }
  }, 60_000)

  it('Reduced motion followed: badges only; not followed: the king tips over even when the system asks for less motion', async () => {
    for (const [follow, tip] of [[true, null], [false, 'black']] as const) {
      const page = await browser!.newPage({ viewport: { width: 1440, height: 940 } })
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.addInitScript((f) => localStorage.setItem('zugzwang.prefs', JSON.stringify({ followReducedMotion: f })), follow)
      await page.goto(base + '/?screen=play&state=fgame-over')
      await page.locator('.end-badge').first().waitFor()
      expect(await page.locator('.board-wrap:visible').first().getAttribute('data-tip')).toBe(tip)
      await page.close()
    }
  }, 60_000)
})
