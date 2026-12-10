// SKILLS-0 G: a headless check of his read (from tools/points0/read_check.cjs; the top card is the skills page in an iframe, no data-id)
// (no window). Prints one JSON line per browser.
// cards, answers given on three cards, then the page reloaded: the answers restored, the tally, the copied text read back, page errors,
// cards that overflow, and the stepper: each card's boards drawn (64 squares), the arrow keys stepping, the named moves marked.
//   node tools/points0/read_check.cjs <playwright module folder> <the page's path> [a folder for one screenshot per browser]
const pw = require(process.argv[2]);
(async () => {
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const ctx = await b.newContext({ viewport: { width: 900, height: 900 } });
    const p = await ctx.newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto('file://' + process.argv[3]);
    const ids = await p.locator('.card[data-id]').evaluateAll(cs => cs.map(c => c.dataset.id));
    const card = k => p.locator('.card[data-id]').nth(k);
    const unit = k => p.locator('.ans').nth(k);
    const aids = await p.locator('.ans').evaluateAll(us => us.map(u => u.dataset.aid));
    await unit(0).locator('input[data-q=t][value=yes]').check();
    await unit(0).locator('input[data-q=b][value=yes]').check();
    await unit(0).locator('.note').fill('first note\twith a tab');
    await unit(1).locator('input[data-q=t][value=partly]').check();
    await unit(1).locator('input[data-q=b][value=no]').check();
    await unit(2).locator('input[data-q=t][value=no]').check();
    const before = await p.locator('#tally').textContent();
    await p.reload();
    const restored = await p.evaluate(() => [...document.querySelectorAll('.ans')].slice(0, 4).map(c => {
      const t = c.querySelector('input[data-q=t]:checked'), w = c.querySelector('input[data-q=b]:checked');
      return [c.dataset.aid, t ? t.value : '', w ? w.value : '', c.querySelector('.note').value];
    }));
    const after = await p.locator('#tally').textContent();
    // the stepper: every card's board has 64 squares; on card 1, the right arrow twice moves to the second move, End to the last
    const boards = await p.evaluate(() => [...document.querySelectorAll('.card[data-id]')].map(c => c.querySelectorAll('.bd .sq').length));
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
    const tabs = await p.evaluate(() => [...document.querySelectorAll('.card[data-id]')].map(c => c.querySelectorAll('.tabs button').length));
    const named = await p.evaluate(() => [...document.querySelectorAll('.card[data-id]')].map(c => {
      let n = 0; c.querySelectorAll('.tabs button').forEach(t => { t.click(); n += c.querySelectorAll('.mvs button.nm').length; });
      c.querySelector('.tabs button') && c.querySelector('.tabs button').click(); return n; }));
    await p.locator('#copy').click();
    const out = await p.locator('#out').inputValue();
    const lines = out.split('\n');
    const keyAt = lines.indexOf('key');
    const want = [aids[0] + '\tyes\tyes\tfirst note with a tab', aids[1] + '\tpartly\tno\t', aids[2] + '\tno\t-\t', aids[3] + '\t-\t-\t'];
    const got = lines.slice(1, 5);
    if (process.argv[4]) await p.screenshot({ path: process.argv[4] + '/read-' + name + '.png' });
    const svg = await p.evaluate(() => { const f = document.querySelector('.chartc iframe'); const d = f && f.contentDocument; return d ? { skills: d.querySelectorAll('.skill').length, subs: d.querySelectorAll('.sub').length } : null; });
    const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
    console.log(JSON.stringify({ browser: name, cards: ids.length, answerSets: aids.length, tallyBefore: before, tallyAfterReload: after, restored,
      readBack: JSON.stringify(got) === JSON.stringify(want), got, lineCount: keyAt - 1, keyLines: lines.slice(keyAt + 1).filter(Boolean).length,
      boards64: boards.every(n => n === 64), tabs, namedMarked: named, stepper: [pos0, pos2, posE, posH], errs, overflowingCards: over, chart: svg }));
    await b.close();
  }
})();
