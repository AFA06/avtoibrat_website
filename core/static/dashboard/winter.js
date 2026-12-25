/* Dashboard-only seasonal preference and background snowfall. */
(function () {
  "use strict";

  const root = document.documentElement;
  const preferenceKey = "avtoibrat.dashboardWinter";
  // The month and day are combined as MMDD so the window is reusable each year.
  const season = { timeZone: "Asia/Tashkent", starts: 1220, ends: 110 };
  if (root.hasAttribute("data-dashboard-winter-ready")) return;
  root.setAttribute("data-dashboard-winter-ready", "");

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const smallScreen = window.matchMedia("(max-width: 680px)");
  const calendar = new Intl.DateTimeFormat("en", {
    timeZone: season.timeZone,
    month: "numeric",
    day: "numeric"
  });
  let preference = readPreference();
  let dashboard = null;
  let button = null;
  let snow = null;
  let paint = null;
  let frame = 0;
  let previousTime = 0;
  let particles = [];
  let width = 0;
  let height = 0;
  let dashboardEvents = null;
  let examState = null;

  function readPreference() {
    try { return localStorage.getItem(preferenceKey); }
    catch { return null; }
  }

  function inSeason() {
    const parts = calendar.formatToParts(new Date());
    const month = Number(parts.find(part => part.type === "month").value);
    const day = Number(parts.find(part => part.type === "day").value);
    const date = month * 100 + day;
    if (season.starts <= season.ends) return date >= season.starts && date <= season.ends;
    return date >= season.starts || date <= season.ends;
  }

  function isEnabled() {
    return preference === "on" || (preference !== "off" && inSeason());
  }

  function stopSnow() {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    if (snow) snow.hidden = true;
  }

  function sizeSnow() {
    if (!snow || !paint) return;
    const scale = Math.min(window.devicePixelRatio || 1, smallScreen.matches ? 1 : 1.35);
    width = window.innerWidth;
    height = window.innerHeight;
    snow.width = Math.round(width * scale);
    snow.height = Math.round(height * scale);
    paint.setTransform(scale, 0, 0, scale, 0, 0);
    const count = smallScreen.matches ? 22 : Math.min(65, Math.ceil(width / 24));
    particles = Array.from({ length: count }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      radius: 0.75 + Math.random() * 1.35,
      speed: 13 + Math.random() * 27,
      sway: 6 + Math.random() * 15,
      phase: Math.random() * Math.PI * 2,
      opacity: 0.28 + Math.random() * 0.36
    }));
  }

  function draw(time) {
    // Cap repaints around 30 fps. Scroll and the rest of the app use their own frame budget.
    if (time - previousTime >= 31) {
      const delta = Math.min((time - previousTime) / 1000, 0.075);
      previousTime = time;
      paint.clearRect(0, 0, width, height);
      paint.fillStyle = root.dataset.theme === "dark" ? "#e4f6ff" : "#477b94";
      for (const particle of particles) {
        particle.y += particle.speed * delta;
        particle.phase += delta * 0.6;
        if (particle.y > height + 8) {
          particle.y = -8;
          particle.x = Math.random() * width;
        }
        const x = particle.x + Math.sin(particle.phase) * particle.sway;
        paint.globalAlpha = particle.opacity;
        paint.beginPath();
        paint.arc(x, particle.y, particle.radius, 0, Math.PI * 2);
        paint.fill();
      }
    }
    frame = requestAnimationFrame(draw);
  }

  function syncSnow() {
    if (!snow || !isEnabled() || reducedMotion.matches || document.hidden || root.classList.contains("exam-active")) {
      stopSnow();
      return;
    }
    if (frame) return;
    paint ||= snow.getContext("2d");
    if (!paint) return;
    sizeSnow();
    snow.hidden = false;
    previousTime = performance.now();
    frame = requestAnimationFrame(draw);
  }

  function applyPreference() {
    if (dashboard) root.dataset.dashboardWinter = isEnabled() ? "on" : "off";
    if (button) button.setAttribute("aria-pressed", String(isEnabled()));
    syncSnow();
  }

  function toggle() {
    preference = isEnabled() ? "off" : "on";
    try { localStorage.setItem(preferenceKey, preference); }
    catch { /* The current dashboard still reflects the choice. */ }
    applyPreference();
  }

  function mount() {
    const next = document.querySelector(".ds-home");
    if (next === dashboard) return;
    stopSnow();
    dashboardEvents?.abort();
    examState?.disconnect();
    dashboardEvents = null;
    examState = null;
    particles = [];
    paint = null;
    button?.closest("li")?.remove();
    dashboard = next;
    button = null;
    snow = null;
    if (!dashboard) {
      delete root.dataset.dashboardWinter;
      return;
    }
    snow = dashboard.querySelector(".ds-snow");
    const template = dashboard.querySelector("#winterControl");
    const theme = document.querySelector("#themeToggle")?.closest("li");
    const controls = document.querySelector(".topbar-nav.float-end");
    if (template instanceof HTMLTemplateElement && controls) {
      const control = document.importNode(template.content, true);
      button = control.querySelector("button");
      button?.addEventListener("click", toggle);
      if (theme) theme.before(control);
      else controls.prepend(control);
    }
    dashboardEvents = new AbortController();
    const { signal } = dashboardEvents;
    document.addEventListener("visibilitychange", applyPreference, { signal });
    reducedMotion.addEventListener("change", syncSnow, { signal });
    window.addEventListener("resize", () => { if (frame) sizeSnow(); }, { passive: true, signal });
    window.addEventListener("pagehide", stopSnow, { signal });
    window.addEventListener("pageshow", applyPreference, { signal });
    examState = new MutationObserver(syncSnow);
    examState.observe(root, { attributes: true, attributeFilter: ["class"] });
    applyPreference();
  }

  // Set the full-load default before the first dashboard element is painted.
  if (document.readyState === "loading") {
    root.dataset.dashboardWinter = isEnabled() ? "on" : "off";
    document.addEventListener("DOMContentLoaded", () => setTimeout(mount, 0), { once: true });
  } else {
    mount();
  }
  document.addEventListener("pjax:load", mount);
  window.addEventListener("storage", event => {
    if (event.key !== preferenceKey && event.key !== null) return;
    preference = readPreference();
    applyPreference();
  });
})();
