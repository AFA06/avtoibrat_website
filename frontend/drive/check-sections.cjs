// Interaction check for the homepage sections: node check-sections.cjs <outdir>
const {chromium} = require('playwright');
(async()=>{
  const out = process.argv[2];
  const browser = await chromium.launch();
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[]; page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8765/uz/',{waitUntil:'networkidle'});
  // map
  await page.locator('#location').scrollIntoViewIfNeeded(); await page.waitForTimeout(3500);
  const frame = page.frames().find(f=>f.url().includes('maps.google'));
  console.log('map frame:', frame ? frame.url().slice(0,90) : 'none');
  await page.locator('.lx-map').screenshot({path:out+'/map.png'});
  // team filter
  await page.locator('#team').scrollIntoViewIfNeeded();
  await page.click('.lx-filter [data-filter=instructor]');
  console.log('visible after instructor filter:', await page.locator('.lx-person:visible').count(), 'of', await page.locator('.lx-person').count());
  await page.click('.lx-filter [data-filter=all]');
  // video
  await page.locator('#videos').scrollIntoViewIfNeeded(); await page.waitForTimeout(800);
  await page.click('.lx-playlist li:nth-child(2) button');
  console.log('player iframe:', await page.locator('.lx-player iframe').getAttribute('src'), '| title:', await page.locator('.lx-player__title').textContent());
  // counters finished
  await page.locator('#about').scrollIntoViewIfNeeded(); await page.waitForTimeout(2200);
  console.log('counters:', await page.locator('.lx-stats [data-count]').allTextContents());
  // drive finish button
  await page.evaluate(()=>scrollTo(0,0)); await page.waitForTimeout(500);
  const st = await page.evaluate(()=>{const t=ScrollTrigger.getById('drive');return t?[t.start,t.end]:null});
  if (st){ await page.evaluate(y=>scrollTo(0,y), st[1]-5); await page.waitForTimeout(1200);
    console.log('finish label:', (await page.locator('.drive-next').textContent()).trim());
    await page.click('.drive-next'); await page.waitForTimeout(1500);
    console.log('about top after finish:', await page.evaluate(()=>Math.round(document.getElementById('about').getBoundingClientRect().top)));
  } else console.log('no drive trigger');
  console.log('errors:', errors);
  await browser.close();
})();
