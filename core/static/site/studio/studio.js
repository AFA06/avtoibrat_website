/* AvtoIbrat homepage behaviour. Everything here enhances markup that already works without JavaScript. */
(function () {
  "use strict";
  var doc = document.documentElement;
  doc.classList.add("js");
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* Course plates: an ARIA tab list. Arrow keys move between categories. */
  var plates = $$(".s-plates [role=tab]");
  function selectPlate(tab, focus) {
    plates.forEach(function (t) {
      var on = t === tab, panel = document.getElementById(t.getAttribute("aria-controls"));
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      if (!panel) return;
      panel.hidden = !on;
      panel.classList.toggle("is-entering", on && !still);
    });
    if (focus) tab.focus();
  }
  plates.forEach(function (tab, i) {
    tab.addEventListener("click", function () { selectPlate(tab); });
    tab.addEventListener("keydown", function (e) {
      var k = e.key, n = plates.length, j = null;
      if (k === "ArrowRight" || k === "ArrowDown") j = (i + 1) % n;
      else if (k === "ArrowLeft" || k === "ArrowUp") j = (i - 1 + n) % n;
      else if (k === "Home") j = 0; else if (k === "End") j = n - 1;
      if (j !== null) { e.preventDefault(); selectPlate(plates[j], true); }
    });
  });
  if (plates.length) {
    var wanted = (location.hash.match(/^#course-(\w+)$/) || [])[1];
    selectPlate(plates.filter(function (t) { return t.dataset.plate === wanted; })[0] || plates[0]);
    $$(".s-course").forEach(function (p) { p.classList.remove("is-entering"); });
  }

  /* Team filter. */
  $$(".s-tabs").forEach(function (group) {
    var people = $$(".s-person", group.parentElement);
    group.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-filter]");
      if (!b) return;
      $$("button", group).forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      people.forEach(function (p) { p.hidden = b.dataset.filter !== "all" && p.dataset.role !== b.dataset.filter; });
    });
  });

  /* Wall of fame lightbox: a native <dialog>, so Esc, focus return and the backdrop work as expected. */
  var box = document.querySelector(".s-lightbox");
  if (box && typeof box.showModal === "function") {
    var opener = null;
    $$(".s-shot__open").forEach(function (b) {
      b.addEventListener("click", function () {
        opener = b;
        var img = box.querySelector(".s-lightbox__photo img");
        box.querySelector(".s-lightbox__photo").hidden = !b.dataset.photo;
        img.src = b.dataset.photo || ""; img.alt = b.dataset.name;
        box.querySelector("h3").textContent = b.dataset.name;
        box.querySelector(".s-lightbox__meta").textContent = b.dataset.meta;
        box.querySelector(".s-lightbox__achievement").textContent = b.dataset.text;
        box.querySelector(".s-lightbox__quote").textContent = b.dataset.quote ? "«" + b.dataset.quote + "»" : "";
        box.showModal();
      });
    });
    box.addEventListener("click", function (e) { if (e.target === box) box.close(); });
    box.addEventListener("close", function () { if (opener) opener.focus(); });
  }

  /* Reviews: one featured voice; the visitor moves through the rest. */
  $$("[data-voices]").forEach(function (stage) {
    var voices = $$(".s-voice", stage), count = stage.querySelector(".s-voices__count b"), at = 0;
    if (voices.length < 2) return;
    function show(i) {
      at = (i + voices.length) % voices.length;
      voices.forEach(function (v, j) { v.hidden = j !== at; });
      if (count) count.textContent = at + 1;
    }
    show(0);
    stage.addEventListener("click", function (e) {
      var b = e.target.closest("[data-voice]");
      if (b) show(at + (b.dataset.voice === "next" ? 1 : -1));
    });
  });

  /* Videos: a still poster until the visitor presses play. */
  $$("[data-player]").forEach(function (player) {
    var section = player.closest("section"), title = player.querySelector(".s-player__title");
    function play(id, label) {
      var f = document.createElement("iframe");
      f.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?autoplay=1&rel=0&playsinline=1";
      f.title = label || "YouTube";
      f.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      f.allowFullscreen = true; f.referrerPolicy = "strict-origin-when-cross-origin";
      player.querySelector("iframe, .s-player__poster").replaceWith(f);
    }
    player.addEventListener("click", function (e) {
      var p = e.target.closest(".s-player__poster");
      if (p) play(p.dataset.video, title && title.textContent);
    });
    $$(".s-playlist button", section).forEach(function (b) {
      b.addEventListener("click", function () {
        $$(".s-playlist button", section).forEach(function (x) { x.removeAttribute("aria-current"); });
        b.setAttribute("aria-current", "true");
        if (title) title.textContent = b.dataset.title;
        play(b.dataset.video, b.dataset.title);
      });
    });
  });

  /* Map: on touch screens a tap is needed first, so scrolling past it never gets trapped. */
  $$("[data-map]").forEach(function (map) {
    var shield = map.querySelector("[data-map-unlock]");
    if (shield) shield.addEventListener("click", function () { map.classList.add("is-live"); });
  });

  /* Sample sign quiz (three questions, answers checked in the browser only). */
  var quiz = document.querySelector(".s-quiz");
  if (quiz) {
    var answers = $$("[data-sign]", quiz), order = ["2.1", "2.4", "2.2"], q = 0;
    var verdict = quiz.querySelector(".verdict"), next = quiz.querySelector(".advance");
    var right = function () { return answers.filter(function (b) { return b.dataset.sign === order[q]; })[0]; };
    var label = function (b) { return b.querySelector("span").textContent; };
    function ask() {
      var r = right(), img = quiz.querySelector(".quiz-prompt img");
      img.src = r.dataset.src; img.alt = r.dataset.shape;
      quiz.querySelector("output").textContent = (q + 1) + " / " + order.length;
      quiz.querySelector("progress").value = q;
      answers.forEach(function (b) { b.disabled = false; b.classList.remove("correct", "error"); });
      verdict.textContent = ""; next.disabled = true;
      next.textContent = q === order.length - 1 ? quiz.dataset.retry : quiz.dataset.next;
    }
    answers.forEach(function (b) {
      b.addEventListener("click", function () {
        var r = right();
        answers.forEach(function (x) { x.disabled = true; });
        r.classList.add("correct");
        if (b !== r) b.classList.add("error");
        verdict.textContent = b === r ? verdict.dataset.right : verdict.dataset.wrong + " " + label(r);
        quiz.querySelector("progress").value = q + 1;
        next.disabled = false; next.focus({ preventScroll: true });
      });
    });
    next.addEventListener("click", function () { q = (q + 1) % order.length; ask(); answers[0].focus({ preventScroll: true }); });
  }

  /* Sign-up form: one submission at a time; the success message comes only from the server. */
  $$("form[data-apply]").forEach(function (form) {
    form.addEventListener("submit", function () {
      var b = form.querySelector("button[type=submit]");
      if (form.dataset.sent) return;
      form.dataset.sent = "1";
      b.setAttribute("aria-busy", "true"); b.textContent = b.dataset.sending;
      setTimeout(function () { b.disabled = true; }, 0);
    });
  });
  var done = document.querySelector(".s-alert[data-focus]");
  if (done) done.focus({ preventScroll: true });
})();
