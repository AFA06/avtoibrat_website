(function () {
  "use strict";
  const form = document.getElementById("assignment-form");
  if (!form) return;
  const value = (name) => form.querySelector(`input[name="${name}"]:checked`)?.value;
  const pane = (id, shown) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.hidden = !shown;
    el.querySelectorAll("input, select, textarea, button").forEach((input) => { input.disabled = !shown; });
  };
  const orderInput = form.querySelector('[name="selection_order"]');
  const previewOrder = form.querySelector("[data-selection-preview]");
  let selectionOrder = [];
  try { selectionOrder = JSON.parse(orderInput?.value || "[]"); } catch (error) {}
  if (!Array.isArray(selectionOrder)) selectionOrder = [];
  const testInputs = [...form.querySelectorAll('input[name="bilets"], input[name="topics"]')];
  const selectionKey = (input) => input && ["bilets", "topics"].includes(input.name)
    ? `${input.name === "bilets" ? "bilet" : "topic"}:${input.value}` : null;
  const syncSelectionOrder = () => {
    if (!orderInput) return;
    const selected = new Map(testInputs.filter((input) => input.checked).map((input) => [selectionKey(input), input]));
    selectionOrder = [...new Set(selectionOrder)].filter((key) => selected.has(key));
    selected.forEach((input, key) => { if (!selectionOrder.includes(key)) selectionOrder.push(key); });
    orderInput.value = JSON.stringify(selectionOrder);
    testInputs.forEach((input) => {
      const row = input.closest("[data-choice]");
      let badge = row.querySelector("[data-selection-position]");
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "as-order-badge";
        badge.dataset.selectionPosition = "";
        row.appendChild(badge);
      }
      badge.hidden = !input.checked;
      badge.textContent = input.checked ? String(selectionOrder.indexOf(selectionKey(input)) + 1) : "";
    });
    if (previewOrder) {
      previewOrder.replaceChildren(...selectionOrder.map((key) => {
        const item = document.createElement("li");
        item.dataset.selectionKey = key;
        item.textContent = selected.get(key).closest("[data-choice]").querySelector("[data-choice-label]").textContent;
        return item;
      }));
    }
  };
  const sync = () => {
    syncSelectionOrder();
    const audience = value("audience"), scope = value("recipient_scope"), kind = value("content_type");
    pane("group-field", audience === "group");
    if (!form.querySelector('[name="content_type"]')) return;
    pane("express-settings", audience === "express");
    pane("express-picker", audience === "express" && scope === "selected");
    const hint = document.getElementById("express-all-hint");
    hint.hidden = scope === "selected";
    pane("individual-picker", audience === "individual");
    // The two lists are tabs of one selection: the hidden one keeps its ticks and is sent too.
    document.getElementById("bilets-picker").hidden = kind !== "bilet";
    document.getElementById("topics-picker").hidden = kind !== "topic";
    const picked = [["bilets", "bilet"], ["topics", "mavzu"]]
      .map(([name, label]) => [form.querySelectorAll(`input[name="${name}"]:checked`).length, label])
      .filter(([count]) => count).map(([count, label]) => `${count} ta ${label}`);
    form.querySelector("[data-content-summary]").textContent = picked.length ? `${picked.join(" va ")} tanlandi` : "Testlarni tanlang";
  };
  form.querySelectorAll("[data-picker]").forEach((picker) => {
    const search = picker.querySelector("[data-picker-search]");
    const rows = [...picker.querySelectorAll("[data-choice]")];
    const updateCount = () => { picker.querySelector("[data-picker-count]").textContent = `Tanlandi: ${picker.querySelectorAll('input[type="checkbox"]:checked').length}`; };
    search.addEventListener("input", () => {
      const query = search.value.trim().toLocaleLowerCase();
      rows.forEach((row) => { row.hidden = !(row.querySelector("[data-choice-label]")?.textContent || row.textContent).toLocaleLowerCase().includes(query); });
      picker.querySelector("[data-no-matches]").hidden = !rows.length || rows.some((row) => !row.hidden);
    });
    picker.querySelector("[data-select-visible]").addEventListener("click", () => {
      rows.filter((row) => !row.hidden).forEach((row) => { row.querySelector("input").checked = true; });
      updateCount(); sync();
    });
    picker.querySelector("[data-clear-selection]").addEventListener("click", () => {
      rows.forEach((row) => { row.querySelector("input").checked = false; });
      updateCount(); sync();
    });
    picker.addEventListener("change", updateCount);
    updateCount();
  });
  form.addEventListener("change", (event) => {
    const key = selectionKey(event.target);
    if (key && event.target.checked && !selectionOrder.includes(key)) selectionOrder.push(key);
    sync();
  });
  form.addEventListener("submit", syncSelectionOrder);
  sync();
  // Deadline: presets fill the number and unit; the line under them says when the task will be due.
  const amount = form.querySelector("[name=deadline_amount]");
  const unit = form.querySelector("[name=deadline_unit]");
  const preview = form.querySelector("[data-deadline-preview]");
  const presets = Array.from(form.querySelectorAll(".as-preset"));
  if (amount && unit && preview) {
    const empty = preview.textContent;
    const pad = (n) => String(n).padStart(2, "0");
    const show = () => {
      const n = parseInt(amount.value, 10);
      presets.forEach((b) => b.classList.toggle("is-on", b.dataset.amount === amount.value && b.dataset.unit === unit.value));
      if (!n || n < 1) { preview.textContent = empty; return; }
      const startInput = form.querySelector("[name=start_date]");
      let opens = new Date();
      if (startInput && startInput.value) {
        const day = new Date(startInput.value + "T00:00");
        if (day > opens) opens = day;
      }
      const due = new Date(opens.getTime() + n * (unit.value === "hours" ? 3600e3 : 86400e3));
      preview.textContent = "Topshirish muddati: " + pad(due.getDate()) + "." + pad(due.getMonth() + 1) + "." + due.getFullYear() + " " + pad(due.getHours()) + ":" + pad(due.getMinutes());
    };
    presets.forEach((b) => b.addEventListener("click", () => { amount.value = b.dataset.amount; unit.value = b.dataset.unit; show(); }));
    [amount, unit, form.querySelector("[name=start_date]")].forEach((el) => el && el.addEventListener("input", show));
    unit.addEventListener("change", show);
    show();
  }
  const error = form.querySelector(".has-error") || document.getElementById("form-errors");
  if (error) error.scrollIntoView({block: "center"});
})();
