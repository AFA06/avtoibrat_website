/* Small, slow snowflakes behind the student dashboard. No images or network requests. */
(function () {
  "use strict";
  const canvas = document.querySelector(".ds-snow");
  if (!canvas || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  let width = 0, height = 0, flakes = [], last = 0;
  const mobile = matchMedia("(max-width: 600px)");
  const random = (min, max) => min + Math.random() * (max - min);

  function makeFlake(anywhere) {
    return { x: random(0, width), y: anywhere ? random(0, height) : -8,
      radius: random(1.2, 3.2), speed: random(0.35, 1.05), drift: random(-0.28, 0.28),
      alpha: random(0.38, 0.72) };
  }

  function resize() {
    width = window.innerWidth;
    height = window.innerHeight;
    const scale = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    flakes = Array.from({ length: mobile.matches ? 28 : Math.min(140, Math.max(65, Math.round(width / 14))) }, () => makeFlake(true));
  }

  function draw(now) {
    if (!canvas.isConnected || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      window.removeEventListener("resize", resize);
      return;
    }
    requestAnimationFrame(draw);
    if (document.hidden || now - last < 32) return;
    const step = Math.min((now - (last || now)) / 32, 2);
    last = now;
    ctx.clearRect(0, 0, width, height);
    const color = getComputedStyle(document.documentElement).getPropertyValue("--ds-snow-color").trim();
    for (let i = 0; i < flakes.length; i++) {
      const flake = flakes[i];
      flake.y += flake.speed * step;
      flake.x += flake.drift * step;
      if (flake.y > height + 8 || flake.x < -8 || flake.x > width + 8) flakes[i] = makeFlake(false);
      ctx.beginPath();
      ctx.fillStyle = `rgba(${color}, ${flake.alpha})`;
      ctx.arc(flake.x, flake.y, flake.radius, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  resize();
  window.addEventListener("resize", resize, { passive: true });
  requestAnimationFrame(draw);
})();
