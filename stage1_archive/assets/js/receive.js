/**
 * StrangerSpace — Receive a Message Page
 */

document.addEventListener("DOMContentLoaded", () => {
  const { Store, renderReactionsBar, renderMoodPill, showToast } = window.StrangerSpace;

  const envelopeWrapper = document.getElementById("envelope-wrapper");
  const openBtn = document.getElementById("open-envelope-btn");
  const envelopeControls = document.getElementById("envelope-controls");
  const revealedCard = document.getElementById("revealed-card");
  const moodPill = document.getElementById("message-mood");
  const sourceTag = document.getElementById("message-source");
  const messageText = document.getElementById("message-text");
  const messageOrigin = document.getElementById("message-origin");
  const reactionsBar = document.getElementById("reactions-bar");
  const anotherBtn = document.getElementById("discover-another-btn");
  const poolNote = document.getElementById("pool-status-note");

  let isAnimating = false;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function updatePoolStatus(result) {
    if (!poolNote) return;
    if (!result || result.totalPool === 0) {
      poolNote.textContent = "No sample messages available.";
      return;
    }
    const baseText = `Prototype sample pool: message ${result.positionInCycle} of ${result.totalPool} in this non-repeating cycle.`;
    poolNote.textContent = result.reshuffled
      ? `${baseText} Every note was discovered — the collection has been reshuffled.`
      : baseText;
  }

  function displayMessage(result) {
    const msg = result.message;
    if (!msg) {
      showToast("No messages found in the sample collection.");
      return;
    }

    renderMoodPill(moodPill, msg.mood);
    sourceTag.textContent = msg.isLocalDemo ? "Your Local Demo Note" : "Sample Prototype Note";
    messageText.textContent = msg.text;
    messageOrigin.textContent = msg.region ? `— Drifted from: ${msg.region}` : "— Drifted from an anonymous corner";

    renderReactionsBar(reactionsBar, msg);
    updatePoolStatus(result);

    if (result.reshuffled) {
      showToast("You've explored every sample message — reshuffling the universe.");
    }

    envelopeWrapper.classList.add("is-hidden");
    envelopeWrapper.classList.remove("is-opening");
    if (envelopeControls) envelopeControls.hidden = true;

    revealedCard.classList.add("is-visible");
    if (anotherBtn) anotherBtn.focus({ preventScroll: true });
  }

  function openEnvelopeSequence() {
    if (isAnimating) return;
    isAnimating = true;
    if (openBtn) openBtn.disabled = true;

    envelopeWrapper.classList.remove("is-hidden");
    if (envelopeControls) envelopeControls.hidden = false;
    revealedCard.classList.remove("is-visible");

    const delay = prefersReducedMotion() ? 60 : 640;

    requestAnimationFrame(() => {
      envelopeWrapper.classList.add("is-opening");
      setTimeout(() => {
        const result = Store.getNextMessage();
        displayMessage(result);
        isAnimating = false;
        if (openBtn) openBtn.disabled = false;
      }, delay);
    });
  }

  if (openBtn) {
    openBtn.addEventListener("click", openEnvelopeSequence);
  }

  if (envelopeWrapper) {
    envelopeWrapper.addEventListener("click", openEnvelopeSequence);
    envelopeWrapper.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openEnvelopeSequence();
      }
    });
  }

  if (anotherBtn) {
    anotherBtn.addEventListener("click", () => {
      if (isAnimating) return;
      revealedCard.classList.remove("is-visible");
      envelopeWrapper.classList.remove("is-hidden", "is-opening");
      if (envelopeControls) envelopeControls.hidden = false;

      const pause = prefersReducedMotion() ? 30 : 180;
      setTimeout(() => {
        openEnvelopeSequence();
      }, pause);
    });
  }

  // Show initial pool progress before first open
  const progress = Store.getPoolProgress();
  if (poolNote && progress.totalPool > 0) {
    poolNote.textContent = `Prototype sample pool: ${progress.seenCount} of ${progress.totalPool} discovered in this cycle.`;
  }
});
