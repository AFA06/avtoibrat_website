(function () {
  "use strict";

  const questions = JSON.parse(document.getElementById("exam-questions-data").textContent);
  const answered = JSON.parse(document.getElementById("exam-answered-data").textContent);
  let remainingSeconds = JSON.parse(document.getElementById("exam-remaining-seconds").textContent);
  const strings = JSON.parse(document.getElementById("exam-strings").textContent);
  const config = window.EXAM_CONFIG;

  const els = {
    counter: document.getElementById("examCounter"),
    timer: document.getElementById("examTimer"),
    timerValue: document.getElementById("examTimerValue"),
    fullscreenBtn: document.getElementById("fullscreenBtn"),
    finishBtn: document.getElementById("finishBtn"),
    questionBar: document.getElementById("examQuestionBar"),
    questionText: document.getElementById("examQuestionText"),
    passStatus: document.getElementById("examPassStatus"),
    questionNum: document.getElementById("examQuestionNum"),
    imageBox: document.getElementById("examImageBox"),
    optionsBox: document.getElementById("examOptions"),
    voiceSlot: document.getElementById("examVoiceSlot"),
    navGrid: document.getElementById("examNavGrid"),
    prevBtn: document.getElementById("prevBtn"),
    nextBtn: document.getElementById("nextBtn"),
    answerModal: document.getElementById("answerModal"),
    answerModalSelection: document.getElementById("answerModalSelection"),
    answerModalKey: document.getElementById("answerModalKey"),
    answerModalText: document.getElementById("answerModalText"),
    answerCancelBtn: document.getElementById("answerCancelBtn"),
    answerConfirmBtn: document.getElementById("answerConfirmBtn"),
    finishModal: document.getElementById("finishModal"),
    saveBtn: document.getElementById("saveBtn"),
    finishCancelBtn: document.getElementById("finishCancelBtn"),
    finishConfirmBtn: document.getElementById("finishConfirmBtn"),
    finishForm: document.getElementById(config.finishFormId),
    textDownBtn: document.getElementById("textDownBtn"),
    textUpBtn: document.getElementById("textUpBtn"),
    textScaleValue: document.getElementById("textScaleValue"),
    autoAdvanceInput: document.getElementById("autoAdvanceInput"),
    lang: document.getElementById("examLang"),
  };

  const practice = Boolean(config.practice);
  const phone = window.matchMedia("(max-width: 640px)");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  const FEEDBACK_DELAY_MS = 1200;
  const PRACTICE_ADVANCE_DELAY_MS = 600;
  const TEXT_SIZE = {
    minLevel: -9,
    maxLevel: 15,
    stepUp: 0.05,
    stepDown: 0.03,
    phoneLevel: 4, // 120%: the starting size on phones, until the student picks another
    storageKey: "avtoibrat.exam.textLevel",
  };
  const AUTO_ADVANCE_STORAGE_KEY = "avtoibrat.exam.autoAdvance";
  const LANGUAGE_STORAGE_KEY = "avtoibrat.exam.language";
  const LANGUAGE_SWAP_MS = 140;
  let currentIndex = 0;
  let language = config.defaultLanguage;
  let pendingSelection = null;
  const pendingAnswers = new Map();
  const sending = new Set(); // questions whose answer is on its way to the server; the others can still be answered
  let autoAdvanceEnabled = true;
  let leaving = false; // set once the test is being finished, so leaving the page is no longer blocked
  const optionOrders = {};
  const VOICE_RATES = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  let voiceRate = 1;
  try {
    const savedRate = Number(localStorage.getItem("avtoibrat.exam.voiceRate"));
    if (VOICE_RATES.includes(savedRate)) voiceRate = savedRate;
  } catch (error) { /* Storage can be unavailable in private browsing. */ }
  const promptedVoices = new Set();
  const listenedVoices = new Set();
  let currentVoice = null; // the explanation being played, stopped when the question changes
  let currentAnimation = null;
  document.addEventListener("pointerdown", (event) => {
    document.querySelectorAll(".exam-voice__speeds[open]").forEach((menu) => {
      if (!menu.parentElement.contains(event.target)) menu.open = false;
    });
  });

  // Text, answers and voice explanation of a question in the language the student has chosen.
  function contentOf(question) {
    return question.languages[language];
  }

  function shuffledOptionOrder(question) {
    const ids = contentOf(question).answers.map((a) => a.id);
    const previous = optionOrders[question.id];

    // Teachers and admins see every question exactly as stored, answers always in the same place.
    if (ids.length < 2 || config.shuffleOptions === false) {
      optionOrders[question.id] = ids;
      return ids;
    }

    const next = previous ? derangement(orderInLanguage(question)) : fisherYates(ids.slice());
    optionOrders[question.id] = next;
    return next;
  }

  // Every option must land on a new key so students re-read instead of memorising positions.
  function derangement(previous) {
    for (let attempt = 0; attempt < 100; attempt++) {
      const candidate = fisherYates(previous.slice());
      if (candidate.every((id, i) => id !== previous[i])) return candidate;
    }
    return previous.slice(1).concat(previous[0]);
  }

  function fisherYates(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  // The order the student already saw, limited to (and completed with) the options of the current language.
  function orderInLanguage(question) {
    const ids = contentOf(question).answers.map((a) => a.id);
    const previous = (optionOrders[question.id] || []).filter((id) => ids.includes(id));
    return previous.concat(ids.filter((id) => !previous.includes(id)));
  }

  function questionOptionOrder(question) {
    if (answered[question.id]) {
      return orderInLanguage(question);
    }
    return shuffledOptionOrder(question);
  }

  // An option like "F1 va F2 javoblar to‘g‘ri" names other options by their original keys.
  // Options move between keys, so the keys in such a text follow the options they point at.
  function linkedText(question, answer) {
    const answers = contentOf(question).answers;
    const order = orderInLanguage(question);
    const pattern = /\bF([1-9])\b/g;
    const keys = [];
    let match;
    while ((match = pattern.exec(answer.text)) !== null) {
      const target = answers[Number(match[1]) - 1];
      if (!target || target.id === answer.id) return answer.text;
      keys.push(order.indexOf(target.id) + 1);
    }
    if (!keys.length) return answer.text;
    keys.sort((x, y) => x - y);
    let next = 0;
    return answer.text.replace(pattern, () => `F${keys[next++]}`);
  }

  function renderCounter() {
    // The word sits in its own span so phones can show just «1 / 20»; it reads the same everywhere else.
    const word = document.createElement("span");
    word.className = "exam-counter__word";
    word.textContent = `${strings.questionCounter} `;
    els.counter.replaceChildren(word, `${currentIndex + 1} / ${questions.length}`);
  }

  function renderSaveButton() {
    if (!els.saveBtn) return;
    const saved = Boolean(questions[currentIndex].saved);
    els.saveBtn.classList.toggle("is-saved", saved);
    els.saveBtn.setAttribute("aria-pressed", saved ? "true" : "false");
    const icon = els.saveBtn.querySelector("i");
    icon.className = saved ? "fas fa-bookmark" : "far fa-bookmark";
  }

  function toggleSave() {
    const question = questions[currentIndex];
    fetch(config.toggleSaveUrl, {
      method: "POST",
      headers: {
        "X-CSRFToken": config.csrfToken,
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: new URLSearchParams({ question_id: question.id }),
    })
      .then((res) => {
        if (!res.ok) throw new Error("save_failed");
        return res.json();
      })
      .then((data) => {
        question.saved = data.saved;
        renderSaveButton();
      })
      .catch(() => {});
  }

  if (els.saveBtn) els.saveBtn.addEventListener("click", toggleSave);

  function renderQuestionPicture(src) {
    const frame = document.createElement("div");
    frame.className = "exam-picture";
    els.imageBox.appendChild(frame);

    if (!src) {
      frame.classList.add("exam-noimage");
      frame.setAttribute("aria-hidden", "true");
      const car = document.createElement("span");
      car.className = "exam-noimage__car";
      frame.appendChild(car);
      return;
    }

    const labels = els.lang.querySelector(`[data-lang="${language}"]`).dataset;
    const status = document.createElement("span");
    status.className = "exam-picture__status is-loading";
    status.setAttribute("role", "status");
    frame.appendChild(status);
    status.textContent = labels.imageLoading;

    const zoom = document.createElement("button");
    zoom.type = "button";
    zoom.className = "exam-zoomable";
    zoom.setAttribute("aria-label", labels.imageZoom);
    zoom.hidden = true;
    zoom.addEventListener("click", () => openLightbox(src));

    const img = document.createElement("img");
    img.alt = "";
    const hint = document.createElement("span");
    hint.className = "exam-zoomable__key";
    hint.setAttribute("aria-hidden", "true");
    hint.textContent = "F";
    zoom.append(img, hint);
    frame.appendChild(zoom);

    img.addEventListener("load", () => {
      status.hidden = true;
      zoom.hidden = false;
    }, { once: true });
    img.addEventListener("error", () => {
      status.classList.remove("is-loading");
      status.textContent = labels.imageError;
    }, { once: true });
    img.src = src;
  }

  // keepOrder: the same question again in another language, so its options stay where they are.
  function renderQuestion({ keepOrder = false } = {}) {
    const question = questions[currentIndex];
    const content = contentOf(question);
    const result = answered[question.id];
    renderSaveButton();

    els.questionText.textContent = content.text;

    if (currentAnimation) {
      currentAnimation.destroy();
      currentAnimation = null;
    }
    els.imageBox.textContent = "";
    if (practice && result && result.animation_scenario && window.DrivingAnimation) {
      const panel = document.createElement("div");
      els.imageBox.appendChild(panel);
      currentAnimation = window.DrivingAnimation.mount(
        panel,
        result.animation_scenario,
        language,
        config.animationStrings
      );
    } else {
      renderQuestionPicture(question.image);
    }

    els.optionsBox.textContent = "";
    els.voiceSlot.replaceChildren();
    els.voiceSlot.hidden = true;
    if (currentVoice) {
      currentVoice.pause();
      currentVoice.removeAttribute("src");
      currentVoice.load();
      currentVoice = null;
    }
    const order = keepOrder ? orderInLanguage(question) : questionOptionOrder(question);
    const answersById = {};
    content.answers.forEach((a) => { answersById[a.id] = a; });
    const correctId = result && result.correct[language];

    order.forEach((answerId, position) => {
      const answer = answersById[answerId];
      const row = document.createElement("div");
      row.className = "exam-option";
      row.dataset.answerId = String(answer.id);

      const key = document.createElement("span");
      key.className = "exam-option__key";
      key.textContent = `F${position + 1}`;

      const text = document.createElement("span");
      text.className = "exam-option__text";
      text.textContent = linkedText(question, answer);

      row.appendChild(key);
      row.appendChild(text);

      if (result) {
        row.classList.add("exam-option--locked");
        if (answer.id === correctId) {
          row.classList.add("exam-option--correct");
        }
        if (answer.id === result.selected && !result.is_correct) {
          row.classList.add("exam-option--wrong");
        }
      } else {
        if (sending.has(question.id)) {
          row.classList.add("exam-option--locked");
          if (pendingAnswers.get(question.id) === answer.id) {
            row.classList.add("exam-option--pending");
            row.setAttribute("aria-busy", "true");
          }
        }
        row.addEventListener("click", () => selectOption(question, answer));
      }

      els.optionsBox.appendChild(row);
    });

    if (result && content.has_explanation && practice) {
      els.voiceSlot.appendChild(explanationPlayer(question));
      els.voiceSlot.hidden = false;
    }

    renderCounter();
    renderNav();
  }

  // After any practice answer: the teacher's voice explanation.
  function formatVoiceTime(seconds) {
    const whole = Number.isFinite(seconds) ? Math.max(0, Math.floor(seconds)) : 0;
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
  }

  function explanationPlayer(question) {
    const title = config.explanationTitle || "Ustoz tushuntirishi";
    const speedLabel = config.animationStrings?.speed || "Tezlik";
    const card = document.createElement("div");
    card.className = "exam-voice";
    card.innerHTML = `
      <button type="button" class="exam-voice__play" aria-label="${title}" aria-pressed="false">
        <svg class="exam-voice__play-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7Z"/></svg>
        <svg class="exam-voice__pause-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5h4v14H6zm8 0h4v14h-4Z"/></svg>
      </button>
      <div class="exam-voice__body">
        <div class="exam-voice__head">
          <span class="exam-voice__title"><i class="ti ti-microphone-2" aria-hidden="true"></i>${title}</span>
          <span class="exam-voice__time"><span class="exam-voice__current">0:00</span><span class="exam-voice__duration"></span></span>
        </div>
        <input type="range" class="exam-voice__bar" min="0" max="1000" value="0" step="1" aria-label="${title}">
      </div>
      <div class="exam-voice__speed-control">
        <button type="button" class="exam-voice__speed">${voiceRate}×</button>
        <details class="exam-voice__speeds">
          <summary aria-label="${speedLabel}" aria-haspopup="menu">▾</summary>
          <div class="exam-voice__speed-menu" role="menu" aria-label="${speedLabel}">
            ${VOICE_RATES.map((rate) => `<button type="button" role="menuitemradio" data-voice-rate="${rate}" aria-checked="false">${rate}×</button>`).join("")}
          </div>
        </details>
      </div>`;
    const voiceKey = `${question.id}:${language}`;
    const needsListen = answered[question.id]?.is_correct === false && !listenedVoices.has(voiceKey);
    const listenHint = document.createElement("button");
    listenHint.type = "button";
    listenHint.className = "exam-voice__hint";
    listenHint.id = `exam-voice-hint-${question.id}`;
    listenHint.setAttribute("aria-live", "polite");
    listenHint.textContent = {
      uz: "Tushuntirishni tinglang",
      "uz-kr": "Тушунтиришни тингланг",
      ru: "Послушайте объяснение",
    }[language] || "Tushuntirishni tinglang";
    card.appendChild(listenHint);
    if (needsListen) {
      card.classList.add("needs-listen");
      if (!promptedVoices.has(voiceKey)) {
        card.classList.add("is-attention");
        promptedVoices.add(voiceKey);
      }
    }
    const speed = card.querySelector(".exam-voice__speed");
    const speedControl = card.querySelector(".exam-voice__speed-control");
    const speedMenu = card.querySelector(".exam-voice__speeds");
    const rateButtons = Array.from(card.querySelectorAll("[data-voice-rate]"));
    const play = card.querySelector(".exam-voice__play");
    if (needsListen) play.setAttribute("aria-describedby", listenHint.id);
    listenHint.addEventListener("click", () => play.click());
    const time = card.querySelector(".exam-voice__time");
    const currentTime = card.querySelector(".exam-voice__current");
    const totalTime = card.querySelector(".exam-voice__duration");
    const bar = card.querySelector(".exam-voice__bar");

    const audioUrl = new URL(config.explanationUrl.replace(/0\/$/, `${question.id}/`), location.href);
    audioUrl.searchParams.set("lang", language);
    const voiceVersion = contentOf(question).explanation_version;
    if (voiceVersion) audioUrl.searchParams.set("v", voiceVersion);
    const audio = new Audio(audioUrl.href);
    audio.preload = "auto";
    audio.defaultPlaybackRate = voiceRate;
    audio.playbackRate = voiceRate;
    audio.preservesPitch = true;
    const paintSpeed = () => {
      speed.textContent = `${voiceRate}×`;
      speed.setAttribute("aria-label", `${speedLabel}: ${voiceRate}×`);
      speed.setAttribute("aria-pressed", String(voiceRate !== 1));
      speedControl.classList.toggle("is-fast", voiceRate > 1);
      rateButtons.forEach((button) => button.setAttribute("aria-checked", String(Number(button.dataset.voiceRate) === voiceRate)));
    };
    const setRate = (rate) => {
      if (!VOICE_RATES.includes(rate)) return;
      voiceRate = rate;
      audio.defaultPlaybackRate = rate;
      audio.playbackRate = rate;
      audio.preservesPitch = true;
      paintSpeed();
      try { localStorage.setItem("avtoibrat.exam.voiceRate", String(rate)); } catch (error) {}
    };
    let holdTimer = null;
    let held = false;
    const clearHold = () => { clearTimeout(holdTimer); holdTimer = null; };
    speed.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      held = false;
      clearHold();
      holdTimer = setTimeout(() => {
        if (!card.isConnected) return;
        held = true;
        speedMenu.open = true;
      }, 450);
    });
    ["pointerup", "pointercancel", "pointerleave", "lostpointercapture"].forEach((type) => speed.addEventListener(type, clearHold));
    speed.addEventListener("contextmenu", (event) => {
      event.preventDefault();
      clearHold();
      speedMenu.open = true;
    });
    speed.addEventListener("click", () => {
      clearHold();
      if (held) { held = false; return; }
      // A quick tap cycles the usual voice-message speeds; the menu keeps fine choices.
      setRate(voiceRate < 1 ? 1 : voiceRate < 1.5 ? 1.5 : voiceRate < 2 ? 2 : 1);
      speedMenu.open = false;
    });
    rateButtons.forEach((button) => button.addEventListener("click", () => {
      setRate(Number(button.dataset.voiceRate));
      speedMenu.open = false;
      speed.focus();
    }));
    card.addEventListener("keydown", (event) => {
      // Voice controls keep their own arrow/space keys, without navigating the test.
      if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " ", "Enter"].includes(event.key) || (event.key === "Escape" && speedMenu.open)) event.stopPropagation();
      if (event.key === "Escape" && speedMenu.open) {
        event.preventDefault();
        speedMenu.open = false;
        speed.focus();
      } else if (speedControl.contains(event.target) && ["ArrowDown", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        speedMenu.open = true;
        const index = rateButtons.indexOf(document.activeElement);
        const next = index < 0 ? rateButtons.findIndex((button) => Number(button.dataset.voiceRate) === voiceRate)
          : (index + (event.key === "ArrowDown" ? 1 : -1) + rateButtons.length) % rateButtons.length;
        rateButtons[Math.max(0, next)].focus();
      }
    });
    paintSpeed();
    let progressFrame = 0;
    let scrubbing = false;
    let seekTimer = null;
    const paintPosition = (position) => {
      const duration = Number.isFinite(audio.duration) ? audio.duration : 0;
      const fraction = duration ? Math.max(0, Math.min(1, position / duration)) : 0;
      bar.value = Math.round(fraction * 1000);
      bar.style.setProperty("--fill", `${fraction * 100}%`);
      const current = formatVoiceTime(position);
      const total = duration ? ` / ${formatVoiceTime(duration)}` : "";
      if (currentTime.textContent !== current) currentTime.textContent = current;
      if (totalTime.textContent !== total) totalTime.textContent = total;
      if (time.title !== current + total) time.title = current + total;
    };
    const paint = () => { if (!scrubbing) paintPosition(audio.currentTime); };
    const stopProgress = () => {
      cancelAnimationFrame(progressFrame);
      progressFrame = 0;
      paint();
    };
    const animateProgress = () => {
      progressFrame = 0;
      if (audio.paused || audio.ended || currentVoice !== audio) return;
      paint();
      progressFrame = requestAnimationFrame(animateProgress);
    };
    const setBuffering = (on) => {
      card.classList.toggle("is-buffering", on);
      play.setAttribute("aria-busy", String(on));
    };
    const setPlaying = (on) => {
      card.classList.toggle("is-playing", on);
      play.setAttribute("aria-pressed", String(on));
      play.setAttribute("aria-label", on ? (config.animationStrings?.pause || title) : (config.animationStrings?.play || title));
    };

    play.addEventListener("click", () => {
      if (!audio.paused) { audio.pause(); return; }
      if (audio.error) audio.load();
      if (audio.ended) audio.currentTime = 0;
      card.classList.remove("is-error");
      audio.play().catch((error) => {
        // Pausing or changing questions can legitimately cancel a pending play.
        if (error.name === "AbortError" || currentVoice !== audio) return;
        setBuffering(false);
        setPlaying(false);
        stopProgress();
        card.classList.add("is-error");
      });
    });
    const commitSeek = () => {
      clearTimeout(seekTimer);
      if (!scrubbing || currentVoice !== audio) return;
      const fraction = Number(bar.value) / 1000;
      scrubbing = false;
      // Seek once on release, rather than repeatedly interrupting audio during a drag.
      if (Number.isFinite(audio.duration) && audio.duration > 0) audio.currentTime = fraction * audio.duration;
      paint();
    };
    bar.addEventListener("pointerdown", () => { scrubbing = true; });
    bar.addEventListener("input", () => {
      scrubbing = true;
      if (Number.isFinite(audio.duration) && audio.duration > 0) paintPosition(Number(bar.value) / 1000 * audio.duration);
    });
    bar.addEventListener("change", commitSeek);
    bar.addEventListener("pointerup", () => { seekTimer = setTimeout(commitSeek, 0); });
    bar.addEventListener("pointercancel", () => {
      clearTimeout(seekTimer);
      scrubbing = false;
      paint();
    });
    audio.addEventListener("loadedmetadata", paint);
    audio.addEventListener("timeupdate", paint);
    audio.addEventListener("durationchange", paint);
    audio.addEventListener("play", () => setPlaying(true));
    audio.addEventListener("playing", () => {
      listenedVoices.add(voiceKey);
      card.classList.remove("needs-listen", "is-attention");
      play.removeAttribute("aria-describedby");
      setBuffering(false);
      stopProgress();
      animateProgress();
    });
    audio.addEventListener("waiting", () => {
      if (!audio.paused) setBuffering(true);
      stopProgress();
    });
    audio.addEventListener("pause", () => {
      setPlaying(false);
      setBuffering(false);
      stopProgress();
    });
    audio.addEventListener("ended", () => {
      setPlaying(false);
      setBuffering(false);
      stopProgress();
    });
    audio.addEventListener("error", () => {
      setBuffering(false);
      setPlaying(false);
      stopProgress();
      if (currentVoice === audio) card.classList.add("is-error");
    });
    currentVoice = audio;
    return card;
  }

  // Long sessions (marathon) have hundreds of cells: build them once, then only update classes.
  const MANY_QUESTIONS = 40;
  let navCells = [];
  let navPlaced = false; // the first placement of the number row jumps, later ones glide

  function buildNav() {
    document.body.classList.toggle("exam--many", questions.length > MANY_QUESTIONS);
    els.navGrid.textContent = "";
    navCells = questions.map((question, index) => {
      const cell = document.createElement("button");
      cell.type = "button";
      cell.className = "exam-navcell";
      cell.textContent = String(index + 1);
      cell.addEventListener("click", () => goToIndex(index));
      els.navGrid.appendChild(cell);
      return cell;
    });
  }

  function renderNav() {
    if (navCells.length !== questions.length) buildNav();
    const passReady = config.passingCorrect > 0 &&
      Object.values(answered).filter((result) => result.is_correct).length >= config.passingCorrect;
    // Once the pass mark is reached the exam can no longer be failed: everything stays green to the end.
    els.questionBar.classList.toggle("exam-question-bar--pass-ready", passReady);
    document.body.classList.toggle("exam--passed", passReady);
    if (els.questionNum) els.questionNum.textContent = String(currentIndex + 1);
    if (els.passStatus) els.passStatus.hidden = !passReady;
    navCells.forEach((cell, index) => {
      const result = answered[questions[index].id];
      cell.classList.toggle("exam-navcell--correct", Boolean(result && result.is_correct));
      cell.classList.toggle("exam-navcell--wrong", Boolean(result && !result.is_correct));
      cell.classList.toggle("exam-navcell--pass-ready", passReady && !result);
      cell.classList.toggle("exam-navcell--current", index === currentIndex);
      if (index === currentIndex) cell.setAttribute("aria-current", "step"); else cell.removeAttribute("aria-current");
    });
    keepCurrentCellVisible();
  }

  // Scroll only the navigator itself, never the page, so the current question's cell stays in view.
  function keepCurrentCellVisible() {
    // On phones the number row itself scrolls sideways; elsewhere the navigator box scrolls.
    const nav = [els.navGrid, els.navGrid.closest(".exam-navigator")].find(
      (box) => box && (box.scrollHeight > box.clientHeight + 1 || box.scrollWidth > box.clientWidth + 1)
    );
    const cell = navCells[currentIndex];
    if (!nav || !cell) return;
    const scrollsVertically = nav.scrollHeight > nav.clientHeight;
    const scrollsHorizontally = nav.scrollWidth > nav.clientWidth;
    if (!scrollsVertically && !scrollsHorizontally) return;
    const navBox = nav.getBoundingClientRect();
    const cellBox = cell.getBoundingClientRect();
    if (phone.matches) {
      // The number row is a carousel: the current number glides to its middle.
      nav.scrollTo({
        left: nav.scrollLeft + cellBox.left - navBox.left - (nav.clientWidth - cellBox.width) / 2,
        behavior: reducedMotion.matches || !navPlaced ? "auto" : "smooth",
      });
      navPlaced = true;
      return;
    }
    if (scrollsVertically && (cellBox.top < navBox.top || cellBox.bottom > navBox.bottom)) {
      nav.scrollTop += cellBox.top - navBox.top - (nav.clientHeight - cellBox.height) / 2;
    }
    if (scrollsHorizontally && (cellBox.left < navBox.left || cellBox.right > navBox.left + nav.clientWidth)) {
      nav.scrollLeft += cellBox.left - navBox.left - (nav.clientWidth - cellBox.width) / 2;
    }
  }

  function goToIndex(index) {
    if (index < 0 || index >= questions.length || index === currentIndex) return;
    currentIndex = index;
    renderQuestion();
    if (phone.matches && window.scrollY > 0) window.scrollTo(0, 0); // start reading from the question
  }

  // Phones: the number row sticks right under the header, whose height depends on the language and the buttons.
  function setupStickyNumbers() {
    const header = document.querySelector(".exam-header");
    const measure = () => document.documentElement.style.setProperty("--exam-header-height", `${header.offsetHeight}px`);
    measure();
    if (window.ResizeObserver) new ResizeObserver(measure).observe(header);
    else window.addEventListener("resize", measure);
  }

  // Swipe left / right anywhere on the question (text, picture, answers, the space below) for the next / previous one.
  // The question follows the finger; a swipe or a scroll never chooses an answer, but a tap with a slightly rolling thumb does.
  function setupSwipeNavigation() {
    const MOVED = 10; // px after which the question starts to follow the finger
    const TAP_SLIP = 24; // px a thumb may slip and still press the answer it landed on
    const TAP_TIME = 700; // ms
    const DISTANCE = 45; // px that always change the question
    const FLICK_DISTANCE = 20; // px that are enough for a quick flick
    const FLICK_SPEED = 0.35; // px per ms
    const sliding = [els.questionBar, document.querySelector(".exam-main")];
    const ignored = ".exam-header, .exam-question-tools, .exam-navigator, .exam-panel-nav, .exam-modal, .exam-pause, .exam-lightbox, input";
    let swipe = null;
    let blockClicksUntil = 0;

    const follow = (offset) => sliding.forEach((el) => {
      el.style.transform = offset ? `translateX(${offset}px)` : "";
    });
    const slideIn = (from, opacity) => {
      if (reducedMotion.matches) return;
      sliding.forEach((el) => el.animate?.(
        [{ transform: `translateX(${from}px)`, opacity }, { transform: "none", opacity: 1 }],
        { duration: 170, easing: "ease-out" }
      ));
    };
    const cancel = () => {
      if (swipe?.horizontal) { follow(0); slideIn(swipe.offset, 1); }
      swipe = null;
    };

    document.addEventListener("touchstart", (event) => {
      if (event.touches.length > 1) {
        if (swipe) blockClicksUntil = performance.now() + 500;
        cancel();
        return;
      }
      blockClicksUntil = 0;
      swipe = null;
      if (paused || leaving || anyModalOpen() || event.target.closest?.(ignored)) return;
      const { identifier, clientX, clientY } = event.touches[0];
      swipe = { identifier, x: clientX, y: clientY, time: performance.now(), index: currentIndex,
                option: event.target.closest?.(".exam-option"), slip: 0, scrolled: false,
                moved: false, horizontal: false, offset: 0 };
    }, { passive: true });

    document.addEventListener("touchmove", (event) => {
      if (!swipe) return;
      const touch = Array.from(event.touches).find((item) => item.identifier === swipe.identifier);
      if (!touch) return;
      const dx = touch.clientX - swipe.x;
      const dy = touch.clientY - swipe.y;
      swipe.slip = Math.max(swipe.slip, Math.hypot(dx, dy));
      if (!swipe.moved) {
        if (Math.hypot(dx, dy) < MOVED) return;
        swipe.moved = true;
        // The first clear direction decides: sideways changes the question, otherwise the page scrolls.
        swipe.horizontal = Math.abs(dx) > Math.abs(dy) && event.cancelable;
      }
      if (!swipe.horizontal) return;
      if (event.cancelable) event.preventDefault();
      const target = swipe.index + (dx < 0 ? 1 : -1);
      const hasTarget = target >= 0 && target < questions.length;
      swipe.offset = reducedMotion.matches ? 0 : dx * (hasTarget ? 0.6 : 0.15);
      follow(swipe.offset);
    }, { passive: false });

    document.addEventListener("scroll", (event) => {
      if (swipe && !event.target.closest?.(ignored)) swipe.scrolled = true;
    }, { capture: true, passive: true });
    document.addEventListener("touchcancel", cancel, { passive: true });
    document.addEventListener("touchend", (event) => {
      if (!swipe) return;
      const touch = Array.from(event.changedTouches).find((item) => item.identifier === swipe.identifier);
      if (!touch) return;
      if (swipe.moved) {
        blockClicksUntil = performance.now() + 500;
        if (event.cancelable) event.preventDefault();
      }
      const dx = touch.clientX - swipe.x;
      const duration = performance.now() - swipe.time;
      const speed = Math.abs(dx) / Math.max(duration, 1);
      const far = swipe.horizontal &&
        (Math.abs(dx) >= DISTANCE || (Math.abs(dx) >= FLICK_DISTANCE && speed >= FLICK_SPEED));
      if (!far && !swipe.scrolled && swipe.slip < TAP_SLIP && duration < TAP_TIME && swipe.index === currentIndex && !paused && !leaving && !anyModalOpen() && swipe.option?.isConnected) {
        // Handle taps on release, without waiting for a delayed synthetic browser click.
        if (event.cancelable) event.preventDefault();
        const { option } = swipe;
        cancel();
        blockClicksUntil = 0;
        option.click();
        blockClicksUntil = performance.now() + 500;
        return;
      }
      if (!swipe.horizontal) { swipe = null; return; }
      const target = swipe.index + (dx < 0 ? 1 : -1);
      if (!far || leaving || paused || anyModalOpen() || swipe.index !== currentIndex ||
          target < 0 || target >= questions.length) {
        cancel();
        return;
      }
      swipe = null;
      follow(0);
      goToIndex(target);
      slideIn(dx < 0 ? 60 : -60, 0.3);
    }, { passive: false });

    // The click some browsers still send after a moved touch must not choose an answer or open the picture.
    document.addEventListener("click", (event) => {
      if (performance.now() >= blockClicksUntil) return;
      event.preventDefault();
      event.stopPropagation();
    }, true);
  }

  function selectOption(question, answer) {
    if (leaving || sending.has(question.id) || answered[question.id]) return;
    if (practice) {
      submitAnswer(question, answer);
      return;
    }
    pendingSelection = { question, answer };
    els.answerModalKey.textContent = `F${orderInLanguage(question).indexOf(answer.id) + 1}`;
    els.answerModalText.textContent = linkedText(question, answer);
    openModal(els.answerModal);
    els.answerModalSelection.focus();
  }

  function confirmSelection() {
    if (!pendingSelection) return;
    const { question, answer } = pendingSelection;
    pendingSelection = null;
    closeModal(els.answerModal);
    submitAnswer(question, answer);
  }

  function cancelSelection() {
    pendingSelection = null;
    closeModal(els.answerModal);
  }

  function submitAnswer(question, answer) {
    if (leaving || sending.has(question.id) || answered[question.id]) return;
    sending.add(question.id);
    pendingAnswers.set(question.id, answer.id);
    // Acknowledge the tap immediately; correctness still comes only from the server.
    if (questions[currentIndex] === question) {
      els.optionsBox.querySelectorAll(".exam-option").forEach((row) => {
        row.classList.add("exam-option--locked");
        if (row.dataset.answerId === String(answer.id)) {
          row.classList.add("exam-option--pending");
          row.setAttribute("aria-busy", "true");
        }
      });
    }
    fetch(config.submitUrl, {
      method: "POST",
      headers: {
        "X-CSRFToken": config.csrfToken,
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: new URLSearchParams({
        session_id: config.sessionId,
        question_id: question.id,
        answer_id: answer.id,
        lang: language,
      }),
    })
      .then((res) => {
        if (!res.ok) throw new Error("submit_failed");
        return res.json();
      })
      .then((data) => {
        answered[question.id] = {
          selected: answer.id,
          correct: data.correct_answer_ids,
          is_correct: data.is_correct,
          animation_scenario: data.animation_scenario || null,
        };
        sending.delete(question.id);
        pendingAnswers.delete(question.id);
        const answeredIndex = questions.indexOf(question);
        // The student may already have moved on while the answer was being sent: leave their question as it is.
        if (currentIndex === answeredIndex) renderQuestion(); else renderNav();
        if (practice && data.animation_scenario) return;
        if (data.exam_failed) {
          // Too many mistakes: the server already closed the exam, so show the answer briefly, then the result.
          setTimeout(submitFinish, FEEDBACK_DELAY_MS);
          return;
        }
        // Leave time to listen to an explanation after either a correct or wrong answer.
        if (practice && (!data.is_correct || contentOf(question).has_explanation)) return;
        const advanceDelay = practice ? PRACTICE_ADVANCE_DELAY_MS : FEEDBACK_DELAY_MS;
        if (questions.every((q) => answered[q.id])) {
          // Everything is answered: offer to finish, same dialog as the Yakunlash button.
          setTimeout(() => { closeLightbox(); openModal(els.finishModal); }, advanceDelay);
          return;
        }
        if (practice && !autoAdvanceEnabled) return;
        setTimeout(() => {
          if (currentIndex === answeredIndex && !anyModalOpen() && (!practice || autoAdvanceEnabled)) {
            goToIndex(currentIndex + 1);
          }
        }, advanceDelay);
      })
      .catch(() => {
        leaving = true;
        window.location.reload();
      });
  }

  function openModal(modal) {
    modal.classList.add("exam-modal--open");
  }

  function closeModal(modal) {
    modal.classList.remove("exam-modal--open");
  }

  function isModalOpen(modal) {
    return Boolean(modal) && modal.classList.contains("exam-modal--open");
  }

  function anyModalOpen() {
    return isModalOpen(els.answerModal) || isModalOpen(els.finishModal);
  }

  async function toggleFullscreen() {
    try {
      if (window.top !== window.self && window.top.avtoExamToggleFullscreen) {
        await window.top.avtoExamToggleFullscreen();
      } else {
        const windowed = document.body.classList.toggle("exam--windowed");
        if (windowed) {
          if (document.fullscreenElement) await document.exitFullscreen();
        } else if (document.fullscreenEnabled) {
          await document.documentElement.requestFullscreen();
        }
      }
    } catch (error) {
      console.warn("Exam fullscreen toggle failed", error);
    }
  }

  function submitFinish() {
    leaving = true;
    els.finishForm.elements.lang.value = language;
    els.finishForm.submit();
  }

  // ---------- Staying in the test ----------
  // The browser's Back button must not drop the student out of a running test: it opens the
  // «finish the test?» dialog instead. Only finishing (button, timer, failed exam) leaves the page.
  function guardBackButton() {
    const trap = () => history.pushState({ examGuard: true }, "", window.location.href);
    // Chrome ignores history entries added before the student touched the page, so the entry
    // is added on the first touch or key press.
    let armed = false;
    const arm = () => {
      if (armed) return;
      armed = true;
      trap();
    };
    document.addEventListener("pointerdown", arm, { capture: true });
    document.addEventListener("keydown", arm, { capture: true });

    window.addEventListener("popstate", () => {
      if (leaving) return;
      trap();
      if (lightboxEl?.classList.contains("is-open")) { closeLightbox(); return; } // Back first closes the picture
      if (!anyModalOpen()) openModal(els.finishModal);
    });
    // Second guard (closing the tab, a fast double Back): the browser's own «leave the page?» question.
    window.addEventListener("beforeunload", (e) => {
      if (leaving) return;
      e.preventDefault();
      e.returnValue = "";
    });
  }

  // ---------- Full screen ----------
  // Browsers only allow full screen after a click, tap or key press, so there is no pop-up:
  // the first thing the student does on the page (an answer, a key, a tap) also opens full screen.
  function setupFullscreenStart() {
    if (phone.matches || !document.fullscreenEnabled || document.fullscreenElement || window.top !== window.self) return;
    const events = ["pointerdown", "keydown", "touchend"];
    const enter = (event) => {
      events.forEach((name) => document.removeEventListener(name, enter, true));
      // A fullscreen control must perform exactly one toggle, even on the
      // first interaction. Physical KeyL also works with Cyrillic keyboards.
      if (event.code === "KeyL" || event.target.closest?.("#fullscreenBtn")) return;
      if (document.body.classList.contains("exam--windowed")) return;
      if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
    };
    events.forEach((name) => document.addEventListener(name, enter, true));
  }

  document.addEventListener("fullscreenchange", () => {
    if (window.top === window.self && !document.fullscreenElement) {
      document.body.classList.add("exam--windowed");
    }
  });

  function formatTime(totalSeconds) {
    const pad = (n) => String(n).padStart(2, "0");
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    return hours ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
  }

  // ---------- Pause (marathon only) ----------
  // The server owns the clock: pausing stops it there, so a reload or another device can't gain time.
  const pauseOverlay = document.getElementById("pauseOverlay");
  const pauseRemaining = document.getElementById("pauseRemaining");
  let paused = Boolean(config.startPaused);

  function showPaused(state) {
    paused = state;
    document.body.classList.toggle("exam--paused", state);
    if (pauseOverlay) pauseOverlay.classList.toggle("is-open", state);
    if (pauseRemaining) pauseRemaining.textContent = formatTime(Math.max(remainingSeconds, 0));
    if (state) document.getElementById("resumeBtn")?.focus();
  }

  async function setPaused(state) {
    if (!config.pauseUrl || state === paused) return;
    showPaused(state); // react at once; the server's answer corrects the time
    try {
      const response = await fetch(config.pauseUrl, {
        method: "POST",
        headers: { "X-CSRFToken": config.csrfToken, "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ action: state ? "pause" : "resume" }),
      });
      if (!response.ok) throw new Error(response.status);
      const data = await response.json();
      remainingSeconds = data.remaining_seconds;
      showPaused(data.paused);
    } catch (error) {
      console.warn("Pause failed", error);
      showPaused(!state);
    }
  }

  function tickTimer() {
    if (paused) return;
    els.timerValue.textContent = formatTime(Math.max(remainingSeconds, 0));
    els.timer.classList.toggle("exam-timer--danger", remainingSeconds <= 60);

    if (remainingSeconds <= 0) {
      clearInterval(timerHandle);
      submitFinish();
      return;
    }
    remainingSeconds -= 1;
  }

  const timerHandle = setInterval(tickTimer, 1000);
  tickTimer();

  // The real exam has no arrow buttons (numbers and the keyboard arrows only).
  els.prevBtn?.addEventListener("click", () => goToIndex(currentIndex - 1));
  els.nextBtn?.addEventListener("click", () => goToIndex(currentIndex + 1));
  els.fullscreenBtn.addEventListener("click", toggleFullscreen);
  els.finishBtn.addEventListener("click", () => openModal(els.finishModal));
  document.getElementById("pauseBtn")?.addEventListener("click", () => setPaused(true));
  document.getElementById("resumeBtn")?.addEventListener("click", () => setPaused(false));
  if (paused) {
    els.timerValue.textContent = formatTime(Math.max(remainingSeconds, 0));
    showPaused(true);
  }

  if (!practice) {
    els.answerCancelBtn.addEventListener("click", cancelSelection);
    els.answerModal.addEventListener("click", (e) => {
      if (e.target === els.answerModal) cancelSelection();
    });
    els.answerConfirmBtn.addEventListener("click", confirmSelection);
    els.answerModalSelection.addEventListener("click", confirmSelection);
  }

  els.finishCancelBtn.addEventListener("click", () => closeModal(els.finishModal));
  els.finishConfirmBtn.addEventListener("click", submitFinish);

  document.addEventListener("keydown", (e) => {

    // While paused only P / Enter (resume) work; everything else stays locked behind the cover.
    if (paused) {
      e.preventDefault();
      if (!e.repeat && (e.code === "KeyP" || e.key === "Enter")) setPaused(false);
      return;
    }
    if (config.pauseUrl && e.code === "KeyP" && !anyModalOpen() && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      if (!e.repeat) setPaused(true);
      return;
    }

    if (isModalOpen(els.answerModal)) {
      if (e.key === "Enter" && !els.answerModal.contains(e.target)) {
        e.preventDefault();
        confirmSelection();
      }
      if (e.key === "Escape") { e.preventDefault(); cancelSelection(); }
      return;
    }

    if (isModalOpen(els.finishModal)) {
      if (e.key === "Enter") { e.preventDefault(); submitFinish(); }
      if (e.key === "Escape") { e.preventDefault(); closeModal(els.finishModal); }
      return;
    }

    if (lightboxEl && lightboxEl.classList.contains("is-open")) {
      if (e.key === "Escape" || e.key.toLowerCase() === "f") { e.preventDefault(); closeLightbox(); }
      return;
    }

    if (e.key.toLowerCase() === "s" && els.saveBtn && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      toggleSave();
      return;
    }

    if (e.key.toLowerCase() === "f" && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const zoom = els.imageBox.querySelector(".exam-zoomable:not([hidden])");
      if (zoom) { e.preventDefault(); zoom.click(); }
      return;
    }

    if (e.key === "Escape") {
      e.preventDefault();
      openModal(els.finishModal);
      return;
    }

    if (e.key === "ArrowLeft") { e.preventDefault(); goToIndex(currentIndex - 1); return; }
    if (e.key === "ArrowRight") { e.preventDefault(); goToIndex(currentIndex + 1); return; }

    if ((e.code === "KeyL" || e.key.toLowerCase() === "l") && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      if (!e.repeat) toggleFullscreen();
      return;
    }

    const fMatch = /^F(\d+)$/.exec(e.key);
    if (fMatch && !anyModalOpen()) {
      e.preventDefault();
      const position = parseInt(fMatch[1], 10) - 1;
      const option = els.optionsBox.children[position];
      if (option && !option.classList.contains("exam-option--locked")) {
        option.click();
      }
    }
  });

  function textScale(level) {
    return 1 + level * (level >= 0 ? TEXT_SIZE.stepUp : TEXT_SIZE.stepDown);
  }

  function readTextLevel() {
    const defaultLevel = phone.matches ? TEXT_SIZE.phoneLevel : 0;
    try {
      const stored = parseInt(window.localStorage.getItem(TEXT_SIZE.storageKey), 10);
      return Number.isNaN(stored) ? defaultLevel : Math.min(Math.max(stored, TEXT_SIZE.minLevel), TEXT_SIZE.maxLevel);
    } catch (error) {
      return defaultLevel;
    }
  }

  function saveTextLevel(level) {
    try {
      window.localStorage.setItem(TEXT_SIZE.storageKey, String(level));
    } catch (error) {
      // Storage can be blocked; the size still applies for this page.
    }
  }

  function setupTextSize() {
    if (!els.textUpBtn || !els.textDownBtn) return;
    let level = readTextLevel();

    const apply = () => {
      const scale = textScale(level);
      document.documentElement.style.setProperty("--exam-text-scale", scale.toFixed(2));
      els.textScaleValue.textContent = `${Math.round(scale * 100)}%`;
      els.textUpBtn.disabled = level >= TEXT_SIZE.maxLevel;
      els.textDownBtn.disabled = level <= TEXT_SIZE.minLevel;
    };

    const change = (step) => {
      level = Math.min(Math.max(level + step, TEXT_SIZE.minLevel), TEXT_SIZE.maxLevel);
      saveTextLevel(level);
      apply();
    };

    els.textUpBtn.addEventListener("click", () => change(1));
    els.textDownBtn.addEventListener("click", () => change(-1));
    apply();
  }

  function readAutoAdvance() {
    try {
      // On by default; only an explicit "0" (user switched it off) disables it.
      return window.localStorage.getItem(AUTO_ADVANCE_STORAGE_KEY) !== "0";
    } catch (error) {
      return true;
    }
  }

  function saveAutoAdvance(enabled) {
    try {
      window.localStorage.setItem(AUTO_ADVANCE_STORAGE_KEY, enabled ? "1" : "0");
    } catch (error) {
      // Storage can be blocked; the choice just won't be remembered.
    }
  }

  function setupAutoAdvance() {
    if (!els.autoAdvanceInput) return;
    autoAdvanceEnabled = readAutoAdvance();
    els.autoAdvanceInput.checked = autoAdvanceEnabled;
    els.autoAdvanceInput.addEventListener("change", () => {
      autoAdvanceEnabled = els.autoAdvanceInput.checked;
      saveAutoAdvance(autoAdvanceEnabled);
    });
  }

  let lightboxEl = null;
  let pictureZoom = null;

  // Touch zoom of the opened picture, the same on every phone: pinch to zoom, drag to move, double tap to zoom in / out.
  function setupPictureZoom(box, img) {
    const MAX = 5;
    const DOUBLE_TAP_SCALE = 2.5;
    const pointers = new Map();
    let view = { scale: 1, x: 0, y: 0 };
    let gesture = null; // where the fingers and the picture were when the number of fingers last changed
    let moved = false;
    let lastTap = null;

    const limit = (value, max) => Math.min(Math.max(value, -max), max);
    const paint = () => {
      // The picture's edges never come further in than the screen's edges.
      view.x = limit(view.x, Math.max(0, (img.offsetWidth * view.scale - box.clientWidth) / 2));
      view.y = limit(view.y, Math.max(0, (img.offsetHeight * view.scale - box.clientHeight) / 2));
      img.style.transform = view.scale > 1 ? `translate(${view.x}px, ${view.y}px) scale(${view.scale})` : "";
    };
    const reset = () => {
      pointers.clear();
      gesture = null;
      lastTap = null;
      moved = false;
      view = { scale: 1, x: 0, y: 0 };
      img.classList.remove("is-moving");
      img.style.transform = "";
    };
    // Change the scale so that the picture's point under `from` ends up under `to` (both measured from the centre).
    const zoomTo = (start, scale, from, to) => {
      const ratio = scale / start.scale;
      view = { scale, x: to.x - (from.x - start.x) * ratio, y: to.y - (from.y - start.y) * ratio };
      paint();
    };
    const fromCentre = (point) => ({ x: point.x - box.clientWidth / 2, y: point.y - box.clientHeight / 2 });
    const fingers = () => {
      const [a, b = a] = Array.from(pointers.values());
      return { middle: fromCentre({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }), spread: Math.hypot(a.x - b.x, a.y - b.y) };
    };
    const rebase = () => { gesture = pointers.size ? { ...fingers(), view: { ...view } } : null; };

    box.addEventListener("pointerdown", (event) => {
      if (event.pointerType === "mouse" || pointers.size === 2) return;
      if (!pointers.size) moved = false;
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      if (pointers.size === 2) moved = true;
      rebase();
    });
    box.addEventListener("pointermove", (event) => {
      if (!pointers.has(event.pointerId)) return;
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      const { middle, spread } = fingers();
      if (!moved && Math.hypot(middle.x - gesture.middle.x, middle.y - gesture.middle.y) < 8) return;
      moved = true;
      img.classList.add("is-moving");
      const scale = pointers.size === 2 && gesture.spread
        ? Math.min(Math.max(gesture.view.scale * spread / gesture.spread, 1), MAX)
        : gesture.view.scale;
      zoomTo(gesture.view, scale, gesture.middle, middle);
    });
    const release = (event) => {
      if (!pointers.delete(event.pointerId)) return;
      rebase();
      if (pointers.size) return;
      img.classList.remove("is-moving");
      if (moved || event.type === "pointercancel" || event.target !== img) { lastTap = null; return; }
      const tap = { x: event.clientX, y: event.clientY, time: performance.now() };
      if (lastTap && tap.time - lastTap.time < 320 && Math.hypot(tap.x - lastTap.x, tap.y - lastTap.y) < 40) {
        lastTap = null;
        const point = fromCentre(tap);
        zoomTo(view, view.scale > 1 ? 1 : DOUBLE_TAP_SCALE, point, point);
      } else {
        lastTap = tap;
      }
    };
    box.addEventListener("pointerup", release);
    box.addEventListener("pointercancel", release);
    // Safari would zoom the whole page on top of this.
    ["gesturestart", "gesturechange"].forEach((name) => box.addEventListener(name, (event) => event.preventDefault()));

    return { reset, moved: () => moved };
  }

  function ensureLightbox() {
    if (lightboxEl) return lightboxEl;
    lightboxEl = document.createElement("div");
    lightboxEl.className = "exam-lightbox";
    lightboxEl.innerHTML = '<img class="exam-lightbox__img" alt="">' +
      '<button type="button" class="exam-lightbox__close" aria-label="×"><i class="fas fa-times" aria-hidden="true"></i></button>';
    // Only a click on the dark backdrop closes it; clicks on the picture do nothing.
    lightboxEl.addEventListener("click", (e) => {
      if (e.target === lightboxEl && !pictureZoom.moved()) closeLightbox();
    });
    lightboxEl.querySelector(".exam-lightbox__close").addEventListener("click", closeLightbox);
    document.body.appendChild(lightboxEl);
    pictureZoom = setupPictureZoom(lightboxEl, lightboxEl.querySelector("img"));
    return lightboxEl;
  }

  function openLightbox(src) {
    if (anyModalOpen()) return;
    const box = ensureLightbox();
    pictureZoom.reset();
    box.querySelector("img").src = src;
    box.classList.add("is-open");
  }

  function closeLightbox() {
    if (lightboxEl) lightboxEl.classList.remove("is-open");
  }

  // ---------- Question language ----------
  // The student can read the questions in any of the languages; the choice is remembered on this device.
  function setupLanguage() {
    const buttons = Array.from(els.lang.querySelectorAll("[data-lang]"));
    const stored = (() => { try { return localStorage.getItem(LANGUAGE_STORAGE_KEY); } catch (e) { return null; } })();
    if (buttons.some((b) => b.dataset.lang === stored)) language = stored;

    const paint = () => {
      const index = buttons.findIndex((b) => b.dataset.lang === language);
      els.lang.style.setProperty("--lang-index", String(Math.max(index, 0)));
      buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === language)));
      const labels = buttons[index]?.dataset;
      const bilet = document.getElementById("examBilet");
      if (bilet && labels?.bilet) bilet.textContent = labels.bilet;
      if (labels?.finishLabel) {
        const { finishLabel, finishTitle, finishHint, finishCancel } = labels;
        els.finishBtn.querySelector(".exam-iconbtn__label").textContent = finishLabel;
        els.finishBtn.title = `${finishLabel} (ESC)`;
        els.finishConfirmBtn.textContent = finishLabel;
        if (finishTitle) document.getElementById("finishModalTitle").textContent = finishTitle;
        if (finishHint) document.getElementById("finishModalHint").textContent = finishHint;
        if (finishCancel) els.finishCancelBtn.textContent = finishCancel;
      }
    };

    let swapTimer = null;
    const choose = (next) => {
      if (next === language) return;
      language = next;
      try { localStorage.setItem(LANGUAGE_STORAGE_KEY, next); } catch (e) { /* storage unavailable: the choice just is not remembered */ }
      document.documentElement.lang = next === "uz-kr" ? "uz-Cyrl" : next;
      paint();
      if (pendingSelection) cancelSelection();

      // Fade the question out, swap its language, fade back in.
      clearTimeout(swapTimer);
      document.body.classList.add("exam--swapping");
      swapTimer = setTimeout(() => {
        renderQuestion({ keepOrder: true });
        document.body.classList.remove("exam--swapping");
      }, LANGUAGE_SWAP_MS);
    };

    buttons.forEach((button) => button.addEventListener("click", () => choose(button.dataset.lang)));
    paint();
  }

  setupLanguage();
  setupTextSize();
  setupAutoAdvance();
  setupStickyNumbers();
  setupSwipeNavigation();
  guardBackButton();
  setupFullscreenStart();
  renderQuestion();

  window.addEventListener("pagehide", () => {
    if (currentAnimation) currentAnimation.destroy();
    if (currentVoice) currentVoice.pause();
  }, { once: true });

  // A fresh real exam opens with an entrance animation (CSS); afterwards questions change without it.
  if (document.body.classList.contains("exam--intro")) {
    setTimeout(() => document.body.classList.remove("exam--intro"), 1600);
  }
})();
