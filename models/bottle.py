"""Bottle journey model tracking ocean bottle releases and discoveries."""

from __future__ import annotations

import uuid
from models import db, utcnow

VALID_BOTTLE_STATUSES = ("pending", "floating", "discovered", "expired", "rejected")


class BottleJourney(db.Model):
    __tablename__ = "bottle_journeys"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    released_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    discovered_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
