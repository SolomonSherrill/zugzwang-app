// SHIP-3 G: the deployed preview walked headless on a computer and at a phone's size, Chromium and WebKit, with the made-up library of tools/ship3/site_library.py: a review run there, a card, the
// Report, a tactics sentence word for word, no page errors. Only the preview's address is reached.
//   node tools/ship3/preview_walk.mjs --url URL --lib LIB.db --out FILE [--shots DIR]
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const APP = opt('--url').replace(/\/?$/, '/'), lib = path.resolve(opt('--lib')), games = JSON.parse(fs.readFileSync(lib.replace(/\.db$/, '.json'), 'utf8'))
const shots = opt('--shots', null), sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const L = [`SHIP-3 preview walk, ${new Date().toISOString()}, ${APP}`]
let bad = 0
const check = (ok, what) => { L.push((ok ? 'ok    ' : 'FAIL  ') + what); if (!ok) bad++; console.log(L[L.length - 1]) }
for (const engine of ['chromium', 'webkit']) for (const size of ['computer', 'phone']) {
  L.push('', '== ' + engine + ', ' + size)
  const view = size === 'phone' ? { width: 390, height: 844 } : { width: 1440, height: 940 }
  const ctx = await pw[engine].launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'ship3-preview-')), { headless: true, viewport: { width: 1440, height: 940 }, hasTouch: size === 'phone' })
  const errs = []
  try {
    await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
    await ctx.addInitScript(() => { try { localStorage.setItem('zugzwang-welcome', 'skipped') } catch {} })
    const p = ctx.pages()[0] ?? await ctx.newPage()
    p.on('pageerror', (e) => /^ResizeObserver loop/.test(e.message) || errs.push(e.message.slice(0, 200)))
    await p.goto(APP)
    const nav = (label) => p.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
    await p.locator('nav[aria-label="Sidebar"]').first().waitFor({ timeout: 240000 }); await sleep(2500)
    await nav('Settings'); await p.getByTestId('settings-library').waitFor({ timeout: 120000 })
    await p.getByLabel('Library file to import').setInputFiles(lib)
    await p.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 }); await sleep(1500)
    const rowOf = (i) => p.locator('[data-game-id]').nth(i)
    if (size === 'computer') {
      // a review, run here: it downloads the engine, which the sentences need too
      const f = games.findIndex((x) => !x.reviewed)
      await nav('Games'); await rowOf(f).waitFor({ timeout: 60000 }); await rowOf(f).getByTestId('review-now').click()
      const sheet = p.getByRole('button', { name: 'Download and review' })
      if (await sheet.waitFor({ timeout: 6000 }).then(() => true).catch(() => false)) await sheet.click()
      const t0 = Date.now()
      // the review opens on its own screen, with its progress; the Report stands there when it is done
      const at = (what) => p.waitForFunction((w) => { const t = document.body.innerText, run = /Reviewing at depth/.test(t); return w === 'running' ? run : !run && /Key moments/.test(t) && /Accuracy/.test(t) }, what, { timeout: what === 'running' ? 240000 : 900000 }).then(() => true).catch(() => false)
      const ran = await at('running'), report = ran && await at('done')
      const secs = ((Date.now() - t0) / 1000).toFixed(0)
      check(report, 'a game reviewed here opens on its Report (' + secs + ' s, the engine downloaded first)')
    }
    // the Report, a card and its tactics sentence, on a game reviewed before
    const g = games.findIndex((x) => x.reviewed), [ply, said] = games[g].said[0]
    await nav('Games'); await rowOf(g).waitFor({ timeout: 60000 }); await rowOf(g).click()
    if (size === 'phone') { await p.setViewportSize(view); await sleep(1500) }
    const opened = await p.waitForFunction((w) => document.body.innerText.includes(w) && /Accuracy/i.test(document.body.innerText), size === 'phone' ? 'Start review' : 'Key moments', { timeout: 60000 }).then(() => true).catch(() => false)
    check(opened, 'the Report opens: its accuracy and ' + (size === 'phone' ? 'table of moves' : 'key moments') + ' are there')
    if (!opened) L.push('        ' + (await p.locator('body').innerText()).replace(/\n+/g, ' / ').slice(0, 900))
    if (size === 'computer') {
      await p.getByRole('tab', { name: 'Moves' }).click({ timeout: 60000 }); await p.locator('[data-ply]').first().waitFor({ timeout: 60000 })
      await p.locator('[data-ply="' + ply + '"]').first().click()
      const ok = await p.waitForFunction((s) => [...document.querySelectorAll('[data-testid="card-sentence"]')].some((e) => e.textContent.trim() === s), said, { timeout: 120000 }).then(() => true).catch(() => false)
      check(ok, 'a card with its tactics sentence, word for word: ' + said)
      if (shots) { fs.mkdirSync(shots, { recursive: true }); await p.screenshot({ path: path.join(shots, 'preview-' + engine + '-' + size + '.png') }) }
    } else {
      const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      check(wide <= 0, 'no sideways scroll at 390x844: ' + wide)
      if (shots) await p.screenshot({ path: path.join(shots, 'preview-' + engine + '-' + size + '.png') })
    }
    check(errs.length === 0, 'page errors: ' + errs.length + ' ' + errs.join(' | '))
  } catch (e) { check(false, 'stopped: ' + String(e).slice(0, 300)); L.push('        ' + (await ctx.pages()[0]?.locator('body').innerText().catch(() => '') ?? '').replace(/\n+/g, ' / ').slice(0, 900)) }
  await Promise.race([ctx.close(), sleep(15000)])
}
L.push('', bad ? bad + ' FAILED' : 'all ok')
fs.writeFileSync(path.resolve(opt('--out')), L.join('\n') + '\n')
process.exit(bad ? 1 : 0)
