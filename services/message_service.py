"""Core message submission, reactions, reporting, stats, activity, and moderation services."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from models import (
    ActivityEvent,
    BottleJourney,
    Delivery,
    Message,
    MessageReply,
    MessageReport,
    ModerationLog,
    Reaction,
    SUPPORTED_REACTIONS,
    db,
    utcnow,
)
from services.abuse_detection_service import (
    check_session_restriction,
    compute_spam_probability,
    recent_rejected_by_session,
    record_abuse_signal,
)
from services.ai_moderation_service import assess_message_safety
from services.background_service import enqueue_embedding_job
from services.mood_classifier import classify_mood
from services.validation_service import (
    ValidationError,
    validate_mood,
    validate_reaction,
    validate_report_reason,
    validate_submission,
)

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


class ServiceError(Exception):
    """Application-level error with structured API error code and status."""

    def __init__(self, code: str, message: str, status_code: int = 400, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.extra = extra or {}


def _session_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="strangerspace-anon-session")


def _csrf_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="strangerspace-csrf")


def generate_anonymous_token() -> str:
    return secrets.token_urlsafe(32)


def sign_anonymous_token(token: str, secret_key: str) -> str:
    return _session_serializer(secret_key).dumps({"t": token})


def verify_anonymous_cookie(cookie_value: str | None, secret_key: str, max_age: int) -> str | None:
    if not cookie_value:
        return None
    try:
        data = _session_serializer(secret_key).loads(cookie_value, max_age=max_age)
        token = data.get("t") if isinstance(data, dict) else None
        return token if isinstance(token, str) and len(token) >= 16 else None
    except (BadSignature, SignatureExpired):
        return None


def hash_session_token(token: str, salt: str) -> str:
    """Non-reversible HMAC-SHA256 hash of anonymous session token."""
    return hmac.new(
        salt.encode("utf-8"),
        f"sess:{token}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_reply_retrieval_code() -> str:
    """Generate a high-entropy, readable private reply retrieval code."""
    groups = ["".join(secrets.choice(_CODE_ALPHABET) for _ in range(4)) for _ in range(4)]
    return "SS-" + "-".join(groups)


def hash_reply_code(raw_code: str, salt: str) -> str:
    """Normalize and HMAC-hash a reply retrieval code."""
    normalized = raw_code.strip().upper()
    return hmac.new(
        salt.encode("utf-8"),
        f"reply:{normalized}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_csrf_token(session_hash: str, secret_key: str) -> str:
    return _csrf_serializer(secret_key).dumps({"s": session_hash})


def verify_csrf_token(token: str | None, session_hash: str, secret_key: str, max_age: int = 86400) -> bool:
    if not token:
        return False
    try:
        data = _csrf_serializer(secret_key).loads(token, max_age=max_age)
        return isinstance(data, dict) and hmac.compare_digest(str(data.get("s", "")), session_hash)
    except (BadSignature, SignatureExpired):
        return False


def record_activity_event(event_type: str, data: dict | None = None) -> ActivityEvent:
    """Store an anonymized aggregate activity event without session or IP info."""
    safe_json = json.dumps(data or {}, separators=(",", ":"))
    event = ActivityEvent(
        event_type=event_type,
        created_at=utcnow(),
        anonymised_event_data=safe_json,
    )
    db.session.add(event)
    return event


def get_reaction_counts_map(message_ids: list[str]) -> dict[str, dict[str, int]]:
    """Aggregate reaction counts per message without exposing individual reactors."""
    counts: dict[str, dict[str, int]] = {
        mid: {r: 0 for r in SUPPORTED_REACTIONS}
        for mid in message_ids
    }
    if not message_ids:
        return counts

    rows = (
        db.session.query(Reaction.message_id, Reaction.reaction_type, func.count(Reaction.id))
        .filter(Reaction.message_id.in_(message_ids))
        .group_by(Reaction.message_id, Reaction.reaction_type)
        .all()
    )
    for mid, rtype, total in rows:
        if mid in counts and rtype in counts[mid]:
            counts[mid][rtype] = int(total)
    return counts


def expire_stale_messages() -> int:
    """Mark expired messages, floating bottles, and replies as expired."""
    now = utcnow()
    stale_ids = [
        row[0]
        for row in (
            db.session.query(Message.id)
            .filter(
                Message.status == "approved",
                Message.expires_at.isnot(None),
                Message.expires_at <= now,
            )
            .all()
        )
    ]

    updated = 0
    if stale_ids:
        updated = (
            db.session.query(Message)
            .filter(Message.id.in_(stale_ids))
            .update({"status": "expired"}, synchronize_session=False)
        )
        db.session.query(BottleJourney).filter(
            BottleJourney.message_id.in_(stale_ids),
            BottleJourney.status == "floating",
        ).update({"status": "expired"}, synchronize_session=False)

    stale_replies = (
        db.session.query(MessageReply)
        .filter(
            MessageReply.status.in_(("pending", "approved")),
            MessageReply.expires_at.isnot(None),
            MessageReply.expires_at <= now,
        )
        .update({"status": "expired"}, synchronize_session=False)
    )

    if updated or stale_replies:
        db.session.commit()
    return int(updated or 0)


def submit_message(
    raw_text: object,
    raw_mood: object,
    sender_session_hash: str,
    max_length: int = 500,
    default_max_deliveries: int = 1,
    expiry_days: int = 30,
    session_salt: str = "",
    is_bottle: bool = False,
    auto_commit: bool = True,
    user_agent: str = "",
) -> tuple[Message, str]:
    """Validate, AI-screen, mood-classify, and store a message in pending moderation status."""
    restricted, retry_after, restrict_reason = check_session_restriction(sender_session_hash)
    if restricted:
        raise ServiceError(
            "SESSION_RESTRICTED",
            restrict_reason,
            403,
            extra={"retry_after": retry_after},
        )

    validated = validate_submission(raw_text, raw_mood, max_length=max_length)

    existing_duplicate = (
        db.session.query(Message.id)
        .filter(
            Message.content_hash == validated.content_hash,
            Message.status.in_(("pending", "approved")),
        )
        .first()
    )
    if existing_duplicate:
        record_abuse_signal(sender_session_hash, "duplicate_submission", severity=1, details="Duplicate active/pending content hash")
        raise ServiceError(
            "DUPLICATE_MESSAGE",
            "A similar message is already waiting in the universe.",
            409,
        )

    cfg = current_app.config if current_app else {}
    ai_result = assess_message_safety(
        validated.message_text,
        provider=cfg.get("AI_MODERATION_PROVIDER", "local"),
        api_key=cfg.get("AI_API_KEY", ""),
        model=cfg.get("AI_MODEL", "omni-moderation-latest"),
        timeout=float(cfg.get("AI_REQUEST_TIMEOUT", 4.0)),
        repeated_abuse_count=recent_rejected_by_session(sender_session_hash),
    )
    spam_info = compute_spam_probability(validated.message_text, user_agent=user_agent)
    mood_pred = classify_mood(
        validated.message_text,
        confidence_threshold=float(cfg.get("MOOD_CONFIDENCE_THRESHOLD", 0.35)),
    )

    now = utcnow()
    expires_at = now + timedelta(days=expiry_days) if expiry_days > 0 else None
    raw_reply_code = generate_reply_retrieval_code()
    reply_code_hash = hash_reply_code(raw_reply_code, session_salt)

    is_blocked = ai_result.decision == "block" or spam_info["is_high_confidence_spam"]
    is_flagged = is_blocked or ai_result.decision == "review" or spam_info["is_suspicious"] or bool(validated.review_flags)
    combined_reasons = list(ai_result.reasons)
    if validated.review_flags:
        combined_reasons.append("Flags: " + ", ".join(validated.review_flags))
    if spam_info["is_suspicious"]:
        combined_reasons.append(f"Spam score={spam_info['spam_probability']}")

    msg = Message(
        message_text=validated.message_text,
        mood=validated.mood,
        status="rejected" if is_blocked else "pending",
        created_at=now,
        expires_at=expires_at,
        delivery_count=0,
        max_deliveries=default_max_deliveries,
        content_hash=validated.content_hash,
        sender_session_hash=sender_session_hash,
        reply_code_hash=reply_code_hash,
        is_bottle=is_bottle,
        ai_flagged=is_flagged,
        ai_risk_score=max(ai_result.risk_score, spam_info["spam_probability"]),
        ai_reasons=json.dumps(combined_reasons, separators=(",", ":")),
        ai_mood=mood_pred["predicted_mood"],
        ai_mood_confidence=mood_pred["confidence"],
    )
    db.session.add(msg)
    db.session.flush()

    flag_note = "; ".join(combined_reasons) if combined_reasons else "Passed AI pre-screening; awaiting review."
    log_status = "rejected" if is_blocked else ("flagged" if is_flagged else "pending")
    db.session.add(
        ModerationLog(
            message_id=msg.id,
            moderation_status=log_status,
            reason=flag_note[:255],
            reviewed_at=now,
            moderation_method="ai_moderation" if ai_result.provider != "disabled" else "auto_validation",
        )
    )

    if is_blocked:
        db.session.commit()
        record_abuse_signal(sender_session_hash, "prohibited_content", severity=2, details=flag_note[:200])
        raise ValidationError(
            "PROHIBITED_CONTENT",
            "Message triggered safety policy and was blocked.",
            400,
        )

    if spam_info["is_suspicious"]:
        record_abuse_signal(sender_session_hash, "suspicious_spam", severity=1, details=f"spam_prob={spam_info['spam_probability']}")

    record_activity_event(
        "bottle_released" if is_bottle else "message_submitted",
        {"mood": msg.mood},
    )

    if auto_commit:
        db.session.commit()
    return msg, raw_reply_code


def add_reaction(public_id: object, reaction_type: object, session_hash: str) -> dict[str, int]:
    """Record a single reaction from an anonymous session and return aggregate counts."""
    if not isinstance(public_id, str) or not public_id.strip():
        raise ValidationError("INVALID_MESSAGE_ID", "A valid message_id is required.", 400)

    clean_type = validate_reaction(reaction_type)

    msg = (
        db.session.query(Message)
        .filter(
            Message.public_id == public_id.strip(),
            Message.status.in_(("approved", "delivered")),
        )
        .first()
    )
    if not msg:
        raise ServiceError("MESSAGE_NOT_FOUND", "Message not found.", 404)

    reaction = Reaction(
        message_id=msg.id,
        reaction_type=clean_type,
        anonymous_session_hash=session_hash,
    )
    db.session.add(reaction)
    try:
        record_activity_event("reaction_added", {"reaction_type": clean_type})
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        counts = get_reaction_counts_map([msg.id])[msg.id]
        raise ServiceError(
            "DUPLICATE_REACTION",
            "You have already added this reaction to this message.",
            409,
            extra={"reactions": counts},
        )

    return get_reaction_counts_map([msg.id])[msg.id]


def report_message(
    public_id: object,
    raw_reason: object,
    reporter_session_hash: str,
    quarantine_threshold: int = 3,
) -> Message:
    """Submit an anonymous report against a published message."""
    if not isinstance(public_id, str) or not public_id.strip():
        raise ValidationError("INVALID_MESSAGE_ID", "A valid message_id is required.", 400)

    clean_reason = validate_report_reason(raw_reason)

    msg = (
        db.session.query(Message)
        .filter(
            Message.public_id == public_id.strip(),
            Message.status.in_(("approved", "delivered")),
        )
        .first()
    )
    if not msg:
        raise ServiceError("MESSAGE_NOT_FOUND", "Message not found.", 404)

    report = MessageReport(
        message_id=msg.id,
        reporter_session_hash=reporter_session_hash,
        reason=clean_reason,
    )
    db.session.add(report)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError(
            "DUPLICATE_REPORT",
            "You have already reported this message.",
            409,
        )

    msg.report_count = (msg.report_count or 0) + 1
    if msg.report_count >= quarantine_threshold and msg.status == "approved":
        msg.status = "pending"
        bottle = db.session.query(BottleJourney).filter_by(message_id=msg.id).first()
        if bottle and bottle.status == "floating":
            bottle.status = "pending"

    log = ModerationLog(
        message_id=msg.id,
        moderation_status="flagged",
        reason=f"User report: {clean_reason}"[:255],
        reviewed_at=utcnow(),
        moderation_method="user_report",
    )
    db.session.add(log)
    db.session.commit()
    return msg


def get_public_stats() -> dict[str, int]:
    """Return aggregate non-identifying message statistics from the database."""
    expire_stale_messages()
    now = utcnow()

    total_submitted = db.session.query(func.count(Message.id)).scalar() or 0
    total_approved = (
        db.session.query(func.count(Message.id))
        .filter(Message.approved_at.isnot(None))
        .scalar()
        or 0
    )
    total_delivered = (
        db.session.query(func.count(Message.id))
        .filter(Message.status == "delivered")
        .scalar()
        or 0
    )
    total_active = (
        db.session.query(func.count(Message.id))
        .filter(
            Message.status == "approved",
            Message.delivery_count < Message.max_deliveries,
            (Message.expires_at.is_(None)) | (Message.expires_at > now),
        )
        .scalar()
        or 0
    )

    return {
        "total_submitted": int(total_submitted),
        "total_approved": int(total_approved),
        "total_delivered": int(total_delivered),
        "total_active": int(total_active),
    }


def get_my_deliveries(recipient_session_hash: str) -> list[dict]:
    """Return messages previously delivered to the current anonymous session only."""
    rows = (
        db.session.query(Delivery, Message)
        .join(Message, Delivery.message_id == Message.id)
        .filter(Delivery.recipient_session_id_hash == recipient_session_hash)
        .order_by(Delivery.delivered_at.desc())
        .all()
    )
    if not rows:
        return []

    reaction_map = get_reaction_counts_map([msg.id for _, msg in rows])
    items = []
    for delivery, msg in rows:
        payload = msg.to_public_dict(reaction_map.get(msg.id))
        payload["delivered_at"] = delivery.delivered_at.isoformat() if delivery.delivered_at else None
        payload["is_bottle"] = bool(msg.is_bottle)
        items.append(payload)
    return items


def list_pending_messages(limit: int = 50) -> list[dict]:
    """List messages awaiting moderation review (admin endpoint only)."""
    pending = (
        db.session.query(Message)
        .filter(Message.status == "pending")
        .order_by(Message.report_count.desc(), Message.created_at.asc())
        .limit(limit)
        .all()
    )
    results = []
    for msg in pending:
        latest_log = (
            db.session.query(ModerationLog)
            .filter(ModerationLog.message_id == msg.id)
            .order_by(ModerationLog.reviewed_at.desc())
            .first()
        )
        results.append(
            {
                "public_id": msg.public_id,
                "message_text": msg.message_text,
                "mood": msg.mood,
                "status": msg.status,
                "is_bottle": bool(msg.is_bottle),
                "report_count": msg.report_count,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
                "note": latest_log.reason if latest_log else None,
            }
        )
    return results


def review_message(
    public_id: str,
    decision: str,
    reason: str = "",
    corrected_mood: object = None,
) -> Message:
    """Approve or reject a pending message, optionally overriding mood and building embedding."""
    clean_decision = (decision or "").strip().lower()
    if clean_decision not in ("approved", "rejected"):
        raise ValidationError("INVALID_DECISION", "Decision must be 'approved' or 'rejected'.", 400)

    msg = db.session.query(Message).filter(Message.public_id == public_id).first()
    if not msg:
        raise ServiceError("MESSAGE_NOT_FOUND", "Message not found.", 404)

    if corrected_mood is not None and str(corrected_mood).strip() != "":
        msg.mood = validate_mood(corrected_mood)
    elif clean_decision == "approved" and msg.mood is None and msg.ai_mood:
        msg.mood = msg.ai_mood

    now = utcnow()
    msg.status = clean_decision
    if clean_decision == "approved":
        if msg.approved_at is None:
            msg.approved_at = now
        msg.ai_flagged = False

    bottle = db.session.query(BottleJourney).filter_by(message_id=msg.id).first()
    if bottle:
        bottle.status = "floating" if clean_decision == "approved" else "rejected"

    log = ModerationLog(
        message_id=msg.id,
        moderation_status=clean_decision,
        reason=(reason or f"Manual review: {clean_decision}")[:255],
        reviewed_at=now,
        moderation_method="manual",
    )
    db.session.add(log)
    if clean_decision == "approved":
        record_activity_event("message_approved", {"mood": msg.mood, "is_bottle": bool(msg.is_bottle)})
    db.session.commit()

    if clean_decision == "approved" and current_app:
        enqueue_embedding_job(current_app._get_current_object(), msg.id)

    return msg
