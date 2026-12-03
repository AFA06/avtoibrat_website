/* Dashboard news strip: 3 / 2 / 1 cards per view (CSS decides), arrows, dots, swipe (native scroll-snap)
   and a gentle autoplay that stops on hover, focus, touch or when the tab is hidden. */
(function () {
  "use strict";
  document.querySelectorAll("[data-carousel]").forEach(function (box) {
    if (box.dataset.ready) return;
    box.dataset.ready = "1";
    var track = box.querySelector(".nc-track"), dots = box.querySelector(".nc-dots");
    var prev = box.querySelector("[data-prev]"), next = box.querySelector("[data-next]");
    var cards = Array.prototype.slice.call(track.children);
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var timer = null, paused = false;

    function perView() {
      var w = cards[0] ? cards[0].getBoundingClientRect().width : 1;
      return Math.max(1, Math.round((track.clientWidth + 16) / (w + 16)));
    }
    function pages() { return Math.max(1, Math.ceil(cards.length / perView())); }
    function page() {
      var max = track.scrollWidth - track.clientWidth;
      if (max <= 2) return 0;
      return Math.round((track.scrollLeft / max) * (pages() - 1));
    }
    function go(n) {
      var total = pages();
      n = (n + total) % total;
      var card = cards[Math.min(n * perView(), cards.length - 1)];
      track.scrollTo({ left: card.offsetLeft - track.offsetLeft, behavior: reduce ? "auto" : "smooth" });
    }
    function drawDots() {
      var total = pages();
      box.querySelector(".nc-tools").style.visibility = total > 1 ? "" : "hidden";
      dots.hidden = total < 2;
      dots.innerHTML = "";
      for (var i = 0; i < total; i++) {
        var b = document.createElement("button");
        b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-label", (i + 1) + " / " + total);
        b.addEventListener("click", go.bind(null, i));
        dots.appendChild(b);
      }
      sync();
    }
    function sync() {
      var p = page(), total = pages();
      Array.prototype.forEach.call(dots.children, function (d, i) {
        d.classList.toggle("is-on", i === p); d.setAttribute("aria-selected", i === p ? "true" : "false");
      });
      prev.disabled = total < 2; next.disabled = total < 2;
    }
    function play() {
      stop();
      if (reduce || paused || pages() < 2) return;
      timer = setInterval(function () { if (!document.hidden && document.body.contains(box)) go(page() + 1); else if (!document.body.contains(box)) stop(); }, 6000);
    }
    function stop() { if (timer) clearInterval(timer); timer = null; }

    prev.addEventListener("click", function () { go(page() - 1); play(); });
    next.addEventListener("click", function () { go(page() + 1); play(); });
    var scrollEnd;
    track.addEventListener("scroll", function () { clearTimeout(scrollEnd); scrollEnd = setTimeout(sync, 80); }, { passive: true });
    track.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { e.preventDefault(); go(page() + 1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); go(page() - 1); }
    });
    ["mouseenter", "focusin", "touchstart"].forEach(function (ev) { box.addEventListener(ev, function () { paused = true; stop(); }, { passive: true }); });
    ["mouseleave", "focusout"].forEach(function (ev) { box.addEventListener(ev, function () { paused = false; play(); }); });
    var resized;
    window.addEventListener("resize", function () { clearTimeout(resized); resized = setTimeout(function () { drawDots(); play(); }, 150); });
    drawDots();
    play();
  });
})();
