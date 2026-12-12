/**
 * StrangerSpace — Homepage interactions
 */

document.addEventListener("DOMContentLoaded", () => {
  const { Store } = window.StrangerSpace;
  const counterEl = document.getElementById("global-message-count");
  const targetCount = Store.getGlobalSampleCount();

  if (counterEl) {
    const prefersReduced =
      document.body.classList.contains("calm-motion") ||
      (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

    if (prefersReduced) {
      counterEl.textContent = targetCount.toLocaleString();
    } else {
      const startVal = Math.max(0, targetCount - 160);
      const duration = 1100;
      const startTime = performance.now();

      function animateCount(now) {
        const progress = Math.min(1, (now - startTime) / duration);
        const eased = 1 - Math.pow(1 - progress, 3);
        const current = Math.round(startVal + (targetCount - startVal) * eased);
        counterEl.textContent = current.toLocaleString();
        if (progress < 1) {
          requestAnimationFrame(animateCount);
        }
      }
      requestAnimationFrame(animateCount);
    }
  }
});
