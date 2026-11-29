// node shoot-studio.cjs <outdir> <width> [light|dark] [full]
const {chromium} = require('playwright');
(async () => {
  const [out, width = '1440', theme = 'light', full] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({viewport: {width: +width, height: 900}});
  const errors = []; p.on('pageerror', e => errors.push(e.message)); p.on('console', m => m.type() === 'error' && errors.push(m.text()));
  p.on('response', r => r.status() >= 400 && errors.push(r.status() + ' ' + r.url()));
  await p.addInitScript(t => localStorage.setItem('avtoibrat.theme', t), theme);
  await p.goto(process.env.URL || 'http://127.0.0.1:8765/uz/', {waitUntil: 'networkidle'});
  await p.waitForTimeout(700);
  { const h = await p.evaluate(() => document.documentElement.scrollHeight); for (let y = 0; y < h; y += 500) { await p.evaluate(y => scrollTo(0, y), y); await p.waitForTimeout(90); } await p.waitForTimeout(1200); }
  const info = await p.evaluate(() => ({h: document.documentElement.scrollHeight, overflow: document.documentElement.scrollWidth > innerWidth,
    ids: [...document.querySelectorAll('main > section')].map(s => s.id || s.className.split(' ')[0])}));
  console.log(width, theme, 'height', info.h, 'h-overflow', info.overflow, info.ids.join(' → '));
  if (full) await p.screenshot({path: `${out}/full-${width}-${theme}.png`, fullPage: true});
  else for (const s of await p.$$('main > section, footer')) {
    const name = await s.evaluate(e => e.id || e.className.split(' ')[0]);
    if (process.env.ONLY && !process.env.ONLY.split(',').includes(name)) continue;
    await s.scrollIntoViewIfNeeded(); await p.waitForTimeout(name === 'location' ? 2500 : 900);
    await s.screenshot({path: `${out}/${width}-${theme}-${name}.png`});
  }
  console.log('errors', errors.filter(e => !/google|gstatic|ytimg|youtube/.test(e)).slice(0, 6));
  await b.close();
})();
