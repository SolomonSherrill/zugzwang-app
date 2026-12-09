// POINTS-0 E: pixels changed between two PNG shots of the same size, and the changed region's box, in a headless browser's canvas
// (no window). node tools/points0/pixel_diff.cjs <playwright module folder> <a.png> <b.png>
const pw = require(process.argv[2]);
const fs = require('fs');
(async () => {
  const b = await pw.chromium.launch({ headless: true });
  const p = await b.newPage();
  const a64 = fs.readFileSync(process.argv[3]).toString('base64'), b64 = fs.readFileSync(process.argv[4]).toString('base64');
  const r = await p.evaluate(async ([x, y]) => {
    const load = s => new Promise(res => { const i = new Image(); i.onload = () => res(i); i.src = 'data:image/png;base64,' + s; });
    const [ia, ib] = await Promise.all([load(x), load(y)]);
    if (ia.width !== ib.width || ia.height !== ib.height) return { sizeA: [ia.width, ia.height], sizeB: [ib.width, ib.height] };
    const px = im => { const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const g = c.getContext('2d');
      g.drawImage(im, 0, 0); return g.getImageData(0, 0, im.width, im.height).data; };
    const da = px(ia), db = px(ib);
    let n = 0, x0 = 1e9, y0 = 1e9, x1 = -1, y1 = -1;
    for (let i = 0; i < da.length; i += 4) {
      if (da[i] !== db[i] || da[i + 1] !== db[i + 1] || da[i + 2] !== db[i + 2] || da[i + 3] !== db[i + 3]) {
        n++; const k = i / 4, xx = k % ia.width, yy = Math.floor(k / ia.width);
        x0 = Math.min(x0, xx); y0 = Math.min(y0, yy); x1 = Math.max(x1, xx); y1 = Math.max(y1, yy);
      }
    }
    return { size: [ia.width, ia.height], changed: n, box: n ? [x0, y0, x1, y1] : null };
  }, [a64, b64]);
  console.log(JSON.stringify(r));
  await b.close();
})();
