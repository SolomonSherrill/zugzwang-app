// CONCEPTS-0 D: a headless check of his read's page (after tools/cost4/read_check.cjs; no window). One JSON line per browser: a choice clicked in each
// column, a note typed, Copy pressed, the page reloaded: everything still there; the copied text read back; page errors; overflow; the stepper; the framed squares.
//   node tools/concepts0/read_check.cjs <playwright module folder> <the page's path>
const pw = require(process.argv[2]);
(async () => {
  let bad = 0;
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const p = await (await b.newContext({ viewport: { width: 900, height: 900 } })).newPage();
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto('file://' + process.argv[3]);
    const card = k => p.locator('.card').nth(k);
    const n = await p.locator('.card').count();
    const t = ['yes', 'partly', 'no'], w = ['yes', 'no', 'yes'];
    for (let k = 0; k < 3; k++) {
      await card(k).locator('input[data-q=t][value=' + t[k] + ']').check();
      await card(k).locator('input[data-q=b][value=' + w[k] + ']').check();
    }
    await card(0).locator('.note').fill('first note\twith a tab');
    const copy = async () => { await p.locator('#copy').click(); return (await p.locator('#out').inputValue()).split('\n').slice(1, 5); };
    const first = await copy();
    await p.reload();
    const restored = await p.evaluate(() => [...document.querySelectorAll('.card')].slice(0, 4).map(c => ['t', 'b'].map(q => (c.querySelector('input[data-q=' + q + ']:checked') || {}).value || '').concat(c.querySelector('.note').value)));
    const again = await copy();
    const want = ['1\tyes\tyes\tfirst note with a tab', '2\tpartly\tno\t', '3\tno\tyes\t', '4\t-\t-\t'];
    const boards = await p.evaluate(() => [...document.querySelectorAll('.card')].every(c => c.querySelectorAll('.bd .sq').length === 64 && c.querySelectorAll('.tabs button').length === 2));
    await card(0).locator('.bd').click();
    const pos = [];
    for (const k of ['Home', 'ArrowRight', 'ArrowRight', 'ArrowLeft', 'End']) { await p.keyboard.press(k); pos.push(await card(0).locator('.pos').textContent()); }
    const framed = await p.evaluate(() => [...document.querySelectorAll('.card')].map(c => { let m = 0; for (const t of c.querySelectorAll('.tabs button')) { t.click(); c.querySelector('.nav button[data-k=e]').click(); m += c.querySelectorAll('.con').length; } return m; }));
    const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
    const ok = n === 20 && JSON.stringify(first) === JSON.stringify(want) && JSON.stringify(again) === JSON.stringify(want) && boards && !errs.length && !over &&
      restored[0].join() === 'yes,yes,first note\twith a tab' && restored[1].join() === 'partly,no,' && restored[2].join() === 'no,yes,';
    bad += !ok;
    console.log(JSON.stringify({ browser: name, ok, cards: n, copied: first, afterReload: again, restored, boards, stepper: pos, framedSquaresAtTheEnds: framed, errs, overflowing: over }));
    await b.close();
  }
  process.exit(bad ? 1 : 0);
})();
