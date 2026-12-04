// EFFECTS-2 D: a headless check of the ticks page (no window). Prints one JSON line per browser: the cards, the tally after ticking,
// the copied text's move lines read back, page errors, cards whose content overflows them.
//   node tools/effects2/ticks_check.cjs <playwright module folder> <the page's path> [a folder for one screenshot per browser]
const pw = require(process.argv[2]);
(async () => {
  for (const name of ['chromium', 'webkit']) {
    const b = await pw[name].launch({ headless: true });
    const p = await b.newPage({ viewport: { width: 900, height: 900 } });
    const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto('file://' + process.argv[3]);
    const cards = await p.locator('.card').count();
    const ids = await p.locator('.card').evaluateAll(cs => cs.map(c => [c.dataset.id, +c.dataset.n]));
    // card 1: tick its first effect and star it; card 2: "none"; card j (the first after them with two effects or more): tick every
    // effect, star the last; card j+1 untouched
    const j = ids.findIndex((c, i) => i >= 2 && c[1] >= 2);
    const c1 = p.locator('.card').nth(0), c2 = p.locator('.card').nth(1), c3 = p.locator('.card').nth(j);
    await c1.locator('.star[data-k="1"]').click();
    await c2.locator('.nonebox').check();
    for (let k = 1; k <= ids[j][1]; k++) await c3.locator('.tick[data-k="' + k + '"]').check();
    await c3.locator('.star[data-k="' + ids[j][1] + '"]').click();
    const tally = await p.locator('#tally').textContent();
    await p.locator('#copy').click();
    const out = await p.locator('#out').inputValue();
    const lines = out.split('\n');
    const keyAt = lines.indexOf('key');
    const want = [ids[0][0] + '\tinclude 1\tmain 1', ids[1][0] + '\tnone\tmain -',
                  ids[j][0] + '\tinclude ' + Array.from({ length: ids[j][1] }, (_, i) => i + 1).join(',') + '\tmain ' + ids[j][1],
                  ids[j + 1][0] + '\t-\tmain -'];
    const all = lines.slice(1, keyAt);
    const got = [all[0], all[1], all[j], all[j + 1]];
    if (process.argv[4]) await p.screenshot({ path: process.argv[4] + '/ticks-' + name + '.png' });
    const keyLines = lines.slice(keyAt + 1).filter(Boolean);
    const onScreen = await p.evaluate(() => /teaching|held back/i.test(document.body.innerText));
    const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
    console.log(JSON.stringify({ browser: name, cards, ticked: ids[j][0] + ' (' + ids[j][1] + ' effects)', tally, readBack: JSON.stringify(got) === JSON.stringify(want), got,
      moveLines: keyAt - 1, keyLines: keyLines.length, keyRoles: [...new Set(keyLines.map(l => l.split('\t')[1]))],
      roleOnScreen: onScreen, errs, overflowingCards: over }));
    await b.close();
  }
})();
