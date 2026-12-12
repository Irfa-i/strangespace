"""Anonymous reply submission, moderation, hashed retrieval, and deletion service."""

from __future__ import annotations

from datetime import timedelta
from sqlalchemy.exc import IntegrityError

from models import Delivery, Message, MessageReply, ModerationLog, db, utcnow
from services.message_service import (
    ServiceError,
    expire_stale_messages,
    hash_reply_code,
    record_activity_event,
)
from services.validation_service import ValidationError, validate_text_body


def submit_reply(
    parent_public_id: object,
    raw_reply_text: object,
    sender_session_hash: str,
    session_salt: str,
    max_length: int = 500,
    expiry_days: int = 14,
) -> MessageReply:
    """Validate and queue an anonymous reply to a delivered message."""
    if not isinstance(parent_public_id, str) or not parent_public_id.strip():
        raise ValidationError("INVALID_MESSAGE_ID", "A valid parent_message_id is required.", 400)

    cleaned_text, review_flags = validate_text_body(raw_reply_text, max_length=max_length, label="Reply")

    parent = (
        db.session.query(Message)
        .filter(
            Message.public_id == parent_public_id.strip(),
            Message.status.in_(("approved", "delivered")),
        )
        .first()
    )
    if not parent or not parent.reply_code_hash:
        raise ServiceError("MESSAGE_NOT_FOUND", "Original message not found or cannot receive replies.", 404)

    if parent.sender_session_hash == sender_session_hash:
        raise ServiceError("SELF_REPLY_FORBIDDEN", "You cannot reply to your own message.", 403)

    delivered_to_sender = (
        db.session.query(Delivery.id)
        .filter_by(message_id=parent.id, recipient_session_id_hash=sender_session_hash)
        .first()
    )
    if not delivered_to_sender:
        raise ServiceError(
            "DELIVERY_REQUIRED",
            "Only a visitor who received this message can send an anonymous reply.",
            403,
        )

    now = utcnow()
    expires_at = now + timedelta(days=expiry_days) if expiry_days > 0 else None

    reply = MessageReply(
        parent_message_id=parent.id,
        reply_text=cleaned_text,
        retrieval_code_hash=parent.reply_code_hash,
        sender_session_hash=sender_session_hash,
        status="pending",
        created_at=now,
        expires_at=expires_at,
    )
    db.session.add(reply)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError(
            "DUPLICATE_REPLY",
            "You have already sent an anonymous reply to this message.",
            409,
        )

    flag_note = (
        "Reply flagged for review: " + ", ".join(review_flags)
        if review_flags
        else "Reply passed basic validation; awaiting moderation review."
    )
    db.session.add(
        ModerationLog(
            message_id=parent.id,
            moderation_status="pending",
            reason=flag_note[:255],
            reviewed_at=now,
            moderation_method="auto_validation_reply",
        )
    )
    record_activity_event("reply_submitted", {"parent_public_id": parent.public_id})
    db.session.commit()
    return reply


def retrieve_replies_by_code(raw_code: object, session_salt: str) -> dict:
    """Retrieve approved, non-expired replies matching the original sender's retrieval code."""
    if not isinstance(raw_code, str) or len(raw_code.strip()) < 8:
        raise ValidationError("INVALID_RETRIEVAL_CODE", "Please provide a valid retrieval code.", 400)

    expire_stale_messages()
    code_hash = hash_reply_code(raw_code, session_salt)

    parent = db.session.query(Message).filter_by(reply_code_hash=code_hash).first()
    if not parent:
        raise ServiceError("INVALID_RETRIEVAL_CODE", "Invalid reply retrieval code.", 404)

    now = utcnow()
    replies = (
        db.session.query(MessageReply)
        .filter(
            MessageReply.retrieval_code_hash == code_hash,
            MessageReply.status == "approved",
            (MessageReply.expires_at.is_(None)) | (MessageReply.expires_at > now),
        )
        .order_by(MessageReply.created_at.asc())
        .all()
    )

    for rep in replies:
        if rep.retrieved_at is None:
            rep.retrieved_at = now

    if replies:
        record_activity_event("reply_retrieved", {"count": len(replies)})
        db.session.commit()

    return {
        "parent_message": {
            "public_id": parent.public_id,
            "message_text": parent.message_text,
            "mood": parent.mood,
        },
        "replies": [rep.to_public_dict() for rep in replies],
    }


def delete_reply(
    public_reply_id: str,
    session_hash: str,
    raw_code: str | None = None,
    session_salt: str = "",
    is_admin: bool = False,
) -> None:
    """Allow authorized sender, original author (with code or session), or admin to delete a reply."""
    reply = (
        db.session.query(MessageReply)
        .filter(
            MessageReply.public_id == public_reply_id,
            MessageReply.status != "deleted",
        )
        .first()
    )
    if not reply:
        raise ServiceError("REPLY_NOT_FOUND", "Reply not found.", 404)

    parent = db.session.get(Message, reply.parent_message_id)
    code_matches = bool(raw_code and hash_reply_code(raw_code, session_salt) == reply.retrieval_code_hash)
    is_reply_author = reply.sender_session_hash == session_hash
    is_original_author = bool(parent and parent.sender_session_hash == session_hash)

    if not (is_admin or code_matches or is_reply_author or is_original_author):
        raise ServiceError("UNAUTHORIZED", "You are not authorized to delete this reply.", 403)

    reply.status = "deleted"
    db.session.commit()


def list_pending_replies(limit: int = 50) -> list[dict]:
    """List pending anonymous replies for Stage 3 moderation review."""
    rows = (
        db.session.query(MessageReply)
        .filter(MessageReply.status == "pending")
        .order_by(MessageReply.created_at.asc())
        .limit(limit)
        .all()
    )
    return [
        {
            "reply_id": r.public_id,
            "reply_text": r.reply_text,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def review_reply(public_reply_id: str, decision: str, reason: str = "") -> MessageReply:
    """Approve or reject a pending anonymous reply."""
    clean_decision = (decision or "").strip().lower()
    if clean_decision not in ("approved", "rejected"):
        raise ValidationError("INVALID_DECISION", "Decision must be 'approved' or 'rejected'.", 400)

    reply = db.session.query(MessageReply).filter_by(public_id=public_reply_id).first()
    if not reply:
        raise ServiceError("REPLY_NOT_FOUND", "Reply not found.", 404)

    now = utcnow()
    reply.status = clean_decision
    if clean_decision == "approved" and reply.approved_at is None:
        reply.approved_at = now

    db.session.add(
        ModerationLog(
            message_id=reply.parent_message_id,
            moderation_status=clean_decision,
            reason=(reason or f"Manual reply review: {clean_decision}")[:255],
            reviewed_at=now,
            moderation_method="manual_reply",
        )
    )
    db.session.commit()
    return reply
