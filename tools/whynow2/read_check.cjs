// WHY-NOW-2 F: a headless check of his read's page (tools/cost4/read_check.cjs, plus the card's marks) (no window). Prints one JSON line per browser: the
// cards, answers given on three cards, then the page reloaded: the answers restored, the tally, the copied text read back, page errors,
// cards that overflow, and the stepper: each card's boards drawn (64 squares), the arrow keys stepping, the named moves marked.
// The marks: on each card's first board, the step after his move draws the SVG overlay (its arrows and squares as the data gives them)
// and the legend; the steps before it draw none.
//   node tools/whynow2/read_check.cjs <playwright module folder> <the page's path> [a folder for one screenshot per browser]
const pw = require(process.argv[2]);
(async () => {
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const ctx = await b.newContext({ viewport: { width: 900, height: 900 } });
    const p = await ctx.newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto('file://' + process.argv[3]);
    const ids = await p.locator('.card').evaluateAll(cs => cs.map(c => c.dataset.id));
    const card = k => p.locator('.card').nth(k);
    await card(0).locator('input[data-q=t][value=ok]').check();
    await card(0).locator('input[data-q=b][value=yes]').check();
    await card(0).locator('.note').fill('first note\twith a tab');
    await card(1).locator('input[data-q=t][value=partly]').check();
    await card(1).locator('input[data-q=b][value=no]').check();
    await card(2).locator('input[data-q=t][value=wrong]').check();
    const before = await p.locator('#tally').textContent();
    await p.reload();
    const restored = await p.evaluate(() => [...document.querySelectorAll('.card')].slice(0, 4).map(c => {
      const t = c.querySelector('input[data-q=t]:checked'), w = c.querySelector('input[data-q=b]:checked');
      return [c.dataset.id, t ? t.value : '', w ? w.value : '', c.querySelector('.note').value];
    }));
    const after = await p.locator('#tally').textContent();
    // the stepper: every card's board has 64 squares; on card 1, the right arrow twice moves to the second move, End to the last
    const boards = await p.evaluate(() => [...document.querySelectorAll('.card')].map(c => c.querySelectorAll('.bd .sq').length));
    const bd = card(0).locator('.bd');
    await bd.click();
    const pos0 = await card(0).locator('.pos').textContent();
    await p.keyboard.press('ArrowRight');
    await p.keyboard.press('ArrowRight');
    const pos2 = await card(0).locator('.pos').textContent();
    await p.keyboard.press('End');
    const posE = await card(0).locator('.pos').textContent();
    await p.keyboard.press('Home');
    const posH = await card(0).locator('.pos').textContent();
    const tabs = await p.evaluate(() => [...document.querySelectorAll('.card')].map(c => c.querySelectorAll('.tabs button').length));
    const named = await p.evaluate(() => [...document.querySelectorAll('.card')].map(c => {
      let n = 0; c.querySelectorAll('.tabs button').forEach(t => { t.click(); n += c.querySelectorAll('.mvs button.nm').length; });
      c.querySelector('.tabs button') && c.querySelector('.tabs button').click(); return n; }));
    // the card's marks: each card's first tab, steps 0, 1 (no marks) and 2 (the board after his move: the overlay and the legend)
    const marks = await p.evaluate(() => [...document.querySelectorAll('.card')].map(c => {
      c.querySelector('.tabs button').click();
      const mv = c.querySelectorAll('.mvs button');
      const at = k => { if (k === 0) { c.querySelector('.nav button[data-k=s]').click(); } else { mv[k - 1].click(); }
        const s = c.querySelector('svg.mk'); return s ? { a: +s.dataset.arrows, s: +s.dataset.squares, ga: s.querySelectorAll('g').length,
          rs: s.querySelectorAll('rect').length, sh: [...s.querySelectorAll('g')].map(g => g.dataset.short).join(''), lg: [...c.querySelectorAll('.lgd > span')].map(e => e.textContent) } : null; };
      const r = [at(0), at(1), (c.querySelectorAll('.mvs button'), at(2))];
      c.querySelector('.nav button[data-k=s]').click();
      return r; }));
    const marksOk = marks.every(([m0, m1, m2]) => m0 === null && m1 === null && m2 && m2.a === m2.ga && m2.s === m2.rs && m2.a >= 1 && m2.lg.length >= 1);
    const legends = marks.map(m => (m[2] ? m[2].lg.join(', ') : '-'));
    const shortTips = marks.map(m => (m[2] ? m[2].sh : '-'));
    await p.locator('#copy').click();
    const out = await p.locator('#out').inputValue();
    const lines = out.split('\n');
    const keyAt = lines.indexOf('key');
    const want = [ids[0] + '\tok\tyes\tfirst note with a tab', ids[1] + '\tpartly\tno\t', ids[2] + '\twrong\t-\t', ids[3] + '\t-\t-\t'];
    const got = lines.slice(1, 5);
    if (process.argv[4]) await p.screenshot({ path: process.argv[4] + '/read-' + name + '.png' });
    const notInApp = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.querySelector('.nia')).length);
    const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
    console.log(JSON.stringify({ browser: name, cards: ids.length, tallyBefore: before, tallyAfterReload: after, restored,
      readBack: JSON.stringify(got) === JSON.stringify(want), got, lineCount: keyAt - 1, keyLines: lines.slice(keyAt + 1).filter(Boolean).length,
      boards64: boards.every(n => n === 64), tabs, namedMarked: named, marksOk, legends, shortTips, stepper: [pos0, pos2, posE, posH], errs, overflowingCards: over, notInApp }));
    await b.close();
  }
})();
