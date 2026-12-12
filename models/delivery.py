"""Delivery model tracking anonymous one-recipient message claims."""

from __future__ import annotations

import uuid
from models import db, utcnow


class Delivery(db.Model):
    __tablename__ = "deliveries"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_session_id_hash = db.Column(db.String(64), nullable=False, index=True)
    delivered_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    claimed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    delivery_status = db.Column(db.String(20), nullable=False, default="delivered")

    __table_args__ = (
        db.UniqueConstraint(
            "message_id",
            "recipient_session_id_hash",
            name="uq_delivery_message_recipient",
        ),
    )
