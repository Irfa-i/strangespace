/**
 * StrangerSpace — Send a Message Page
 */

document.addEventListener("DOMContentLoaded", () => {
  const { Store, showToast, renderMoodPill } = window.StrangerSpace;

  const MAX_CHARS = 500;
  const MIN_CHARS = 3;

  const form = document.getElementById("send-form");
  const composerCard = document.getElementById("composer-card");
  const textarea = document.getElementById("message-input");
  const charCounter = document.getElementById("char-counter");
  const formError = document.getElementById("form-error");
  const piiWarning = document.getElementById("pii-warning");
  const moodChipsContainer = document.getElementById("mood-chips");
  const submitBtn = document.getElementById("release-btn");

  const releaseFlight = document.getElementById("release-flight");
  const confirmationCard = document.getElementById("send-confirmation");
  const writeAnotherBtn = document.getElementById("write-another-btn");

  const localListSection = document.getElementById("local-notes-section");
  const localListContainer = document.getElementById("local-notes-list");
  const clearLocalBtn = document.getElementById("clear-local-notes-btn");

  let selectedMood = null;
  let isSubmitting = false;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function detectSensitiveHints(text) {
    const emailPattern = /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i;
    const phonePattern = /(?:\+?\d[\d\s().-]{7,}\d)/;
    const handlePattern = /(?:^|\s)@[A-Za-z0-9_]{3,}/;
    const urlPattern = /(?:https?:\/\/|www\.)\S+/i;
    return (
      emailPattern.test(text) ||
      phonePattern.test(text) ||
      handlePattern.test(text) ||
      urlPattern.test(text)
    );
  }

  function updateCounterAndHints() {
    if (!textarea || !charCounter) return;
    if (textarea.value.length > MAX_CHARS) {
      textarea.value = textarea.value.slice(0, MAX_CHARS);
    }

    const len = textarea.value.length;
    charCounter.textContent = `${len} / ${MAX_CHARS}`;
    charCounter.classList.toggle("is-near", len >= 420 && len < MAX_CHARS);
    charCounter.classList.toggle("is-limit", len >= MAX_CHARS);

    if (formError && textarea.value.trim().length >= MIN_CHARS) {
      formError.textContent = "";
      textarea.classList.remove("has-error");
    }

    if (piiWarning) {
      const hasSensitive = detectSensitiveHints(textarea.value);
      piiWarning.classList.toggle("is-visible", hasSensitive);
    }
  }

  function initMoodChips() {
    if (!moodChipsContainer) return;
    const chips = moodChipsContainer.querySelectorAll(".mood-chip");
    chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        const mood = chip.getAttribute("data-mood");
        const alreadySelected = selectedMood === mood;

        chips.forEach((c) => c.setAttribute("aria-pressed", "false"));
        if (alreadySelected) {
          selectedMood = null;
        } else {
          selectedMood = mood;
          chip.setAttribute("aria-pressed", "true");
        }
      });
    });
  }

  function renderLocalNotes() {
    if (!localListSection || !localListContainer) return;
    const demos = Store.getDemoMessages();
    if (demos.length === 0) {
      localListSection.hidden = true;
      localListContainer.innerHTML = "";
      return;
    }

    localListSection.hidden = false;
    localListContainer.innerHTML = "";

    demos.slice(0, 6).forEach((note) => {
      const item = document.createElement("article");
      item.className = "glass-subcard";
      item.style.padding = "1rem 1.15rem";

      const topRow = document.createElement("div");
      topRow.style.display = "flex";
      topRow.style.flexWrap = "wrap";
      topRow.style.justifyContent = "space-between";
      topRow.style.alignItems = "center";
      topRow.style.gap = "0.5rem";
      topRow.style.marginBottom = "0.55rem";

      const pill = document.createElement("span");
      renderMoodPill(pill, note.mood);

      const timeEl = document.createElement("span");
      timeEl.style.fontSize = "0.78rem";
      timeEl.style.color = "var(--text-muted)";
      const dt = note.createdAt ? new Date(note.createdAt) : null;
      timeEl.textContent = dt && !isNaN(dt) ? `Saved locally · ${dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "Saved locally";

      topRow.appendChild(pill);
      topRow.appendChild(timeEl);

      const body = document.createElement("p");
      body.style.margin = "0";
      body.style.color = "var(--text-primary)";
      body.style.whiteSpace = "pre-wrap";
      body.style.wordBreak = "break-word";
      body.textContent = note.text;

      item.appendChild(topRow);
      item.appendChild(body);
      localListContainer.appendChild(item);
    });
  }

  function resetComposer() {
    if (!form || !composerCard || !confirmationCard) return;
    form.reset();
    selectedMood = null;
    if (moodChipsContainer) {
      moodChipsContainer.querySelectorAll(".mood-chip").forEach((c) => {
        c.setAttribute("aria-pressed", "false");
      });
    }
    if (formError) formError.textContent = "";
    if (textarea) textarea.classList.remove("has-error");
    if (piiWarning) piiWarning.classList.remove("is-visible");
    updateCounterAndHints();

    confirmationCard.classList.remove("is-visible");
    if (releaseFlight) releaseFlight.classList.remove("is-active");
    composerCard.hidden = false;
    composerCard.classList.remove("is-releasing");
    isSubmitting = false;
    if (submitBtn) submitBtn.disabled = false;
    if (textarea) textarea.focus();
  }

  if (textarea) {
    textarea.addEventListener("input", updateCounterAndHints);
    updateCounterAndHints();
  }

  initMoodChips();
  renderLocalNotes();

  if (form) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (isSubmitting || !textarea) return;

      const trimmed = textarea.value.trim();
      if (trimmed.length === 0) {
        formError.textContent = "Please write a message before releasing it into the universe.";
        textarea.classList.add("has-error");
        textarea.focus();
        return;
      }

      if (trimmed.length < MIN_CHARS) {
        formError.textContent = `Please write at least ${MIN_CHARS} characters so a stranger receives a complete thought.`;
        textarea.classList.add("has-error");
        textarea.focus();
        return;
      }

      if (trimmed.length > MAX_CHARS) {
        formError.textContent = `Messages must stay within ${MAX_CHARS} characters.`;
        textarea.classList.add("has-error");
        textarea.focus();
        return;
      }

      isSubmitting = true;
      if (submitBtn) submitBtn.disabled = true;
      formError.textContent = "";
      textarea.classList.remove("has-error");

      Store.addDemoMessage(trimmed, selectedMood);
      renderLocalNotes();

      if (prefersReducedMotion()) {
        composerCard.hidden = true;
        confirmationCard.classList.add("is-visible");
        isSubmitting = false;
        if (writeAnotherBtn) writeAnotherBtn.focus();
        return;
      }

      composerCard.classList.add("is-releasing");
      setTimeout(() => {
        composerCard.hidden = true;
        if (releaseFlight) releaseFlight.classList.add("is-active");

        setTimeout(() => {
          if (releaseFlight) releaseFlight.classList.remove("is-active");
          confirmationCard.classList.add("is-visible");
          isSubmitting = false;
          if (writeAnotherBtn) writeAnotherBtn.focus();
        }, 1150);
      }, 650);
    });
  }

  if (writeAnotherBtn) {
    writeAnotherBtn.addEventListener("click", resetComposer);
  }

  if (clearLocalBtn) {
    clearLocalBtn.addEventListener("click", () => {
      Store.clearDemoMessages();
      renderLocalNotes();
      showToast("Cleared local demo messages from this browser.");
    });
  }
});
