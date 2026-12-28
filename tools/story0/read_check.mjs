#!/usr/bin/env node
// STORY-0 F: his read opened as he will, at 390 px in Chromium and WebKit: no page error, no request outside, no sideways scroll, no text cut, every board steps, answers kept over a reload, the copy.
// Usage: node tools/story0/read_check.mjs <a folder with node_modules/playwright> <page.html>
import { createServer } from 'node:http'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [, , store, page_] = process.argv
const { chromium, webkit } = await import(pathToFileURL(join(store, 'node_modules', 'playwright', 'index.mjs')).href)
const body = readFileSync(page_)
let bad = 0
for (const [name, kind] of [['chromium', chromium], ['webkit', webkit]]) {
  const server = createServer((q, r) => { if (q.url !== '/') { r.writeHead(q.url === '/favicon.ico' ? 204 : 404); r.end(); return } r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(body) })
  await new Promise((ok) => server.listen(0, '127.0.0.1', ok))
  const url = `http://127.0.0.1:${server.address().port}/`
  const browser = await kind.launch()
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true })
  const page = await ctx.newPage()
  const errors = [], outside = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  page.on('request', (q) => { if (!q.url().startsWith(url)) outside.push(q.url()) })
  await page.goto(url)
  const cards = await page.locator('.card').count()
  const rows = await page.evaluate(() => [...document.querySelectorAll('.card')].map((c) => {
    const q = (s) => c.querySelector(s)
    const wide = [...c.querySelectorAll('*')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).length
    const g = q('.graph').getBoundingClientRect()
    const cut = [...c.querySelectorAll('.say,.mv,.meta,.cap,button')].filter((e) => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').length
    const tabs = [...c.querySelectorAll('.tabs button')].map((b) => { b.click(); const at = q('.step').textContent, cur = q('.moves .cur')?.textContent; q('.next').click(); const next = q('.step').textContent; q('.prev').click(); return { tab: b.textContent, at, cur, stepped: at !== next || at.split(' / ')[0] === at.split(' / ')[1], squares: q('.board').children.length, men: q('.board').querySelectorAll('.pw,.pb').length } })
    return { n: c.dataset.n, wide, cut, graph: Math.round(g.width) + 'x' + Math.round(g.height), marks: c.querySelectorAll('.graph circle').length, tabs }
  }))
  await page.locator('#c1 .verdict button').nth(1).click()
  await page.locator('#c1 .verdict input').fill('a note to keep')
  await page.locator('.card').last().locator('.verdict button').nth(2).click()
  await page.reload()
  const kept = await page.evaluate(() => ({ first: document.querySelector('#c1 .verdict button[aria-pressed=true]')?.textContent, note: document.querySelector('#c1 input').value, last: [...document.querySelectorAll('.card')].at(-1).querySelector('.verdict button[aria-pressed=true]')?.textContent }))
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
  await page.locator('#copy').click()
  const copy = await page.locator('#out').inputValue()
  const named = rows.every((r) => r.tabs.every((t) => t.tab === 'The end' || t.cur?.replace(/^\d+\.+/, '') === t.tab.replace(/^\d+\.+/, '')))
  const ok = !errors.length && !outside.length && sideways <= 0 && cards === 10 && kept.first === 'Partly' && kept.note === 'a note to keep' && kept.last === 'Not what decided it' && named &&
    copy.includes('a note to keep') && rows.every((r) => !r.wide && !r.cut && r.tabs.every((t) => t.stepped && t.squares === 64))
  if (!ok) bad++
  console.log(`${name} at 390 px: ${ok ? 'OK' : 'FAILED'}; ${cards} cards; kept after a reload ${JSON.stringify(kept)}; each tab opens at its move ${named}; sideways ${sideways}; page errors ${JSON.stringify(errors)}; outside requests ${outside.length}; the copy has ${copy.split('\n').length} lines`)
  for (const r of rows) console.log(`  ${r.n}: wide ${r.wide}, cut ${r.cut}, graph ${r.graph}, ${r.marks} marked; ${r.tabs.map((t) => `${t.tab} ${t.at} (${t.men} men)`).join('; ')}`)
  await browser.close()
  server.close()
}
process.exit(bad ? 1 : 0)
