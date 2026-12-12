/**
 * StrangerSpace — Shared Store, Non-Repetitive Pool & Ambient UI
 * Stage 1 Frontend Prototype (localStorage + local sample pool only)
 */

(function (global) {
  "use strict";

  const STORAGE_KEYS = {
    DEMO_MESSAGES: "strangerspace_demo_messages",
    SEEN_IDS: "strangerspace_seen_ids",
    LAST_ID: "strangerspace_last_id",
    REACTIONS: "strangerspace_user_reactions",
    PREFS: "strangerspace_prefs"
  };

  const REACTION_META = [
    { key: "heart", emoji: "❤️", label: "Warmth" },
    { key: "sunflower", emoji: "🌻", label: "Hope" },
    { key: "hug", emoji: "🫂", label: "Comfort" },
    { key: "sparkle", emoji: "✨", label: "Magic" }
  ];

  const MOOD_ICONS = {
    "Kindness": "🕊️",
    "Motivation": "🌟",
    "Friendship": "🤝",
    "Funny": "🌙",
    "Random Thoughts": "💭",
    "Unspoken Feelings": "🫀",
    "Life Advice": "🧭"
  };

  function safeReadJSON(key, fallback) {
    try {
      const raw = global.localStorage.getItem(key);
      if (!raw) return fallback;
      const parsed = JSON.parse(raw);
      return parsed ?? fallback;
    } catch (_err) {
      return fallback;
    }
  }

  function safeWriteJSON(key, value) {
    try {
      global.localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (_err) {
      return false;
    }
  }

  const Store = {
    getDemoMessages() {
      const list = safeReadJSON(STORAGE_KEYS.DEMO_MESSAGES, []);
      return Array.isArray(list) ? list : [];
    },

    getAllMessages() {
      const base = Array.isArray(global.STRANGERSPACE_MESSAGES) ? global.STRANGERSPACE_MESSAGES : [];
      const demos = this.getDemoMessages();
      return [...demos, ...base];
    },

    getSeenIds() {
      const ids = safeReadJSON(STORAGE_KEYS.SEEN_IDS, []);
      return Array.isArray(ids) ? ids : [];
    },

    getNextMessage() {
      const pool = this.getAllMessages();
      if (pool.length === 0) {
        return { message: null, reshuffled: false, positionInCycle: 0, totalPool: 0 };
      }

      const validIds = new Set(pool.map((m) => m.id));
      let seenIds = this.getSeenIds().filter((id) => validIds.has(id));
      const lastId = safeReadJSON(STORAGE_KEYS.LAST_ID, null);

      let unseen = pool.filter((m) => !seenIds.includes(m.id));
      let reshuffled = false;

      if (unseen.length === 0) {
        reshuffled = seenIds.length > 0;
        seenIds = [];
        unseen = pool.length > 1 && lastId
          ? pool.filter((m) => m.id !== lastId)
          : [...pool];
      }

      const index = Math.floor(Math.random() * unseen.length);
      const chosen = unseen[index];

      seenIds.push(chosen.id);
      safeWriteJSON(STORAGE_KEYS.SEEN_IDS, seenIds);
      safeWriteJSON(STORAGE_KEYS.LAST_ID, chosen.id);

      return {
        message: chosen,
        reshuffled,
        positionInCycle: seenIds.length,
        totalPool: pool.length
      };
    },

    getPoolProgress() {
      const pool = this.getAllMessages();
      const validIds = new Set(pool.map((m) => m.id));
      const seenIds = this.getSeenIds().filter((id) => validIds.has(id));
      return {
        seenCount: seenIds.length,
        totalPool: pool.length
      };
    },

    resetCycle() {
      safeWriteJSON(STORAGE_KEYS.SEEN_IDS, []);
      safeWriteJSON(STORAGE_KEYS.LAST_ID, null);
    },

    addDemoMessage(rawText, mood) {
      const text = String(rawText || "").trim().slice(0, 500);
      const cleanMood = mood && String(mood).trim() ? String(mood).trim() : null;
      const entry = {
        id: "local-" + Date.now() + "-" + Math.random().toString(36).slice(2, 7),
        text,
        mood: cleanMood,
        region: "Saved locally in this browser (Prototype)",
        isLocalDemo: true,
        createdAt: new Date().toISOString(),
        reactions: { heart: 0, sunflower: 0, hug: 0, sparkle: 0 }
      };
      const existing = this.getDemoMessages();
      existing.unshift(entry);
      safeWriteJSON(STORAGE_KEYS.DEMO_MESSAGES, existing);
      return entry;
    },

    clearDemoMessages() {
      safeWriteJSON(STORAGE_KEYS.DEMO_MESSAGES, []);
    },

    clearAllLocalData() {
      Object.values(STORAGE_KEYS).forEach((key) => {
        try {
          global.localStorage.removeItem(key);
        } catch (_err) {
          // ignore storage errors
        }
      });
    },

    getUserReactionsMap() {
      const map = safeReadJSON(STORAGE_KEYS.REACTIONS, {});
      return map && typeof map === "object" ? map : {};
    },

    getUserReactionsForMessage(messageId) {
      const map = this.getUserReactionsMap();
      const arr = map[messageId];
      return Array.isArray(arr) ? arr : [];
    },

    toggleReaction(messageId, reactionKey) {
      const map = this.getUserReactionsMap();
      const current = Array.isArray(map[messageId]) ? [...map[messageId]] : [];
      const idx = current.indexOf(reactionKey);
      let active = false;
      if (idx >= 0) {
        current.splice(idx, 1);
      } else {
        current.push(reactionKey);
        active = true;
      }
      map[messageId] = current;
      safeWriteJSON(STORAGE_KEYS.REACTIONS, map);
      return { active, userReactions: current };
    },

    getDisplayReactions(message) {
      const base = (message && message.reactions) || {};
      const userList = message ? this.getUserReactionsForMessage(message.id) : [];
      const result = {};
      REACTION_META.forEach(({ key }) => {
        const baseVal = Number(base[key]) || 0;
        result[key] = baseVal + (userList.includes(key) ? 1 : 0);
      });
      return result;
    },

    getGlobalSampleCount() {
      const baseline = Number(global.STRANGERSPACE_BASELINE_COUNT) || 14829;
      return baseline + this.getDemoMessages().length;
    },

    getPrefs() {
      const prefs = safeReadJSON(STORAGE_KEYS.PREFS, { calmMotion: false });
      return {
        calmMotion: Boolean(prefs && prefs.calmMotion)
      };
    },

    setCalmMotion(enabled) {
      const prefs = this.getPrefs();
      prefs.calmMotion = Boolean(enabled);
      safeWriteJSON(STORAGE_KEYS.PREFS, prefs);
      return prefs;
    }
  };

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
    }, 3200);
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

  function renderReactionsBar(container, message, onAfterToggle) {
    if (!container || !message) return;
    container.innerHTML = "";

    const userSelected = Store.getUserReactionsForMessage(message.id);
    const counts = Store.getDisplayReactions(message);

    REACTION_META.forEach(({ key, emoji, label }) => {
      const isActive = userSelected.includes(key);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "reaction-btn" + (isActive ? " is-active" : "");
      btn.setAttribute("aria-pressed", String(isActive));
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

      btn.addEventListener("click", () => {
        const res = Store.toggleReaction(message.id, key);
        const updatedCounts = Store.getDisplayReactions(message);
        btn.classList.toggle("is-active", res.active);
        btn.setAttribute("aria-pressed", String(res.active));
        btn.setAttribute("aria-label", `${label} reaction (${updatedCounts[key]})`);
        countSpan.textContent = String(updatedCounts[key]);

        btn.classList.remove("is-popping");
        void btn.offsetWidth;
        btn.classList.add("is-popping");

        if (res.active) {
          spawnFloatingEmoji(btn, emoji);
        }
        if (typeof onAfterToggle === "function") {
          onAfterToggle(key, res.active);
        }
      });

      container.appendChild(btn);
    });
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
    const prefs = Store.getPrefs();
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
        const updated = Store.setCalmMotion(!Store.getPrefs().calmMotion);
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
    Store,
    REACTION_META,
    MOOD_ICONS,
    showToast,
    spawnFloatingEmoji,
    renderReactionsBar,
    renderMoodPill
  };
})(window);
