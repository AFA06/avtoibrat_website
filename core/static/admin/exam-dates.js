/* Admin → Imtihon sanasi form: audience fields, quick dates, student search and the live student-view preview. */
(function () {
  "use strict";
  const form = document.querySelector("[data-ed-form]");
  if (!form) return;
  const when = form.querySelector("#id_exam_at");
  const preview = document.querySelector("[data-ed-preview]");
  const P = (k) => preview && preview.querySelector(`[data-p="${k}"]`);
  const pad = (n) => String(n).padStart(2, "0");

  // audience → show only the matching picker
  function syncAudience() {
    const value = (form.querySelector("[data-audience]:checked") || {}).value;
    form.querySelectorAll("[data-for]").forEach((el) => { el.hidden = el.dataset.for !== value; });
  }
  form.querySelectorAll("[data-audience]").forEach((r) => r.addEventListener("change", syncAudience));
  syncAudience();

  // quick dates keep the chosen time (default 09:00)
  form.querySelectorAll(".ed-quick [data-days]").forEach((btn) => btn.addEventListener("click", () => {
    const time = (when.value.split("T")[1] || "09:00").slice(0, 5);
    const d = new Date(); d.setDate(d.getDate() + Number(btn.dataset.days));
    when.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${time}`;
    when.dispatchEvent(new Event("input"));
  }));

  // student search filters the select's options
  form.querySelectorAll("[data-filter]").forEach((input) => {
    const select = form.querySelector(input.dataset.filter);
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      [...select.options].forEach((o, i) => { if (i) o.hidden = q && !o.text.toLowerCase().includes(q); });
    });
  });

  // live preview, with the same heat levels as the student dashboard
  const HEAT = [[1, "inferno", "Ertaga yoki bugun — gulxan! Eng kuchli olov."], [7, "blaze", "Oxirgi hafta — alanga."],
                [30, "flame", "8–30 kun — olov yonmoqda."], [Infinity, "ember", "30 kundan ko‘p — cho‘g‘, kun yaqinlashgan sari kuchayadi."]];
  function render() {
    if (!preview) return;
    const kind = form.querySelector("input[name=kind]:checked");
    P("kind").textContent = kind ? kind.dataset.label : "";
    const target = when.value ? new Date(when.value) : null;
    if (!target || isNaN(target)) { P("days").textContent = "—"; P("when").textContent = "Sana tanlanmagan"; return; }
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const day = new Date(target); day.setHours(0, 0, 0, 0);
    const days = Math.round((day - today) / 86400000);
    P("days").textContent = days === 0 ? "BUGUN" : days < 0 ? "—" : String(days);
    P("unit").textContent = days === 0 ? "imtihon kuni" : days < 0 ? "o‘tib ketgan" : "kun qoldi";
    P("when").textContent = `${pad(target.getDate())}.${pad(target.getMonth() + 1)}.${target.getFullYear()} · ${pad(target.getHours())}:${pad(target.getMinutes())}`;
    const [, level, text] = HEAT.find(([max]) => days <= max);
    preview.className = `xc xc--${level}`;
    P("heat").textContent = days < 0 ? "O‘tib ketgan kunni tanlab bo‘lmaydi." : text;
    const left = Math.max(0, target - Date.now()), s = Math.floor(left / 1000);
    P("d").textContent = String(Math.floor(s / 86400)); P("h").textContent = pad(Math.floor(s / 3600) % 24);
    P("m").textContent = pad(Math.floor(s / 60) % 60); P("s").textContent = pad(s % 60);
  }
  form.addEventListener("input", render);
  form.addEventListener("change", render);
  render();
  setInterval(render, 1000);
})();
