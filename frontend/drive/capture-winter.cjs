const {chromium}=require('playwright');
const fs=require('fs');
const path=require('node:path'),assert=require('node:assert/strict');
const out=path.resolve(__dirname,'../../design-review/public-winter-edition-2027');
const base=process.env.PREVIEW_URL || 'http://127.0.0.1:8027';
assert(['localhost','127.0.0.1'].includes(new URL(base).hostname),'Capture may only target localhost');
const label=process.env.WINTER_MODE==='off'?'before':'after';
(async()=>{fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
 const results=[];
 for(const [width,height] of [[1920,1080],[1440,900],[768,1024],[390,844]]){
 const page=await browser.newPage({viewport:{width,height}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(mode=>localStorage.setItem('avtoibrat.publicWinter',mode),label==='before'?'off':'on');await page.goto(base+'/uz/');await page.waitForFunction(()=>document.querySelector('.pass')?.driveFrame?.(),null,{timeout:60000});await page.waitForTimeout(1200);
 await page.screenshot({path:`${out}/${label}-${width}x${height}.png`});
 const states=[];for(const p of [0,.1,.25,.4,.6,.8,1]){await page.evaluate(p=>{const t=ScrollTrigger.getById('drive');scrollTo({top:t.start+p*(t.end-t.start),behavior:'instant'})},p);await page.waitForFunction(p=>{const f=document.querySelector('.pass').driveFrame(),t=ScrollTrigger.getById('drive');return Math.abs(f.progress-p)<.0006&&Math.abs(f.progress-t.progress)<.000002},p,{timeout:15000});states.push(await page.locator('.pass').evaluate(e=>e.driveFrame()));}
 await page.evaluate(()=>{ScrollTrigger.getById('drive').disable(true);document.documentElement.style.scrollBehavior='auto'}); for(const el of await page.locator('main > section').all()){if(await el.isVisible()){await el.scrollIntoViewIfNeeded();await page.waitForTimeout(180);}}
 await page.waitForTimeout(800);await page.evaluate(()=>document.querySelectorAll('[data-reveal]').forEach(el=>el.classList.add('is-in')));await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await page.waitForTimeout(450);
 await page.addStyleTag({content:'.sx-head{position:relative!important;top:auto!important}'});await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await page.screenshot({path:`${out}/${label}-full-${width}.png`,fullPage:true});
 results.push({width,height,errors,states,metrics:await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,resources:performance.getEntriesByType('resource').reduce((n,r)=>n+r.transferSize,0),dom:document.querySelectorAll('*').length,links:[...document.querySelectorAll('a')].map(a=>a.getAttribute('href')),prices:[...document.querySelectorAll('.s-price')].map(e=>e.textContent),nav:performance.getEntriesByType('navigation')[0].toJSON()}))});await page.close();
 }
 fs.writeFileSync(out+'/'+label+'.json',JSON.stringify(results,null,2));await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
