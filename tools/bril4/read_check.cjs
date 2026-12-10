// BRIL-4B D: headless checks of the read page (no window on the owner's screen): script errors, the cards, the boards'
// boxes (inside their card, no horizontal overflow), stepping, verdicts and notes kept across a reload, "Copy my answers".
//   PLAYWRIGHT=<path to node_modules/playwright> node tools/bril4/read_check.cjs <page.html> <screenshot prefix>
const { chromium } = require(process.env.PLAYWRIGHT);
const [page_, shot] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch({ headless: true });
  const out = { errors: [] };
  for (const [w, h] of [[1440, 900], [1280, 720], [800, 900]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    p.on('pageerror', e => out.errors.push(`${w}: ${e.message}`));
    p.on('console', m => { if (m.type() === 'error') out.errors.push(`${w}: console ${m.text()}`); });
    await p.goto('file://' + page_);
    const dom = await p.evaluate(() => {
      const cards = [...document.querySelectorAll('.card')];
      const bad = [];
      cards.forEach(c => {
        const cr = c.getBoundingClientRect();
        const b = c.querySelector('.board'); const br = b.getBoundingClientRect();
        if (b.children.length !== 64) bad.push(`card ${c.dataset.n}: ${b.children.length} squares`);
        if (br.left < cr.left - 0.5 || br.right > cr.right + 0.5) bad.push(`card ${c.dataset.n}: board outside its card by ${Math.max(cr.left - br.left, br.right - cr.right).toFixed(1)} px`);
        if (c.scrollWidth > c.clientWidth) bad.push(`card ${c.dataset.n}: overflow ${c.scrollWidth - c.clientWidth} px`);
        const pieces = b.querySelectorAll('.pw,.pb').length; if (!pieces) bad.push(`card ${c.dataset.n}: no pieces`);
      });
      const de = document.documentElement;
      return { cards: cards.length, bad, docOverflowX: de.scrollWidth - de.clientWidth,
               s1: document.getElementById('s1').textContent, s2: document.getElementById('s2').textContent,
               count: document.getElementById('count').textContent };
    });
    out[`${w}x${h}`] = dom;
    if (w === 1440) {
      await p.screenshot({ path: `${shot}-top-1440.png` });
      // stepping on the named case: to the end of the played line
      const c0 = p.locator('#c0');
      await c0.locator('.last').click();
      out.step0 = await c0.locator('.step').textContent();
      out.f7 = await c0.locator('.board .sq[title=f7]').textContent();
      out.cur0 = await c0.locator('.moves span.cur').textContent();
      await c0.locator('.tabs button').nth(1).click();
      out.tab1 = await c0.locator('.tabs button[aria-pressed=true] .lsc').textContent();
      out.step0b = await c0.locator('.step').textContent();
      // a verdict and a note, then a reload
      const c1 = p.locator('.card').nth(1);
      const n1 = await c1.getAttribute('data-n');
      await c1.locator('button[data-v=brilliant]').click();
      await c1.locator('input').fill('test note');
      await p.locator('.card').nth(0).locator('button[data-v=not]').click();
      out.afterClick = { count: await p.locator('#count').textContent(), s1: await p.locator('#s1').textContent(), s2: await p.locator('#s2').textContent() };
      await p.reload();
      const c1b = p.locator(`.card[data-n="${n1}"]`);
      out.kept = { pressed: await c1b.locator('button[data-v=brilliant]').getAttribute('aria-pressed'), note: await c1b.locator('input').inputValue(),
                   named: await p.locator('#c0 button[data-v=not]').getAttribute('aria-pressed'), count: await p.locator('#count').textContent() };
      await p.locator('#copy').click();
      const t = await p.locator('#out').inputValue();
      out.copied = { lines: t.split('\n').length, head: t.split('\n').slice(0, 3) };
      await p.evaluate(() => localStorage.clear());
    }
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out, null, 1));
})();
