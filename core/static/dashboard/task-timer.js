/* Vazifalar: live countdown to each task's deadline. After it the task stays open; the timer says it ended. */
(function () {
  if (window.__taskTimer) clearInterval(window.__taskTimer);
  const pad = (n) => String(n).padStart(2, "0");
  function tick() {
    const timers = document.querySelectorAll(".tk-timer[data-due]");
    if (!timers.length) { clearInterval(window.__taskTimer); window.__taskTimer = null; return; }
    const now = Date.now();
    timers.forEach((el) => {
      if (el.dataset.done === "1") return;   // finished work: the deadline date stays as it is
      const left = Math.floor((new Date(el.dataset.due).getTime() - now) / 1000);
      const label = el.querySelector(".tk-timer__label");
      const value = el.querySelector(".tk-timer__value");
      if (left <= 0) {
        el.classList.add("is-over");
        label.textContent = el.dataset.over;
        value.textContent = el.querySelector(".tk-timer__due").textContent;
        return;
      }
      const days = Math.floor(left / 86400);
      const rest = left % 86400;
      const clock = pad(Math.floor(rest / 3600)) + ":" + pad(Math.floor(rest % 3600 / 60)) + ":" + pad(rest % 60);
      label.textContent = el.dataset.left;
      value.textContent = (days ? days + " " + el.dataset.day + " " : "") + clock;
      el.classList.toggle("is-urgent", left < 3 * 3600);
    });
  }
  tick();
  window.__taskTimer = setInterval(tick, 1000);
})();
