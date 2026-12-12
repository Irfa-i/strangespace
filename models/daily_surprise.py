"""Daily surprise model enforcing one daily surprise per session per server date."""

from __future__ import annotations

import uuid
from models import db, utcnow


class DailySurprise(db.Model):
    __tablename__ = "daily_surprises"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_session_hash = db.Column(db.String(64), nullable=False, index=True)
    surprise_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint(
            "recipient_session_hash",
            "surprise_date",
            name="uq_daily_surprise_session_date",
        ),
    )
