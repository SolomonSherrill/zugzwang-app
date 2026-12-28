// SHIP-3 C5: the tactics sentences in Review on a built website, headless, Chromium and WebKit: every engine search logged (its command, start and end), with the requests and
// events of the core's worker. It checks, per engine:
// - the sentences: each move the library's file says one of appears on its card, after a review, one sentence on the card;
// - one search at a time: no search starts before the one before it ended;
// - never while a review runs: no search at the chain's depth (16) between a review's request and its end, though moves that need one were opened meanwhile;
// - a click never waits: the time from a click on another move to that move's card, with a chain's searches under way and with the engine idle.
// The site is a copy with one file changed: engine/engineHost.js also tells a BroadcastChannel each command's times. The library is public games with made-up names
// (tools/ship3/site_library.py). Nothing leaves the machine.
//   node tools/ship3/site_review.mjs --root <site> --lib <file.db> --out <file.out> [--engines chromium,webkit] [--shots <dir>]
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'

const args = process.argv.slice(2)
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d }
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const pw = createRequire(import.meta.url)(path.join(repo, 'desktop', 'node_modules', 'playwright', 'index.js'))
const lib = path.resolve(opt('--lib')), games = JSON.parse(fs.readFileSync(lib.replace(/\.db$/, '.json'), 'utf8'))
const shots = opt('--shots', null)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const site = fs.mkdtempSync(path.join(os.tmpdir(), 'ship3-site-'))
fs.cpSync(path.resolve(opt('--root', path.join(repo, 'desktop', 'web', 'public'))), site, { recursive: true })
const host = path.join(site, 'engine', 'engineHost.js')
const src = fs.readFileSync(host, 'utf8'), mark = '    out.push(await send(c))\n'
if (src.split(mark).length !== 2) throw new Error('engineHost.js is not as this check knows it')
fs.writeFileSync(host, "const SHIP3 = new BroadcastChannel('ship3')\n" + src.replace(mark, () => "    const s0 = performance.timeOrigin + performance.now()\n" + mark
  + "    if (c.startsWith('go')) SHIP3.postMessage({ c, t0: s0, t1: performance.timeOrigin + performance.now() })\n"))

const HOOK = () => {
  window.__go = []; window.__msg = []
  new BroadcastChannel('ship3').onmessage = (e) => window.__go.push(e.data)
  const now = () => performance.timeOrigin + performance.now(), W = window.Worker
  const text = (d) => { try { return typeof d === 'string' ? d : JSON.stringify(d) } catch { return '' } }
  window.Worker = class extends W {
    constructor(...a) { super(...a); this.addEventListener('message', (e) => { const s = text(e.data); if (s && s.length < 20000) window.__msg.push({ t: now(), in: s.slice(0, 600) }) }) }
    postMessage(m, ...r) { const s = text(m); if (s && s.length < 20000) window.__msg.push({ t: now(), out: s.slice(0, 600) }); super.postMessage(m, ...r) }
  }
}
// a click on a move of the list, and the time until its card stands
const JUMP = (ply) => new Promise((done) => {
  const want = document.querySelector('[data-ply="' + ply + '"]')
  if (!want) return done(null)
  const san = () => document.querySelector('[data-testid="move-card"] .san')?.textContent?.trim() ?? ''
  const before = san(), t0 = performance.now()
  want.click()
  const look = () => { const s = san(); if ((s && s !== before) || performance.now() - t0 > 8000) done(performance.now() - t0); else requestAnimationFrame(look) }
  requestAnimationFrame(look)
})
const stats = (xs) => { const s = [...xs].sort((a, b) => a - b); return s.length ? `${s.length}: median ${s[Math.floor(s.length / 2)].toFixed(0)} ms, longest ${s[s.length - 1].toFixed(0)} ms` : '0' }

const L = [`SHIP-3 site review, ${new Date().toISOString()}`]
let bad = 0
const check = (ok, what) => { L.push((ok ? 'ok    ' : 'FAIL  ') + what); if (!ok) bad++; console.log(L[L.length - 1]) }
const servers = []
for (const name of opt('--engines', 'chromium,webkit').split(',')) {
  const port = 20000 + Math.floor(Math.random() * 20000), APP = 'http://localhost:' + port + '/'
  servers.push(spawn(process.execPath, [path.join(repo, 'desktop', 'web', 'serve.mjs'), site, '--port', String(port), '--isolate'], { stdio: 'ignore' }))
  await sleep(800)
  const o = { headless: true, viewport: { width: 1440, height: 940 }, serviceWorkers: 'allow' }
  if (name === 'webkit') o.proxy = { server: 'http://127.0.0.1:9', bypass: 'localhost,127.0.0.1' }
  const ctx = await pw[name].launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), 'ship3-' + name + '-')), o)
  await ctx.route((u) => !u.href.startsWith(APP), (r) => r.abort())
  await ctx.addInitScript(HOOK)
  const page = ctx.pages()[0] ?? await ctx.newPage(), errs = []
  page.on('pageerror', (e) => /^ResizeObserver loop/.test(e.message) || errs.push(e.message.slice(0, 200)))
  L.push('', '== ' + name)
  try {
    await page.goto(APP)
    const nav = (label) => page.getByRole('navigation', { name: 'Sidebar' }).getByRole('button', { name: new RegExp('^' + label) }).first().click()
    await sleep(2500)
    await nav('Settings')
    await page.getByTestId('settings-library').waitFor({ timeout: 120000 })
    await page.getByLabel('Library file to import').setInputFiles(lib)
    await page.getByTestId('settings-library').locator('p.note[role=status]').waitFor({ timeout: 120000 })
    await sleep(1500)
    L.push('        ' + (await page.getByTestId('settings-library').locator('p.note[role=status]').innerText()).trim())
    const rowOf = (g) => page.locator('[data-game-id]').nth(games.indexOf(g))     // the newest day first
    const open = async (g) => {
      await nav('Games'); await rowOf(g).waitFor({ timeout: 60000 }); await sleep(600)
      await rowOf(g).click(); await page.getByRole('tab', { name: 'Moves' }).click({ timeout: 60000 }); await page.locator('[data-ply]').first().waitFor({ timeout: 60000 }); await sleep(1200)
    }
    const read = () => page.evaluate(() => ({ go: window.__go, msg: window.__msg }))
    const seen = async (s, ms) => page.waitForFunction((want) => [...document.querySelectorAll('[data-testid="card-sentence"]')].some((e) => e.textContent.trim() === want), s, { timeout: ms }).then(() => true).catch(() => false)

    // 1. a review runs, and moves that need the chain's searches are opened beside it
    const fresh = games.find((g) => !g.reviewed), first = games[0]
    await nav('Games'); await rowOf(fresh).waitFor({ timeout: 60000 })
    await rowOf(fresh).getByTestId('review-now').click()
    const sheet = page.getByRole('button', { name: 'Download and review' })
    if (await sheet.waitFor({ timeout: 6000 }).then(() => true).catch(() => false)) await sheet.click()
    await page.waitForFunction(() => window.__go.length > 3, null, { timeout: 240000 })
    await open(first)
    const during = []
    for (const [ply] of first.said) { during.push(await page.evaluate(JUMP, ply)); await sleep(700) }
    const atOpen = await read()
    const doneBefore = atOpen.msg.some((m) => m.in?.includes('"analysis_done"'))
    await page.waitForFunction(() => window.__msg.some((m) => m.in?.includes('"analysis_done"')), null, { timeout: 900000 })
    const { msg: m1, go: go1 } = await read()
    const asked = m1.find((m) => m.out?.includes('analyze_game'))?.t, ended = m1.find((m) => m.in?.includes('"analysis_done"'))?.t
    check(!doneBefore, `the review still ran while ${first.said.length} moves with something to prove were opened`)

    // 2. then the sentences, one by one
    let shown = 0, two = 0
    const all = []
    for (const g of games.filter((x) => x.reviewed)) {
      await open(g)
      for (const [ply, s] of g.said) {
        await page.evaluate(JUMP, ply)
        const ok = await seen(s, 90000)
        if (ok) shown++
        else { all.push(ply + ': ' + (await page.locator('[data-testid="move-card"]').innerText().catch(() => 'no card')).replace(/\n+/g, ' / ').slice(0, 200) + ' (wanted: ' + s + ')') }
        if (await page.locator('[data-testid="card-sentence"]').count() > 1 || (ok && await page.locator('[data-testid="card-effects"]').count())) two++
        if (ok && shown === 1 && shots) { fs.mkdirSync(shots, { recursive: true }); await page.screenshot({ path: path.join(shots, name + '-1440x940.png') }) }
      }
    }
    const want = games.filter((g) => g.reviewed).reduce((n, g) => n + g.said.length, 0)
    check(shown === want, `${shown} of ${want} tactics sentences on their cards, word for word`)
    for (const x of all) L.push('        ' + x)
    check(two === 0, `${two} of those cards with a second sentence or line`)

    const go2 = (await read()).go.slice(go1.length)
    check(go2.some((x) => /depth 16/.test(x.c)), `${go2.filter((x) => /depth 16/.test(x.c)).length} searches at the chain's depth after the review (so the check above can tell)`)

    // 3. clicks: a fresh page (nothing kept), a move that needs the searches opened, then other moves clicked while they run
    await page.reload(); await sleep(3000)
    const busy = [], idle = []
    for (const g of games.filter((x) => x.reviewed)) {
      await open(g)
      for (const [ply] of g.said) {
        await page.evaluate(JUMP, ply)
        for (const p of [ply - 4, ply - 6, ply - 2]) {
          if (p < 0) continue
          await sleep(120)
          const n0 = (await read()).go.length, ms = await page.evaluate(JUMP, p)
          await sleep(300)
          if (ms !== null) ((await read()).go.length > n0 ? busy : idle).push(ms)
        }
      }
    }
    await sleep(4000)
    for (let i = 0; i < 8; i++) { idle.push(await page.evaluate(JUMP, i % 2 ? 2 : 5)); await sleep(500) }
    const end = await read()
    L.push(`        clicks beside a review: ${stats(during.filter((x) => x !== null))}; while searches ran: ${stats(busy)}; with the engine idle: ${stats(idle.filter((x) => x !== null))}`)
    check(Math.max(0, ...busy, ...during) < 1000, 'no click waited a second for its card')

    for (const [what, go] of [['the review and the moves opened beside it', go1], ['the sentences, one by one', go2], ['after the reload', end.go]]) {
      const s = [...go].sort((a, b) => a.t0 - b.t0)
      const over = s.filter((x, i) => i && x.t0 < s[i - 1].t1 - 0.5).length
      check(over === 0, `${what}: ${s.length} searches, ${over} started before the one before it ended`)
    }
    const deep = go1.filter((x) => /depth 16/.test(x.c) && x.t0 > asked && x.t0 < ended).length
    check(asked && ended && deep === 0, `${deep} searches at the chain's depth between the review's request and its end (${((ended - asked) / 1000).toFixed(0)} s)`)
    check(errs.length === 0, `page errors: ${errs.length} ${errs.join(' | ')}`)
  } catch (e) {
    check(false, 'stopped: ' + String(e).slice(0, 400))
    L.push('        the page: ' + (await page.locator('body').innerText().catch(() => '')).replace(/\n+/g, ' / ').slice(0, 1500), '        page errors: ' + errs.join(' | '))
  }
  await Promise.race([ctx.close(), sleep(15000)])
}
for (const s of servers) s.kill()
fs.rmSync(site, { recursive: true, force: true })
L.push('', bad ? bad + ' FAILED' : 'all ok')
fs.writeFileSync(path.resolve(opt('--out')), L.join('\n') + '\n')
console.log(L[L.length - 1])
process.exit(bad ? 1 : 0)
