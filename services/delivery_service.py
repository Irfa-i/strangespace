"""Atomic, concurrency-safe anonymous message discovery (random, mood, bottle, daily)."""

from __future__ import annotations

import secrets
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import case
from sqlalchemy.exc import IntegrityError, OperationalError

from models import BottleJourney, DailySurprise, Delivery, Message, db, utcnow
from services.message_service import (
    ServiceError,
    expire_stale_messages,
    get_reaction_counts_map,
    record_activity_event,
)
from services.validation_service import validate_mood

# Serializes atomic claim attempts across threads sharing an in-process SQLite connection
_claim_lock = threading.Lock()


def _claim_message_locked(
    recipient_session_hash: str,
    mood: str | None = None,
    bottle_only: bool = False,
) -> Message | None:
    """Select and claim one eligible approved message while holding _claim_lock."""
    expire_stale_messages()
    now = utcnow()

    for _attempt in range(8):
        already_delivered_subq = db.session.query(Delivery.message_id).filter(
            Delivery.recipient_session_id_hash == recipient_session_hash
        )

        query = db.session.query(Message.id).filter(
            Message.status == "approved",
            Message.delivery_count < Message.max_deliveries,
            (Message.expires_at.is_(None)) | (Message.expires_at > now),
            Message.sender_session_hash != recipient_session_hash,
            ~Message.id.in_(already_delivered_subq),
        )

        if mood is not None:
            query = query.filter(Message.mood == mood)

        if bottle_only:
            query = query.join(BottleJourney, BottleJourney.message_id == Message.id).filter(
                BottleJourney.status == "floating"
            )

        eligible_ids = [row[0] for row in query.all()]
        if not eligible_ids:
            return None

        chosen_id = secrets.choice(eligible_ids)

        try:
            updated_rows = (
                db.session.query(Message)
                .filter(
                    Message.id == chosen_id,
                    Message.status == "approved",
                    Message.delivery_count < Message.max_deliveries,
                    (Message.expires_at.is_(None)) | (Message.expires_at > now),
                )
                .update(
                    {
                        Message.delivery_count: Message.delivery_count + 1,
                        Message.status: case(
                            (Message.delivery_count + 1 >= Message.max_deliveries, "delivered"),
                            else_=Message.status,
                        ),
                    },
                    synchronize_session=False,
                )
            )

            if updated_rows != 1:
                db.session.rollback()
                continue

            claimed_at = utcnow()
            delivery = Delivery(
                message_id=chosen_id,
                recipient_session_id_hash=recipient_session_hash,
                delivered_at=claimed_at,
                claimed_at=claimed_at,
                delivery_status="delivered",
            )
            db.session.add(delivery)

            if bottle_only:
                bottle = db.session.query(BottleJourney).filter_by(message_id=chosen_id).first()
                if bottle:
                    bottle.status = "discovered"
                    bottle.discovered_at = claimed_at

            msg = db.session.get(Message, chosen_id)
            if msg:
                record_activity_event(
                    "bottle_discovered" if bottle_only else "message_discovered",
                    {"mood": msg.mood, "public_id": msg.public_id},
                )
            return msg

        except (IntegrityError, OperationalError):
            db.session.rollback()
            continue

    return None


def _serialize_claimed(msg: Message | None) -> dict | None:
    if not msg:
        return None
    reactions = get_reaction_counts_map([msg.id]).get(msg.id)
    payload = msg.to_public_dict(reactions)
    payload["is_bottle"] = bool(msg.is_bottle)
    return payload


def discover_random_message(recipient_session_hash: str) -> dict | None:
    """Atomically claim one eligible approved message from the universe."""
    with _claim_lock:
        msg = _claim_message_locked(recipient_session_hash)
        if not msg:
            return None
        db.session.commit()
        return _serialize_claimed(msg)


def discover_message_by_mood(recipient_session_hash: str, raw_mood: str) -> dict | None:
    """Validate mood and atomically claim one matching approved message."""
    mood = validate_mood(raw_mood)
    if not mood:
        raise ServiceError("INVALID_MOOD", "A valid mood category is required.", 400)

    with _claim_lock:
        msg = _claim_message_locked(recipient_session_hash, mood=mood)
        if not msg:
            return None
        db.session.commit()
        return _serialize_claimed(msg)


def discover_bottle_message(recipient_session_hash: str) -> dict | None:
    """Atomically claim one floating approved ocean bottle message."""
    with _claim_lock:
        msg = _claim_message_locked(recipient_session_hash, bottle_only=True)
        if not msg:
            return None
        db.session.commit()
        return _serialize_claimed(msg)


def discover_daily_surprise(
    recipient_session_hash: str,
    tz_name: str = "UTC",
    reveal_hour: int = 0,
    now_override: datetime | None = None,
) -> dict | None:
    """Claim one daily surprise message per anonymous session per server calendar date."""
    try:
        tz = ZoneInfo(tz_name)
        tz_label = tz.key
    except (ZoneInfoNotFoundError, Exception):
        tz = timezone.utc
        tz_label = "UTC"

    local_now = (now_override or utcnow()).astimezone(tz)
    if local_now.hour < reveal_hour:
        raise ServiceError(
            "DAILY_NOT_YET_REVEALED",
            f"Today's Daily Surprise opens at {reveal_hour:02d}:00 ({tz_label}).",
            403,
        )

    today = local_now.date()

    with _claim_lock:
        existing_claim = (
            db.session.query(DailySurprise)
            .filter_by(recipient_session_hash=recipient_session_hash, surprise_date=today)
            .first()
        )
        if existing_claim:
            raise ServiceError(
                "DAILY_ALREADY_CLAIMED",
                "You have already opened today's Daily Surprise. Come back tomorrow!",
                409,
            )

        msg = _claim_message_locked(recipient_session_hash)
        if not msg:
            return None

        surprise = DailySurprise(
            message_id=msg.id,
            recipient_session_hash=recipient_session_hash,
            surprise_date=today,
            created_at=utcnow(),
        )
        db.session.add(surprise)
        record_activity_event("daily_surprise_claimed", {"mood": msg.mood})

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise ServiceError(
                "DAILY_ALREADY_CLAIMED",
                "You have already opened today's Daily Surprise. Come back tomorrow!",
                409,
            )

        payload = _serialize_claimed(msg)
        if payload is not None:
            payload["surprise_date"] = today.isoformat()
        return payload
