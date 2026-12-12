/**
 * StrangerSpace — Stranger Universe Interactive Constellation & Discovery (Stage 3)
 */

document.addEventListener("DOMContentLoaded", () => {
  const {
    MOOD_ICONS,
    apiFetch,
    renderReactionsBar,
    renderJourneyControls,
    renderMoodPill,
    showToast
  } = window.StrangerSpace;

  const statStars = document.getElementById("u-stat-stars");
  const statApproved = document.getElementById("u-stat-approved");
  const statChains = document.getElementById("u-stat-chains");
  const statBottles = document.getElementById("u-stat-bottles");

  const constellationGrid = document.getElementById("constellation-grid");
  const universeEmpty = document.getElementById("universe-empty-state");
  const loadMoreBtn = document.getElementById("universe-load-more");
  const eventsFeed = document.getElementById("universe-events-feed");

  const revealedCard = document.getElementById("universe-revealed-card");
  const moodPill = document.getElementById("u-message-mood");
  const sourceTag = document.getElementById("u-message-source");
  const messageText = document.getElementById("u-message-text");
  const messageOrigin = document.getElementById("u-message-origin");
  const reactionsBar = document.getElementById("u-reactions-bar");
  const journeyContainer = document.getElementById("u-journey-container");

  let currentPage = 1;
  let isDiscovering = false;

  async function loadUniverseStats() {
    try {
      const res = await apiFetch("/api/universe/stats");
      if (res.ok && res.data && res.data.stats) {
        const s = res.data.stats;
        if (statStars) statStars.textContent = String(s.total_stars || 0);
        if (statApproved) statApproved.textContent = String(s.total_approved || 0);
        if (statChains) statChains.textContent = String(s.total_chains || 0);
        if (statBottles) statBottles.textContent = String(s.total_bottles_floating || 0);
      }
    } catch (_err) {
      // non-fatal
    }
  }

  async function discoverFromStar(mood) {
    if (isDiscovering) return;
    isDiscovering = true;
    showToast("Reaching toward a glowing star...");
    const endpoint = mood
      ? `/api/discover/mood/${encodeURIComponent(mood)}`
      : "/api/discover/random";

    try {
      let res = await apiFetch(endpoint, { method: "GET" });
      if (!res.ok && mood) {
        res = await apiFetch("/api/discover/random", { method: "GET" });
      }
      if (res.ok && res.data && res.data.data) {
        const msg = res.data.data;
        renderMoodPill(moodPill, msg.mood);
        if (sourceTag) sourceTag.textContent = "Claimed from the Universe";
        messageText.textContent = msg.message_text;
        if (messageOrigin) {
          const dt = msg.created_at ? new Date(msg.created_at) : null;
          messageOrigin.textContent =
            dt && !isNaN(dt)
              ? `— Entered the sky on ${dt.toLocaleDateString()}`
              : "— Drifting anonymously";
        }
        renderReactionsBar(reactionsBar, msg);
        renderJourneyControls(journeyContainer, msg);
        revealedCard.classList.add("is-visible");
        revealedCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
        loadUniverseStats();
      } else {
        showToast((res.data && res.data.message) || "No discoverable star available for your session right now.");
      }
    } catch (_err) {
      showToast("Network error while connecting to Stranger Universe.");
    } finally {
      isDiscovering = false;
    }
  }

  function renderStarNodes(stars, append = false) {
    if (!constellationGrid) return;
    if (!append) constellationGrid.innerHTML = "";

    stars.forEach((star) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "star-node-btn";
      btn.setAttribute("aria-label", `Discover an anonymous ${star.mood || "star"} message`);

      const orb = document.createElement("span");
      orb.className = "star-orb";
      orb.setAttribute("aria-hidden", "true");
      orb.textContent =
        star.node_type === "bottle"
          ? "🍾"
          : star.node_type === "chain"
            ? "🔗"
            : (star.mood && MOOD_ICONS[star.mood]) || "✦";

      const label = document.createElement("span");
      label.className = "star-meta";
      label.textContent = star.mood || "Starlight Note";

      btn.appendChild(orb);
      btn.appendChild(label);
      btn.addEventListener("click", () => discoverFromStar(star.mood));
      constellationGrid.appendChild(btn);
    });
  }

  function renderActivityEvents(events) {
    if (!eventsFeed) return;
    eventsFeed.innerHTML = "";
    if (!events || events.length === 0) {
      eventsFeed.innerHTML = `<p style="margin:0;color:var(--text-muted);font-size:0.88rem;">No recent anonymized activity yet.</p>`;
      return;
    }
    const labels = {
      message_submitted: "A new note entered moderation",
      message_approved: "A note joined the sky",
      message_discovered: "A stranger unsealed an envelope",
      bottle_released: "A bottle was set toward the sea",
      bottle_discovered: "A glowing bottle washed ashore",
      reply_submitted: "An anonymous reply entered moderation",
      reply_retrieved: "An anonymous reply was retrieved",
      chain_created: "A kindness chain grew a new link",
      daily_surprise_claimed: "A daily surprise was opened",
      reaction_added: "A gentle reaction was sent"
    };
    events.slice(0, 8).forEach((ev) => {
      const row = document.createElement("div");
      row.className = "glass-subcard";
      row.style.padding = "0.65rem 0.9rem";
      row.style.fontSize = "0.84rem";
      row.style.display = "flex";
      row.style.justifyContent = "space-between";
      row.style.gap = "0.5rem";

      const textSpan = document.createElement("span");
      const moodNote = ev.data && ev.data.mood ? ` (${ev.data.mood})` : "";
      textSpan.textContent = `✦ ${labels[ev.event_type] || ev.event_type}${moodNote}`;

      const timeSpan = document.createElement("span");
      timeSpan.style.color = "var(--text-muted)";
      const dt = ev.created_at ? new Date(ev.created_at) : null;
      timeSpan.textContent = dt && !isNaN(dt) ? dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";

      row.appendChild(textSpan);
      row.appendChild(timeSpan);
      eventsFeed.appendChild(row);
    });
  }

  async function loadUniversePage(page, append = false) {
    try {
      const res = await apiFetch(`/api/universe/activity?page=${page}&limit=18`);
      if (!res.ok || !res.data) return;

      const stars = res.data.stars || [];
      if (!append && stars.length === 0) {
        if (universeEmpty) universeEmpty.hidden = false;
        if (constellationGrid) constellationGrid.innerHTML = "";
      } else {
        if (universeEmpty) universeEmpty.hidden = true;
        renderStarNodes(stars, append);
      }

      if (loadMoreBtn) {
        loadMoreBtn.hidden = !res.data.has_more;
      }

      if (!append) {
        renderActivityEvents(res.data.events || []);
      }
    } catch (_err) {
      showToast("Unable to load Stranger Universe activity.");
    }
  }

  if (loadMoreBtn) {
    loadMoreBtn.addEventListener("click", () => {
      currentPage += 1;
      loadUniversePage(currentPage, true);
    });
  }

  loadUniverseStats();
  loadUniversePage(1, false);
});
