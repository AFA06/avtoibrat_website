/* Teacher form: presets, per-section «all» switch, «needs» rules (an action turns its view on; turning a view
   off turns its actions off), live counters, and a warning when a group is moved from another teacher. */
(function () {
  "use strict";
  var form = document.querySelector("[data-teacher-form]");
  if (!form) return;
  var boxes = Array.prototype.slice.call(form.querySelectorAll('input[name="permissions"]'));
  var byCode = {};
  boxes.forEach(function (b) { byCode[b.value] = b; });
  var count = form.querySelector("[data-perm-count]");

  function enforce(changed) {
    if (changed && changed.checked && changed.dataset.needs && byCode[changed.dataset.needs]) byCode[changed.dataset.needs].checked = true;
    if (changed && !changed.checked) boxes.forEach(function (b) { if (b.dataset.needs === changed.value) b.checked = false; });
  }
  function refresh() {
    count.textContent = boxes.filter(function (b) { return b.checked; }).length;
    form.querySelectorAll("[data-section]").forEach(function (sec) {
      var inner = sec.querySelectorAll('input[name="permissions"]'), on = 0;
      inner.forEach(function (b) { if (b.checked) on++; });
      var all = sec.querySelector("[data-section-all]");
      all.checked = on === inner.length; all.indeterminate = on > 0 && on < inner.length;
      sec.classList.toggle("is-on", on > 0);
    });
    form.querySelector("[data-group-count]").textContent = form.querySelectorAll('input[name="groups"]:checked').length;
    form.querySelectorAll('[data-preset]').forEach(function (btn) {
      var want = btn.dataset.preset ? btn.dataset.preset.split(",") : [];
      var same = boxes.every(function (b) { return b.checked === (want.indexOf(b.value) !== -1); });
      btn.classList.toggle("is-on", same);
    });
  }

  boxes.forEach(function (b) { b.addEventListener("change", function () { enforce(b); refresh(); }); });
  form.querySelectorAll("[data-section-all]").forEach(function (all) {
    all.addEventListener("change", function () {
      all.closest("[data-section]").querySelectorAll('input[name="permissions"]').forEach(function (b) { b.checked = all.checked; });
      refresh();
    });
  });
  form.querySelectorAll("[data-preset]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var want = btn.dataset.preset ? btn.dataset.preset.split(",") : [];
      boxes.forEach(function (b) { b.checked = want.indexOf(b.value) !== -1; });
      refresh();
    });
  });
  form.querySelectorAll('input[name="groups"]').forEach(function (g) {
    g.addEventListener("change", function () { g.closest(".tc-group").classList.toggle("is-on", g.checked); refresh(); });
    g.closest(".tc-group").classList.toggle("is-on", g.checked);
  });
  refresh();
})();
