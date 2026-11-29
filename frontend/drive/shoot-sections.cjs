// Screenshot each homepage section: node shoot-sections.cjs <outdir> [width] [theme]
const {chromium} = require('playwright');
(async()=>{
  const [out, width='1440', theme='light'] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({viewport:{width:+width,height:900}, reducedMotion:'reduce'});
  const errors=[]; page.on('pageerror',e=>errors.push(e.message)); page.on('console',m=>m.type()==='error'&&errors.push(m.text()));
  await page.addInitScript(t=>localStorage.setItem('avtoibrat.theme',t), theme);
  await page.goto(process.env.URL||'http://127.0.0.1:8765/uz/',{waitUntil:'networkidle'});
  const ids = await page.$$eval('main > section, #main > section, body section[id]', s=>s.filter(x=>x.id).map(x=>x.id));
  console.log('order:', [...new Set(ids)].join(' → '));
  for (const id of process.env.ONLY ? process.env.ONLY.split(',') : [...new Set(ids)]) {
    const el = await page.$('#'+id); if(!el) continue;
    await el.scrollIntoViewIfNeeded(); await page.waitForTimeout(id==='location'?4000:400);
    await el.screenshot({path:`${out}/${width}-${theme}-${id}.png`}).catch(e=>console.log(id,e.message.slice(0,80)));
  }
  console.log('errors:', errors.slice(0,8));
  await browser.close();
})();
