"""Admin authentication, RBAC permissions, moderation queues, audit logs, and analytics."""

from __future__ import annotations

import json
from datetime import timedelta
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func

from models import (
    AbuseSignal,
    ActivityEvent,
    AdminAuditLog,
    AdminUser,
    BottleJourney,
    Message,
    MessageChain,
    MessageReply,
    ModerationLog,
    Reaction,
    SessionRestriction,
    VALID_ADMIN_ROLES,
    db,
    utcnow,
)
from services.message_service import ServiceError, expire_stale_messages
from services.validation_service import ValidationError


def _admin_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="strangerspace-admin-auth")


def sign_admin_session(admin_id: str, secret_key: str) -> str:
    return _admin_serializer(secret_key).dumps({"aid": admin_id})


def verify_admin_session(cookie_val: str | None, secret_key: str, max_age: int) -> AdminUser | None:
    if not cookie_val:
        return None
    try:
        data = _admin_serializer(secret_key).loads(cookie_val, max_age=max_age)
        aid = data.get("aid") if isinstance(data, dict) else None
        if not aid:
            return None
        user = db.session.get(AdminUser, aid)
        if user and user.is_active:
            return user
        return None
    except (BadSignature, SignatureExpired):
        return None


def create_admin_user(username: str, raw_password: str, role: str = "moderator") -> AdminUser:
    clean_user = (username or "").strip().lower()
    if len(clean_user) < 3:
        raise ValidationError("INVALID_USERNAME", "Username must be at least 3 characters.", 400)
    if len(raw_password or "") < 8:
        raise ValidationError("WEAK_PASSWORD", "Password must be at least 8 characters.", 400)
    clean_role = (role or "moderator").strip().lower()
    if clean_role not in VALID_ADMIN_ROLES:
        raise ValidationError("INVALID_ROLE", f"Role must be one of {VALID_ADMIN_ROLES}.", 400)

    if db.session.query(AdminUser).filter_by(username=clean_user).first():
        raise ServiceError("DUPLICATE_ADMIN", "Admin username already exists.", 409)

    user = AdminUser(username=clean_user, role=clean_role, is_active=True)
    user.set_password(raw_password)
    db.session.add(user)
    db.session.commit()
    return user


def authenticate_admin(username: str, raw_password: str) -> AdminUser:
    clean_user = (username or "").strip().lower()
    user = db.session.query(AdminUser).filter_by(username=clean_user).first()
    if not user or not user.is_active or not user.check_password(raw_password or ""):
        raise ServiceError("INVALID_CREDENTIALS", "Invalid username or password.", 401)
    user.last_login_at = utcnow()
    record_admin_audit(user, "admin_login", "admin_user", user.username, "Successful admin login")
    db.session.commit()
    return user


def record_admin_audit(
    admin_user: AdminUser | None,
    action: str,
    target_type: str,
    target_public_id: str | None = None,
    details: str = "",
) -> None:
    db.session.add(
        AdminAuditLog(
            admin_user_id=admin_user.id if admin_user else None,
            admin_username=admin_user.username if admin_user else "token_admin",
            action=action[:64],
            target_type=target_type[:40],
            target_public_id=target_public_id[:64] if target_public_id else None,
            details=details[:255] if details else None,
            created_at=utcnow(),
        )
    )


def _serialize_admin_message(msg: Message) -> dict:
    reasons = []
    if msg.ai_reasons:
        try:
            reasons = json.loads(msg.ai_reasons)
        except ValueError:
            reasons = [msg.ai_reasons]
    return {
        "public_id": msg.public_id,
        "message_text": msg.message_text,
        "mood": msg.mood,
        "ai_mood": msg.ai_mood,
        "ai_mood_confidence": msg.ai_mood_confidence,
        "status": msg.status,
        "is_bottle": bool(msg.is_bottle),
        "ai_flagged": bool(msg.ai_flagged),
        "ai_risk_score": msg.ai_risk_score,
        "ai_reasons": reasons,
        "report_count": int(msg.report_count or 0),
        "delivery_count": int(msg.delivery_count or 0),
        "max_deliveries": int(msg.max_deliveries or 1),
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
        "approved_at": msg.approved_at.isoformat() if msg.approved_at else None,
    }


def query_admin_messages(
    queue_type: str = "pending",
    search: str = "",
    limit: int = 50,
    page: int = 1,
) -> dict:
    """Query pending, ai_flagged, reported, or all messages safely without exposing visitor PII."""
    safe_limit = min(100, max(1, int(limit)))
    safe_page = max(1, int(page))
    offset = (safe_page - 1) * safe_limit

    query = db.session.query(Message)
    if queue_type == "pending":
        query = query.filter(Message.status == "pending")
    elif queue_type == "ai_flagged":
        query = query.filter(Message.ai_flagged.is_(True), Message.status.in_(("pending", "rejected")))
    elif queue_type == "reported":
        query = query.filter(Message.report_count > 0)
    elif queue_type in ("approved", "rejected", "delivered", "expired"):
        query = query.filter(Message.status == queue_type)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            (Message.message_text.ilike(term))
            | (Message.mood.ilike(term))
            | (Message.public_id.ilike(term))
        )

    total = query.count()
    rows = (
        query.order_by(Message.report_count.desc(), Message.ai_flagged.desc(), Message.created_at.desc())
        .offset(offset)
        .limit(safe_limit)
        .all()
    )
    return {
        "total": int(total),
        "page": safe_page,
        "limit": safe_limit,
        "items": [_serialize_admin_message(m) for m in rows],
    }


def delete_message_by_admin(public_id: str, admin_user: AdminUser | None, reason: str = "") -> None:
    msg = db.session.query(Message).filter_by(public_id=public_id).first()
    if not msg:
        raise ServiceError("MESSAGE_NOT_FOUND", "Message not found.", 404)

    record_admin_audit(
        admin_user,
        "delete_message",
        "message",
        msg.public_id,
        reason or "Deleted by administrator",
    )
    db.session.delete(msg)
    db.session.commit()


def get_moderation_history(limit: int = 50) -> list[dict]:
    rows = (
        db.session.query(ModerationLog, Message.public_id)
        .join(Message, ModerationLog.message_id == Message.id)
        .order_by(ModerationLog.reviewed_at.desc())
        .limit(min(100, limit))
        .all()
    )
    return [
        {
            "public_id": pub_id,
            "moderation_status": log.moderation_status,
            "reason": log.reason,
            "moderation_method": log.moderation_method,
            "reviewed_at": log.reviewed_at.isoformat() if log.reviewed_at else None,
        }
        for log, pub_id in rows
    ]


def get_audit_logs(limit: int = 50) -> list[dict]:
    rows = (
        db.session.query(AdminAuditLog)
        .order_by(AdminAuditLog.created_at.desc())
        .limit(min(100, limit))
        .all()
    )
    return [
        {
            "admin_username": row.admin_username,
            "action": row.action,
            "target_type": row.target_type,
            "target_public_id": row.target_public_id,
            "details": row.details,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def get_platform_analytics() -> dict:
    """Return real aggregated platform analytics without exposing any visitor identifiers."""
    expire_stale_messages()
    now = utcnow()

    submitted = db.session.query(func.count(Message.id)).scalar() or 0
    approved = db.session.query(func.count(Message.id)).filter(Message.approved_at.isnot(None)).scalar() or 0
    rejected = db.session.query(func.count(Message.id)).filter(Message.status == "rejected").scalar() or 0
    delivered = db.session.query(func.count(Message.id)).filter(Message.status == "delivered").scalar() or 0
    active = (
        db.session.query(func.count(Message.id))
        .filter(
            Message.status == "approved",
            Message.delivery_count < Message.max_deliveries,
            (Message.expires_at.is_(None)) | (Message.expires_at > now),
        )
        .scalar()
        or 0
    )
    reported = db.session.query(func.count(Message.id)).filter(Message.report_count > 0).scalar() or 0
    ai_flagged = db.session.query(func.count(Message.id)).filter(Message.ai_flagged.is_(True)).scalar() or 0

    mood_rows = db.session.query(Message.mood, func.count(Message.id)).group_by(Message.mood).all()
    mood_distribution = {(m if m else "Unlabeled"): int(c) for m, c in mood_rows}

    reaction_rows = db.session.query(Reaction.reaction_type, func.count(Reaction.id)).group_by(Reaction.reaction_type).all()
    reactions_summary = {r: int(c) for r, c in reaction_rows}

    bottle_discoveries = (
        db.session.query(func.count(BottleJourney.id))
        .filter(BottleJourney.status == "discovered")
        .scalar()
        or 0
    )
    chain_links = db.session.query(func.count(MessageChain.id)).scalar() or 0

    cutoff_14d = now - timedelta(days=14)
    recent_events = (
        db.session.query(ActivityEvent.created_at, ActivityEvent.event_type)
        .filter(ActivityEvent.created_at >= cutoff_14d)
        .all()
    )
    daily_activity: dict[str, int] = {}
    for dt, _etype in recent_events:
        if dt:
            day_key = dt.date().isoformat()
            daily_activity[day_key] = daily_activity.get(day_key, 0) + 1

    abuse_rows = (
        db.session.query(AbuseSignal.signal_type, func.count(AbuseSignal.id))
        .group_by(AbuseSignal.signal_type)
        .all()
    )
    abuse_by_type = {sig: int(c) for sig, c in abuse_rows}
    active_restrictions = (
        db.session.query(func.count(SessionRestriction.id))
        .filter(SessionRestriction.restricted_until.isnot(None), SessionRestriction.restricted_until > now)
        .scalar()
        or 0
    )
    pending_replies = db.session.query(func.count(MessageReply.id)).filter(MessageReply.status == "pending").scalar() or 0

    return {
        "counts": {
            "submitted": int(submitted),
            "approved": int(approved),
            "rejected": int(rejected),
            "delivered": int(delivered),
            "active": int(active),
            "reported": int(reported),
            "ai_flagged": int(ai_flagged),
            "pending_replies": int(pending_replies),
            "bottle_discoveries": int(bottle_discoveries),
            "chain_links": int(chain_links),
            "active_restrictions": int(active_restrictions),
        },
        "mood_distribution": mood_distribution,
        "reactions": reactions_summary,
        "daily_activity": dict(sorted(daily_activity.items())),
        "abuse_signals": abuse_by_type,
    }
