// EFFECTS-1 E: a headless check of the read page (Chromium, no window). Prints one JSON line: the cards, the tally after marking
// two cards, the Copy output's line count and its first lines, page errors, and cards whose content overflows them.
//   node tools/effects1/read_check.cjs <playwright module folder> <the page's path>
const { chromium } = require(process.argv[2]);
(async () => {
  const b = await chromium.launch({ headless: true });
  const p = await b.newPage({ viewport: { width: 900, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(String(e)));
  await p.goto('file://' + process.argv[3]);
  const cards = await p.locator('.card').count();
  await p.locator('.card[data-n="1"] [data-v="ok"]').click();
  await p.locator('.card[data-n="1"] [data-v="yes"]').click();
  await p.locator('.card[data-n="2"] [data-v="wrong"]').click();
  await p.locator('.card[data-n="2"] input').fill('a note');
  const tally = await p.locator('#tally').textContent();
  await p.locator('#copy').click();
  const out = await p.locator('#out').inputValue();
  const over = await p.evaluate(() => [...document.querySelectorAll('.card')].filter(c => c.scrollWidth > c.clientWidth + 1).length);
  console.log(JSON.stringify({ cards, tally, lines: out.split('\n').length, first: out.split('\n').slice(0, 3), errs, overflowingCards: over }));
  await b.close();
})();
