/**
 * StrangerSpace — Receive Page (Random, Mood-Based, Daily Surprise + Journey Controls)
 */

document.addEventListener("DOMContentLoaded", () => {
  const {
    MOODS_LIST,
    MOOD_ICONS,
    apiFetch,
    renderReactionsBar,
    renderJourneyControls,
    renderMoodPill,
    showToast
  } = window.StrangerSpace;

  const modeTabs = document.querySelectorAll(".mode-tab");
  const moodPanel = document.getElementById("mood-discovery-panel");
  const moodChipsWrap = document.getElementById("discover-mood-chips");
  const clearMoodPrefBtn = document.getElementById("clear-mood-pref-btn");
  const moodPrefStatus = document.getElementById("mood-pref-status");

  const envelopeWrapper = document.getElementById("envelope-wrapper");
  const openBtn = document.getElementById("open-envelope-btn");
  const envelopeControls = document.getElementById("envelope-controls");
  const loadingStatus = document.getElementById("receive-loading-status");
  const revealedCard = document.getElementById("revealed-card");
  const quietCard = document.getElementById("quiet-universe-card");
  const quietMessage = document.getElementById("quiet-universe-text");
  const retryQuietBtn = document.getElementById("retry-quiet-btn");

  const moodPill = document.getElementById("message-mood");
  const sourceTag = document.getElementById("message-source");
  const messageText = document.getElementById("message-text");
  const messageOrigin = document.getElementById("message-origin");
  const reactionsBar = document.getElementById("reactions-bar");
  const journeyContainer = document.getElementById("report-container");
  const anotherBtn = document.getElementById("discover-another-btn");

  const historySection = document.getElementById("my-deliveries-section");
  const historyList = document.getElementById("my-deliveries-list");

  let activeMode = "random";
  let selectedMood = null;
  let isBusy = false;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function syncModeUI() {
    modeTabs.forEach((tab) => {
      const isCurrent = tab.getAttribute("data-mode") === activeMode;
      tab.classList.toggle("is-active", isCurrent);
      tab.setAttribute("aria-selected", String(isCurrent));
    });
    if (moodPanel) {
      moodPanel.hidden = activeMode !== "mood";
    }
    if (openBtn) {
      if (activeMode === "daily") {
        openBtn.textContent = "🎁 Open Daily Surprise";
      } else if (activeMode === "recommended") {
        openBtn.textContent = "🧭 Find Matched Message";
      } else if (activeMode === "mood" && selectedMood) {
        openBtn.textContent = `✨ Discover ${selectedMood} Note`;
      } else {
        openBtn.textContent = "✨ Open Envelope";
      }
    }
  }

  function renderMoodChips() {
    if (!moodChipsWrap) return;
    moodChipsWrap.innerHTML = "";
    MOODS_LIST.forEach((mood) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "mood-chip";
      btn.setAttribute("data-mood", mood);
      btn.setAttribute("aria-pressed", String(selectedMood === mood));
      btn.textContent = `${MOOD_ICONS[mood] || "✨"} ${mood}`;
      btn.addEventListener("click", async () => {
        selectedMood = mood;
        moodChipsWrap.querySelectorAll(".mood-chip").forEach((c) => {
          c.setAttribute("aria-pressed", String(c.getAttribute("data-mood") === mood));
        });
        syncModeUI();
        try {
          await apiFetch("/api/preferences", {
            method: "PUT",
            body: JSON.stringify({ preferred_mood: mood })
          });
          if (moodPrefStatus) moodPrefStatus.textContent = `Saved mood preference: ${mood}`;
        } catch (_err) {
          // non-fatal preference error
        }
      });
      moodChipsWrap.appendChild(btn);
    });
  }

  async function loadMoodPreference() {
    try {
      const res = await apiFetch("/api/preferences");
      if (res.ok && res.data && res.data.preferences && res.data.preferences.preferred_mood) {
        selectedMood = res.data.preferences.preferred_mood;
        renderMoodChips();
        syncModeUI();
        if (moodPrefStatus) moodPrefStatus.textContent = `Saved preference: ${selectedMood}`;
      }
    } catch (_err) {
      // ignore preference load failure
    }
  }

  if (clearMoodPrefBtn) {
    clearMoodPrefBtn.addEventListener("click", async () => {
      selectedMood = null;
      activeMode = "random";
      renderMoodChips();
      syncModeUI();
      try {
        await apiFetch("/api/preferences", {
          method: "PUT",
          body: JSON.stringify({ preferred_mood: null })
        });
      } catch (_err) {
        // ignore
      }
      if (moodPrefStatus) moodPrefStatus.textContent = "Preferences cleared — returned to random discovery.";
      showToast("Mood preference cleared.");
    });
  }

  modeTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      activeMode = tab.getAttribute("data-mode") || "random";
      if (quietCard) quietCard.classList.remove("is-visible");
      revealedCard.classList.remove("is-visible");
      envelopeWrapper.classList.remove("is-hidden", "is-opening");
      if (envelopeControls) envelopeControls.hidden = false;
      syncModeUI();
    });
  });

  function showQuietState(message, isError = false) {
    envelopeWrapper.classList.add("is-hidden");
    envelopeWrapper.classList.remove("is-opening");
    if (envelopeControls) envelopeControls.hidden = true;
    revealedCard.classList.remove("is-visible");
    if (quietMessage) {
      quietMessage.textContent =
        message || "The universe is quiet right now. Leave a message and come back soon.";
      quietMessage.style.color = isError ? "var(--accent-rose)" : "var(--text-secondary)";
    }
    if (quietCard) quietCard.classList.add("is-visible");
  }

  function displayMessage(msg) {
    if (quietCard) quietCard.classList.remove("is-visible");
    renderMoodPill(moodPill, msg.mood);
    if (sourceTag) {
      sourceTag.textContent =
        activeMode === "daily" ? "Daily Surprise · Delivered" : "Delivered to Your Session";
    }
    messageText.textContent = msg.message_text;
    if (messageOrigin) {
      const dt = msg.created_at ? new Date(msg.created_at) : null;
      messageOrigin.textContent =
        dt && !isNaN(dt)
          ? `— Sent anonymously on ${dt.toLocaleDateString()}`
          : "— Sent anonymously from somewhere in the world";
    }

    renderReactionsBar(reactionsBar, msg);
    renderJourneyControls(journeyContainer, msg);

    envelopeWrapper.classList.add("is-hidden");
    envelopeWrapper.classList.remove("is-opening");
    if (envelopeControls) envelopeControls.hidden = true;

    revealedCard.classList.add("is-visible");
    if (anotherBtn) anotherBtn.focus({ preventScroll: true });
    loadDeliveryHistory();
  }

  async function loadDeliveryHistory() {
    if (!historySection || !historyList) return;
    try {
      const res = await apiFetch("/api/messages/my-deliveries");
      if (!res.ok || !res.data || !Array.isArray(res.data.deliveries) || res.data.deliveries.length === 0) {
        historySection.hidden = true;
        return;
      }
      historySection.hidden = false;
      historyList.innerHTML = "";
      res.data.deliveries.slice(0, 6).forEach((item) => {
        const card = document.createElement("article");
        card.className = "glass-subcard";
        card.style.padding = "1rem 1.15rem";

        const meta = document.createElement("div");
        meta.style.display = "flex";
        meta.style.justifyContent = "space-between";
        meta.style.alignItems = "center";
        meta.style.gap = "0.5rem";
        meta.style.marginBottom = "0.5rem";

        const pill = document.createElement("span");
        renderMoodPill(pill, item.mood);

        const time = document.createElement("span");
        time.style.fontSize = "0.78rem";
        time.style.color = "var(--text-muted)";
        const dt = item.delivered_at ? new Date(item.delivered_at) : null;
        time.textContent = dt && !isNaN(dt) ? `Delivered ${dt.toLocaleString()}` : "Delivered";

        meta.appendChild(pill);
        meta.appendChild(time);

        const body = document.createElement("p");
        body.style.margin = "0";
        body.style.color = "var(--text-primary)";
        body.style.whiteSpace = "pre-wrap";
        body.textContent = item.message_text;

        card.appendChild(meta);
        card.appendChild(body);
        historyList.appendChild(card);
      });
    } catch (_err) {
      // non-fatal
    }
  }

  async function discoverAndOpen() {
    if (isBusy) return;
    if (activeMode === "mood" && !selectedMood) {
      showToast("Please choose a mood first, or switch to Random discovery.");
      return;
    }

    isBusy = true;
    [openBtn, anotherBtn, retryQuietBtn].forEach((b) => {
      if (b) b.disabled = true;
    });

    if (quietCard) quietCard.classList.remove("is-visible");
    revealedCard.classList.remove("is-visible");
    envelopeWrapper.classList.remove("is-hidden", "is-opening");
    if (envelopeControls) envelopeControls.hidden = false;
    if (loadingStatus) loadingStatus.textContent = "Listening across the night sky...";

    let endpoint = "/api/discover/random";
    if (activeMode === "mood" && selectedMood) {
      endpoint = `/api/discover/mood/${encodeURIComponent(selectedMood)}`;
    } else if (activeMode === "recommended") {
      endpoint = selectedMood
        ? `/api/discover/recommended?mood=${encodeURIComponent(selectedMood)}`
        : "/api/discover/recommended";
    } else if (activeMode === "daily") {
      endpoint = "/api/discover/daily";
    }

    try {
      const animDelay = prefersReducedMotion() ? 40 : 540;
      const [res] = await Promise.all([
        apiFetch(endpoint, { method: "GET" }),
        new Promise((resolve) => setTimeout(resolve, animDelay))
      ]);

      if (loadingStatus) loadingStatus.textContent = "";

      if (res.ok && res.data && res.data.data) {
        envelopeWrapper.classList.add("is-opening");
        setTimeout(() => {
          displayMessage(res.data.data);
          isBusy = false;
          [openBtn, anotherBtn, retryQuietBtn].forEach((b) => {
            if (b) b.disabled = false;
          });
        }, prefersReducedMotion() ? 40 : 480);
        return;
      }

      if (res.data && res.data.code === "NO_MESSAGE_AVAILABLE") {
        showQuietState(res.data.message || "The universe is quiet right now. Leave a message and come back soon.", false);
      } else if (res.data && (res.data.code === "DAILY_ALREADY_CLAIMED" || res.data.code === "DAILY_NOT_YET_REVEALED")) {
        showQuietState(res.data.message, false);
      } else {
        showQuietState(
          (res.data && res.data.message) || "Unable to retrieve a message right now.",
          true
        );
      }
    } catch (_err) {
      if (loadingStatus) loadingStatus.textContent = "";
      showToast("Network error while connecting to StrangerSpace.");
      showQuietState("Unable to reach the StrangerSpace server right now.", true);
    }

    isBusy = false;
    [openBtn, anotherBtn, retryQuietBtn].forEach((b) => {
      if (b) b.disabled = false;
    });
  }

  if (openBtn) openBtn.addEventListener("click", discoverAndOpen);
  if (anotherBtn) anotherBtn.addEventListener("click", discoverAndOpen);
  if (retryQuietBtn) retryQuietBtn.addEventListener("click", discoverAndOpen);

  if (envelopeWrapper) {
    envelopeWrapper.addEventListener("click", discoverAndOpen);
    envelopeWrapper.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        discoverAndOpen();
      }
    });
  }

  renderMoodChips();
  syncModeUI();
  loadMoodPreference();
  loadDeliveryHistory();
});
