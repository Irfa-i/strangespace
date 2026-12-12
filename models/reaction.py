"""Reaction model storing anonymous emoji reactions without duplicate votes."""

from __future__ import annotations

import uuid
from models import db, utcnow

SUPPORTED_REACTIONS = ("heart", "sunflower", "hug", "sparkle", "smile")


class Reaction(db.Model):
    __tablename__ = "reactions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reaction_type = db.Column(db.String(20), nullable=False)
    anonymous_session_hash = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint(
            "message_id",
            "reaction_type",
            "anonymous_session_hash",
            name="uq_reaction_session_type",
        ),
    )
