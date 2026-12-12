/**
 * StrangerSpace — Message in a Bottle 2.0 (Discover + Release + Stats + Journeys)
 */

document.addEventListener("DOMContentLoaded", () => {
  const {
    apiFetch,
    renderReactionsBar,
    renderJourneyControls,
    renderMoodPill,
    showToast
  } = window.StrangerSpace;

  const modeTabs = document.querySelectorAll(".mode-tab");
  const discoverView = document.getElementById("bottle-discover-view");
  const releaseView = document.getElementById("bottle-release-view");
  const statsStrip = document.getElementById("bottle-stats-strip");

  const bottleBtn = document.getElementById("bottle-btn");
  const openBottleBtn = document.getElementById("open-bottle-btn");
  const statusBadge = document.getElementById("ocean-status-badge");
  const scrollCard = document.getElementById("bottle-scroll-card");
  const quietCard = document.getElementById("bottle-quiet-card");
  const quietText = document.getElementById("bottle-quiet-text");

  const moodPill = document.getElementById("bottle-mood");
  const sourceTag = document.getElementById("bottle-source");
  const messageText = document.getElementById("bottle-text");
  const messageOrigin = document.getElementById("bottle-origin");
  const reactionsBar = document.getElementById("bottle-reactions");
  const journeyContainer = document.getElementById("bottle-report-container");
  const nextBottleBtn = document.getElementById("next-bottle-btn");

  const releaseForm = document.getElementById("bottle-release-form");
  const releaseText = document.getElementById("bottle-input");
  const releaseCounter = document.getElementById("bottle-char-counter");
  const releaseError = document.getElementById("bottle-form-error");
  const releaseMoodChips = document.getElementById("bottle-mood-chips");
  const releaseSubmitBtn = document.getElementById("bottle-submit-btn");
  const releaseConfirm = document.getElementById("bottle-release-confirmation");
  const releaseCodeEl = document.getElementById("bottle-retrieval-code");
  const releaseAnotherBtn = document.getElementById("release-another-bottle-btn");

  let isBusy = false;
  let releaseMood = null;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  async function refreshBottleStats() {
    if (!statsStrip) return;
    try {
      const res = await apiFetch("/api/bottles/stats");
      if (res.ok && res.data && res.data.stats) {
        const s = res.data.stats;
        statsStrip.textContent =
          `Floating bottles: ${s.total_floating} · Discovered: ${s.total_discovered} · Total released: ${s.total_released} · Expired: ${s.total_expired}`;
      }
    } catch (_err) {
      // ignore
    }
  }

  modeTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const mode = tab.getAttribute("data-bottle-mode");
      modeTabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("is-active", active);
        t.setAttribute("aria-selected", String(active));
      });
      if (discoverView) discoverView.hidden = mode !== "discover";
      if (releaseView) releaseView.hidden = mode !== "release";
    });
  });

  async function openBottle() {
    if (isBusy) return;
    isBusy = true;
    if (openBottleBtn) openBottleBtn.disabled = true;
    if (nextBottleBtn) nextBottleBtn.disabled = true;

    if (quietCard) quietCard.classList.remove("is-visible");
    scrollCard.classList.remove("is-visible");
    bottleBtn.classList.add("is-uncorked");
    if (statusBadge) statusBadge.textContent = "Listening to the midnight tide...";

    try {
      const delay = prefersReducedMotion() ? 40 : 480;
      const [res] = await Promise.all([
        apiFetch("/api/bottles/discover", { method: "POST", body: "{}" }),
        new Promise((resolve) => setTimeout(resolve, delay))
      ]);

      if (res.ok && res.data && res.data.data) {
        const msg = res.data.data;
        renderMoodPill(moodPill, msg.mood);
        if (sourceTag) sourceTag.textContent = "Ocean Bottle · Delivered to Your Session";
        messageText.textContent = msg.message_text;
        if (messageOrigin) {
          const dt = msg.created_at ? new Date(msg.created_at) : null;
          messageOrigin.textContent =
            dt && !isNaN(dt)
              ? `— Washed ashore · ${dt.toLocaleDateString()}`
              : "— Washed ashore from distant waters";
        }

        renderReactionsBar(reactionsBar, msg);
        renderJourneyControls(journeyContainer, msg);

        scrollCard.classList.add("is-visible");
        if (statusBadge) statusBadge.textContent = "Bottle uncorked";
        if (openBottleBtn) openBottleBtn.textContent = "🌊 Find Another Bottle";
        refreshBottleStats();
        scrollCard.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "nearest" });
      } else {
        bottleBtn.classList.remove("is-uncorked");
        const isEmpty = res.data && res.data.code === "NO_MESSAGE_AVAILABLE";
        if (statusBadge) statusBadge.textContent = isEmpty ? "Calm waters — no bottles floating" : "Tide interrupted";
        if (quietText) {
          quietText.textContent = isEmpty
            ? "The digital ocean is calm right now. Release a bottle or return soon."
            : (res.data && res.data.message) || "Unable to retrieve a bottle right now.";
        }
        if (quietCard) quietCard.classList.add("is-visible");
      }
    } catch (_err) {
      bottleBtn.classList.remove("is-uncorked");
      if (statusBadge) statusBadge.textContent = "Connection error";
      showToast("Unable to connect to StrangerSpace server.");
    }

    isBusy = false;
    if (openBottleBtn) openBottleBtn.disabled = false;
    if (nextBottleBtn) nextBottleBtn.disabled = false;
  }

  function handleBottleTrigger() {
    if (isBusy) return;
    if (bottleBtn.classList.contains("is-uncorked")) {
      bottleBtn.classList.remove("is-uncorked");
      scrollCard.classList.remove("is-visible");
      if (statusBadge) statusBadge.textContent = "Reaching for another bottle...";
      setTimeout(openBottle, prefersReducedMotion() ? 30 : 220);
    } else {
      openBottle();
    }
  }

  if (bottleBtn) bottleBtn.addEventListener("click", handleBottleTrigger);
  if (openBottleBtn) openBottleBtn.addEventListener("click", handleBottleTrigger);
  if (nextBottleBtn) nextBottleBtn.addEventListener("click", handleBottleTrigger);

  // Release a Bottle Form
  if (releaseMoodChips) {
    releaseMoodChips.querySelectorAll(".mood-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const mood = chip.getAttribute("data-mood");
        const same = releaseMood === mood;
        releaseMoodChips.querySelectorAll(".mood-chip").forEach((c) => c.setAttribute("aria-pressed", "false"));
        if (same) {
          releaseMood = null;
        } else {
          releaseMood = mood;
          chip.setAttribute("aria-pressed", "true");
        }
      });
    });
  }

  if (releaseText && releaseCounter) {
    releaseText.addEventListener("input", () => {
      if (releaseText.value.length > 500) releaseText.value = releaseText.value.slice(0, 500);
      releaseCounter.textContent = `${releaseText.value.length} / 500`;
      if (releaseError && releaseText.value.trim()) releaseError.textContent = "";
    });
  }

  if (releaseForm && releaseText) {
    releaseForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const trimmed = releaseText.value.trim();
      if (!trimmed) {
        if (releaseError) releaseError.textContent = "Please write a message before releasing a bottle.";
        return;
      }
      if (releaseSubmitBtn) releaseSubmitBtn.disabled = true;
      try {
        const res = await apiFetch("/api/bottles/release", {
          method: "POST",
          body: JSON.stringify({ message_text: trimmed, mood: releaseMood })
        });
        if (res.ok && res.data && res.data.success) {
          releaseForm.hidden = true;
          if (releaseCodeEl) {
            releaseCodeEl.textContent = (res.data.data && res.data.data.reply_retrieval_code) || "";
          }
          if (releaseConfirm) releaseConfirm.hidden = false;
          refreshBottleStats();
          showToast("Message bottle submitted for review.");
        } else {
          if (releaseError) {
            releaseError.textContent = (res.data && res.data.message) || "Unable to release bottle.";
          }
        }
      } catch (_err) {
        if (releaseError) releaseError.textContent = "Network error while releasing bottle.";
      } finally {
        if (releaseSubmitBtn) releaseSubmitBtn.disabled = false;
      }
    });
  }

  if (releaseAnotherBtn && releaseForm && releaseConfirm) {
    releaseAnotherBtn.addEventListener("click", () => {
      releaseForm.reset();
      releaseMood = null;
      if (releaseMoodChips) {
        releaseMoodChips.querySelectorAll(".mood-chip").forEach((c) => c.setAttribute("aria-pressed", "false"));
      }
      if (releaseCounter) releaseCounter.textContent = "0 / 500";
      releaseConfirm.hidden = true;
      releaseForm.hidden = false;
    });
  }

  refreshBottleStats();
});
