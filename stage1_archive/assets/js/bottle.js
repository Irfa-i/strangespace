/**
 * StrangerSpace — Message in a Bottle Page
 */

document.addEventListener("DOMContentLoaded", () => {
  const { Store, renderReactionsBar, renderMoodPill, showToast } = window.StrangerSpace;

  const bottleBtn = document.getElementById("bottle-btn");
  const openBottleBtn = document.getElementById("open-bottle-btn");
  const statusBadge = document.getElementById("ocean-status-badge");
  const scrollCard = document.getElementById("bottle-scroll-card");
  const moodPill = document.getElementById("bottle-mood");
  const sourceTag = document.getElementById("bottle-source");
  const messageText = document.getElementById("bottle-text");
  const messageOrigin = document.getElementById("bottle-origin");
  const reactionsBar = document.getElementById("bottle-reactions");
  const nextBottleBtn = document.getElementById("next-bottle-btn");

  let isOpening = false;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function openBottle() {
    if (isOpening) return;
    isOpening = true;
    if (openBottleBtn) openBottleBtn.disabled = true;
    if (nextBottleBtn) nextBottleBtn.disabled = true;

    bottleBtn.classList.add("is-uncorked");
    if (statusBadge) statusBadge.textContent = "Uncorking glowing bottle...";

    const delay = prefersReducedMotion() ? 60 : 520;
    setTimeout(() => {
      const result = Store.getNextMessage();
      const msg = result.message;

      if (!msg) {
        showToast("No sample messages available right now.");
        isOpening = false;
        if (openBottleBtn) openBottleBtn.disabled = false;
        if (nextBottleBtn) nextBottleBtn.disabled = false;
        return;
      }

      renderMoodPill(moodPill, msg.mood);
      sourceTag.textContent = msg.isLocalDemo ? "Your Local Demo Note" : "Sample Ocean Note";
      messageText.textContent = msg.text;
      messageOrigin.textContent = msg.region ? `— Washed ashore from: ${msg.region}` : "— Washed ashore from distant waters";

      renderReactionsBar(reactionsBar, msg);

      scrollCard.classList.add("is-visible");
      if (statusBadge) {
        statusBadge.textContent = `Bottle ${result.positionInCycle} of ${result.totalPool} in this cycle`;
      }
      if (openBottleBtn) {
        openBottleBtn.textContent = "Cast Bottle Back & Find Another";
      }

      if (result.reshuffled) {
        showToast("Every bottle in the ocean was read — new tides have brought fresh bottles.");
      }

      isOpening = false;
      if (openBottleBtn) openBottleBtn.disabled = false;
      if (nextBottleBtn) nextBottleBtn.disabled = false;
      scrollCard.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "nearest" });
    }, delay);
  }

  function handleBottleTrigger() {
    if (isOpening) return;
    if (bottleBtn.classList.contains("is-uncorked")) {
      bottleBtn.classList.remove("is-uncorked");
      scrollCard.classList.remove("is-visible");
      if (statusBadge) statusBadge.textContent = "A new bottle is drifting closer...";
      setTimeout(openBottle, prefersReducedMotion() ? 40 : 280);
    } else {
      openBottle();
    }
  }

  if (bottleBtn) {
    bottleBtn.addEventListener("click", handleBottleTrigger);
  }

  if (openBottleBtn) {
    openBottleBtn.addEventListener("click", handleBottleTrigger);
  }

  if (nextBottleBtn) {
    nextBottleBtn.addEventListener("click", handleBottleTrigger);
  }

  const progress = Store.getPoolProgress();
  if (statusBadge && progress.totalPool > 0) {
    statusBadge.textContent = `${progress.seenCount} of ${progress.totalPool} bottles opened in this cycle`;
  }
});
