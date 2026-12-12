/**
 * StrangerSpace — Shared Fetch API Client, Reactions, Journey Controls & Ambient UI (Stage 3)
 */

(function (global) {
  "use strict";

  const PREFS_KEY = "strangerspace_prefs";

  const REACTION_META = [
    { key: "heart", emoji: "❤️", label: "Warmth" },
    { key: "sunflower", emoji: "🌻", label: "Hope" },
    { key: "hug", emoji: "🫂", label: "Comfort" },
    { key: "sparkle", emoji: "✨", label: "Magic" },
    { key: "smile", emoji: "😊", label: "Smile" }
  ];

  const MOODS_LIST = [
    "Happiness",
    "Kindness",
    "Motivation",
    "Friendship",
    "Humour",
    "Loneliness",
    "Random Thoughts",
    "Life Advice",
    "Unspoken Feelings"
  ];

  const MOOD_ICONS = {
    "Happiness": "☀️",
    "Kindness": "🕊️",
    "Motivation": "🌟",
    "Friendship": "🤝",
    "Humour": "😄",
    "Loneliness": "🌙",
    "Random Thoughts": "💭",
    "Life Advice": "🧭",
    "Unspoken Feelings": "🫀"
  };

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign({ Accept: "application/json" }, options.headers || {});

    if (method !== "GET" && method !== "HEAD") {
      headers["Content-Type"] = headers["Content-Type"] || "application/json";
      const csrf = getCsrfToken();
      if (csrf) {
        headers["X-CSRF-Token"] = csrf;
      }
    }

    const response = await fetch(url, {
      ...options,
      method,
      headers,
      credentials: "same-origin"
    });

    let data = null;
    try {
      data = await response.json();
    } catch (_err) {
      data = { success: false, message: "Unexpected server response." };
    }

    return { ok: response.ok, status: response.status, data };
  }

  function getPrefs() {
    try {
      const raw = global.localStorage.getItem(PREFS_KEY);
      const parsed = raw ? JSON.parse(raw) : null;
      return { calmMotion: Boolean(parsed && parsed.calmMotion) };
    } catch (_err) {
      return { calmMotion: false };
    }
  }

  function setCalmMotion(enabled) {
    const prefs = { calmMotion: Boolean(enabled) };
    try {
      global.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    } catch (_err) {
      // ignore storage errors
    }
    return prefs;
  }

  let toastTimer = null;

  function showToast(message) {
    let toast = document.getElementById("ss-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "ss-toast";
      toast.className = "toast-banner";
      toast.setAttribute("role", "status");
      toast.setAttribute("aria-live", "polite");
      document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.classList.add("is-visible");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast.classList.remove("is-visible");
    }, 3400);
  }

  function spawnFloatingEmoji(anchorEl, emoji) {
    if (!anchorEl || document.body.classList.contains("calm-motion")) return;
    if (global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const rect = anchorEl.getBoundingClientRect();
    const burst = document.createElement("span");
    burst.className = "floating-burst";
    burst.textContent = emoji;
    burst.style.left = rect.left + rect.width / 2 + "px";
    burst.style.top = rect.top - 6 + "px";
    burst.setAttribute("aria-hidden", "true");
    document.body.appendChild(burst);
    setTimeout(() => burst.remove(), 950);
  }

  function renderMoodPill(pillEl, mood) {
    if (!pillEl) return;
    if (mood) {
      const icon = MOOD_ICONS[mood] || "✨";
      pillEl.className = "mood-pill";
      pillEl.textContent = `${icon} ${mood}`;
    } else {
      pillEl.className = "mood-pill mood-pill--neutral";
      pillEl.textContent = "🌌 Unlabeled Note";
    }
  }

  function renderReactionsBar(container, message) {
    if (!container || !message) return;
    container.innerHTML = "";

    const counts = Object.assign(
      { heart: 0, sunflower: 0, hug: 0, sparkle: 0, smile: 0 },
      message.reactions || {}
    );

    const buttonsByKey = {};

    const syncCounts = (updatedCounts) => {
      REACTION_META.forEach(({ key, label }) => {
        const entry = buttonsByKey[key];
        if (!entry) return;
        const val = Number(updatedCounts[key]) || 0;
        entry.countEl.textContent = String(val);
        entry.btn.setAttribute("aria-label", `${label} reaction (${val})`);
      });
    };

    REACTION_META.forEach(({ key, emoji, label }) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "reaction-btn";
      btn.setAttribute("aria-pressed", "false");
      btn.setAttribute("aria-label", `${label} reaction (${counts[key]})`);

      const emojiSpan = document.createElement("span");
      emojiSpan.className = "reaction-emoji";
      emojiSpan.setAttribute("aria-hidden", "true");
      emojiSpan.textContent = emoji;

      const countSpan = document.createElement("span");
      countSpan.className = "reaction-count";
      countSpan.textContent = String(counts[key]);

      btn.appendChild(emojiSpan);
      btn.appendChild(countSpan);
      buttonsByKey[key] = { btn, countEl: countSpan };

      btn.addEventListener("click", async () => {
        if (btn.disabled) return;
        btn.disabled = true;
        try {
          const res = await apiFetch("/api/reactions", {
            method: "POST",
            body: JSON.stringify({
              message_id: message.public_id,
              reaction_type: key
            })
          });

          if (res.ok && res.data && res.data.reactions) {
            syncCounts(res.data.reactions);
            btn.classList.add("is-active");
            btn.setAttribute("aria-pressed", "true");
            btn.classList.remove("is-popping");
            void btn.offsetWidth;
            btn.classList.add("is-popping");
            spawnFloatingEmoji(btn, emoji);
          } else if (res.status === 409) {
            btn.classList.add("is-active");
            btn.setAttribute("aria-pressed", "true");
            if (res.data && res.data.reactions) {
              syncCounts(res.data.reactions);
            }
            showToast(res.data.message || "You have already added this reaction.");
          } else {
            showToast((res.data && res.data.message) || "Could not record reaction right now.");
          }
        } catch (_err) {
          showToast("Network error while sending reaction.");
        } finally {
          btn.disabled = false;
        }
      });

      container.appendChild(btn);
    });
  }

  function renderJourneyControls(container, message) {
    if (!container || !message || !message.public_id) return;
    container.innerHTML = "";
    const publicId = message.public_id;

    const actionsBar = document.createElement("div");
    actionsBar.className = "journey-actions-bar";

    const replyToggleBtn = document.createElement("button");
    replyToggleBtn.type = "button";
    replyToggleBtn.className = "btn-space btn-ghost-subtle";
    replyToggleBtn.textContent = "💌 Send an Anonymous Reply";

    const chainToggleBtn = document.createElement("button");
    chainToggleBtn.type = "button";
    chainToggleBtn.className = "btn-space btn-ghost-subtle";
    chainToggleBtn.textContent = "🔗 Continue Kindness Chain";

    const viewChainBtn = document.createElement("button");
    viewChainBtn.type = "button";
    viewChainBtn.className = "btn-space btn-ghost-subtle";
    viewChainBtn.textContent = "✨ View Chain";

    const reportToggleBtn = document.createElement("button");
    reportToggleBtn.type = "button";
    reportToggleBtn.className = "btn-space btn-ghost-subtle";
    reportToggleBtn.textContent = "🚩 Report";

    actionsBar.appendChild(replyToggleBtn);
    actionsBar.appendChild(chainToggleBtn);
    actionsBar.appendChild(viewChainBtn);
    actionsBar.appendChild(reportToggleBtn);

    // 1. Anonymous Reply Panel
    const replyPanel = document.createElement("div");
    replyPanel.className = "inline-journey-panel";
    replyPanel.innerHTML = `
      <p style="margin:0 0 0.55rem;font-size:0.86rem;color:var(--text-secondary);">
        Send one gentle, moderated anonymous reply back to this message's author (max 500 characters).
      </p>
      <textarea class="message-textarea" style="min-height:95px;font-size:0.94rem;" maxlength="500" placeholder="Write a kind anonymous reply..."></textarea>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.75rem;margin-top:0.6rem;flex-wrap:wrap;">
        <span class="reply-status" style="font-size:0.82rem;color:var(--text-muted);"></span>
        <button type="button" class="btn-space btn-secondary-glass submit-reply-btn" style="padding:0.5rem 1.05rem;font-size:0.85rem;">Submit Reply</button>
      </div>
    `;
    const replyInput = replyPanel.querySelector("textarea");
    const replyStatus = replyPanel.querySelector(".reply-status");
    const submitReplyBtn = replyPanel.querySelector(".submit-reply-btn");

    submitReplyBtn.addEventListener("click", async () => {
      const text = replyInput.value.trim();
      if (!text) {
        replyStatus.textContent = "Please write a reply first.";
        replyStatus.style.color = "var(--accent-rose)";
        return;
      }
      submitReplyBtn.disabled = true;
      replyStatus.textContent = "Submitting reply...";
      replyStatus.style.color = "var(--text-muted)";
      try {
        const res = await apiFetch("/api/replies", {
          method: "POST",
          body: JSON.stringify({ parent_message_id: publicId, reply_text: text })
        });
        if (res.ok) {
          replyStatus.textContent = res.data.message || "Reply submitted for moderation review.";
          replyStatus.style.color = "var(--accent-sky)";
          replyInput.disabled = true;
          replyToggleBtn.disabled = true;
          replyToggleBtn.textContent = "💌 Reply Submitted";
          showToast("Anonymous reply submitted for review.");
        } else {
          replyStatus.textContent = (res.data && res.data.message) || "Unable to submit reply.";
          replyStatus.style.color = "var(--accent-rose)";
          submitReplyBtn.disabled = false;
        }
      } catch (_err) {
        replyStatus.textContent = "Network error while submitting reply.";
        replyStatus.style.color = "var(--accent-rose)";
        submitReplyBtn.disabled = false;
      }
    });

    // 2. Continue Kindness Chain Panel
    const chainPanel = document.createElement("div");
    chainPanel.className = "inline-journey-panel";
    const moodOptions = MOODS_LIST.map((m) => `<option value="${m}">${MOOD_ICONS[m] || ""} ${m}</option>`).join("");
    chainPanel.innerHTML = `
      <p style="margin:0 0 0.55rem;font-size:0.86rem;color:var(--text-secondary);">
        Write a new message inspired by this note to extend the anonymous Kindness Chain.
      </p>
      <textarea class="message-textarea" style="min-height:95px;font-size:0.94rem;" maxlength="500" placeholder="Write an inspired message for another stranger..."></textarea>
      <div style="display:flex;justify-content:space-between;align-items:center;gap:0.75rem;margin-top:0.65rem;flex-wrap:wrap;">
        <select class="report-input" style="width:auto;margin:0;padding:0.45rem 0.75rem;">
          <option value="">Optional mood...</option>
          ${moodOptions}
        </select>
        <button type="button" class="btn-space btn-secondary-glass submit-chain-btn" style="padding:0.5rem 1.05rem;font-size:0.85rem;">Add to Kindness Chain</button>
      </div>
      <div class="chain-status" style="margin-top:0.55rem;font-size:0.83rem;color:var(--text-muted);"></div>
    `;
    const chainInput = chainPanel.querySelector("textarea");
    const chainMoodSelect = chainPanel.querySelector("select");
    const chainStatus = chainPanel.querySelector(".chain-status");
    const submitChainBtn = chainPanel.querySelector(".submit-chain-btn");

    submitChainBtn.addEventListener("click", async () => {
      const text = chainInput.value.trim();
      if (!text) {
        chainStatus.textContent = "Please write an inspired message first.";
        chainStatus.style.color = "var(--accent-rose)";
        return;
      }
      submitChainBtn.disabled = true;
      chainStatus.textContent = "Submitting chain message...";
      chainStatus.style.color = "var(--text-muted)";
      try {
        const res = await apiFetch("/api/chains/create", {
          method: "POST",
          body: JSON.stringify({
            parent_message_id: publicId,
            message_text: text,
            mood: chainMoodSelect.value || null
          })
        });
        if (res.ok && res.data) {
          const code = res.data.data && res.data.data.reply_retrieval_code;
          chainStatus.style.color = "var(--accent-sky)";
          chainStatus.textContent =
            (res.data.message || "Added to moderation queue.") +
            (code ? ` Your private reply retrieval code: ${code}` : "");
          chainInput.disabled = true;
          chainMoodSelect.disabled = true;
          showToast("Kindness chain message submitted for review.");
        } else {
          chainStatus.textContent = (res.data && res.data.message) || "Unable to create chain message.";
          chainStatus.style.color = "var(--accent-rose)";
          submitChainBtn.disabled = false;
        }
      } catch (_err) {
        chainStatus.textContent = "Network error while creating chain message.";
        chainStatus.style.color = "var(--accent-rose)";
        submitChainBtn.disabled = false;
      }
    });

    // 3. View Kindness Chain Panel
    const viewChainPanel = document.createElement("div");
    viewChainPanel.className = "inline-journey-panel";
    const chainStatusHeader = document.createElement("p");
    chainStatusHeader.style.margin = "0";
    chainStatusHeader.style.fontSize = "0.85rem";
    chainStatusHeader.style.color = "var(--text-secondary)";
    const chainTimeline = document.createElement("div");
    chainTimeline.className = "chain-timeline";
    viewChainPanel.appendChild(chainStatusHeader);
    viewChainPanel.appendChild(chainTimeline);

    viewChainBtn.addEventListener("click", async () => {
      const opening = !viewChainPanel.classList.contains("is-open");
      [replyPanel, chainPanel, reportPanel].forEach((p) => p.classList.remove("is-open"));
      viewChainPanel.classList.toggle("is-open", opening);
      if (!opening) return;

      chainStatusHeader.textContent = "Loading anonymous kindness chain...";
      chainTimeline.innerHTML = "";
      try {
        const res = await apiFetch(`/api/chains/${encodeURIComponent(publicId)}`);
        if (res.ok && res.data && res.data.data) {
          const nodes = res.data.data.nodes || [];
          chainStatusHeader.textContent =
            nodes.length <= 1
              ? "This note is at the start of a chain — continue it to inspire the next link."
              : `Anonymous Kindness Chain (${nodes.length} approved notes):`;
          nodes.forEach((node, idx) => {
            const card = document.createElement("div");
            card.className = "chain-node" + (node.is_current ? " is-current" : "");
            const meta = document.createElement("div");
            meta.style.fontSize = "0.76rem";
            meta.style.color = "var(--accent-sky)";
            meta.style.marginBottom = "0.3rem";
            meta.textContent = `Step ${idx + 1}${node.mood ? " · " + node.mood : ""}${node.is_current ? " (Current Note)" : ""}`;
            const body = document.createElement("p");
            body.style.margin = "0";
            body.style.fontSize = "0.94rem";
            body.textContent = node.message_text;
            card.appendChild(meta);
            card.appendChild(body);
            chainTimeline.appendChild(card);
          });
        } else {
          chainStatusHeader.textContent = "Unable to load chain right now.";
        }
      } catch (_err) {
        chainStatusHeader.textContent = "Network error while loading chain.";
      }
    });

    // 4. Report Panel
    const reportPanel = document.createElement("div");
    reportPanel.className = "inline-journey-panel";
    reportPanel.innerHTML = `
      <label style="display:block;font-size:0.83rem;margin-bottom:0.4rem;color:var(--text-secondary);">
        Why are you flagging this message? (Anonymous review)
      </label>
      <input type="text" class="report-input" maxlength="200" placeholder="e.g., personal info, spam, harassment, or unsafe content" />
      <div style="display:flex;gap:0.6rem;align-items:center;flex-wrap:wrap;">
        <button type="button" class="btn-space btn-secondary-glass submit-report-btn" style="padding:0.45rem 0.95rem;font-size:0.82rem;">Submit Report</button>
        <span class="report-status" style="font-size:0.82rem;color:var(--text-muted);"></span>
      </div>
    `;
    const reportInput = reportPanel.querySelector("input");
    const submitReportBtn = reportPanel.querySelector(".submit-report-btn");
    const reportStatus = reportPanel.querySelector(".report-status");

    submitReportBtn.addEventListener("click", async () => {
      const reason = reportInput.value.trim();
      if (!reason) {
        reportStatus.textContent = "Please enter a brief reason.";
        reportStatus.style.color = "var(--accent-rose)";
        reportInput.focus();
        return;
      }
      submitReportBtn.disabled = true;
      reportStatus.textContent = "Submitting report...";
      reportStatus.style.color = "var(--text-muted)";
      try {
        const res = await apiFetch("/api/messages/report", {
          method: "POST",
          body: JSON.stringify({ message_id: publicId, reason })
        });
        if (res.ok) {
          reportStatus.textContent = res.data.message || "Flagged for moderation review.";
          reportStatus.style.color = "var(--accent-sky)";
          reportInput.disabled = true;
          reportToggleBtn.disabled = true;
          reportToggleBtn.textContent = "🚩 Reported";
          showToast("Message flagged for review.");
        } else {
          reportStatus.textContent = (res.data && res.data.message) || "Unable to submit report.";
          reportStatus.style.color = "var(--accent-rose)";
          submitReportBtn.disabled = false;
        }
      } catch (_err) {
        reportStatus.textContent = "Network error while reporting.";
        reportStatus.style.color = "var(--accent-rose)";
        submitReportBtn.disabled = false;
      }
    });

    const toggleOnly = (targetPanel, focusEl) => {
      const opening = !targetPanel.classList.contains("is-open");
      [replyPanel, chainPanel, viewChainPanel, reportPanel].forEach((p) => p.classList.remove("is-open"));
      if (opening) {
        targetPanel.classList.add("is-open");
        if (focusEl) focusEl.focus();
      }
    };

    replyToggleBtn.addEventListener("click", () => toggleOnly(replyPanel, replyInput));
    chainToggleBtn.addEventListener("click", () => toggleOnly(chainPanel, chainInput));
    reportToggleBtn.addEventListener("click", () => toggleOnly(reportPanel, reportInput));

    container.appendChild(actionsBar);
    container.appendChild(replyPanel);
    container.appendChild(chainPanel);
    container.appendChild(viewChainPanel);
    container.appendChild(reportPanel);
  }

  function initStarfield() {
    const canvas = document.getElementById("cosmos-canvas");
    if (!canvas || !canvas.getContext) return;
    const ctx = canvas.getContext("2d");
    let width = 0;
    let height = 0;
    let stars = [];
    let animId = null;

    const prefersReduced = () =>
      document.body.classList.contains("calm-motion") ||
      (global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches);

    function createStars() {
      const count = Math.min(130, Math.max(48, Math.floor((width * height) / 14000)));
      stars = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        r: Math.random() * 1.55 + 0.35,
        alpha: Math.random() * 0.65 + 0.2,
        speed: Math.random() * 0.015 + 0.004,
        phase: Math.random() * Math.PI * 2,
        hue: Math.random() > 0.72 ? "196, 181, 253" : Math.random() > 0.35 ? "186, 230, 253" : "255, 255, 255"
      }));
    }

    function resize() {
      width = global.innerWidth;
      height = global.innerHeight;
      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      createStars();
      drawFrame(0);
    }

    function drawFrame(time) {
      ctx.clearRect(0, 0, width, height);
      const t = time * 0.001;
      stars.forEach((s) => {
        const twinkle = prefersReduced()
          ? s.alpha
          : s.alpha + Math.sin(t * (s.speed * 140) + s.phase) * 0.28;
        const clamped = Math.max(0.1, Math.min(0.95, twinkle));
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${s.hue}, ${clamped.toFixed(2)})`;
        ctx.fill();
      });
    }

    function tick(time) {
      drawFrame(time);
      if (!prefersReduced()) {
        animId = global.requestAnimationFrame(tick);
      } else {
        animId = null;
      }
    }

    resize();
    global.addEventListener("resize", resize);

    if (!prefersReduced()) {
      animId = global.requestAnimationFrame(tick);
    }

    global.addEventListener("strangerspace:motion-change", () => {
      if (animId) {
        global.cancelAnimationFrame(animId);
        animId = null;
      }
      drawFrame(0);
      if (!prefersReduced()) {
        animId = global.requestAnimationFrame(tick);
      }
    });
  }

  function initNavigationAndPrefs() {
    const prefs = getPrefs();
    document.body.classList.toggle("calm-motion", prefs.calmMotion);

    const toggleBtn = document.getElementById("nav-toggle");
    const drawer = document.getElementById("mobile-drawer");

    if (toggleBtn && drawer) {
      const closeDrawer = () => {
        drawer.classList.remove("is-open");
        toggleBtn.setAttribute("aria-expanded", "false");
      };

      toggleBtn.addEventListener("click", () => {
        const isOpen = drawer.classList.toggle("is-open");
        toggleBtn.setAttribute("aria-expanded", String(isOpen));
      });

      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && drawer.classList.contains("is-open")) {
          closeDrawer();
          toggleBtn.focus();
        }
      });

      drawer.querySelectorAll("a").forEach((link) => {
        link.addEventListener("click", closeDrawer);
      });
    }

    const motionBtn = document.getElementById("calm-motion-toggle");
    if (motionBtn) {
      const syncLabel = (isCalm) => {
        motionBtn.setAttribute("aria-pressed", String(isCalm));
        motionBtn.textContent = isCalm ? "✨ Resume Starlight Motion" : "🌙 Calm Motion";
      };
      syncLabel(prefs.calmMotion);
      motionBtn.addEventListener("click", () => {
        const updated = setCalmMotion(!getPrefs().calmMotion);
        document.body.classList.toggle("calm-motion", updated.calmMotion);
        syncLabel(updated.calmMotion);
        global.dispatchEvent(new CustomEvent("strangerspace:motion-change"));
        showToast(updated.calmMotion ? "Calm motion enabled." : "Starlight motion resumed.");
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    initNavigationAndPrefs();
    initStarfield();
  });

  global.StrangerSpace = {
    REACTION_META,
    MOODS_LIST,
    MOOD_ICONS,
    apiFetch,
    getPrefs,
    setCalmMotion,
    showToast,
    spawnFloatingEmoji,
    renderReactionsBar,
    renderJourneyControls,
    renderMoodPill
  };
})(window);
