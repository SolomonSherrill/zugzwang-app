// SHIP-2 G: his read page at 390 in Chromium and WebKit, headless: an answer and a note kept after a reload, Copy, no page errors, no sideways scroll,
// the marks drawn and the boards stepping. node harness/ship2Read.ts <page.html>
import { createServer } from 'node:http'
import { readFileSync } from 'node:fs'
import { chromium, webkit } from 'playwright'

const page = readFileSync(process.argv[2])
let bad = 0
for (const [name, kind, port] of [['chromium', chromium, 5351], ['webkit', webkit, 5352]] as const) {
  const server = createServer((_q, s) => { s.setHeader('content-type', 'text/html; charset=utf-8'); s.end(page) }).listen(port, '127.0.0.1')
  const b = await kind.launch()
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, deviceScaleFactor: 2 })
  const errors: string[] = [], outside: string[] = []
  await ctx.route((u) => u.hostname !== '127.0.0.1', (r) => { outside.push(r.request().url()); return r.abort() })
  const p = await ctx.newPage()
  p.on('pageerror', (e) => errors.push(String(e)))
  p.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) errors.push(m.text()) })
  const at = `http://127.0.0.1:${port}/`
  await p.goto(at)
  const cards = await p.locator('section.card').count()
  const shape = await p.evaluate(() => [...document.querySelectorAll('section.card')].map((c) => ({
    n: (c as HTMLElement).dataset.n, squares: c.querySelectorAll('.board > div').length, arrows: c.querySelectorAll('.board svg path').length / 2,
    marks: c.querySelectorAll('.board svg rect').length, wide: c.scrollWidth > c.clientWidth + 1, text: [...c.querySelectorAll('.say')].map((s) => s.textContent).join(' || '),
    small: [...c.querySelectorAll('.verdict button')].filter((x) => x.getBoundingClientRect().height < 32).length })))
  const c = p.locator('section.card').first()
  await c.locator('button[data-v="show it"]').click()
  await c.locator('input').fill('a note to keep')
  await c.locator('input').blur()
  const last = p.locator('section.card').last()
  await last.locator('button[data-v="wrong"]').click()
  const before = await c.locator('.step').textContent()
  await c.locator('.next').click()
  const stepped = (await c.locator('.step').textContent()) !== before
  await p.reload()
  const kept = await p.evaluate(() => {
    const s = [...document.querySelectorAll('section.card')], on = (x: Element) => x.querySelector('.verdict button.on, .verdict button[aria-pressed="true"], .verdict button[class]:not([class=""])')?.getAttribute('data-v')
    return { first: on(s[0]), note: (s[0].querySelector('input') as HTMLInputElement).value, last: on(s[s.length - 1]) }
  })
  await p.locator('#copy').click()
  const out = await p.locator('#out').inputValue()
  const side = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
  const ok = kept.first === 'show it' && kept.note === 'a note to keep' && kept.last === 'wrong' && /a note to keep/.test(out) && stepped && side <= 0 && !errors.length && !shape.some((x) => x.wide || x.small || x.squares < 64)
  bad += ok ? 0 : 1
  console.log(`${name}: ${ok ? 'OK' : 'FAIL'}; ${cards} cards; kept after a reload ${JSON.stringify(kept)}; stepped ${stepped}; sideways ${side}; page errors ${JSON.stringify(errors)}; outside requests ${outside.length}`)
  if (name === 'chromium') console.log(shape.map((x) => `  ${x.n}: ${x.arrows} arrows, ${x.marks} squares; ${x.squares} on the board; wide ${x.wide}; small ${x.small}`).join('\n') + '\nCopy gives:\n' + out)
  await b.close(); server.close()
}
process.exitCode = bad ? 1 : 0
