// BRIL-5 his read, checked before it is handed over (no window): headless Chromium and WebKit; page errors, every board and card inside its box,
// a choice in each section, a note, "Copy my answers", everything still there after a reload.
//   PLAYWRIGHT=<node_modules/playwright> node tools/bril5/read_check.cjs <page.html> <screenshot prefix>
const pw = require(process.env.PLAYWRIGHT);
const [page_, shot] = process.argv.slice(2);
(async () => {
  let fail = 0;
  for (const name of ['chromium', 'webkit']) {
    const browser = await pw[name].launch({ headless: true });
    for (const [w, h] of [[1440, 900], [800, 900], [390, 844]]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h } });
      const p = await ctx.newPage();
      const errors = [];
      p.on('pageerror', e => errors.push(e.message));
      p.on('console', m => { if (m.type() === 'error') errors.push('console ' + m.text()); });
      await p.goto('file://' + page_);
      const dom = await p.evaluate(() => {
        const bad = [];
        document.querySelectorAll('.card').forEach(c => {
          const cr = c.getBoundingClientRect(), b = c.querySelector('.board'), br = b.getBoundingClientRect();
          if (b.children.length !== 64 || !b.querySelector('.pw,.pb')) bad.push(c.id + ' board');
          if (br.left < cr.left - 0.5 || br.right > cr.right + 0.5) bad.push(c.id + ' board outside its card');
          if (c.scrollWidth > c.clientWidth) bad.push(c.id + ' overflow ' + (c.scrollWidth - c.clientWidth));
        });
        const de = document.documentElement;
        return { cards: document.querySelectorAll('.card').length, bad, overflowX: de.scrollWidth - de.clientWidth };
      });
      if (errors.length || dom.bad.length) { fail++; console.log('FAIL', name, w + 'x' + h, JSON.stringify({ ...dom, errors })); await ctx.close(); continue; }
      const picks = {};
      for (const s of ['D', 'M', 'X']) {
        const c = p.locator('.card[data-n^="' + s + '"]').first();
        if (!(await c.count())) { picks[s] = 'no cards'; continue; }
        const id = await c.getAttribute('data-n');
        await c.locator('.last').click();
        const v = s === 'D' ? 'yes' : 'brilliant';
        await c.locator('.verdict button[data-v="' + v + '"]').click();
        await c.locator('input').fill('note ' + s);
        picks[s] = [id, v];
      }
      const d2 = p.locator('.card[data-n="D2"]');
      if (await d2.count()) await d2.locator('.verdict button[data-v="no"]').click();
      const copy = async () => { await p.locator('#copy').click(); await p.waitForFunction(() => document.getElementById('copied').textContent); return p.locator('#out').inputValue(); };
      const before = await copy();
      await p.reload();
      const kept = {};
      for (const s of Object.keys(picks)) if (Array.isArray(picks[s])) {
        const c = p.locator('.card[data-n="' + picks[s][0] + '"]');
        kept[s] = (await c.locator('.verdict button[data-v="' + picks[s][1] + '"]').getAttribute('aria-pressed')) === 'true' && (await c.locator('input').inputValue()) === 'note ' + s;
      }
      const same = (await copy()) === before;
      const ok = !errors.length && !dom.bad.length && dom.overflowX <= 0 && same && Object.values(kept).every(Boolean);
      fail += ok ? 0 : 1;
      console.log(ok ? 'PASS' : 'FAIL', name, w + 'x' + h, JSON.stringify({ ...dom, errors, kept, copySameAfterReload: same, copiedLines: before.split('\n').length }));
      if (name === 'chromium') await p.evaluate(() => { localStorage.clear(); scrollTo(0, 0); });
      if (name === 'chromium') { await p.reload(); await p.screenshot({ path: shot + '-' + w + '.png' }); }
      await ctx.close();
    }
    await browser.close();
  }
  process.exit(fail ? 1 : 0);
})();
