// SKILLS-0 F: a headless check of his skills page (no window): one screenshot per browser at 1440x960, and the DOM checks: boxes outside
// the page body or the viewport, elements whose text overflows where nothing should scroll, the rows' left edges, page errors.
//   node tools/skills0/page_check.cjs <playwright module folder> <the page's path> <a folder for the screenshots>
const pw = require(process.argv[2]);
(async () => {
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const p = await (await b.newContext({ viewport: { width: 1440, height: 960 } })).newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto('file://' + process.argv[3]);
    await p.evaluate(() => document.fonts.ready);   // the page loads Geist from the web, as the mockup does: measure after it
    const r = await p.evaluate(() => {
      const body = document.getElementById('body').getBoundingClientRect();
      const all = [...document.querySelectorAll('#body *')];
      const outside = all.filter(e => { const q = e.getBoundingClientRect(); return q.width && (q.right > body.right + 0.5 || q.bottom > body.bottom + 0.5 || q.left < body.left - 0.5); })
        .map(e => e.tagName + ':' + (e.textContent || '').slice(0, 30));
      const over = all.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow !== 'ellipsis' && e.clientWidth)
        .map(e => e.tagName + ':' + (e.textContent || '').slice(0, 30));
      const ellipsed = all.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow === 'ellipsis').map(e => (e.textContent || '').slice(0, 60));
      const lefts = [...document.querySelectorAll('.skill')].map(e => Math.round(e.getBoundingClientRect().left));
      const subs = [...document.querySelectorAll('.sub')].map(e => Math.round(e.getBoundingClientRect().left));
      const bars = [...document.querySelectorAll('.rbar')].map(e => Math.round(e.getBoundingClientRect().left));
      const sections = [...document.querySelectorAll('#body section')].map(e => { const q = e.getBoundingClientRect(); return [Math.round(q.left), Math.round(q.top), Math.round(q.right), Math.round(q.bottom)]; });
      return { sections, skills: lefts.length, subs: subs.length, skillLefts: [...new Set(lefts)], subLefts: [...new Set(subs)], barLefts: [...new Set(bars)],
        outside, overflowing: over, ellipsed, bodyBottom: Math.round(body.bottom),
        lastBottom: Math.round(Math.max(...all.map(e => e.getBoundingClientRect().bottom))) };
    });
    await p.screenshot({ path: process.argv[4] + '/page-' + name + '.png' });
    console.log(JSON.stringify({ browser: name, ...r, errs }));
    await b.close();
  }
})();
