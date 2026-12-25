/* AvtoIbrat homepage behaviour for the sections after the driving film.
   Everything enhances markup that already works without JavaScript. The film (.s-drive) is never touched. */
(function () {
  "use strict";
  var doc = document.documentElement;
  doc.classList.add("js");
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* Reveal: only switched on here, so content stays visible if this script never runs. */
  if ("IntersectionObserver" in window && !still) {
    var targets = $$("main [data-reveal]").filter(function (el) { return !el.closest(".s-drive"); });
    targets.forEach(function (el) {
      var group = el.parentElement ? $$(":scope > [data-reveal]", el.parentElement) : [];
      var i = group.indexOf(el);
      if (i > 0) el.style.setProperty("--d", Math.min(i, 6) * 70 + "ms");
    });
    doc.classList.add("lx-on");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    targets.forEach(function (el) { io.observe(el); });
  }

  /* Courses: ARIA tabs, a sliding underline and direction-aware vehicle entrance. */
  var plates = $$(".s-plates [role=tab]"), bar = document.querySelector(".s-plates__bar");
  var coursesSection = document.querySelector(".s-courses"), current = 0;
  function moveBar(tab) {
    if (!bar || !tab) return;
    bar.style.width = tab.offsetWidth - 18 + "px";
    bar.style.transform = "translateX(" + tab.offsetLeft + "px)";
  }
  function selectPlate(tab, focus) {
    var next = plates.indexOf(tab), fromLeft = next < current;
    plates.forEach(function (t, i) {
      var on = t === tab, panel = document.getElementById(t.getAttribute("aria-controls"));
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      if (!panel) return;
      panel.hidden = !on;
      panel.classList.remove("is-entering", "from-left");
      if (on && !still && next !== current) { void panel.offsetWidth; panel.classList.add("is-entering"); if (fromLeft) panel.classList.add("from-left"); }
    });
    current = next;
    if (coursesSection) coursesSection.dataset.active = tab.dataset.plate;
    moveBar(tab);
    if (focus) tab.focus();
  }
  plates.forEach(function (tab, i) {
    tab.addEventListener("click", function () { selectPlate(tab); });
    tab.addEventListener("keydown", function (e) {
      var n = plates.length, j = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") j = (i + 1) % n;
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") j = (i - 1 + n) % n;
      else if (e.key === "Home") j = 0; else if (e.key === "End") j = n - 1;
      if (j !== null) { e.preventDefault(); selectPlate(plates[j], true); }
    });
  });
  if (plates.length) {
    var wanted = (location.hash.match(/^#course-(\w+)$/) || [])[1];
    var first = plates.filter(function (t) { return t.dataset.plate === wanted; })[0] || plates[0];
    current = plates.indexOf(first);
    selectPlate(first);
    window.addEventListener("resize", function () { moveBar(plates[current]); });
    if (document.fonts) document.fonts.ready.then(function () { moveBar(plates[current]); });
  }

  /* Team filter. */
  $$(".s-tabs").forEach(function (group) {
    var people = $$(".s-person", group.closest("section"));
    group.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-filter]");
      if (!b) return;
      $$("button", group).forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      people.forEach(function (p) {
        p.hidden = b.dataset.filter !== "all" && p.dataset.role !== b.dataset.filter;
        p.classList.add("is-in");
      });
    });
  });

  /* Wall of fame: «show all», and a lightbox with previous/next, arrow keys and focus return. */
  var wall = document.querySelector(".s-wall"), more = document.querySelector("[data-more-toggle]");
  if (more && wall) more.addEventListener("click", function () {
    wall.classList.add("is-all"); $$(".s-shot[data-more]", wall).forEach(function (s) { s.classList.add("is-in"); });
    more.parentElement.remove();
  });
  var box = document.querySelector(".s-lightbox");
  if (box && typeof box.showModal === "function") {
    var shots = $$(".s-shot__open"), at = 0, opener = null;
    var visible = function () { return shots.filter(function (b) { return b.offsetParent !== null; }); };
    function fill(b, animate) {
      var list = visible(); at = list.indexOf(b);
      var img = box.querySelector(".s-lightbox__photo img");
      box.querySelector(".s-lightbox__photo").hidden = !b.dataset.photo;
      img.src = b.dataset.photo || ""; img.alt = b.dataset.name;
      box.querySelector("h3").textContent = b.dataset.name;
      box.querySelector(".s-lightbox__meta").textContent = b.dataset.meta;
      box.querySelector(".s-lightbox__achievement").textContent = b.dataset.text;
      box.querySelector(".s-lightbox__quote").textContent = b.dataset.quote ? "«" + b.dataset.quote + "»" : "";
      box.querySelector(".s-lightbox__count").textContent = (at + 1) + " / " + list.length;
      box.querySelector(".s-lightbox__nav").hidden = list.length < 2;
      if (animate && !still) { box.classList.remove("is-swapping"); void box.offsetWidth; box.classList.add("is-swapping"); }
    }
    function step(d) { var list = visible(); fill(list[(at + d + list.length) % list.length], true); }
    shots.forEach(function (b) {
      b.addEventListener("click", function () { opener = b; fill(b); box.showModal(); });
    });
    box.addEventListener("click", function (e) {
      if (e.target === box) box.close();
      var nav = e.target.closest("[data-lb]"); if (nav) step(nav.dataset.lb === "next" ? 1 : -1);
    });
    box.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
    });
    box.addEventListener("close", function () { var list = visible(); var target = list[at] || opener; if (target) target.focus({ preventScroll: true }); });
  }

  /* Reviews: one featured voice; people buttons and arrows switch it with a short crossfade. */
  $$("[data-voices]").forEach(function (stage) {
    var voices = $$(".s-voice", stage), frame = stage.querySelector(".s-voices__frame");
    var people = $$("[data-voice-to]", stage), count = stage.querySelector(".s-voices__count b"), at = 0;
    if (voices.length < 2) return;
    function show(i, animate) {
      var next = (i + voices.length) % voices.length, fromLeft = next < at;
      var h = frame.offsetHeight;
      voices.forEach(function (v, j) { v.hidden = j !== next; v.classList.remove("is-shown", "from-left"); });
      people.forEach(function (p, j) { if (j === next) p.setAttribute("aria-current", "true"); else p.removeAttribute("aria-current"); });
      if (count) count.textContent = next + 1;
      if (animate && !still) {
        voices[next].classList.add("is-shown"); if (fromLeft) voices[next].classList.add("from-left");
        var to = frame.scrollHeight; frame.style.height = h + "px"; void frame.offsetWidth; frame.style.height = to + "px";
        setTimeout(function () { frame.style.height = ""; }, 320);
      }
      at = next;
    }
    show(0);
    stage.addEventListener("click", function (e) {
      var b = e.target.closest("[data-voice]"), p = e.target.closest("[data-voice-to]");
      if (b) show(at + (b.dataset.voice === "next" ? 1 : -1), true);
      if (p) show(+p.dataset.voiceTo, true);
    });
  });

  /* Videos: a still poster until the visitor presses play. */
  $$("[data-player]").forEach(function (player) {
    var section = player.closest("section"), title = player.querySelector("[data-player-title]");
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

  /* Journey: the road fills as the section scrolls past (no pinning, no scroll hijacking). */
  var route = document.querySelector("[data-route]");
  if (route) {
    var fillEl = route.querySelector(".s-route__fill"), stops = $$(".s-route__stops li", route), ticking = false;
    function paint() {
      ticking = false;
      var r = route.getBoundingClientRect(), mid = window.innerHeight * 0.6;
      var p = Math.max(0, Math.min(1, (mid - r.top) / r.height));
      fillEl.style.setProperty("--p", (p * 100).toFixed(1) + "%");
      stops.forEach(function (li) { var d = li.querySelector(".s-route__dot").getBoundingClientRect(); li.classList.toggle("is-passed", d.top + d.height / 2 < mid); });
    }
    if (still) { fillEl.style.setProperty("--p", "100%"); stops.forEach(function (li) { li.classList.add("is-passed"); }); }
    else {
      window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(paint); } }, { passive: true });
      paint();
    }
  }

  /* Map: on touch screens a tap is needed first, so scrolling past it never gets trapped. */
  $$("[data-map]").forEach(function (map) {
    var shield = map.querySelector("[data-map-unlock]");
    if (shield) shield.addEventListener("click", function () { map.classList.add("is-live"); });
  });

  /* Sample sign quiz: three questions, checked in the browser, with a result at the end. */
  var quiz = document.querySelector(".s-quiz");
  if (quiz) {
    var answers = $$("[data-sign]", quiz), order = ["2.1", "2.4", "2.2"], q = 0, right = 0;
    var verdict = quiz.querySelector(".verdict"), next = quiz.querySelector(".advance"), done = quiz.querySelector(".s-quiz__done");
    var answer = function () { return answers.filter(function (b) { return b.dataset.sign === order[q]; })[0]; };
    var label = function (b) { return b.querySelector("span").textContent; };
    function ask() {
      var r = answer(), img = quiz.querySelector(".s-quiz__prompt img");
      img.src = r.dataset.src; img.alt = r.dataset.shape;
      quiz.querySelector("output").textContent = (q + 1) + " / " + order.length;
      quiz.querySelector("progress").value = q;
      answers.forEach(function (b) { b.disabled = false; b.classList.remove("correct", "error"); b.removeAttribute("aria-describedby"); });
      verdict.textContent = ""; next.disabled = true; done.hidden = true;
      next.textContent = quiz.dataset.next;
      if (!still) { quiz.classList.remove("is-swapping"); void quiz.offsetWidth; quiz.classList.add("is-swapping"); }
    }
    answers.forEach(function (b) {
      b.addEventListener("click", function () {
        var r = answer();
        answers.forEach(function (x) { x.disabled = true; });
        r.classList.add("correct");
        if (b !== r) b.classList.add("error"); else right += 1;
        verdict.textContent = b === r ? verdict.dataset.right : verdict.dataset.wrong + " " + label(r);
        quiz.querySelector("progress").value = q + 1;
        var last = q === order.length - 1;
        if (last) { done.hidden = false; done.querySelector(".s-quiz__score").textContent = verdict.dataset.score + ": " + right + " / " + order.length; }
        next.textContent = last ? quiz.dataset.retry : quiz.dataset.next;
        next.disabled = false; next.focus({ preventScroll: true });
      });
    });
    next.addEventListener("click", function () {
      if (q === order.length - 1) right = 0;
      q = (q + 1) % order.length; ask(); answers[0].focus({ preventScroll: true });
    });
  }

  /* FAQ: smooth open and close on top of native <details>, so keyboard and no-JS behaviour stay native. */
  $$("[data-accordion] details").forEach(function (d) {
    var s = d.querySelector("summary"), a = d.querySelector(".s-qa__a");
    if (!a || still) return;
    s.addEventListener("click", function (e) {
      e.preventDefault();
      if (d.open) {
        a.style.height = a.scrollHeight + "px"; void a.offsetHeight;
        a.style.transition = "height .3s cubic-bezier(.16,1,.3,1)"; a.style.height = "0px";
        setTimeout(function () { d.open = false; a.style.height = a.style.transition = ""; }, 300);
      } else {
        d.open = true; var h = a.scrollHeight; a.style.height = "0px"; void a.offsetHeight;
        a.style.transition = "height .35s cubic-bezier(.16,1,.3,1)"; a.style.height = h + "px";
        setTimeout(function () { a.style.height = a.style.transition = ""; }, 350);
      }
    });
  });

  var applicationPanel = document.querySelector("#apply .s-form");
  function showApplicationFeedback(target) {
    if (!target) return;
    applicationPanel.classList.add("is-in");
    target.focus({ preventScroll: true });
    (target.closest(".s-field") || target).scrollIntoView({ block: "nearest", behavior: "instant" });
  }
  if (applicationPanel) {
    showApplicationFeedback(applicationPanel.querySelector("[data-focus], [aria-invalid='true']"));
    applicationPanel.addEventListener("submit", async function (event) {
      var form = event.target;
      if (!form.matches("form[data-apply]") || !window.fetch) return;
      event.preventDefault();
      var button = form.querySelector("button[type=submit]");
      if (button.disabled) return;
      var originalLabel = button.textContent;
      var sendError = form.querySelector("[data-send-error]");
      sendError.hidden = true;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.textContent = button.dataset.sending;
      try {
        var response = await fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: { Accept: "application/json" }
        });
        if (!response.ok && response.status !== 400) throw new Error("Submission failed");
        var result = await response.json();
        if (typeof result.html !== "string") throw new Error("Missing form response");
        applicationPanel.innerHTML = result.html;
        showApplicationFeedback(applicationPanel.querySelector("[data-focus], [aria-invalid='true']"));
      } catch {
        button.disabled = false;
        button.removeAttribute("aria-busy");
        button.textContent = originalLabel;
        sendError.hidden = false;
        showApplicationFeedback(sendError.firstElementChild);
      }
    });
  }
})();
