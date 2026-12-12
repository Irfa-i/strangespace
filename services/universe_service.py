"""Stranger Universe aggregate statistics and paginated anonymized star nodes."""

from __future__ import annotations

from sqlalchemy import func

from models import ActivityEvent, BottleJourney, Message, MessageChain, db, utcnow
from services.message_service import expire_stale_messages


def get_universe_stats() -> dict:
    """Return aggregate non-identifying universe stats without geographic claims."""
    expire_stale_messages()
    now = utcnow()

    active_filter = (
        (Message.status == "approved")
        & (Message.delivery_count < Message.max_deliveries)
        & ((Message.expires_at.is_(None)) | (Message.expires_at > now))
    )

    total_stars = db.session.query(func.count(Message.id)).filter(active_filter).scalar() or 0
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
    total_chains = db.session.query(func.count(MessageChain.id)).scalar() or 0
    total_bottles_floating = (
        db.session.query(func.count(BottleJourney.id))
        .filter(BottleJourney.status == "floating")
        .scalar()
        or 0
    )

    mood_rows = (
        db.session.query(Message.mood, func.count(Message.id))
        .filter(active_filter)
        .group_by(Message.mood)
        .all()
    )
    mood_distribution = {
        (mood if mood else "Unlabeled"): int(count)
        for mood, count in mood_rows
    }

    return {
        "total_stars": int(total_stars),
        "total_approved": int(total_approved),
        "total_delivered": int(total_delivered),
        "total_chains": int(total_chains),
        "total_bottles_floating": int(total_bottles_floating),
        "mood_distribution": mood_distribution,
    }


def get_universe_activity(page: int = 1, limit: int = 24) -> dict:
    """Return paginated anonymized star nodes and recent anonymized activity events."""
    expire_stale_messages()
    now = utcnow()

    safe_page = max(1, int(page))
    safe_limit = min(40, max(1, int(limit)))
    offset = (safe_page - 1) * safe_limit

    base_query = db.session.query(Message).filter(
        Message.status == "approved",
        Message.delivery_count < Message.max_deliveries,
        (Message.expires_at.is_(None)) | (Message.expires_at > now),
    )

    total_count = base_query.count()
    rows = (
        base_query.order_by(Message.approved_at.desc(), Message.created_at.desc())
        .offset(offset)
        .limit(safe_limit)
        .all()
    )

    chain_child_ids = {
        row[0]
        for row in db.session.query(MessageChain.child_message_id)
        .filter(MessageChain.child_message_id.in_([m.id for m in rows]))
        .all()
    } if rows else set()

    stars = [
        {
            "public_id": msg.public_id,
            "mood": msg.mood,
            "node_type": "bottle" if msg.is_bottle else ("chain" if msg.id in chain_child_ids else "star"),
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }
        for msg in rows
    ]

    recent_events = (
        db.session.query(ActivityEvent)
        .order_by(ActivityEvent.created_at.desc())
        .limit(12)
        .all()
    )

    return {
        "page": safe_page,
        "limit": safe_limit,
        "total_stars": int(total_count),
        "has_more": (offset + len(stars)) < total_count,
        "stars": stars,
        "events": [ev.to_public_dict() for ev in recent_events],
    }
