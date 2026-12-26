/* Public landing page only. Calendar and local preference are independent of color mode. */
(function () {
  'use strict';
  const root = document.documentElement;
  const schedule = Object.freeze({timeZone: 'Asia/Tashkent', start: '2026-12-20', festiveEnd: '2027-01-10', end: '2027-02-28'});
  const key = 'avtoibrat.publicWinter';
  const calendar = new Intl.DateTimeFormat('en-CA', {timeZone: schedule.timeZone, year: 'numeric', month: '2-digit', day: '2-digit'});
  function phaseAt(now = new Date()) {
    const parts = Object.fromEntries(calendar.formatToParts(now).map(p => [p.type, p.value]));
    const date = `${parts.year}-${parts.month}-${parts.day}`;
    return date < schedule.start || date > schedule.end ? null : date <= schedule.festiveEnd ? 'new-year' : 'winter';
  }
  let temporaryPreference = null;
  function preference() { try { return temporaryPreference ?? localStorage.getItem(key); } catch { return temporaryPreference; } }
  function enabled(now = new Date()) { return phaseAt(now) !== null && preference() !== 'off'; }
  function setRoot() {
    if (enabled()) root.dataset.publicWinter = phaseAt();
    else delete root.dataset.publicWinter;
  }
  Object.defineProperty(window, 'AvtoPublicWinter', {value: Object.freeze({schedule, key, phaseAt, enabled})});
  setRoot();
  document.addEventListener('DOMContentLoaded', () => {
    const button = /** @type {HTMLButtonElement | null} */ (document.getElementById('public-winter-toggle'));
    const hero = document.querySelector('.s-drive .pass');
    if (!(button instanceof HTMLButtonElement) || !(hero instanceof HTMLElement)) return;
    const lang = root.lang;
    button.setAttribute('aria-label', lang === 'ru' ? 'Зимнее оформление' : lang === 'uz-kr' ? 'Қишки безаклар' : 'Qishki bezaklar');
    const events = new AbortController();
    function sync() {
      const old = root.dataset.publicWinter;
      setRoot();
      button.setAttribute('aria-pressed', String(enabled()));
      button.disabled = !phaseAt();
      if (old !== root.dataset.publicWinter) window.dispatchEvent(new Event('avto:public-winter'));
    }
    button.addEventListener('click', () => {
      const next = enabled() ? 'off' : 'on';
      try { localStorage.setItem(key, next); } catch { temporaryPreference = next; }
      sync();
    }, {signal: events.signal});
    window.addEventListener('storage', e => { if (e.key === key || e.key === null) sync(); }, {signal: events.signal});
    document.addEventListener('visibilitychange', sync, {signal: events.signal});
    window.addEventListener('pageshow', sync, {signal: events.signal});
    const timer = setInterval(sync, 60000);
    window.addEventListener('pagehide', e => { if (!e.persisted) { clearInterval(timer); events.abort(); } }, {signal: events.signal});
    sync();
  }, {once: true});
})();
