/* Admin news form: language tabs, picture pick / drop with preview, live student-card preview, schedule label. */
(function () {
  "use strict";
  var form = document.querySelector("[data-news-form]");
  if (!form) return;

  // Language tabs (open the one with errors first)
  var tabs = form.querySelectorAll("[data-lang]"), panes = form.querySelectorAll("[data-lang-pane]");
  function showLang(lang) {
    tabs.forEach(function (t) { t.classList.toggle("is-on", t.dataset.lang === lang); });
    panes.forEach(function (p) { p.hidden = p.dataset.langPane !== lang; });
  }
  tabs.forEach(function (t) { t.addEventListener("click", function () { showLang(t.dataset.lang); }); });
  var withError = Array.prototype.find.call(panes, function (p) { return p.querySelector(".has-error"); });
  if (withError) showLang(withError.dataset.langPane);

  // Picture
  var input = form.querySelector('input[type="file"][name="image"]');
  var drop = form.querySelector("[data-drop]"), preview = form.querySelector("[data-preview]");
  var pvImg = form.querySelector("[data-pv-img]"), remove = form.querySelector(".nwa-remove");
  var removeBox = remove && remove.querySelector("input");
  function showFile(file) {
    if (!file || !/^image\//.test(file.type)) return;
    var url = URL.createObjectURL(file);
    preview.src = url; preview.hidden = false; pvImg.src = url; pvImg.hidden = false;
    drop.classList.add("has-image");
    if (remove) { remove.hidden = false; removeBox.checked = false; }
  }
  form.querySelector("[data-pick]").addEventListener("click", function () { input.click(); });
  input.addEventListener("change", function () { showFile(input.files[0]); });
  ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("is-drag"); }); });
  ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("is-drag"); }); });
  drop.addEventListener("drop", function (e) {
    var file = e.dataTransfer.files[0];
    if (!file) return;
    var dt = new DataTransfer(); dt.items.add(file); input.files = dt.files;
    showFile(file);
  });
  if (removeBox) removeBox.addEventListener("change", function () {
    var off = removeBox.checked;
    preview.hidden = off; pvImg.hidden = off; drop.classList.toggle("has-image", !off);
    if (off) input.value = "";
  });

  // Live preview
  var title = form.querySelector("#id_title"), body = form.querySelector("#id_body"), when = form.querySelector("#id_published_at");
  var pvTitle = form.querySelector("[data-pv-title]"), pvBody = form.querySelector("[data-pv-body]");
  var pvDate = form.querySelector("[data-pv-date]"), pvTag = form.querySelector("[data-pv-tag]"), pvCover = form.querySelector("[data-pv-cover]");
  var publish = form.querySelector("[data-publish-label] span");
  function pad(n) { return ("0" + n).slice(-2); }
  function refresh() {
    pvTitle.textContent = title.value.trim() || "Sarlavha";
    var text = body.value.replace(/\s+/g, " ").trim();
    pvBody.textContent = text.length > 140 ? text.slice(0, 137) + "…" : text;
    var picked = form.querySelector('input[name="category"]:checked');
    var label = picked ? picked.parentElement.textContent.trim() : "";
    pvTag.textContent = label;
    pvCover.className = "nwa-preview__cover " + (picked ? picked.parentElement.className.match(/nwa-tone--\w+/)[0] : "");
    var d = when.value ? new Date(when.value) : new Date();
    pvDate.textContent = pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + d.getFullYear();
    publish.textContent = when.value && d.getTime() > Date.now() + 60000 ? "Rejalashtirish" : "E’lon qilish";
  }
  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);
  refresh();
})();
