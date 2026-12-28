// EXPLAIN-MAP C: a headless check of his read's page (no window), from its file, in Chromium and WebKit: a yes and a no clicked, a note typed,
// Copy pressed, the answers there after a reload and in the copied text, the stepper, the boards, no page errors. One JSON line a browser;
// exit 1 when anything fails.
//   node tools/xmap/read_check.cjs <playwright module folder> <the page> [a folder for one screenshot a browser]
const pw = require(process.argv[2]);
(async () => {
  let bad = 0;
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const p = await (await b.newContext({ viewport: { width: 900, height: 900 } })).newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    p.on('console', m => m.type() === 'error' && errs.push(m.text()));
    await p.goto('file://' + process.argv[3]);
    const n = await p.locator('.card[data-id]').count();
    const card = k => p.locator('.card[data-id]').nth(k);
    await card(0).locator('input[value=yes]').click();
    await card(0).locator('.note').click();
    await p.keyboard.type('that my rook was loose');
    await card(1).locator('input[value=no]').click();
    await p.locator('#copy').click();
    const copied = (await p.locator('#out').inputValue()).split('\n');
    await p.reload();
    const kept = await p.evaluate(() => [...document.querySelectorAll('.card[data-id]')].slice(0, 3).map(c =>
      [c.querySelector('input:checked')?.value ?? '', c.querySelector('.note').value]));
    const tally = await p.locator('#tally').textContent();
    const boards = await p.evaluate(() => [...document.querySelectorAll('.card[data-id]')].map(c => [...c.querySelectorAll('.bd')].map(x => x.querySelectorAll('.sq').length).join()));
    const pos = [];
    await card(0).locator('.live .bd').click();
    for (const k of ['Home', 'ArrowRight', 'End']) { await p.keyboard.press(k); pos.push(await card(0).locator('.pos').textContent()); }
    await card(0).locator('.tabs button').nth(1).click();
    pos.push(await card(0).locator('.sub').textContent());
    const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
    if (process.argv[4]) await p.screenshot({ path: process.argv[4] + '/read-' + name + '.png' });
    const checks = {
      twenty: n === 20, copied: copied[1] === '1\tyes\tthat my rook was loose' && copied[2] === '2\tno\t' && copied[3] === '3\t-\t' && copied.length === 42,
      kept: JSON.stringify(kept) === JSON.stringify([['yes', 'that my rook was loose'], ['no', ''], ['', '']]), tally: tally === '2 of 20 answered',
      boards: boards.every(x => x === '64,64,64'), stepper: pos[0].startsWith('start') && pos[1].includes('(1 of') && new Set(pos).size === 4, overflow: over === 0, errors: errs.length === 0,
    };
    if (Object.values(checks).some(v => !v)) bad = 1;
    console.log(JSON.stringify({ browser: name, checks, copied: copied.slice(0, 4), kept, pos, errs }));
    await b.close();
  }
  process.exit(bad);
})();
