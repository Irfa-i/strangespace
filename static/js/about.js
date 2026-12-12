/**
 * StrangerSpace — About & Live System Summary (Stage 2)
 */

document.addEventListener("DOMContentLoaded", async () => {
  const { apiFetch } = window.StrangerSpace;
  const summaryEl = document.getElementById("prototype-storage-summary");
  if (!summaryEl) return;

  try {
    const res = await apiFetch("/api/messages/stats");
    if (res.ok && res.data && res.data.stats) {
      const s = res.data.stats;
      summaryEl.textContent =
        `Live Database Stats — Submitted: ${s.total_submitted} · Approved: ${s.total_approved} · Active: ${s.total_active} · Delivered: ${s.total_delivered}.`;
    } else {
      summaryEl.textContent = "Live statistics unavailable right now.";
    }
  } catch (_err) {
    summaryEl.textContent = "Unable to load live statistics.";
  }
});
