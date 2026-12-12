/**
 * StrangerSpace — About & Prototype Data Controls
 */

document.addEventListener("DOMContentLoaded", () => {
  const { Store, showToast } = window.StrangerSpace;

  const summaryEl = document.getElementById("prototype-storage-summary");
  const resetCycleBtn = document.getElementById("reset-cycle-btn");
  const clearAllBtn = document.getElementById("clear-all-data-btn");

  function refreshSummary() {
    if (!summaryEl) return;
    const demos = Store.getDemoMessages();
    const progress = Store.getPoolProgress();
    summaryEl.textContent =
      `Local demo messages saved in this browser: ${demos.length} · ` +
      `Sample cycle progress: ${progress.seenCount} of ${progress.totalPool} seen.`;
  }

  if (resetCycleBtn) {
    resetCycleBtn.addEventListener("click", () => {
      Store.resetCycle();
      refreshSummary();
      showToast("Non-repeating message cycle reset.");
    });
  }

  if (clearAllBtn) {
    clearAllBtn.addEventListener("click", () => {
      Store.clearAllLocalData();
      document.body.classList.remove("calm-motion");
      const motionBtn = document.getElementById("calm-motion-toggle");
      if (motionBtn) {
        motionBtn.setAttribute("aria-pressed", "false");
        motionBtn.textContent = "🌙 Calm Motion";
      }
      window.dispatchEvent(new CustomEvent("strangerspace:motion-change"));
      refreshSummary();
      showToast("All local prototype preferences and demo notes cleared.");
    });
  }

  refreshSummary();
});
