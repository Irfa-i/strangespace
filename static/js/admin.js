/**
 * StrangerSpace — Authenticated Admin Moderation & Analytics Console (Stage 4)
 */

document.addEventListener("DOMContentLoaded", () => {
  const { MOODS_LIST, apiFetch, showToast } = window.StrangerSpace;

  const adminRole = document.body.getAttribute("data-admin-role") || "moderator";
  const canDelete = adminRole === "admin" || adminRole === "superadmin";

  const logoutBtn = document.getElementById("admin-logout-btn");
  const queueTabs = document.querySelectorAll("[data-queue]");
  const searchForm = document.getElementById("admin-search-form");
  const searchInput = document.getElementById("admin-search-input");
  const queueList = document.getElementById("admin-queue-list");
  const breakdownBox = document.getElementById("admin-breakdown-box");
  const logsBox = document.getElementById("admin-logs-box");

  let activeQueue = "pending";
  let searchQuery = "";

  async function loadAnalytics() {
    const res = await apiFetch("/api/admin/analytics");
    if (!res.ok || !res.data || !res.data.analytics) return;
    const a = res.data.analytics;
    const c = a.counts || {};

    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = String(val ?? 0);
    };
    set("a-submitted", c.submitted);
    set("a-approved", c.approved);
    set("a-rejected", c.rejected);
    set("a-delivered", c.delivered);
    set("a-active", c.active);
    set("a-reported", c.reported);
    set("a-bottles", c.bottle_discoveries);
    set("a-chains", c.chain_links);

    if (breakdownBox) {
      const moods = Object.entries(a.mood_distribution || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "None yet";
      const reacts = Object.entries(a.reactions || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "None yet";
      const abuse = Object.entries(a.abuse_signals || {}).map(([k, v]) => `${k}: ${v}`).join(" · ") || "None recorded";
      const daily = Object.entries(a.daily_activity || {}).map(([d, v]) => `${d} (${v})`).join(", ") || "No recent events";
      breakdownBox.innerHTML = `
        <div><strong>Mood Distribution:</strong> ${moods}</div>
        <div><strong>Reactions:</strong> ${reacts}</div>
        <div><strong>Abuse Signals:</strong> ${abuse} (Active session restrictions: ${c.active_restrictions || 0})</div>
        <div><strong>Daily Activity (14d):</strong> ${daily}</div>
      `;
    }
  }

  async function loadLogs() {
    if (!logsBox) return;
    const histRes = await apiFetch("/api/admin/history");
    const items = [];
    if (histRes.ok && histRes.data && Array.isArray(histRes.data.history)) {
      histRes.data.history.slice(0, 15).forEach((h) => {
        items.push(`[${h.moderation_method}] ${h.moderation_status} · ${h.public_id.slice(0, 8)} — ${h.reason || ""}`);
      });
    }
    if (canDelete) {
      const auditRes = await apiFetch("/api/admin/audit-logs");
      if (auditRes.ok && auditRes.data && Array.isArray(auditRes.data.logs)) {
        auditRes.data.logs.slice(0, 10).forEach((l) => {
          items.push(`[AUDIT ${l.admin_username}] ${l.action} (${l.target_public_id || "-"}) — ${l.details || ""}`);
        });
      }
    }
    logsBox.innerHTML = "";
    if (items.length === 0) {
      logsBox.textContent = "No moderation or audit logs yet.";
      return;
    }
    items.forEach((line) => {
      const p = document.createElement("div");
      p.textContent = line;
      logsBox.appendChild(p);
    });
  }

  async function loadQueue() {
    if (!queueList) return;
    queueList.innerHTML = `<div class="glass-card" style="padding:1.25rem;">Loading queue...</div>`;

    if (activeQueue === "replies") {
      const res = await apiFetch("/api/admin/replies/pending");
      queueList.innerHTML = "";
      const list = (res.ok && res.data && res.data.pending) || [];
      if (list.length === 0) {
        queueList.innerHTML = `<div class="glass-card" style="padding:1.25rem;color:var(--text-muted);">No pending replies.</div>`;
        return;
      }
      list.forEach((rep) => {
        const card = document.createElement("article");
        card.className = "glass-card";
        card.style.padding = "1.25rem";
        const body = document.createElement("p");
        body.style.margin = "0 0 0.75rem";
        body.textContent = rep.reply_text;

        const bar = document.createElement("div");
        bar.style.display = "flex";
        bar.style.gap = "0.6rem";
        const appBtn = document.createElement("button");
        appBtn.type = "button";
        appBtn.className = "btn-space btn-primary-glow";
        appBtn.textContent = "Approve Reply";
        appBtn.addEventListener("click", async () => {
          await apiFetch(`/api/admin/replies/${encodeURIComponent(rep.reply_id)}/review`, {
            method: "POST",
            body: JSON.stringify({ decision: "approved", reason: "Approved via console" })
          });
          showToast("Reply approved.");
          refreshAll();
        });

        const rejBtn = document.createElement("button");
        rejBtn.type = "button";
        rejBtn.className = "btn-space btn-ghost-subtle";
        rejBtn.textContent = "Reject Reply";
        rejBtn.addEventListener("click", async () => {
          await apiFetch(`/api/admin/replies/${encodeURIComponent(rep.reply_id)}/review`, {
            method: "POST",
            body: JSON.stringify({ decision: "rejected", reason: "Rejected via console" })
          });
          showToast("Reply rejected.");
          refreshAll();
        });

        bar.appendChild(appBtn);
        bar.appendChild(rejBtn);
        card.appendChild(body);
        card.appendChild(bar);
        queueList.appendChild(card);
      });
      return;
    }

    const res = await apiFetch(
      `/api/admin/messages?queue=${encodeURIComponent(activeQueue)}&q=${encodeURIComponent(searchQuery)}`
    );
    queueList.innerHTML = "";
    const items = (res.ok && res.data && res.data.items) || [];
    if (items.length === 0) {
      queueList.innerHTML = `<div class="glass-card" style="padding:1.25rem;color:var(--text-muted);">No messages in this queue.</div>`;
      return;
    }

    items.forEach((msg) => {
      const card = document.createElement("article");
      card.className = "glass-card";
      card.style.padding = "1.35rem";

      const meta = document.createElement("div");
      meta.style.display = "flex";
      meta.style.flexWrap = "wrap";
      meta.style.justifyContent = "space-between";
      meta.style.gap = "0.5rem";
      meta.style.fontSize = "0.8rem";
      meta.style.color = "var(--text-muted)";
      meta.textContent =
        `ID: ${msg.public_id} · Status: ${msg.status}` +
        (msg.is_bottle ? " · Bottle" : "") +
        (msg.ai_flagged ? ` · AI Flagged (risk=${msg.ai_risk_score ?? 0})` : "") +
        (msg.report_count ? ` · Reports=${msg.report_count}` : "") +
        (msg.ai_mood ? ` · AI Mood=${msg.ai_mood} (${msg.ai_mood_confidence})` : "");

      const textEl = document.createElement("p");
      textEl.style.margin = "0.7rem 0";
      textEl.style.fontSize = "1.02rem";
      textEl.style.whiteSpace = "pre-wrap";
      textEl.textContent = msg.message_text;

      const reasonsEl = document.createElement("div");
      reasonsEl.style.fontSize = "0.82rem";
      reasonsEl.style.color = "var(--accent-sky)";
      reasonsEl.style.marginBottom = "0.85rem";
      reasonsEl.textContent = (msg.ai_reasons && msg.ai_reasons.length) ? `Notes: ${msg.ai_reasons.join(" | ")}` : "";

      const controls = document.createElement("div");
      controls.style.display = "flex";
      controls.style.flexWrap = "wrap";
      controls.style.gap = "0.55rem";
      controls.style.alignItems = "center";

      const moodSelect = document.createElement("select");
      moodSelect.className = "report-input";
      moodSelect.style.width = "auto";
      moodSelect.style.margin = "0";
      const emptyOpt = document.createElement("option");
      emptyOpt.value = "";
      emptyOpt.textContent = msg.mood ? `Keep mood: ${msg.mood}` : "Auto / No mood";
      moodSelect.appendChild(emptyOpt);
      MOODS_LIST.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = `Mood: ${m}`;
        moodSelect.appendChild(opt);
      });

      const reasonInput = document.createElement("input");
      reasonInput.type = "text";
      reasonInput.className = "report-input";
      reasonInput.style.width = "210px";
      reasonInput.style.margin = "0";
      reasonInput.placeholder = "Moderation reason (optional)";

      const approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "btn-space btn-primary-glow";
      approveBtn.style.padding = "0.45rem 1rem";
      approveBtn.textContent = "Approve";
      approveBtn.addEventListener("click", async () => {
        await apiFetch(`/api/admin/messages/${encodeURIComponent(msg.public_id)}/review`, {
          method: "POST",
          body: JSON.stringify({
            decision: "approved",
            mood: moodSelect.value || msg.mood || msg.ai_mood || null,
            reason: reasonInput.value.trim()
          })
        });
        showToast("Message approved.");
        refreshAll();
      });

      const rejectBtn = document.createElement("button");
      rejectBtn.type = "button";
      rejectBtn.className = "btn-space btn-secondary-glass";
      rejectBtn.style.padding = "0.45rem 1rem";
      rejectBtn.textContent = "Reject";
      rejectBtn.addEventListener("click", async () => {
        await apiFetch(`/api/admin/messages/${encodeURIComponent(msg.public_id)}/review`, {
          method: "POST",
          body: JSON.stringify({
            decision: "rejected",
            reason: reasonInput.value.trim() || "Rejected by moderator"
          })
        });
        showToast("Message rejected.");
        refreshAll();
      });

      controls.appendChild(moodSelect);
      controls.appendChild(reasonInput);
      controls.appendChild(approveBtn);
      controls.appendChild(rejectBtn);

      if (canDelete) {
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn-space btn-ghost-subtle";
        delBtn.style.padding = "0.45rem 0.9rem";
        delBtn.textContent = "Delete";
        delBtn.addEventListener("click", async () => {
          await apiFetch(`/api/admin/messages/${encodeURIComponent(msg.public_id)}`, {
            method: "DELETE",
            body: JSON.stringify({ reason: reasonInput.value.trim() || "Deleted by admin" })
          });
          showToast("Message deleted.");
          refreshAll();
        });
        controls.appendChild(delBtn);
      }

      card.appendChild(meta);
      card.appendChild(textEl);
      if (reasonsEl.textContent) card.appendChild(reasonsEl);
      card.appendChild(controls);
      queueList.appendChild(card);
    });
  }

  function refreshAll() {
    loadAnalytics();
    loadQueue();
    loadLogs();
  }

  queueTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      activeQueue = tab.getAttribute("data-queue") || "pending";
      queueTabs.forEach((t) => t.classList.toggle("is-active", t === tab));
      loadQueue();
    });
  });

  if (searchForm) {
    searchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      searchQuery = searchInput ? searchInput.value.trim() : "";
      loadQueue();
    });
  }

  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      await apiFetch("/api/admin/logout", { method: "POST", body: "{}" });
      window.location.href = "/admin/login";
    });
  }

  refreshAll();
});
