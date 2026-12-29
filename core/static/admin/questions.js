(function () {
  "use strict";

  // --- Answer rows: add, remove, renumber keys and radio values ---
  function renumber(list) {
    list.querySelectorAll(".qs-answer").forEach((row, index) => {
      row.querySelector(".qs-key").textContent = `F${index + 1}`;
      row.querySelector("input[type=radio]").value = index;
    });
    refresh(list);
  }

  // What is missing in an answer list: at least two filled rows and one of them marked «To‘g‘ri».
  function problemOf(list) {
    const rows = Array.from(list.querySelectorAll(".qs-answer"));
    const filled = rows.filter((row) => Array.from(row.querySelectorAll("input[type=text]")).some((i) => i.value.trim()));
    const correct = rows.findIndex((row) => row.querySelector("input[type=radio]").checked);
    if (filled.length < 2) return "Kamida 2 ta javob yozing.";
    if (correct < 0 || !filled.includes(rows[correct])) return "To‘g‘ri javob qatoridagi «To‘g‘ri» tugmasini bosing.";
    return "";
  }

  function refresh(list) {
    const status = document.querySelector(`[data-status="${list.dataset.list}"]`);
    const rows = Array.from(list.querySelectorAll(".qs-answer"));
    const correct = rows.findIndex((row) => row.querySelector("input[type=radio]").checked);
    const problem = problemOf(list);
    list.classList.remove("has-problem");
    status.className = `qs-status ${problem ? "is-warn" : "is-ok"}`;
    status.textContent = problem || `✓ To‘g‘ri javob: F${correct + 1}`;
  }

  document.querySelectorAll("[data-list]").forEach((list) => {
    list.addEventListener("input", () => refresh(list));
    list.addEventListener("change", () => refresh(list));
    refresh(list);
  });

  const form = document.getElementById("question-form");
  if (form) {
    form.addEventListener("submit", (event) => {
      const broken = Array.from(document.querySelectorAll("[data-list]")).filter((list) => problemOf(list));
      if (!broken.length) return;
      event.preventDefault();
      broken.forEach((list) => list.classList.add("has-problem"));
      broken[0].scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  // --- List: changing only a question's picture uploads it straight away ---
  const imageDialog = document.getElementById("question-image-dialog");
  if (typeof imageDialog?.showModal === "function") {
    const preview = imageDialog.querySelector("img");
    document.addEventListener("click", (event) => {
      const link = event.target.closest("[data-question-image]");
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      preview.src = link.href;
      imageDialog.showModal();
    });
    imageDialog.addEventListener("click", (event) => {
      if (event.target === imageDialog || event.target === preview) imageDialog.close();
    });
    imageDialog.addEventListener("close", () => preview.removeAttribute("src"));
  }

  document.addEventListener("change", (event) => {
    const input = event.target.closest("[data-quick-picture]");
    if (!input || !input.files.length) return;
    const pic = input.closest(".qs-pic");
    pic.classList.add("is-busy");
    pic.requestSubmit();
  });

  // Keep the search input mounted so typing and the caret survive result updates.
  let updateTopicLabels = () => {};
  const searchForm = document.querySelector("[data-question-search]");
  if (searchForm) {
    const results = document.querySelector("[data-question-results]");
    const searchStatus = document.querySelector("[data-search-status]");
    const clearLink = searchForm.querySelector("[data-question-clear]");
    const searchInput = searchForm.elements.q;
    const createLink = document.querySelector("[data-question-create]");
    const syncCreateLink = () => {
      if (!createLink) return;
      const url = new URL(createLink.href);
      url.search = "";
      const bilet = searchForm.elements.bilet.value;
      if (bilet) url.searchParams.set("kategoriya", bilet);
      createLink.href = url;
    };
    syncCreateLink();
    let debounce = null;
    let controller = null;
    let revision = 0;
    const cancelPending = () => {
      clearTimeout(debounce);
      controller?.abort();
      revision += 1;
    };
    const searchUrl = () => {
      const url = new URL(searchForm.action || location.href);
      url.search = new URLSearchParams(new FormData(searchForm)).toString();
      return url;
    };
    const loadResults = async (url) => {
      syncCreateLink();
      cancelPending();
      const requestRevision = revision;
      controller = new AbortController();
      results.setAttribute("aria-busy", "true");
      searchStatus.hidden = false;
      searchStatus.textContent = "Qidirilmoqda…";
      try {
        const response = await fetch(url, { signal: controller.signal, credentials: "same-origin" });
        if (!response.ok) throw new Error(String(response.status));
        const html = new DOMParser().parseFromString(await response.text(), "text/html");
        if (requestRevision !== revision) return;
        const nextResults = html.querySelector("[data-question-results]");
        if (!nextResults) {
          if (response.redirected) { location.assign(response.url); return; }
          throw new Error("Missing question results");
        }
        results.replaceChildren(...nextResults.childNodes);
        clearLink.hidden = !Array.from(new URL(url).searchParams.entries()).some(([key, value]) => key !== "page" && value);
        history.replaceState(null, "", url);
        updateTopicLabels();
        searchStatus.hidden = true;
      } catch (error) {
        if (error.name === "AbortError" || requestRevision !== revision) return;
        searchStatus.textContent = "Qidiruv yuklanmadi. Qidirish tugmasini bosib qayta urinib ko‘ring.";
      } finally {
        if (requestRevision === revision) results.removeAttribute("aria-busy");
      }
    };
    searchInput.addEventListener("input", (event) => {
      cancelPending();
      results.removeAttribute("aria-busy");
      searchStatus.hidden = true;
      if (!event.isComposing) debounce = setTimeout(() => loadResults(searchUrl()), 250);
    });
    searchInput.addEventListener("compositionend", () => {
      cancelPending();
      debounce = setTimeout(() => loadResults(searchUrl()), 250);
    });
    searchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      loadResults(searchUrl());
    });
    searchForm.addEventListener("change", (event) => {
      if (event.target.matches("select")) loadResults(searchUrl());
    });
    clearLink.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      searchInput.value = "";
      searchForm.querySelectorAll("select[name]").forEach((select) => { select.value = ""; });
      loadResults(new URL(clearLink.href));
    });
    results.addEventListener("click", (event) => {
      const link = event.target.closest(".sd-pager a");
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      loadResults(new URL(link.href));
    });
  }

  document.querySelectorAll("[data-add]").forEach((button) => {
    button.addEventListener("click", () => {
      const list = document.querySelector(`[data-list="${button.dataset.add}"]`);
      if (list.children.length >= Number(list.dataset.limit)) return;
      const row = list.lastElementChild.cloneNode(true);
      row.querySelectorAll("input[type=text]").forEach((input) => (input.value = ""));
      row.querySelector("input[type=hidden]").value = "";
      row.querySelector("input[type=radio]").checked = false;
      list.appendChild(row);
      renumber(list);
      row.querySelector("input[type=text]").focus();
      button.disabled = list.children.length >= Number(list.dataset.limit);
    });
  });

  document.querySelectorAll("[data-list]").forEach((list) => {
    list.addEventListener("click", (event) => {
      const remove = event.target.closest("[data-remove]");
      if (!remove) return;
      const row = remove.closest(".qs-answer");
      if (list.children.length > 2) {
        row.remove();
      } else {
        row.querySelectorAll("input[type=text]").forEach((input) => (input.value = ""));
        row.querySelector("input[type=radio]").checked = false;
      }
      renumber(list);
      document.querySelector(`[data-add="${list.dataset.list}"]`).disabled = false;
    });
  });

  // --- Topic checkboxes: search, "only ticked" view and a live count ---
  const filter = document.querySelector("[data-topic-filter]");
  const topicList = document.querySelector("[data-topic-list]");
  const onlyBtn = document.querySelector("[data-topic-only]");
  const countEl = document.querySelector("[data-topic-count]");
  const emptyEl = document.querySelector("[data-topic-empty]");
  const topicLanguage = document.querySelector("[data-topic-language]");
  const topicLabels = JSON.parse(document.getElementById("question-topic-labels")?.textContent || "{}");
  function refreshTopics() {
    if (!topicList) return;
    const needle = filter ? filter.value.trim().toLowerCase() : "";
    const only = onlyBtn && onlyBtn.getAttribute("aria-pressed") === "true";
    let shown = 0, ticked = 0;
    topicList.querySelectorAll(".qs-check").forEach((row) => {
      const input = row.querySelector("input");
      if (input.checked) ticked += 1;
      const names = Object.values(topicLabels[input.value]?.topic || {});
      const matches = !needle || names.some((name) => name.toLowerCase().includes(needle));
      const hide = !matches || (only && !input.checked);
      row.hidden = Boolean(hide);
      if (!hide) shown += 1;
    });
    if (countEl) {
      countEl.textContent = `${ticked} ta tanlangan`;
      countEl.classList.toggle("is-on", ticked > 0);
    }
    if (emptyEl) {
      emptyEl.textContent = only && !needle ? "Hali mavzu tanlanmagan." : "Bunday mavzu topilmadi.";
      emptyEl.hidden = shown > 0;
    }
  }
  if (filter) filter.addEventListener("input", refreshTopics);
  if (onlyBtn) onlyBtn.addEventListener("click", () => {
    onlyBtn.setAttribute("aria-pressed", onlyBtn.getAttribute("aria-pressed") === "true" ? "false" : "true");
    refreshTopics();
  });
  if (topicList) topicList.addEventListener("change", refreshTopics);

  // --- The main topic needs no second tick among the extra ones ---
  const main = document.getElementById("id_mavzu");
  const boxes = Array.from(document.querySelectorAll("[data-topic-list] input[type=checkbox]"));
  if (topicLanguage) {
    const key = "avtoibrat.admin.topic-language";
    updateTopicLabels = () => {
      const language = topicLanguage.value;
      document.querySelectorAll("#id_mavzu option, [data-topic-select] option").forEach((option) => {
        const labels = topicLabels[option.value];
        if (!labels) return;
        option.textContent = labels.topic[language];
        if (option.parentElement.tagName === "OPTGROUP") option.parentElement.label = labels.group[language];
      });
      document.querySelectorAll("[data-topic-name]").forEach((node) => {
        const name = topicLabels[node.dataset.topicName]?.topic[language];
        if (name) node.textContent = name;
      });
    };
    try {
      const saved = localStorage.getItem(key);
      if (Array.from(topicLanguage.options).some((option) => option.value === saved)) topicLanguage.value = saved;
    } catch (error) { /* The current page still supports switching. */ }
    topicLanguage.addEventListener("change", () => {
      try { localStorage.setItem(key, topicLanguage.value); } catch (error) { /* Storage is optional. */ }
      updateTopicLabels();
    });
    updateTopicLabels();
  }
  function syncMain() {
    boxes.forEach((box) => {
      const same = main && box.value === main.value;
      if (same) box.checked = false;
      box.disabled = Boolean(same);
      const row = box.closest(".qs-check");
      row.title = same ? "Bu asosiy mavzu sifatida tanlangan" : "";
      let note = row.querySelector(".qs-check-note");
      if (same && !note) {
        note = document.createElement("small");
        note.className = "qs-check-note";
        note.textContent = "Asosiy mavzu";
        row.querySelector("span").appendChild(note);
      } else if (!same && note) {
        note.remove();
      }
    });
    refreshTopics();
  }
  if (main) {
    main.addEventListener("change", syncMain);
    syncMain();
  } else {
    refreshTopics();
  }

  // --- Voice explanations: two independent languages, one microphone at a time. ---
  const voicePanels = [...document.querySelectorAll("[data-voice]")];
  const voiceTabs = [...document.querySelectorAll("[data-voice-tab]")];
  const updateVoiceState = (box, state) => {
    box.dataset.voiceState = state;
    const tab = voiceTabs.find((item) => item.dataset.voiceTab === box.dataset.voiceLanguage);
    if (!tab) return;
    tab.classList.toggle("has-voice", state !== "empty");
    tab.querySelector("[data-voice-badge]").textContent = { saved: "Yozilgan", draft: "Saqlanmagan", empty: "Hali yo‘q" }[state];
  };
  const setVoiceBusy = (box, busy) => {
    box.dataset.voiceBusy = String(busy);
    const active = voicePanels.some((panel) => panel.dataset.voiceBusy === "true");
    voiceTabs.forEach((tab) => { tab.disabled = active; });
  };
  const selectVoiceLanguage = (language) => {
    if (voicePanels.some((panel) => panel.dataset.voiceBusy === "true")) return;
    voiceTabs.forEach((tab) => {
      const selected = tab.dataset.voiceTab === language;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    voicePanels.forEach((panel) => {
      panel.querySelector("[data-voice-player]")?.pause();
      panel.hidden = panel.dataset.voiceLanguage !== language;
    });
    try { localStorage.setItem("avtoibrat.admin.voiceLanguage", language); } catch (error) {}
  };
  voiceTabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectVoiceLanguage(tab.dataset.voiceTab));
    tab.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === "Home" ? 0 : event.key === "End" ? voiceTabs.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + voiceTabs.length) % voiceTabs.length;
      if (voiceTabs[next].disabled) return;
      selectVoiceLanguage(voiceTabs[next].dataset.voiceTab);
      voiceTabs[next].focus();
    });
  });
  if (voiceTabs.length) {
    let selected = "uz";
    try { selected = localStorage.getItem("avtoibrat.admin.voiceLanguage") || selected; } catch (error) {}
    const invalid = voicePanels.find((panel) => panel.querySelector(".sd-error"));
    if (invalid) selected = invalid.dataset.voiceLanguage;
    if (!voiceTabs.some((tab) => tab.dataset.voiceTab === selected)) selected = "uz";
    selectVoiceLanguage(selected);
  }
  voicePanels.forEach((box) => {
    const input = box.querySelector("[data-audio-input]");
    const player = box.querySelector("[data-voice-player]");
    const status = box.querySelector("[data-voice-status]");
    const recordButton = box.querySelector("[data-record]");
    const elapsed = box.querySelector("[data-record-time]");
    const deleteButton = box.querySelector("[data-voice-delete]");
    const storedUrl = player.getAttribute("src");
    updateVoiceState(box, storedUrl ? "saved" : "empty");
    const tools = box.querySelector("[data-voice-tools]");
    const durationLabel = box.querySelector("[data-voice-duration]");
    const download = box.querySelector("[data-voice-download]");
    const speed = box.querySelector("[data-voice-speed]");
    let knownDuration = 0;
    const formatDuration = (value) => {
      const seconds = Math.max(0, Math.round(value));
      return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    };
    const paintDuration = () => {
      const duration = Number.isFinite(player.duration) && player.duration > 0 ? player.duration : knownDuration;
      durationLabel.textContent = duration > 0 ? `Davomiyligi: ${formatDuration(duration)}` : "Davomiyligi: —";
    };
    player.addEventListener("durationchange", paintDuration);
    player.addEventListener("loadedmetadata", () => {
      paintDuration();
      // Older streaming recordings need a seek to discover their final timestamp.
      if (!Number.isFinite(player.duration)) {
        player.addEventListener("timeupdate", () => { player.currentTime = 0; paintDuration(); }, { once: true });
        player.currentTime = 1e10;
      }
    });
    speed.addEventListener("change", () => {
      player.defaultPlaybackRate = Number(speed.value);
      player.playbackRate = Number(speed.value);
      player.preservesPitch = true;
    });
    const show = (url, text, duration = 0, filename = "tushuntirish") => {
      player.pause();
      knownDuration = duration;
      player.src = url;
      player.playbackRate = Number(speed.value);
      if (url.startsWith("blob:")) download.href = url;
      else {
        const downloadUrl = new URL(url, location.href);
        downloadUrl.searchParams.set("download", "1");
        download.href = downloadUrl.href;
      }
      updateVoiceState(box, url.startsWith("blob:") ? "draft" : "saved");
      download.download = filename;
      tools.hidden = false;
      paintDuration();
      player.hidden = false;
      status.textContent = text;
      deleteButton.hidden = false;
    };
    const showNothing = () => {
      player.pause();
      player.removeAttribute("src");
      player.hidden = true;
      player.load();
      tools.hidden = true;
      knownDuration = 0;
      elapsed.hidden = true;
      deleteButton.hidden = true;
      status.textContent = "Hali yo‘q.";
      updateVoiceState(box, "empty");
    };
    input.addEventListener("change", () => {
      if (input.files[0]) show(URL.createObjectURL(input.files[0]), `Tanlandi: ${input.files[0].name}`, 0, input.files[0].name);
    });

    // Delete: a new, unsaved recording is just dropped (the saved one comes back);
    // the saved explanation is deleted on the server after a second click to confirm.
    let confirmTimer = null;
    const resetDelete = () => {
      clearTimeout(confirmTimer);
      deleteButton.classList.remove("is-confirming");
      deleteButton.querySelector("span").textContent = "O‘chirish";
    };
    deleteButton.addEventListener("click", async () => {
      if (input.files.length) {
        input.value = "";
        if (storedUrl && box.dataset.deleteUrl) show(storedUrl, "Saqlangan tushuntirish bor. Yangisini yozsangiz, almashadi.");
        else showNothing();
        return;
      }
      if (!deleteButton.classList.contains("is-confirming")) {
        deleteButton.classList.add("is-confirming");
        deleteButton.querySelector("span").textContent = "Rostdan o‘chirilsinmi?";
        confirmTimer = setTimeout(resetDelete, 4000);
        return;
      }
      resetDelete();
      deleteButton.disabled = true;
      try {
        const response = await fetch(box.dataset.deleteUrl, {
          method: "POST",
          headers: { "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value },
          credentials: "same-origin",
        });
        if (!response.ok) throw new Error(String(response.status));
        delete box.dataset.deleteUrl;
        showNothing();
        status.textContent = "O‘chirildi. Endi yangisini yozishingiz mumkin.";
      } catch (error) {
        status.textContent = "O‘chirib bo‘lmadi. Qayta urinib ko‘ring.";
      } finally {
        deleteButton.disabled = false;
      }
    });
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      recordButton.hidden = true;
      return;
    }
    let recorder = null;
    let timer = null;
    let startedAt = 0;
    let stoppedSeconds = null;
    let stoppedAt = null;
    let failed = false;
    let previewUrl = null;
    const seconds = () => Math.max(0, Math.floor((performance.now() - startedAt) / 1000));
    const paintTime = () => { elapsed.textContent = `${stoppedSeconds ?? seconds()} soniya`; };
    const stop = () => {
      if (recorder && recorder.state !== "inactive") {
        stoppedAt = performance.now();
        stoppedSeconds = seconds();
        paintTime();
        clearInterval(timer);
        recordButton.disabled = true;
        recorder.stop();
      }
    };
    box.closest("form").addEventListener("submit", (event) => {
      if (recordButton.disabled || (recorder && recorder.state !== "inactive")) {
        event.preventDefault();
        status.textContent = "Avval yozuvni to‘xtating, keyin saqlang.";
      }
    });
    recordButton.addEventListener("click", async () => {
      if (recorder && recorder.state === "recording") return stop();
      if (voicePanels.some((panel) => panel.dataset.voiceBusy === "true")) return;
      setVoiceBusy(box, true);
      recordButton.disabled = true;
      let stream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const chunks = [];
        const active = new MediaRecorder(stream);
        recorder = active;
        failed = false;
        active.addEventListener("dataavailable", (event) => {
          if (event.data.size) chunks.push(event.data);
        });
        active.addEventListener("error", () => {
          failed = true;
          setVoiceBusy(box, false);
          stoppedSeconds = seconds();
          clearInterval(timer);
          stream.getTracks().forEach((track) => track.stop());
          recordButton.disabled = false;
          input.disabled = false;
          deleteButton.disabled = false;
          recordButton.classList.remove("is-recording");
          recordButton.querySelector("span").textContent = "Ovoz yozish";
          status.textContent = "Yozib bo‘lmadi. Qayta urinib ko‘ring.";
        });
        active.addEventListener("stop", async () => {
          recordButton.disabled = input.disabled = deleteButton.disabled = true;
          clearInterval(timer);
          paintTime();
          stream.getTracks().forEach((track) => track.stop());
          recordButton.classList.remove("is-recording");
          recordButton.querySelector("span").textContent = "Ovoz yozish";
          if (failed || !chunks.length) {
            setVoiceBusy(box, false);
            recordButton.disabled = input.disabled = deleteButton.disabled = false;
            status.textContent = "Yozib bo‘lmadi. Qayta urinib ko‘ring.";
            return;
          }
          const type = active.mimeType || "audio/webm";
          const extension = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
          const durationMs = Math.max(1, (stoppedAt ?? performance.now()) - startedAt);
          const raw = new Blob(chunks, { type });
          let blob = raw;
          try { blob = await window.withVoiceDuration(raw, durationMs); } catch (error) { /* Preserve the recording. */ }
          const file = new File([blob], `tushuntirish.${extension}`, { type });
          const transfer = new DataTransfer();
          transfer.items.add(file);
          input.files = transfer.files;
          if (previewUrl) URL.revokeObjectURL(previewUrl);
          previewUrl = URL.createObjectURL(file);
          show(previewUrl, `Yozildi (${elapsed.textContent}) — saqlash tugmasini bosing.`, durationMs / 1000, file.name);
          recordButton.disabled = input.disabled = deleteButton.disabled = false;
          setVoiceBusy(box, false);
        });
        player.pause();
        active.start(1000);
        startedAt = performance.now();
        stoppedSeconds = null;
        stoppedAt = null;
        elapsed.hidden = false;
        paintTime();
        timer = setInterval(paintTime, 200);
        input.disabled = true;
        deleteButton.disabled = true;
        recordButton.classList.add("is-recording");
        recordButton.querySelector("span").textContent = "To‘xtatish";
        status.textContent = "Yozilmoqda… Tugatgach, to‘xtatish tugmasini bosing.";
      } catch (error) {
        clearInterval(timer);
        stream?.getTracks().forEach((track) => track.stop());
        input.disabled = false;
        deleteButton.disabled = false;
        status.textContent = stream ? "Yozib bo‘lmadi. Qayta urinib ko‘ring." : "Mikrofonga ruxsat berilmadi.";
      } finally {
        recordButton.disabled = false;
        if (!recorder || recorder.state === "inactive") setVoiceBusy(box, false);
      }
    });
  });

  // --- Show how many questions the chosen bilet already has ---
  const bilet = document.getElementById("id_kategoriya");
  const note = document.getElementById("bilet-note");
  const counts = JSON.parse(document.getElementById("bilet-counts")?.textContent || "{}");
  const inBilet = document.getElementById("id_use_in_bilet");
  const voiceTarget = document.querySelector("[data-voice-target]");
  function showCount() {
    if (voiceTarget) voiceTarget.textContent = bilet.value ? `Ovoz saqlanadigan bilet: ${bilet.selectedOptions[0].textContent}` : "Avval biletni tanlang.";
    const total = counts[bilet.value] || 0;
    const editing = location.pathname.match(/\/questions\/\d+\/$/);
    note.textContent = `Bu biletda hozir ${total} ta savol bor.`;
    note.classList.toggle("qs-bilet-full", total >= 20 && !editing);
    if (total >= 20 && !editing && (!inBilet || inBilet.checked)) note.textContent += ` Yangi savol bilan ${total+1} ta bo‘ladi.`;
  }
  if (bilet && note) {
    bilet.addEventListener("change", showCount);
    inBilet?.addEventListener("change", showCount);
    showCount();
  }
})();
