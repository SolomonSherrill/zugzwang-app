// WEB-1 E (WEB.md Y9): the website's screens in headless Chromium, at 1440 x 940 and on a phone at 390 x 844, each shot with its
// DOM checks (the page's and the content's horizontal overflow; interactive elements outside the viewport; text cut without an
// ellipsis) written beside it. A made-up library (tools/web1/d_library_fixture.py: 12 games, 5 reviews, 3 Practice items) is
// imported through Settings first; the first visit is shot in a fresh profile.
//
//   node tools/web1/e_screens.mjs --out <dir> [--port 8833] [--root desktop/web/public]
// Build first: (cd desktop && npm run build:web) && python tools/web0/build_web.py --download-dir <web0-dl>
import { spawn, execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const require = createRequire(import.meta.url)
const pw = require(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const port = Number(opt('--port', '8833'))
const root = opt('--root', path.join(repo, 'desktop', 'web', 'public'))
const outDir = opt('--out', path.join(repo, 'review', 'scratch', 'web1', 'e'))
const only = opt('--only', '')
const py = opt('--python', path.join(repo, '.venv', 'bin', 'python'))
fs.mkdirSync(outDir, { recursive: true })
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'web1-e-'))
const fixture = path.join(tmp, 'fixture', 'zugzwang.db')
execFileSync(py, [path.join(repo, 'tools', 'web1', 'd_library_fixture.py'), 'make', fixture])
const server = spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), root, '--port', String(port), '--isolate'], { stdio: 'ignore' })
const out = { when: new Date().toISOString(), serverPid: server.pid, shots: [] }
await new Promise((r) => setTimeout(r, 800))
const APP = `http://localhost:${port}/`
const DESK = { width: 1440, height: 940 }
const PHONE = { width: 390, height: 844 }

async function dom(page) {
  return page.evaluate(() => {
    const vw = innerWidth, vh = innerHeight
    const doc = document.scrollingElement
    const content = document.querySelector('main.content')
    const off = []
    for (const el of document.querySelectorAll('button, a, input, select, [role=tab]')) {
      const r = el.getBoundingClientRect()
      if (!r.width || !r.height) continue
      const st = getComputedStyle(el)
      if (st.visibility === 'hidden' || st.display === 'none') continue
      let scroller = false
      for (let p = el.parentElement; p; p = p.parentElement) {
        const o = getComputedStyle(p).overflowX
        if ((o === 'auto' || o === 'scroll') && p.scrollWidth > p.clientWidth) { scroller = true; break }
      }
      if (scroller) continue                 // inside a strip that scrolls sideways (the phone's moves): reached by scrolling
      if (r.right > vw + 0.5 || r.left < -0.5) off.push(((el.getAttribute('aria-label') || el.textContent || el.tagName).trim().slice(0, 40)) + ` [${Math.round(r.left)}..${Math.round(r.right)}]`)
    }
    const cut = []
    const ell = []                           // text cut with an ellipsis (on purpose, but listed: the checker's round 1)
    for (const el of document.querySelectorAll('main.content *')) {
      if (el.children.length) continue
      const st = getComputedStyle(el)
      if (st.overflow === 'visible' || el.scrollWidth <= el.clientWidth + 1 || !el.clientWidth) continue
      if (['INPUT', 'TEXTAREA', 'SELECT', 'svg', 'path'].includes(el.tagName)) continue
      if (st.textOverflow === 'ellipsis') { ell.push((el.textContent || '').trim().slice(0, 40)); continue }
      cut.push((el.textContent || '').trim().slice(0, 40))
    }
    // boxes past the viewport's sides (a board, a panel: not only controls; the phone review's clipped board, visual check)
    const wide = []
    for (const el of document.querySelectorAll('main.content *, .cg-wrap')) {
      const r = el.getBoundingClientRect()
      if (!r.width || !r.height || (r.right <= vw + 0.5 && r.left >= -0.5)) continue
      let hiddenBy = false
      for (let p = el.parentElement; p; p = p.parentElement) {
        const o = getComputedStyle(p).overflowX
        if (o !== 'visible') { const pr = p.getBoundingClientRect(); if (pr.right <= vw + 0.5 && pr.left >= -0.5) { hiddenBy = true; break } }
      }
      if (hiddenBy) continue                 // clipped or scrolled by a container that is itself on screen
      wide.push((el.getAttribute('data-testid') || el.className?.baseVal || el.className || el.tagName).toString().slice(0, 40) + ` [${Math.round(r.left)}..${Math.round(r.right)}]`)
    }
    // where the named parts sit (top..bottom, left..right), for layout claims: the graph, the card, the move list, the board
    const parts = {}
    for (const [k, sel] of [['graph', '.moves > .graph'], ['card', "[data-testid='move-card']"], ['moves', "aside [role='grid']"], ['board', '.board-col .board'], ['nav', '.board-col .nav'], ['momentNav', "[data-testid='moment-nav']"], ['tabs', "[data-testid='phone-tabs']"]]) {
      const el = [...document.querySelectorAll(sel)].find((x) => x.getBoundingClientRect().width > 0)
      if (!el) continue
      const r = el.getBoundingClientRect()
      parts[k] = [Math.round(r.top), Math.round(r.bottom), Math.round(r.left), Math.round(r.right)]
    }
    return {
      viewport: [vw, vh],
      parts,
      boxesPastEdge: wide.slice(0, 20),
      boxesPastEdgeCount: wide.length,
      pageOverflowX: doc.scrollWidth - doc.clientWidth,
      contentOverflowX: content ? content.scrollWidth - content.clientWidth : null,
      offscreenControls: off.slice(0, 20),
      offscreenCount: off.length,
      cutText: cut.slice(0, 20),
      cutCount: cut.length,
      ellipsised: ell.slice(0, 20),
      ellipsisedCount: ell.length,
    }
  })
}
async function shot(page, name) {
  if (only && !name.includes(only)) return
  await page.waitForTimeout(500)
  const file = path.join(outDir, `${name}.png`)
  await page.screenshot({ path: file })
  const d = await dom(page)
  out.shots.push({ name, file: path.relative(repo, file), ...d })
}
async function nav(page, label, phone) {
  if (phone) await page.getByTestId('phone-tabs').getByRole('button', { name: label }).click()
  else await page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
  await page.waitForTimeout(1200)
}

const GAME = `[Event "Berlin"]
[Site "Berlin"]
[Date "2026.12.01"]
[White "bob"]
[Black "alice"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. b4 Bxb4 5. c3 Ba5 6. d4 exd4 7. O-O d3 8. Qb3 Qf6 9. e5 Qg6 10. Re1 Nge7 11. Ba3 b5
12. Qxb5 Rb8 13. Qa4 Bb6 14. Nbd2 Bb7 15. Ne4 Qf5 16. Bxd3 Qh5 17. Nf6+ gxf6 18. exf6 Rg8 19. Rad1 Qxf3 20. Rxe7+ Nxe7
21. Qxd7+ Kxd7 22. Bf5+ Ke8 23. Bd7+ Kf8 24. Bxe7# 1-0
`
let browser
try {
  browser = await pw.chromium.launch({ headless: true })
  // ── the first visit, a fresh profile ──
  for (const [tag, vp] of [['desk', DESK], ['phone', PHONE]]) {
    const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 1 })
    const page = await ctx.newPage()
    page.on('pageerror', (e) => (out.pageErrors = (out.pageErrors || []).concat(String(e).slice(0, 300))))
    await page.goto(APP)
    await page.getByTestId('first-visit').waitFor({ timeout: 120000 })
    await shot(page, `first-visit-${tag}`)
    // the moment shown (one of his 20 at random), by id, so a check can read its marks in moments.json
    out[`moment${tag}`] = await page.getByTestId('first-moment').getAttribute('data-moment').catch(() => null)
    if (tag === 'phone') {
      // WEB-1 F (addendum point 6): the card's board, scrolled into view, so its marks and coordinates are on the shot
      await page.getByTestId('first-moment').locator('.board').first().scrollIntoViewIfNeeded()
      await shot(page, 'first-visit-phone-card')
    }
    await ctx.close()
  }
  // ── the library: imported through Settings, then each screen ──
  const ctx = await browser.newContext({ viewport: DESK, deviceScaleFactor: 1, acceptDownloads: true })
  await ctx.addInitScript(() => localStorage.setItem('zugzwang-welcome', 'skipped'))
  const page = await ctx.newPage()
  page.on('pageerror', (e) => (out.pageErrors = (out.pageErrors || []).concat(String(e).slice(0, 300))))
  await page.goto(APP)
  await page.getByRole('button', { name: 'Settings' }).first().click({ timeout: 120000 })
  await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
  await page.getByLabel('Library file to import').setInputFiles(fixture)
  await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
  out.imported = (await page.getByTestId('settings-library').locator('p.note[role=status]').textContent()).trim()
  for (const phone of [false, true]) {
    const tag = phone ? 'phone' : 'desk'
    await page.setViewportSize(phone ? PHONE : DESK)
    await page.waitForTimeout(600)
    await nav(page, 'Home', phone)
    await shot(page, `home-${tag}`)
    await nav(page, 'Games', phone)
    await page.locator('[data-game-id]').first().waitFor({ timeout: 60000 })
    await shot(page, `games-${tag}`)
    if (!phone) {
      await page.getByTestId('review-several-open').click()
      await page.getByTestId('several-summary').waitFor()
      await page.waitForTimeout(800)
      out.severalSummary = (await page.getByTestId('several-summary').textContent()).trim()
      await shot(page, 'several-desk')
      await page.getByRole('button', { name: 'Cancel' }).click()
    }
    if (!phone) {
      // a real game reviewed here, by the browser's Stockfish 18 (the fixture's runs carry no scores): the Evergreen Game,
      // Berlin 1852 (public domain), its players given the public scan's made-up names, dated newest so it heads the list; the
      // user is Black, whose play gives the report its moments (3, measured: the Opera Game gives none for either side)
      await page.getByRole('button', { name: 'Import PGN' }).click()
      await page.getByRole('textbox', { name: 'PGN' }).fill(GAME)
      const dlg = page.getByRole('dialog', { name: 'Import PGN' })
      await page.waitForTimeout(400)
      // the user's game, as Black
      if ((await dlg.getByTestId('mine-switch').getAttribute('aria-checked')) !== 'true') await dlg.getByTestId('mine-switch').click()
      if (await dlg.getByTestId('mine-side').count()) await dlg.getByTestId('mine-side').getByRole('button', { name: 'Black' }).click()
      out.importMine = { switch: await dlg.getByTestId('mine-switch').getAttribute('aria-checked'), side: await dlg.getByTestId('mine-side').count() }
      out.importDialog = { text: (await dlg.textContent()).replace(/\s+/g, ' ').slice(0, 400), primaryDisabled: await dlg.locator('button.primary').isDisabled() }
      await dlg.locator('button.primary').click({ timeout: 10000 })
      // a single game's import closes the popover and starts its review (Games' imported())
      await dlg.waitFor({ state: 'detached', timeout: 60000 })
      await page.waitForTimeout(800)
      const t0 = Date.now()
      await page.locator('[data-game-id]').first().getByTestId('review-now').click()
      await page.getByTestId('review-analysing').waitFor({ timeout: 30000 }).catch(() => {})
      await page.getByTestId('review-analysing').waitFor({ state: 'detached', timeout: 600000 })
      out.gameReviewSeconds = Math.round((Date.now() - t0) / 100) / 10
    } else {
      await page.locator('[data-game-id]').first().getByTestId('review-now').click()
    }
    await page.waitForTimeout(2500)
    out[`reviewHeader${tag}`] = ((await page.locator('.review header').first().textContent().catch(() => '')) || '').replace(/\s+/g, ' ').trim().slice(0, 200)
    // on the Moves tab where the boards WB3/WB5 show it: on a computer the first moment, 17. Nf6+ (ply 33), on a phone the
    // first moment through the moment row
    const movesTab = page.getByRole('tab', { name: 'Moves' })
    if (!phone && (await movesTab.count())) await movesTab.first().click()
    await page.evaluate(() => (document.activeElement instanceof HTMLElement ? document.activeElement.blur() : undefined))
    await page.keyboard.press('Home')
    if (phone && (await page.getByTestId('moment-nav').count())) {
      // a phone steps from moment to moment (WB5): the first one
      await page.getByRole('button', { name: 'Next moment' }).click()
    } else {
      for (let k = 0; k < 33; k++) await page.keyboard.press('ArrowRight')
    }
    out[`reviewWhere${tag}`] = (await page.getByTestId('nav-where').first().textContent().catch(() => '')).trim()
    out[`momentNav${tag}`] = (await page.getByTestId('moment-nav').textContent({ timeout: 2000 }).catch(() => null))?.trim() ?? null
    await page.waitForTimeout(2500)
    await shot(page, `review-${tag}`)
    await nav(page, 'Practice', phone)
    await shot(page, `practice-${tag}`)
    await nav(page, 'Puzzles', phone)
    await page.waitForTimeout(3000)
    await shot(page, `puzzles-${tag}`)
    if (!phone) {
      await nav(page, 'Settings', phone)
      await shot(page, 'settings-desk')
    }
  }
} catch (e) {
  out.error = String(e).slice(0, 2000)
} finally {
  await browser?.close()
  server.kill()
  fs.writeFileSync(path.join(outDir, 'e_screens.json'), JSON.stringify(out, null, 2))
}
console.log(JSON.stringify({ shots: out.shots.length, error: out.error ?? null, pageErrors: out.pageErrors ?? [] }))
