/**
 * StrangerSpace — Send a Message & Anonymous Reply Retrieval (Stage 3)
 */

document.addEventListener("DOMContentLoaded", () => {
  const { apiFetch, showToast } = window.StrangerSpace;

  const MAX_CHARS = 500;

  const form = document.getElementById("send-form");
  const composerCard = document.getElementById("composer-card");
  const textarea = document.getElementById("message-input");
  const honeypot = document.getElementById("website-field");
  const charCounter = document.getElementById("char-counter");
  const formError = document.getElementById("form-error");
  const piiWarning = document.getElementById("pii-warning");
  const moodChipsContainer = document.getElementById("mood-chips");
  const submitBtn = document.getElementById("release-btn");

  const releaseFlight = document.getElementById("release-flight");
  const confirmationCard = document.getElementById("send-confirmation");
  const confirmationTitle = document.getElementById("confirmation-title");
  const confirmationSub = document.getElementById("confirmation-subtitle");
  const retrievalCodeValue = document.getElementById("retrieval-code-value");
  const copyRetrievalBtn = document.getElementById("copy-retrieval-code-btn");
  const writeAnotherBtn = document.getElementById("write-another-btn");

  const retrieveForm = document.getElementById("retrieve-replies-form");
  const retrieveInput = document.getElementById("retrieval-code-input");
  const retrieveStatus = document.getElementById("retrieve-status");
  const retrievedList = document.getElementById("retrieved-replies-list");

  let selectedMood = null;
  let isSubmitting = false;

  const prefersReducedMotion = () =>
    document.body.classList.contains("calm-motion") ||
    (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function detectSensitiveHints(text) {
    const emailPattern = /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i;
    const phonePattern = /(?:\+?\d[\d\s().-]{7,}\d)/;
    const handlePattern = /(?:^|\s)@[A-Za-z0-9_]{3,}/;
    const urlPattern = /(?:https?:\/\/|www\.)\S+/i;
    return (
      emailPattern.test(text) ||
      phonePattern.test(text) ||
      handlePattern.test(text) ||
      urlPattern.test(text)
    );
  }

  function updateCounterAndHints() {
    if (!textarea || !charCounter) return;
    if (textarea.value.length > MAX_CHARS) {
      textarea.value = textarea.value.slice(0, MAX_CHARS);
    }

    const len = textarea.value.length;
    charCounter.textContent = `${len} / ${MAX_CHARS}`;
    charCounter.classList.toggle("is-near", len >= 420 && len < MAX_CHARS);
    charCounter.classList.toggle("is-limit", len >= MAX_CHARS);

    if (formError && textarea.value.trim().length > 0) {
      formError.textContent = "";
      textarea.classList.remove("has-error");
    }

    if (piiWarning) {
      piiWarning.classList.toggle("is-visible", detectSensitiveHints(textarea.value));
    }
  }

  function initMoodChips() {
    if (!moodChipsContainer) return;
    const chips = moodChipsContainer.querySelectorAll(".mood-chip");
    chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        const mood = chip.getAttribute("data-mood");
        const alreadySelected = selectedMood === mood;
        chips.forEach((c) => c.setAttribute("aria-pressed", "false"));
        if (alreadySelected) {
          selectedMood = null;
        } else {
          selectedMood = mood;
          chip.setAttribute("aria-pressed", "true");
        }
      });
    });
  }

  function resetComposer() {
    if (!form || !composerCard || !confirmationCard) return;
    form.reset();
    selectedMood = null;
    if (moodChipsContainer) {
      moodChipsContainer.querySelectorAll(".mood-chip").forEach((c) => {
        c.setAttribute("aria-pressed", "false");
      });
    }
    if (formError) formError.textContent = "";
    if (textarea) textarea.classList.remove("has-error");
    if (piiWarning) piiWarning.classList.remove("is-visible");
    updateCounterAndHints();

    confirmationCard.classList.remove("is-visible");
    if (releaseFlight) releaseFlight.classList.remove("is-active");
    composerCard.hidden = false;
    composerCard.classList.remove("is-releasing");
    isSubmitting = false;
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "✨ Release Into the Universe";
    }
    if (textarea) textarea.focus();
  }

  if (textarea) {
    textarea.addEventListener("input", updateCounterAndHints);
    updateCounterAndHints();
  }

  initMoodChips();

  if (copyRetrievalBtn && retrievalCodeValue) {
    copyRetrievalBtn.addEventListener("click", async () => {
      const code = retrievalCodeValue.textContent.trim();
      if (!code) return;
      try {
        await navigator.clipboard.writeText(code);
        showToast("Private retrieval code copied.");
      } catch (_err) {
        showToast("Select and copy the code manually.");
      }
    });
  }

  if (form) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (isSubmitting || !textarea) return;

      const trimmed = textarea.value.trim();
      if (!trimmed) {
        formError.textContent = "Please write a message before submitting.";
        textarea.classList.add("has-error");
        textarea.focus();
        return;
      }

      if (trimmed.length > MAX_CHARS) {
        formError.textContent = `Messages must stay within ${MAX_CHARS} characters.`;
        textarea.classList.add("has-error");
        textarea.focus();
        return;
      }

      isSubmitting = true;
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = "Submitting...";
      }
      formError.textContent = "";
      textarea.classList.remove("has-error");

      try {
        const res = await apiFetch("/api/messages", {
          method: "POST",
          body: JSON.stringify({
            message_text: trimmed,
            mood: selectedMood,
            website: honeypot ? honeypot.value : ""
          })
        });

        if (!res.ok || !res.data || !res.data.success) {
          formError.textContent =
            (res.data && res.data.message) || "Unable to submit your message right now.";
          textarea.classList.add("has-error");
          isSubmitting = false;
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = "✨ Release Into the Universe";
          }
          return;
        }

        if (confirmationTitle) {
          confirmationTitle.textContent = res.data.message || "Your message has been submitted for review.";
        }
        if (confirmationSub) {
          confirmationSub.textContent =
            "Status: Pending moderation review. Once approved, it will be eligible for one anonymous stranger to discover.";
        }
        if (retrievalCodeValue) {
          retrievalCodeValue.textContent = (res.data.data && res.data.data.reply_retrieval_code) || "";
        }

        if (prefersReducedMotion()) {
          composerCard.hidden = true;
          confirmationCard.classList.add("is-visible");
          isSubmitting = false;
          if (writeAnotherBtn) writeAnotherBtn.focus();
          return;
        }

        composerCard.classList.add("is-releasing");
        setTimeout(() => {
          composerCard.hidden = true;
          if (releaseFlight) releaseFlight.classList.add("is-active");
          setTimeout(() => {
            if (releaseFlight) releaseFlight.classList.remove("is-active");
            confirmationCard.classList.add("is-visible");
            isSubmitting = false;
            if (writeAnotherBtn) writeAnotherBtn.focus();
          }, 1050);
        }, 620);
      } catch (_err) {
        formError.textContent = "Network error while submitting your message.";
        showToast("Could not reach server.");
        isSubmitting = false;
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = "✨ Release Into the Universe";
        }
      }
    });
  }

  if (writeAnotherBtn) {
    writeAnotherBtn.addEventListener("click", resetComposer);
  }

  if (retrieveForm && retrieveInput && retrieveStatus && retrievedList) {
    retrieveForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const code = retrieveInput.value.trim();
      if (!code) {
        retrieveStatus.textContent = "Please enter your private reply retrieval code.";
        retrieveStatus.style.color = "var(--accent-rose)";
        return;
      }

      retrieveStatus.textContent = "Checking for approved replies...";
      retrieveStatus.style.color = "var(--text-muted)";
      retrievedList.innerHTML = "";

      try {
        const res = await apiFetch("/api/replies/retrieve", {
          method: "POST",
          body: JSON.stringify({ retrieval_code: code })
        });

        if (!res.ok || !res.data || !res.data.success) {
          retrieveStatus.textContent = (res.data && res.data.message) || "Invalid retrieval code.";
          retrieveStatus.style.color = "var(--accent-rose)";
          return;
        }

        const replies = res.data.replies || [];
        if (replies.length === 0) {
          retrieveStatus.textContent = "No approved replies yet for this retrieval code. Check back later.";
          retrieveStatus.style.color = "var(--accent-sky)";
          return;
        }

        retrieveStatus.textContent = `Found ${replies.length} approved anonymous repl${replies.length === 1 ? "y" : "ies"}:`;
        retrieveStatus.style.color = "var(--accent-sky)";

        replies.forEach((rep) => {
          const card = document.createElement("article");
          card.className = "glass-subcard";
          card.style.padding = "1rem 1.15rem";

          const text = document.createElement("p");
          text.style.margin = "0 0 0.65rem";
          text.style.whiteSpace = "pre-wrap";
          text.textContent = rep.reply_text;

          const row = document.createElement("div");
          row.style.display = "flex";
          row.style.justifyContent = "space-between";
          row.style.alignItems = "center";
          row.style.gap = "0.5rem";

          const dateSpan = document.createElement("span");
          dateSpan.style.fontSize = "0.78rem";
          dateSpan.style.color = "var(--text-muted)";
          const dt = rep.created_at ? new Date(rep.created_at) : null;
          dateSpan.textContent = dt && !isNaN(dt) ? `Sent ${dt.toLocaleString()}` : "Anonymous reply";

          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "btn-space btn-ghost-subtle";
          delBtn.style.fontSize = "0.78rem";
          delBtn.style.padding = "0.35rem 0.75rem";
          delBtn.textContent = "🗑️ Delete Reply";
          delBtn.addEventListener("click", async () => {
            delBtn.disabled = true;
            const delRes = await apiFetch(`/api/replies/${encodeURIComponent(rep.reply_id)}`, {
              method: "DELETE",
              body: JSON.stringify({ retrieval_code: code })
            });
            if (delRes.ok) {
              card.remove();
              showToast("Reply deleted.");
            } else {
              delBtn.disabled = false;
              showToast((delRes.data && delRes.data.message) || "Could not delete reply.");
            }
          });

          row.appendChild(dateSpan);
          row.appendChild(delBtn);
          card.appendChild(text);
          card.appendChild(row);
          retrievedList.appendChild(card);
        });
      } catch (_err) {
        retrieveStatus.textContent = "Network error while checking replies.";
        retrieveStatus.style.color = "var(--accent-rose)";
      }
    });
  }
});
