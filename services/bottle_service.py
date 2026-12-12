"""Message in a Bottle 2.0 release and ocean statistics service."""

from __future__ import annotations

from sqlalchemy import func

from models import BottleJourney, Message, db
from services.message_service import expire_stale_messages, submit_message


def release_bottle(
    raw_text: object,
    raw_mood: object,
    sender_session_hash: str,
    session_salt: str,
    max_length: int = 500,
    default_max_deliveries: int = 1,
    expiry_days: int = 30,
) -> tuple[Message, str]:
    """Create a pending bottle message and its BottleJourney tracking record."""
    msg, reply_code = submit_message(
        raw_text=raw_text,
        raw_mood=raw_mood,
        sender_session_hash=sender_session_hash,
        max_length=max_length,
        default_max_deliveries=default_max_deliveries,
        expiry_days=expiry_days,
        session_salt=session_salt,
        is_bottle=True,
        auto_commit=False,
    )

    journey = BottleJourney(
        message_id=msg.id,
        released_at=msg.created_at,
        status="pending",
    )
    db.session.add(journey)
    db.session.commit()
    return msg, reply_code


def get_bottle_stats() -> dict[str, int]:
    """Return honest aggregate ocean bottle counts from the database."""
    expire_stale_messages()

    total_released = db.session.query(func.count(BottleJourney.id)).scalar() or 0
    total_floating = (
        db.session.query(func.count(BottleJourney.id))
        .filter(BottleJourney.status == "floating")
        .scalar()
        or 0
    )
    total_discovered = (
        db.session.query(func.count(BottleJourney.id))
        .filter(BottleJourney.status == "discovered")
        .scalar()
        or 0
    )
    total_expired = (
        db.session.query(func.count(BottleJourney.id))
        .filter(BottleJourney.status == "expired")
        .scalar()
        or 0
    )

    return {
        "total_released": int(total_released),
        "total_floating": int(total_floating),
        "total_discovered": int(total_discovered),
        "total_expired": int(total_expired),
    }
