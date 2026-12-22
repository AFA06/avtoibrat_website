/* Student panel bell: school news and new tasks with an unread badge.
   Loaded once; the top bar survives pjax navigation, so it refreshes on "pjax:load", on focus and every minute. */
(function () {
  "use strict";
  var root = document.querySelector("[data-bell]");
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "1";

  var toggle = root.querySelector(".nb-toggle"), panel = root.querySelector(".nb-panel");
  var list = root.querySelector(".nb-list"), empty = root.querySelector(".nb-empty");
  var badge = root.querySelector(".nb-count"), sub = root.querySelector(".nb-sub"), allBtn = root.querySelector(".nb-all");
  var items = [], loading = null, lastLoad = 0;

  function esc(text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function ago(iso) {
    var s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000), d = root.dataset;
    if (s < 60) return d.i18nNow;
    if (s < 3600) return Math.floor(s / 60) + " " + d.i18nMin;
    if (s < 86400) return Math.floor(s / 3600) + " " + d.i18nHour;
    if (s < 86400 * 7) return Math.floor(s / 86400) + " " + d.i18nDay;
    var t = new Date(iso);
    return ("0" + t.getDate()).slice(-2) + "." + ("0" + (t.getMonth() + 1)).slice(-2) + "." + t.getFullYear();
  }

  function setUnread(n) {
    badge.textContent = n > 9 ? "9+" : n;
    badge.hidden = !n;
    root.classList.toggle("has-new", n > 0);
    sub.textContent = n ? n + " " + sub.dataset.some : sub.dataset.none;
    allBtn.hidden = !n;
    var news = items.filter(function (i) { return i.unread && i.kind === "news"; }).length;
    document.querySelectorAll("[data-news-badge]").forEach(function (b) { b.textContent = news > 9 ? "9+" : news; b.hidden = !news; });
  }

  function render() {
    empty.hidden = items.length > 0;
    list.hidden = !items.length;
    list.innerHTML = items.map(function (i) {
      return '<a role="listitem" class="nb-item' + (i.unread ? " is-unread" : "") + '" href="' + esc(i.url) + '" data-key="' + esc(i.key) + '">' +
        '<span class="nb-ico nb-ico--' + esc(i.tone) + '">' + (i.image ? '<img src="' + esc(i.image) + '" alt="" loading="lazy">' : '<i class="ti ' + esc(i.icon) + '"></i>') + "</span>" +
        '<span class="nb-body"><span class="nb-meta"><em>' + esc(i.label) + "</em> · " + esc(ago(i.at)) + "</span>" +
        "<b>" + esc(i.title) + "</b>" + (i.text ? "<small>" + esc(i.text) + "</small>" : "") + "</span>" +
        (i.unread ? '<span class="nb-dot" aria-label="new"></span>' : "") + "</a>";
    }).join("");
  }

  function load(force) {
    if (loading) return loading;
    if (!force && Date.now() - lastLoad < 15000) return Promise.resolve();
    loading = fetch(root.dataset.feed, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { items = data.items || []; lastLoad = Date.now(); setUnread(data.unread || 0); render(); })
      .catch(function () { /* keep the last state; the next poll retries */ })
      .then(function () { loading = null; });
    return loading;
  }

  function markRead(body) {
    return fetch(root.dataset.read, {
      method: "POST", credentials: "same-origin", keepalive: true,
      headers: { "Content-Type": "application/json", "X-CSRFToken": window.avtoCsrfToken(root.dataset.csrf) },
      body: JSON.stringify(body),
    }).then(function (r) { return r.json(); }).then(function (d) { setUnread(d.unread || 0); }).catch(function () {});
  }

  function open() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    root.classList.add("is-open");
    load(true);
  }
  function close() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    root.classList.remove("is-open");
  }

  toggle.addEventListener("click", function (e) { e.stopPropagation(); panel.hidden ? open() : close(); });
  document.addEventListener("click", function (e) { if (!panel.hidden && !root.contains(e.target)) close(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) { close(); toggle.focus(); } });

  list.addEventListener("click", function (e) {
    var link = e.target.closest(".nb-item");
    if (!link) return;
    var item = items.find(function (i) { return i.key === link.dataset.key; });
    if (item && item.unread) {
      item.unread = false;
      setUnread(items.filter(function (i) { return i.unread; }).length);
      markRead({ keys: [item.key] });
    }
    close();
  });

  allBtn.addEventListener("click", function () {
    items.forEach(function (i) { i.unread = false; });
    setUnread(0); render();
    markRead({ all: true });
  });

  document.addEventListener("pjax:load", function () { close(); load(true); });
  window.addEventListener("focus", function () { load(false); });
  setInterval(function () { if (!document.hidden) load(true); }, 60000);
  load(true);
})();
