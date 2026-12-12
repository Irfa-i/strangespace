"""Hybrid rule + ML spam/abuse scoring and progressive session protection."""

from __future__ import annotations

import math
import re
from datetime import timedelta

from models import AbuseSignal, Message, SessionRestriction, db, utcnow

_CAPS_RE = re.compile(r"[A-Z]")
_ALPHA_RE = re.compile(r"[A-Za-z]")
_URL_COUNT_RE = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_BOT_UA_RE = re.compile(r"(?:python-requests|curl/|wget/|scrapy|headless|bot\b)", re.IGNORECASE)

_SPAM_KEYWORDS = (
    "free money",
    "crypto",
    "giveaway",
    "promo",
    "discount",
    "click here",
    "telegram",
    "whatsapp",
    "followers",
    "loan",
)


def compute_spam_probability(text: str, user_agent: str = "", rapid_burst_count: int = 0) -> dict:
    """
    Lightweight logistic regression spam scorer combining rule-based heuristics
    and feature weights. Never triggers permanent bans from a single score.
    """
    clean = (text or "").strip()
    length = max(1, len(clean))
    alpha_count = len(_ALPHA_RE.findall(clean))
    caps_ratio = len(_CAPS_RE.findall(clean)) / max(1, alpha_count)
    url_count = len(_URL_COUNT_RE.findall(clean))
    spam_kw_hits = sum(1 for kw in _SPAM_KEYWORDS if kw in clean.lower())
    digit_ratio = sum(1 for ch in clean if ch.isdigit()) / length
    bot_ua = 1.0 if (user_agent and _BOT_UA_RE.search(user_agent)) else 0.0

    # Weighted linear combination -> sigmoid
    logit = (
        -2.2
        + 1.6 * min(url_count, 3)
        + 1.35 * spam_kw_hits
        + 1.4 * (1.0 if caps_ratio > 0.65 and alpha_count > 10 else 0.0)
        + 1.2 * (1.0 if digit_ratio > 0.4 and length > 12 else 0.0)
        + 0.7 * min(rapid_burst_count, 4)
        + 0.4 * bot_ua
    )
    prob = 1.0 / (1.0 + math.exp(-logit))
    return {
        "spam_probability": round(prob, 4),
        "is_suspicious": prob >= 0.5,
        "is_high_confidence_spam": prob >= 0.88,
        "url_count": url_count,
        "keyword_hits": spam_kw_hits,
    }


def recent_session_strikes(session_hash: str, hours: int = 24) -> int:
    cutoff = utcnow() - timedelta(hours=hours)
    return (
        db.session.query(AbuseSignal)
        .filter(
            AbuseSignal.session_hash == session_hash,
            AbuseSignal.created_at >= cutoff,
        )
        .count()
    )


def recent_rejected_by_session(session_hash: str, hours: int = 24) -> int:
    cutoff = utcnow() - timedelta(hours=hours)
    return (
        db.session.query(Message)
        .filter(
            Message.sender_session_hash == session_hash,
            Message.status == "rejected",
            Message.created_at >= cutoff,
        )
        .count()
    )


def record_abuse_signal(
    session_hash: str,
    signal_type: str,
    severity: int = 1,
    details: str = "",
) -> SessionRestriction | None:
    """
    Record an abuse signal and apply progressive temporary restrictions ONLY after
    accumulated high/repeated strikes (never on one uncertain prediction).
    """
    now = utcnow()
    db.session.add(
        AbuseSignal(
            session_hash=session_hash,
            signal_type=signal_type[:40],
            severity=max(1, min(3, int(severity))),
            details=details[:255],
            created_at=now,
        )
    )

    restriction = db.session.query(SessionRestriction).filter_by(session_hash=session_hash).first()
    if restriction is None:
        restriction = SessionRestriction(
            session_hash=session_hash,
            strike_count=severity,
            updated_at=now,
        )
        db.session.add(restriction)
    else:
        restriction.strike_count = (restriction.strike_count or 0) + severity
        restriction.updated_at = now

    if restriction.strike_count >= 5:
        restriction.restricted_until = now + timedelta(minutes=15)
        restriction.reason = f"Temporary 15-minute cooldown after repeated abuse signals ({signal_type})."[:255]

    db.session.commit()
    return restriction


def check_session_restriction(session_hash: str) -> tuple[bool, int, str]:
    """Return (is_restricted, retry_after_seconds, reason)."""
    restriction = db.session.query(SessionRestriction).filter_by(session_hash=session_hash).first()
    if not restriction or not restriction.restricted_until:
        return False, 0, ""

    now = utcnow()
    until = restriction.restricted_until
    if until.tzinfo is None:
        from datetime import timezone
        until = until.replace(tzinfo=timezone.utc)

    if until > now:
        retry_after = max(1, int((until - now).total_seconds()))
        return True, retry_after, restriction.reason or "Temporary restriction active."

    return False, 0, ""
