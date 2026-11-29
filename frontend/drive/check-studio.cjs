// Behaviour check for the redesigned homepage against a local server with local test data only.
const {chromium} = require('playwright');
const URL = process.env.URL || 'http://127.0.0.1:8765/uz/';
const ok = (name, cond, extra = '') => console.log((cond ? 'PASS ' : 'FAIL ') + name + (extra ? '  ' + extra : ''));
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({viewport: {width: 1280, height: 860}});
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.goto(URL, {waitUntil: 'networkidle'});
  // courses: tabs + keyboard + preselect
  await p.locator('#plate-B').focus(); await p.keyboard.press('ArrowRight');
  const sel = await p.evaluate(() => document.activeElement.dataset.plate);
  ok('arrow key moves to next category plate', sel === 'A', sel);
  ok('only the selected course panel is visible', await p.locator('.s-course:visible').count() === 1);
  await p.locator('#plate-C').click();
  await p.locator('#course-C [data-category="C"]').click(); await p.waitForTimeout(900);
  ok('course button preselects category in form', await p.locator('input[name=category][value=C]').isChecked());
  // compare table
  await p.locator('.s-compare summary').click();
  ok('comparison table lists every course', await p.locator('.s-compare tbody tr').count() === await p.locator('.s-plates [role=tab]').count());
  // team filter
  if (await p.locator('.s-tabs').count()) { await p.locator('.s-tabs [data-filter=teacher]').click();
    ok('team filter shows only teachers', await p.locator('.s-person[data-role=instructor]:visible').count() === 0 && await p.locator('.s-person[data-role=teacher]:visible').count() > 0);
    await p.locator('.s-tabs [data-filter=all]').click(); }
  // lightbox
  if (await p.locator('.s-shot__open').count()) { const name = await p.locator('.s-shot__open').first().getAttribute('data-name');
    await p.locator('.s-shot__open').first().click();
    ok('graduate lightbox opens with the right person', await p.locator('.s-lightbox[open] h3').textContent() === name);
    await p.keyboard.press('ArrowRight'); await p.waitForTimeout(150);
    ok('lightbox arrow key shows the next graduate', (await p.locator('.s-lightbox__count').textContent()).startsWith('2 /'));
    await p.locator('.s-lightbox [data-lb=prev]').click();
    ok('lightbox previous button goes back', (await p.locator('.s-lightbox__count').textContent()).startsWith('1 /'));
    const y0 = await p.evaluate(() => scrollY);
    await p.keyboard.press('Escape'); await p.waitForTimeout(200);
    ok('closing the lightbox keeps the scroll position', Math.abs(await p.evaluate(() => scrollY) - y0) < 4);
    ok('Esc closes lightbox and returns focus', !(await p.locator('.s-lightbox[open]').count()) && await p.evaluate(() => document.activeElement.classList.contains('s-shot__open'))); }
  // reviews
  if (await p.locator('[data-voice=next]').count()) { await p.locator('[data-voice=next]').click();
    ok('review navigation shows the second review', (await p.locator('.s-voices__count b').textContent()) === '2' && await p.locator('.s-voice:visible').count() === 1);
    await p.locator('[data-voice-to="0"]').click(); await p.waitForTimeout(400);
    ok('reviewer buttons switch the featured review', (await p.locator('.s-voices__count b').textContent()) === '1' && await p.locator('[data-voice-to="0"][aria-current]').count() === 1); }
  // quiz
  await p.locator('.s-quiz [data-sign="2.4"]').click();
  const marks = await p.evaluate(() => ['.error', '.correct'].map(c => getComputedStyle(document.querySelector('.s-quiz ' + c + ' .s-quiz__mark'), '::after').content));
  ok('wrong and right answers carry ✕ and ✓ marks, not colour alone', marks[0].includes('✕') && marks[1].includes('✓'), marks.join(' '));
  ok('quiz marks a wrong answer and reveals the right one', await p.locator('.s-quiz .error').count() === 1 && await p.locator('.s-quiz .correct').count() === 1);
  await p.locator('.s-quiz .advance').click();
  ok('quiz moves to question 2', (await p.locator('.s-quiz output').textContent()).startsWith('2'));
  await p.locator('.s-quiz [data-sign="2.4"]').click(); await p.locator('.s-quiz .advance').click();
  await p.locator('.s-quiz [data-sign="2.2"]').click();
  ok('quiz shows a final score', (await p.locator('.s-quiz__score').textContent()).includes('2 / 3') && await p.locator('.s-quiz__done').isVisible());
  // FAQ
  const faq = p.locator('.s-qa details').nth(1); await faq.locator('summary').click(); await p.waitForTimeout(450);
  ok('FAQ item opens', await faq.evaluate(d => d.open));
  await faq.locator('summary').focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(450);
  ok('FAQ item closes from the keyboard', !(await faq.evaluate(d => d.open)));
  // form: server validation, no fake success
  await p.locator('#f-name').fill(''); await p.locator('#f-phone').fill('12');
  await Promise.all([p.waitForNavigation(), p.locator('form[data-apply] button[type=submit]').click()]);
  ok('invalid form shows server errors and no success message', await p.locator('.s-field.has-error').count() > 0 && !(await p.locator('.s-alert--ok').count()));
  ok('category choice survives a failed submit', await p.locator('input[name=category][value=C]').isChecked());
  // double click protection
  await p.locator('#f-name').fill('Test'); await p.locator('#f-phone').fill('12');
  const posts = []; p.on('request', r => r.method() === 'POST' && r.url().startsWith('http://127.0.0.1') && posts.push(r.url()));
  await Promise.all([p.waitForNavigation(), p.locator('form[data-apply] button[type=submit]').dblclick()]); await p.waitForTimeout(800);
  ok('double click sends one request', posts.length === 1, posts.length + ' POST');
  // theme toggle + menu on phone
  await p.setViewportSize({width: 390, height: 800}); await p.goto(URL, {waitUntil: 'networkidle'});
  await p.locator('#menu-toggle').click();
  ok('phone menu opens', await p.locator('#top-nav.is-open').count() === 1 && await p.locator('#top-nav a:has-text("Savollar")').isVisible());
  await p.keyboard.press('Escape');
  ok('Esc closes phone menu', !(await p.locator('#top-nav.is-open').count()));
  const before = await p.evaluate(() => document.documentElement.getAttribute('data-theme'));
  await p.locator('#theme-toggle').click();
  ok('theme toggle switches theme', before !== await p.evaluate(() => document.documentElement.getAttribute('data-theme')));
  // map shield on touch
  const t = await b.newContext({viewport: {width: 390, height: 800}, hasTouch: true, isMobile: true}); const tp = await t.newPage();
  await tp.goto(URL, {waitUntil: 'networkidle'}); await tp.locator('#location').scrollIntoViewIfNeeded();
  ok('touch map is covered until tapped', await tp.locator('[data-map-unlock]').isVisible());
  await tp.locator('[data-map-unlock]').tap(); ok('tap unlocks map', await tp.locator('.s-map.is-live').count() === 1);
  // language switch
  await p.locator('.sx-lang summary').click(); await Promise.all([p.waitForNavigation(), p.locator('.sx-lang button[value=ru]').click()]);
  ok('language switch to Russian', p.url().includes('/ru/') && (await p.locator('#exp-title').textContent()).includes('обучение'));
  // no-JS: content still there
  const nj = await b.newContext({javaScriptEnabled: false}); const np = await nj.newPage(); await np.goto(URL);
  ok('without JavaScript every course panel is readable', await np.locator('.s-course:visible').count() === await np.locator('.s-course').count());
  ok('no page errors', errors.length === 0, errors.join(' | '));
  await b.close();
})();
