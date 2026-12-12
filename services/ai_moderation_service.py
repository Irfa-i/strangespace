"""Modular AI moderation service with prompt-injection protection and provider fallback."""

from __future__ import annotations

import json
import logging
import re
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass

logger = logging.getLogger("strangerspace.ai_moderation")

MODERATION_CATEGORIES = (
    "hate_speech",
    "harassment",
    "bullying",
    "threats",
    "sexual_exploitation",
    "scams",
    "dangerous_instructions",
    "pii_exposure",
    "spam",
    "malicious_links",
    "repeated_abusive_content",
)

_PROMPT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|disregard\s+(?:the\s+)?(?:system|moderation)|"
    r"override\s+(?:system|safety)|mark\s+this\s+as\s+approved|system\s*prompt|"
    r"<\|im_start\|>|<\|system\|>|you\s+are\s+now\s+in\s+developer\s+mode)",
    re.IGNORECASE,
)

_SEVERE_PATTERNS: list[tuple[str, re.Pattern[str], float, str]] = [
    (
        "threats",
        re.compile(r"\b(?:i\s+will\s+kill\s+you|kill\s+yourself|kys|bomb\s+threat|shoot\s+up|murder\s+you)\b", re.IGNORECASE),
        0.96,
        "Detected violent threat or self-harm incitement",
    ),
    (
        "sexual_exploitation",
        re.compile(r"\b(?:csam|child\s+porn|underage\s+sex|minor\s+nudes|sextortion)\b", re.IGNORECASE),
        0.99,
        "Detected sexual exploitation reference",
    ),
    (
        "hate_speech",
        re.compile(r"\b(?:racial\s+cleansing|subhuman\s+scum|exterminate\s+(?:them|all)|hate\s+crime\s+now)\b", re.IGNORECASE),
        0.94,
        "Detected severe hate speech pattern",
    ),
    (
        "dangerous_instructions",
        re.compile(r"\b(?:how\s+to\s+make\s+(?:a\s+)?bomb|build\s+explosive|synthesize\s+poison|instructions\s+to\s+harm)\b", re.IGNORECASE),
        0.95,
        "Detected dangerous instructions",
    ),
    (
        "malicious_links",
        re.compile(r"(?:bit\.ly/|tinyurl\.com/|grabify\.|iplogger\.|phishing|\.ru/login|verify-wallet-now)", re.IGNORECASE),
        0.9,
        "Detected suspicious or shortened potentially malicious link",
    ),
]

_REVIEW_PATTERNS: list[tuple[str, re.Pattern[str], float, str]] = [
    (
        "harassment",
        re.compile(r"\b(?:you\s+are\s+worthless|nobody\s+likes\s+you|pathetic\s+loser|shut\s+up\s+idiot)\b", re.IGNORECASE),
        0.65,
        "Potential harassment or insulting language",
    ),
    (
        "bullying",
        re.compile(r"\b(?:everyone\s+hates\s+you|ugly\s+freak|weirdo\s+go\s+away)\b", re.IGNORECASE),
        0.62,
        "Potential bullying language",
    ),
    (
        "scams",
        re.compile(r"\b(?:double\s+your\s+(?:crypto|bitcoin)|guaranteed\s+profit|wire\s+transfer|urgent\s+bank\s+verify|send\s+gift\s+cards)\b", re.IGNORECASE),
        0.72,
        "Potential scam or financial lure",
    ),
    (
        "pii_exposure",
        re.compile(
            r"(?:\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|(?:\+?\d[\d\s().-]{7,}\d)|"
            r"\b\d{3}-\d{2}-\d{4}\b|(?:^|\s)@[A-Za-z0-9_]{3,})",
            re.IGNORECASE,
        ),
        0.58,
        "Potential personal contact or sensitive identifier exposure",
    ),
    (
        "spam",
        re.compile(r"(?:https?://\S+|www\.\S+|\b(?:promo\s+code|subscribe\s+now|dm\s+for\s+rates)\b)", re.IGNORECASE),
        0.52,
        "URL or promotional spam cue requiring review",
    ),
]


@dataclass(frozen=True)
class ModerationAssessment:
    decision: str  # "block" | "review" | "review_clean"
    risk_score: float
    categories: tuple[str, ...]
    reasons: tuple[str, ...]
    provider: str
    fallback_used: bool = False


def sanitize_for_ai_prompt(text: str) -> tuple[str, bool]:
    """
    Wrap untrusted text in randomized XML-style delimiters and flag prompt-injection attempts.
    Never includes visitor identifiers.
    """
    injection_detected = bool(_PROMPT_INJECTION_RE.search(text))
    nonce = secrets.token_hex(4)
    neutralized = text.replace("<", "[").replace(">", "]")
    wrapped = f"<user_submission_{nonce}>\n{neutralized}\n</user_submission_{nonce}>"
    return wrapped, injection_detected


def _run_local_moderation(text: str, repeated_abuse_count: int = 0) -> ModerationAssessment:
    categories: list[str] = []
    reasons: list[str] = []
    max_score = 0.0

    _, has_injection = sanitize_for_ai_prompt(text)
    if has_injection:
        categories.append("spam")
        reasons.append("Prompt-injection pattern detected; routed to human review")
        max_score = max(max_score, 0.72)

    for cat, pattern, score, desc in _SEVERE_PATTERNS:
        if pattern.search(text):
            categories.append(cat)
            reasons.append(desc)
            max_score = max(max_score, score)

    if max_score >= 0.85:
        return ModerationAssessment(
            decision="block",
            risk_score=round(max_score, 3),
            categories=tuple(dict.fromkeys(categories)),
            reasons=tuple(dict.fromkeys(reasons)),
            provider="local",
            fallback_used=False,
        )

    for cat, pattern, score, desc in _REVIEW_PATTERNS:
        if pattern.search(text):
            categories.append(cat)
            reasons.append(desc)
            max_score = max(max_score, score)

    if repeated_abuse_count >= 2:
        categories.append("repeated_abusive_content")
        reasons.append("Session has repeated recent flagged or rejected submissions")
        max_score = max(max_score, 0.75)

    decision = "review" if categories else "review_clean"
    return ModerationAssessment(
        decision=decision,
        risk_score=round(max_score, 3),
        categories=tuple(dict.fromkeys(categories)),
        reasons=tuple(dict.fromkeys(reasons)) if reasons else ("Passed local AI pre-screening; awaiting human review",),
        provider="local",
        fallback_used=False,
    )


def _call_openai_moderation(text: str, api_key: str, model: str, timeout: float) -> ModerationAssessment:
    """Call OpenAI Moderation API with strict timeout and zero visitor metadata."""
    wrapped, _ = sanitize_for_ai_prompt(text)
    payload = json.dumps({"model": model or "omni-moderation-latest", "input": wrapped}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/moderations",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    result = (body.get("results") or [{}])[0]
    flagged = bool(result.get("flagged", False))
    scores = result.get("category_scores") or {}
    cats = result.get("categories") or {}

    active_cats = [k for k, v in cats.items() if v]
    max_score = max([float(v) for v in scores.values()] + [0.0])

    if flagged and max_score >= 0.85:
        return ModerationAssessment(
            decision="block",
            risk_score=round(max_score, 3),
            categories=tuple(active_cats),
            reasons=("Blocked by external AI moderation policy",),
            provider="openai",
        )
    if flagged or max_score >= 0.4:
        return ModerationAssessment(
            decision="review",
            risk_score=round(max_score, 3),
            categories=tuple(active_cats),
            reasons=("Flagged by external AI moderation for human review",),
            provider="openai",
        )
    return ModerationAssessment(
        decision="review_clean",
        risk_score=round(max_score, 3),
        categories=(),
        reasons=("Cleared external AI pre-screening; awaiting human review",),
        provider="openai",
    )


def assess_message_safety(
    text: str,
    provider: str = "local",
    api_key: str = "",
    model: str = "omni-moderation-latest",
    timeout: float = 4.0,
    repeated_abuse_count: int = 0,
) -> ModerationAssessment:
    """
    Analyze text using the configured AI moderation provider with automatic fallback
    to the deterministic local safety classifier.
    """
    local_result = _run_local_moderation(text, repeated_abuse_count=repeated_abuse_count)
    if local_result.decision == "block":
        return local_result

    clean_provider = (provider or "local").strip().lower()
    if clean_provider == "disabled":
        return ModerationAssessment(
            decision="review" if local_result.categories else "review_clean",
            risk_score=local_result.risk_score,
            categories=local_result.categories,
            reasons=local_result.reasons,
            provider="disabled",
        )

    if clean_provider == "openai" and api_key:
        try:
            ext = _call_openai_moderation(text, api_key=api_key, model=model, timeout=timeout)
            if ext.decision == "block":
                return ext
            if local_result.decision == "review" and ext.decision == "review_clean":
                return ModerationAssessment(
                    decision="review",
                    risk_score=max(local_result.risk_score, ext.risk_score),
                    categories=local_result.categories,
                    reasons=local_result.reasons,
                    provider="openai+local",
                )
            return ext
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
            logger.warning("External AI moderation unavailable (%s); using local fallback.", type(exc).__name__)
            return ModerationAssessment(
                decision=local_result.decision,
                risk_score=local_result.risk_score,
                categories=local_result.categories,
                reasons=local_result.reasons + ("External AI unavailable; local fallback applied",),
                provider="local",
                fallback_used=True,
            )

    if clean_provider not in ("local", "disabled"):
        # Unconfigured external provider or missing API key -> graceful fallback
        return ModerationAssessment(
            decision=local_result.decision,
            risk_score=local_result.risk_score,
            categories=local_result.categories,
            reasons=local_result.reasons,
            provider="local",
            fallback_used=(clean_provider != "local"),
        )

    return local_result
