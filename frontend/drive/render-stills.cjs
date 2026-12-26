// node render-stills.cjs <bundle.js> <outdir> : writes gentra-*.png stills
const {chromium} = require('playwright'); const fs = require('fs'); const path = require('path');
const [bundle, out] = process.argv.slice(2), stat = path.resolve(__dirname, '../../core/static/site/drive');
const views = {
  hero:  {width: 2400, height: 1500, azimuth: 40, elevation: 4.5, distance: 7.6, fov: 30, targetY: .68, decal: true},
  rear:  {width: 2400, height: 1500, azimuth: 140, elevation: 6, distance: 7.8, fov: 30, targetY: .68, decal: true},
  side:  {width: 2000, height: 1000, azimuth: 90, elevation: 4, distance: 9.5, fov: 28, targetY: .7, decal: true},
};
(async () => {
  const browser = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const page = await browser.newPage();
  page.on('console', m => console.log('page:', m.text()));
  await page.route('http://still.local/**', r => {
    const name = new URL(r.request().url()).pathname.slice(1);
    if (name === '' ) return r.fulfill({contentType: 'text/html', body: '<!doctype html><body style="margin:0"><script type="module" src="/render.js"></script>'});
    if (name === 'official-logo.png') return r.fulfill({path:path.resolve(stat,'../../brand/logo-white.png')});
    if (name === 'render.js') return r.fulfill({contentType: 'text/javascript', body: fs.readFileSync(bundle)});
    return r.fulfill({body: fs.readFileSync(path.join(stat, name))});
  });
  await page.goto('http://still.local/'); await page.waitForFunction(() => window.renderStill);
  for (const [name, view] of Object.entries(views)) {
    const t = Date.now(); const res = await page.evaluate(v => renderStill(v), view);
    fs.writeFileSync(path.join(out, `gentra-${name}.png`), Buffer.from(res.data.split(',')[1], 'base64'));
    console.log(name, res.size, (Date.now() - t) + 'ms');
    await page.evaluate(() => document.body.querySelectorAll('canvas').forEach(c => c.remove()));
  }
  await browser.close();
})();
