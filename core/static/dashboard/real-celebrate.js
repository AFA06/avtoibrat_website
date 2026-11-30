/* Passed real exam: fireworks bursts and a confetti shower over the result card (~5 s), then the canvas goes away.
   Called by real-crash.js once the car crosses the finish line. Skipped for reduced motion. */
(function () {
  "use strict";
  const COLORS = ["#34d399", "#5eead4", "#fde047", "#f8fafc", "#60a5fa", "#f472b6"];
  const rand = (a, b) => a + Math.random() * (b - a);
  const pick = (list) => list[Math.floor(Math.random() * list.length)];

  window.realCelebrate = function () {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const canvas = document.createElement("canvas");
    canvas.className = "rx-celebrate";
    canvas.setAttribute("aria-hidden", "true");
    document.body.appendChild(canvas);
    const ctx = canvas.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    let w = 0, h = 0;
    function resize() {
      w = window.innerWidth; h = window.innerHeight;
      canvas.width = w * dpr; canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize();
    window.addEventListener("resize", resize);

    const rockets = [], sparks = [], confetti = [];
    const DURATION = 4200;                 // new fireworks / confetti stop after this; the rest falls out
    const start = performance.now();
    let nextRocket = 0;

    function launch() {
      rockets.push({
        x: rand(w * 0.15, w * 0.85), y: h, vy: -rand(h * 0.011, h * 0.015),
        top: rand(h * 0.12, h * 0.42), color: pick(COLORS),
      });
    }
    function burst(x, y, color) {
      const n = 70;
      for (let i = 0; i < n; i++) {
        const angle = (Math.PI * 2 * i) / n, speed = rand(1.5, 5.2);
        sparks.push({ x, y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, life: 1,
          decay: rand(0.012, 0.02), color: Math.random() < 0.25 ? "#fff" : color });
      }
    }
    function throwConfetti(count) {
      for (let i = 0; i < count; i++) {
        const fromLeft = i % 2 === 0;
        confetti.push({
          x: fromLeft ? -10 : w + 10, y: rand(h * 0.55, h * 0.85),
          vx: (fromLeft ? 1 : -1) * rand(4, 11), vy: -rand(8, 15),
          size: rand(6, 11), rot: rand(0, Math.PI), spin: rand(-0.25, 0.25),
          color: pick(COLORS), sway: rand(0, Math.PI * 2),
        });
      }
    }
    throwConfetti(160);
    setTimeout(() => throwConfetti(90), 900);

    function frame(now) {
      const t = now - start;
      ctx.clearRect(0, 0, w, h);
      if (t < DURATION && now >= nextRocket) { launch(); nextRocket = now + rand(260, 520); }

      for (let i = rockets.length - 1; i >= 0; i--) {
        const r = rockets[i];
        r.y += r.vy; r.vy *= 0.985;
        ctx.fillStyle = r.color;
        ctx.fillRect(r.x - 1.5, r.y, 3, 10);
        if (r.y <= r.top || r.vy > -1) { burst(r.x, r.y, r.color); rockets.splice(i, 1); }
      }
      ctx.globalCompositeOperation = "lighter";
      for (let i = sparks.length - 1; i >= 0; i--) {
        const s = sparks[i];
        s.x += s.vx; s.y += s.vy; s.vx *= 0.97; s.vy = s.vy * 0.97 + 0.06; s.life -= s.decay;
        if (s.life <= 0) { sparks.splice(i, 1); continue; }
        ctx.globalAlpha = s.life;
        ctx.fillStyle = s.color;
        ctx.beginPath(); ctx.arc(s.x, s.y, 2.2, 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      for (let i = confetti.length - 1; i >= 0; i--) {
        const c = confetti[i];
        c.vy = Math.min(c.vy + 0.32, 4.2); c.vx *= 0.985; c.sway += 0.08;
        c.x += c.vx + Math.sin(c.sway) * 0.8; c.y += c.vy; c.rot += c.spin;
        if (c.y > h + 20) { confetti.splice(i, 1); continue; }
        ctx.globalAlpha = 1;
        ctx.save();
        ctx.translate(c.x, c.y); ctx.rotate(c.rot);
        ctx.scale(1, Math.cos(c.sway * 1.6));
        ctx.fillStyle = c.color;
        ctx.fillRect(-c.size / 2, -c.size / 4, c.size, c.size / 2);
        ctx.restore();
      }
      ctx.globalAlpha = 1;
      if (t > DURATION && !rockets.length && !sparks.length && !confetti.length) {
        window.removeEventListener("resize", resize);
        canvas.remove();
        return;
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  };
})();
