/**
 * StrangerSpace — Homepage Real Database Stats (Stage 2)
 */

document.addEventListener("DOMContentLoaded", async () => {
  const { apiFetch } = window.StrangerSpace;
  const counterEl = document.getElementById("global-message-count");
  const breakdownEl = document.getElementById("stats-breakdown");

  if (!counterEl) return;

  try {
    const res = await apiFetch("/api/messages/stats");
    if (res.ok && res.data && res.data.stats) {
      const s = res.data.stats;
      counterEl.textContent = Number(s.total_submitted || 0).toLocaleString();
      if (breakdownEl) {
        breakdownEl.textContent =
          `Approved: ${s.total_approved} · Active waiting: ${s.total_active} · Delivered: ${s.total_delivered}`;
      }
    } else {
      counterEl.textContent = "0";
      if (breakdownEl) breakdownEl.textContent = "Unable to load live statistics.";
    }
  } catch (_err) {
    counterEl.textContent = "—";
    if (breakdownEl) breakdownEl.textContent = "Statistics temporarily unavailable.";
  }
});
