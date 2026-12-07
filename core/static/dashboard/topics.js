(function () {
  "use strict";

  // Student → Mavzulashtirilgan testlar: search and section filter, and the start sheet of a topic.
  const config = window.TOPIC_TESTS || { quickSize: 20, minutesPerQuestion: 1 };
  const sheet = document.getElementById("tp-sheet");
  const search = document.getElementById("tp-search");
  const noResults = document.getElementById("tp-no-results");
  const groups = Array.from(document.querySelectorAll(".tp-group"));
  const cards = Array.from(document.querySelectorAll(".tp-card"));
  const chips = Array.from(document.querySelectorAll(".tp-chip"));
  const filterStrip = document.querySelector(".tp-filter-strip");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const scrollBehavior = reduceMotion ? "auto" : "smooth";

  if (filterStrip) {
    const filters = document.getElementById("tp-filters");
    const [previous, next] = filterStrip.querySelectorAll("[data-scroll-filters]");
    function updateArrows() {
      previous.hidden = next.hidden = filters.scrollWidth - filterStrip.clientWidth <= 1;
      previous.disabled = filters.scrollLeft <= 1;
      next.disabled = filters.scrollWidth - filters.clientWidth - filters.scrollLeft <= 1;
    }
    for (const arrow of [previous, next]) {
      arrow.addEventListener("click", () => {
        filters.scrollBy({ left: Number(arrow.dataset.scrollFilters) * filters.clientWidth * 0.8, behavior: scrollBehavior });
      });
    }
    filters.addEventListener("scroll", updateArrows, { passive: true });
    new ResizeObserver(updateArrows).observe(filterStrip);
    document.fonts.ready.then(updateArrows);
    updateArrows();
  }

  const resetDialog = document.getElementById("tp-reset-dialog");
  document.getElementById("tp-reset-open").addEventListener("click", () => resetDialog.showModal());
  resetDialog.addEventListener("click", (event) => {
    if (event.target === resetDialog) resetDialog.close();
  });

  // ---------- Filtering ----------
  // Apostrophes come in many shapes in Uzbek text (o‘, o', oʻ); compare without them.
  const normalize = (text) => text.toLowerCase().replace(/[‘’ʻʼ'`]/g, "").replace(/\s+/g, " ").trim();
  cards.forEach((card) => (card.dataset.search = normalize(card.dataset.name)));

  let activeGroup = "";
  let onlyTasks = false;
  const taskOnly = document.querySelector("[data-task-only]");
  if (taskOnly) {
    taskOnly.addEventListener("click", () => {
      onlyTasks = !onlyTasks;
      taskOnly.setAttribute("aria-pressed", String(onlyTasks));
      applyFilter();
    });
  }

  function applyFilter() {
    const query = search ? normalize(search.value) : "";
    let shown = 0;
    groups.forEach((group) => {
      const groupMatches = !activeGroup || group.dataset.group === activeGroup;
      let visible = 0;
      group.querySelectorAll(".tp-card").forEach((card) => {
        const match = groupMatches && (!query || card.dataset.search.includes(query)) && (!onlyTasks || Boolean(card.dataset.task));
        card.hidden = !match;
        visible += match;
      });
      group.hidden = visible === 0;
      shown += visible;
    });
    if (noResults) noResults.hidden = shown > 0;
  }

  if (search) {
    search.addEventListener("input", applyFilter);
    search.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && search.value) {
        search.value = "";
        applyFilter();
      }
    });
    // "/" jumps to the search box, like on most sites with search.
    document.addEventListener("keydown", (event) => {
      if (event.key === "/" && document.activeElement === document.body) {
        event.preventDefault();
        search.focus();
      }
    });
  }

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      activeGroup = chip.dataset.filter;
      chips.forEach((c) => {
        const on = c === chip;
        c.classList.toggle("is-active", on);
        c.setAttribute("aria-selected", on ? "true" : "false");
      });
      chip.scrollIntoView({ block: "nearest", inline: "center", behavior: scrollBehavior });
      applyFilter();
    });
  });

  // ---------- Start sheet ----------
  if (!sheet) return;
  const modes = Object.fromEntries(
    Array.from(sheet.querySelectorAll(".tp-mode")).map((link) => [link.dataset.mode, link])
  );

  function setMode(link, url, count) {
    link.hidden = count === 0 && link.dataset.mode !== "mistakes";
    link.classList.toggle("is-disabled", count === 0);
    link.classList.remove("is-loading");
    if (count) {
      link.href = url;
      link.removeAttribute("aria-disabled");
    } else {
      link.removeAttribute("href");
      link.setAttribute("aria-disabled", "true");
    }
    link.querySelectorAll("[data-count]").forEach((el) => (el.textContent = count));
    link.querySelectorAll("[data-minutes]").forEach((el) => (el.textContent = count * config.minutesPerQuestion));
  }

  function openSheet(card) {
    const total = Number(card.dataset.total);
    const mistakes = Number(card.dataset.mistakes);
    const url = card.dataset.url + "?mode=";

    sheet.querySelector("#tp-sheet-title").textContent = card.dataset.name;
    const taskNote = sheet.querySelector("[data-sheet-task]");
    const taskState = card.dataset.task || "";
    if (taskNote) {
      taskNote.hidden = !taskState;
      taskNote.querySelector("span").textContent = taskState ? taskNote.dataset[taskState] : "";
    }
    sheet.querySelector('[data-stat="total"]').textContent = total;
    sheet.querySelector('[data-stat="learned"]').textContent = card.dataset.learned;
    sheet.querySelector('[data-stat="mistakes"]').textContent = mistakes;

    // A topic with no more questions than a quick test only offers «all questions».
    setMode(modes.quick, url + "quick", total > config.quickSize ? config.quickSize : 0);
    setMode(modes.all, url + "all", total);
    setMode(modes.mistakes, url + "mistakes", mistakes);
    Object.values(modes).forEach((link) => link.classList.toggle("is-task-mode", link.dataset.mode === "all" && (taskState === "todo" || taskState === "ongoing")));
    sheet.querySelector("[data-hint-some]").hidden = mistakes === 0;
    sheet.querySelector("[data-hint-none]").hidden = mistakes > 0;

    sheet.showModal();
    requestAnimationFrame(() => sheet.classList.add("is-open"));
  }

  function closeSheet() {
    if (!sheet.open) return;
    sheet.classList.remove("is-open");
    if (reduceMotion) {
      sheet.close();
      return;
    }
    const panel = sheet.querySelector(".tp-sheet__panel");
    const done = () => {
      panel.removeEventListener("transitionend", done);
      if (!sheet.classList.contains("is-open")) sheet.close();
    };
    panel.addEventListener("transitionend", done);
    setTimeout(done, 350); // in case the transition never fires
  }

  cards.forEach((card) => card.addEventListener("click", () => openSheet(card)));
  sheet.querySelector("[data-close]").addEventListener("click", closeSheet);
  sheet.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeSheet();
  });
  // A click on the dimmed backdrop (the dialog itself, outside the panel) closes the sheet.
  sheet.addEventListener("click", (event) => {
    if (event.target === sheet) closeSheet();
  });

  Object.values(modes).forEach((link) => {
    link.addEventListener("click", (event) => {
      if (!link.getAttribute("href") || link.classList.contains("is-loading")) {
        event.preventDefault();
        return;
      }
      link.classList.add("is-loading");
    });
  });

  // From the dashboard («Ko‘proq xato qilingan mavzular»): ?focus=<topic id> scrolls to that topic and
  // traces its border for a few seconds. It only points the topic out; the start sheet stays closed.
  const focusId = new URLSearchParams(window.location.search).get("focus");
  const focused = focusId && cards.find((card) => card.dataset.topicId === focusId);
  if (focusId) {
    const url = new URL(window.location.href);
    url.searchParams.delete("focus");
    history.replaceState(history.state, "", url.pathname + url.search + url.hash);
  }
  if (focused) {
    focused.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    focused.classList.add("is-spotlight");
    setTimeout(() => focused.classList.remove("is-spotlight"), reduceMotion ? 3000 : 4200);
  }

  // Coming back with the browser's Back button restores the page from cache with the sheet still open.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted && sheet.open) {
      sheet.classList.remove("is-open");
      sheet.close();
    }
  });
})();
