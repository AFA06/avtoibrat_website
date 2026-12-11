(function () {
  "use strict";

  const config = document.currentScript.dataset;
  const idleMs = 300000;
  let deadline = Number(config.deadline) * 1000;
  let lastSync = 0;
  let timer;
  let pending;
  let locked = false;
  let navigationUntil = 0;
  const body = () => new URLSearchParams({ csrfmiddlewaretoken: config.csrf });

  function lock() {
    if (locked) return;
    locked = true;
    document.body.inert = true;
    document.body.style.visibility = "hidden";
    clearTimeout(pending);
    fetch(config.logout, { method: "POST", body: body(), redirect: "manual", keepalive: true })
      .then(() => location.replace(config.login))
      .catch(() => setTimeout(() => {
        locked = false;
        lock();
      }, 2000));
  }

  function check() {
    clearTimeout(timer);
    const remaining = deadline - Date.now();
    if (remaining <= 0) return lock();
    timer = setTimeout(check, remaining);
  }

  function sync() {
    clearTimeout(pending);
    if (locked) return;
    lastSync = Date.now();
    fetch(config.activity, { method: "POST", body: body(), redirect: "manual", keepalive: true })
      .then((response) => { if (!response.ok) lock(); })
      .catch(() => { /* The server still enforces its stored deadline. */ });
  }

  function activity(event) {
    if (!event.isTrusted || locked) return;
    if (Date.now() >= deadline) return lock();
    deadline = Date.now() + idleMs;
    check();
    if (Date.now() - lastSync >= 10000) sync();
    else {
      clearTimeout(pending);
      pending = setTimeout(sync, 1000);
    }
  }

  ["pointerdown", "pointermove", "keydown", "wheel", "touchstart"].forEach((type) => {
    document.addEventListener(type, activity, { passive: true });
  });
  document.addEventListener("visibilitychange", check);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) location.reload();
    else check();
  });

  function continueWithinAdmin(target, url) {
    if (target && target !== "_self") return;
    const destination = new URL(url, location.href);
    if (destination.origin === location.origin && destination.pathname.startsWith("/admin/")) {
      navigationUntil = Date.now() + 5000;
    }
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || event.defaultPrevented || link.hasAttribute("download") ||
        event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
        link.getAttribute("href").startsWith("#")) return;
    continueWithinAdmin(link.target, link.href);
  });
  document.addEventListener("submit", (event) => {
    if (!event.defaultPrevented && event.target.method !== "dialog") {
      continueWithinAdmin(event.submitter?.getAttribute("formtarget") || event.target.target,
        event.submitter?.getAttribute("formaction") || event.target.action);
    }
  });
  if (!("popup" in config)) {
    window.addEventListener("pagehide", () => {
      if (Date.now() < navigationUntil || locked) return;
      if (!navigator.sendBeacon?.(config.logout, body())) {
        fetch(config.logout, { method: "POST", body: body(), keepalive: true }).catch(() => {});
      }
    });
  }
  check();
})();
