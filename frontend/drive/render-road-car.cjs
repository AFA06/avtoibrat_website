// node render-road-car.cjs <bundle.js> <outdir> <side ±1> : writes road-car-body.png, road-car-wheel.png and road-car.json
const {chromium} = require('playwright'); const fs = require('fs'); const path = require('path');
const [bundle, out, side = '1'] = process.argv.slice(2), stat = path.resolve(__dirname, '../../core/static/site/drive');
(async () => {
  const browser = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  const page = await browser.newPage();
  page.on('console', m => console.log('page:', m.text()));
  page.on('pageerror', e => console.log('error:', e.message));
  await page.route('http://still.local/**', r => {
    const name = new URL(r.request().url()).pathname.slice(1);
    if (name === '') return r.fulfill({contentType: 'text/html', body: '<!doctype html><body style="margin:0"><script type="module" src="/render.js"></script>'});
    if (name === 'render.js') return r.fulfill({contentType: 'text/javascript', body: fs.readFileSync(bundle)});
    if (name === 'student-logo.jpg') return r.fulfill({path: path.resolve(stat, '../../dashboard/student-logo.jpg')});
    return r.fulfill({body: fs.readFileSync(path.join(stat, name))});
  });
  await page.goto('http://still.local/'); await page.waitForFunction(() => window.renderRoadCar);
  const res = await page.evaluate(o => renderRoadCar(o), {side: Number(side), pxPerMetre: 220});
  const png = (d) => Buffer.from(d.split(',')[1], 'base64');
  fs.writeFileSync(path.join(out, 'road-car-body.png'), png(res.body));
  fs.writeFileSync(path.join(out, 'road-car-wheel.png'), png(res.wheel));
  delete res.body; delete res.wheel;
  fs.writeFileSync(path.join(out, 'road-car.json'), JSON.stringify(res, null, 1));
  console.log(JSON.stringify(res));
  await browser.close();
})();
