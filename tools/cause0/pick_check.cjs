// CAUSE-0 C: a headless check of his page (no window), from its file, at 390 x 844 in Chromium and WebKit: a reason and "none" pressed, a note typed,
// Copy pressed, the answers there after a reload and in the copied text, both lines stepped, the boards, sideways scroll, buttons under 44 px, page
// errors, and nothing of the key in the page. One JSON line a browser; exit 1 when anything fails.
//   node tools/cause0/pick_check.cjs <playwright module folder> <the page> [a folder for one screenshot a browser]
const pw = require(process.argv[2]);
const fs = require('fs');
(async () => {
  let bad = 0;
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const p = await (await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 })).newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    p.on('console', m => m.type() === 'error' && errs.push(m.text()));
    await p.goto('file://' + process.argv[3]);
    const n = await p.locator('.card').count();
    const card = k => p.locator('.card').nth(k);
    await card(0).locator('.why').nth(1).click();
    await card(0).locator('input').click();
    await p.keyboard.type('the knight had nowhere to go');
    await card(1).locator('.why').last().click();
    await p.locator('#copy').click();
    const copied = (await p.locator('#out').inputValue()).split('\n');
    await p.reload();
    const kept = await p.evaluate(() => [...document.querySelectorAll('.card')].slice(0, 3).map(c => [c.querySelector('.why[aria-pressed=true]')?.dataset.v ?? '', c.querySelector('input').value]));
    const tally = await p.locator('#count').textContent();
    const pos = [];
    for (const k of ['.first', '.next', '.last', '.prev']) { await card(2).locator(k).click(); pos.push(await card(2).locator('.step').textContent()); }
    const before = await card(2).locator('.moves').textContent();
    await card(2).locator('.tabs button').nth(1).click();
    const other = await card(2).locator('.moves').textContent();
    const dom = await p.evaluate(() => ({
      sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      over: [...document.querySelectorAll('.card, .why, .verdict')].filter(c => c.scrollWidth > c.clientWidth + 1).length,
      small: [...document.querySelectorAll('button')].filter(x => x.getBoundingClientRect().height < 43.5).length,
      boards: [...document.querySelectorAll('.board')].every(x => x.querySelectorAll('.sq').length === 64),
      reasons: [...document.querySelectorAll('.card')].map(c => c.querySelectorAll('.why').length - 1).join(),
    }));
    if (process.argv[4]) await p.screenshot({ path: process.argv[4] + '/pick-' + name + '.png', fullPage: false });
    const checks = {
      cards: n === 12, copied: copied.length === 13 && copied[1].endsWith(': B (the knight had nowhere to go)') && copied[2].endsWith(': none') && copied[3].endsWith(': —'),
      kept: JSON.stringify(kept) === JSON.stringify([['B', 'the knight had nowhere to go'], ['none', ''], ['', '']]), tally: tally === '2 of 12 answered',
      stepper: pos[0].startsWith('0 /') && pos[1].startsWith('1 /') && new Set(pos).size === 4 && before !== other, sideways: dom.sideways <= 0, over: dom.over === 0,
      small: dom.small === 0, boards: dom.boards, key: !/"(picked|closes|change|passed|game)"/.test(fs.readFileSync(process.argv[3], 'utf8')), errors: errs.length === 0,
    };
    if (Object.values(checks).some(v => !v)) bad = 1;
    console.log(JSON.stringify({ browser: name, checks, pos, dom, errs }));
    await b.close();
  }
  process.exit(bad);
})();
