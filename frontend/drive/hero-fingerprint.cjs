// Records how the protected driving hero renders: computed styles of every element in it, the
// ScrollTrigger distances and screenshots, per viewport and theme. Compare two runs to prove it is unchanged.
// node hero-fingerprint.cjs <outdir>
const {chromium} = require('playwright'); const fs = require('fs');
const PROPS = ['display','position','top','left','right','bottom','width','height','margin','padding','font-family','font-size','font-weight','line-height','letter-spacing','color','background-color','background-image','border','border-radius','opacity','transform','z-index','box-shadow','text-transform','gap','grid-template-columns','flex-direction','align-items','justify-content','visibility','overflow','object-fit','filter'];
(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, {recursive: true});
  const b = await chromium.launch(); const result = {};
  for (const [w, h] of [[1440, 900], [768, 1024], [390, 844]]) for (const theme of ['light', 'dark']) {
    const p = await b.newPage({viewport: {width: w, height: h}}); p.setDefaultTimeout(120000);
    await p.addInitScript(t => localStorage.setItem('avtoibrat.theme', t), theme);
    await p.goto('http://127.0.0.1:8765/uz/', {waitUntil: 'networkidle'}); await p.waitForTimeout(2500);
    const key = `${w}-${theme}`;
    result[key] = await p.evaluate(props => {
      const els = [...document.querySelectorAll('.s-drive, .s-drive *')];
      const t = window.ScrollTrigger && ScrollTrigger.getById('drive');
      return {trigger: t ? [Math.round(t.start), Math.round(t.end)] : null, count: els.length,
        styles: els.map(e => { const cs = getComputedStyle(e); return e.tagName + '.' + (e.className && e.className.baseVal === undefined ? e.className : '') + ' ' + props.map(k => cs[k] || cs.getPropertyValue(k)).join('|'); })};
    }, PROPS);
    await p.screenshot({path: `${out}/${key}-start.png`});
    const tr = result[key].trigger;
    if (tr) { await p.evaluate(y => scrollTo(0, y), tr[1] - 4); await p.waitForTimeout(2500); await p.screenshot({path: `${out}/${key}-end.png`}); }
    await p.close();
  }
  fs.writeFileSync(`${out}/fingerprint.json`, JSON.stringify(result, null, 1));
  console.log(Object.entries(result).map(([k, v]) => `${k}: ${v.count} elements, trigger ${v.trigger}`).join('\n'));
  await b.close();
})();
