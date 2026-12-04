/* Student dashboard → «Imtihongacha»: live clock, rising fire, and the big number counting down to today's value.
   The clock follows the server's time (data-now), so a phone with a wrong clock still shows the right countdown. */
(function () {
  "use strict";
  const card = document.querySelector("[data-xc]");
  if (!card) return;

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const target = Number(card.dataset.target);
  const skew = Number(card.dataset.now) - Date.now();
  const cells = { d: card.querySelector('[data-xc="d"]'), h: card.querySelector('[data-xc="h"]'),
                  m: card.querySelector('[data-xc="m"]'), s: card.querySelector('[data-xc="s"]') };
  const pad = (n) => String(n).padStart(2, "0");

  // ---- live clock ---------------------------------------------------------------------------
  function tick() {
    const left = Math.max(0, target - (Date.now() + skew));
    if (!left) {
      card.classList.add("is-started");
      const clock = card.querySelector(".xc-clock");
      if (clock) clock.hidden = true;
      return false;
    }
    const s = Math.floor(left / 1000);
    const parts = { d: Math.floor(s / 86400), h: Math.floor(s / 3600) % 24, m: Math.floor(s / 60) % 60, s: s % 60 };
    for (const key in parts) {
      const el = cells[key];
      if (!el) continue;
      const text = key === "d" ? String(parts.d) : pad(parts[key]);
      if (el.textContent !== text) {
        el.textContent = text;
        if (!reduced) { el.classList.remove("is-tick"); void el.offsetWidth; el.classList.add("is-tick"); }
      }
    }
    return true;
  }
  if (tick()) {
    const timer = setInterval(() => { if (!tick()) clearInterval(timer); }, 1000);
  }

  // ---- big number counts down to today's value -----------------------------------------------
  const daysEl = card.querySelector("[data-xc-days]");
  const days = Number(card.dataset.days);
  if (daysEl && !reduced && days >= 0) {
    const from = days + Math.min(30, Math.max(9, Math.round(days * 0.6)));
    const start = performance.now(), duration = 1300;
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      daysEl.textContent = String(Math.round(from - (from - days) * eased));
      if (t < 1) requestAnimationFrame(step);
    };
    daysEl.textContent = String(from);
    requestAnimationFrame(step);
  }

  // ---- fire ----------------------------------------------------------------------------------
  const canvas = card.querySelector(".xc-fire");
  if (!canvas || reduced) return;
  const ctx = canvas.getContext("2d");
  const level = { ember: 0.35, flame: 0.55, blaze: 0.8, inferno: 1 }[
    (card.className.match(/xc--(\w+)/) || [])[1]] || 0.4;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  let w = 0, h = 0, particles = [], running = false, raf = 0;

  function resize() {
    const r = card.getBoundingClientRect();
    w = r.width; h = r.height;
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function spawn(spark) {
    const life = spark ? 90 + Math.random() * 80 : 40 + Math.random() * 50 * level;
    return {
      x: Math.random() * w, y: h + 10,
      vx: (Math.random() - 0.5) * (spark ? 0.9 : 0.5), vy: -(spark ? 0.9 + Math.random() * 1.4 : 1 + Math.random() * 2.2 * level),
      r: spark ? 1 + Math.random() * 1.6 : (14 + Math.random() * 26) * (0.6 + level * 0.6),
      life, age: 0, spark,
    };
  }
  const flames = Math.round(30 + 90 * level), sparks = Math.round(8 + 26 * level);

  function frame() {
    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = "lighter";
    while (particles.filter((p) => !p.spark).length < flames) particles.push(spawn(false));
    while (particles.filter((p) => p.spark).length < sparks) particles.push(spawn(true));
    for (const p of particles) {
      p.age++; p.x += p.vx + Math.sin((p.age + p.x) * 0.05) * 0.3; p.y += p.vy;
      const t = p.age / p.life;
      if (p.spark) {
        ctx.fillStyle = `rgba(255, ${190 - t * 90 | 0}, 90, ${(1 - t) * 0.9})`;
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill();
      } else {
        const r = p.r * (1 - t * 0.7);
        const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
        const a = (1 - t) * 0.16 * (0.6 + level * 0.5);
        g.addColorStop(0, `rgba(255, 214, 120, ${a})`);
        g.addColorStop(0.4, `rgba(255, 120, 40, ${a * 0.8})`);
        g.addColorStop(1, "rgba(200, 40, 10, 0)");
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill();
      }
    }
    // flames stay low (the bottom ~45% of the card); sparks drift higher
    particles = particles.filter((p) => p.age < p.life && p.y > (p.spark ? -10 : h * (0.55 - level * 0.2)));
    ctx.globalCompositeOperation = "source-over";
    if (running) raf = requestAnimationFrame(frame);
  }
  function play() { if (!running) { running = true; raf = requestAnimationFrame(frame); } }
  function stop() { running = false; cancelAnimationFrame(raf); }

  resize();
  window.addEventListener("resize", resize);
  // Only burn while the card is on screen and the tab is visible: no battery spent on a hidden fire.
  let onScreen = true;
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([e]) => { onScreen = e.isIntersecting; onScreen && !document.hidden ? play() : stop(); }).observe(card);
  }
  document.addEventListener("visibilitychange", () => (document.hidden || !onScreen ? stop() : play()));
  play();
})();
