"""Message model storing anonymous user submissions and moderation state."""

from __future__ import annotations

import uuid
from models import db, utcnow

VALID_MESSAGE_STATUSES = (
    "pending",
    "approved",
    "rejected",
    "delivered",
    "expired",
)


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    public_id = db.Column(
        db.String(36),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: str(uuid.uuid4()),
    )
    message_text = db.Column(db.Text, nullable=False)
    mood = db.Column(db.String(40), nullable=True, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

    delivery_count = db.Column(db.Integer, nullable=False, default=0)
    max_deliveries = db.Column(db.Integer, nullable=False, default=1)
    report_count = db.Column(db.Integer, nullable=False, default=0)

    content_hash = db.Column(db.String(64), nullable=False, index=True)
    sender_session_hash = db.Column(db.String(64), nullable=False, index=True)
    reply_code_hash = db.Column(db.String(64), nullable=True, index=True)
    is_bottle = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    # Stage 4 AI Moderation, Mood Classification & Semantic Matching Fields
    ai_flagged = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false(), index=True)
    ai_risk_score = db.Column(db.Float, nullable=True)
    ai_reasons = db.Column(db.Text, nullable=True)
    ai_mood = db.Column(db.String(40), nullable=True, index=True)
    ai_mood_confidence = db.Column(db.Float, nullable=True)
    embedding_json = db.Column(db.Text, nullable=True)

    deliveries = db.relationship(
        "Delivery",
        backref="message",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    reactions = db.relationship(
        "Reaction",
        backref="message",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    moderation_logs = db.relationship(
        "ModerationLog",
        backref="message",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        db.Index("ix_messages_discoverable", "status", "delivery_count", "expires_at"),
    )

    def to_public_dict(self, reaction_counts: dict[str, int] | None = None) -> dict:
        """Serialize only safe public fields (never internal id or session hashes)."""
        return {
            "public_id": self.public_id,
            "message_text": self.message_text,
            "mood": self.mood,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "reactions": reaction_counts
            if reaction_counts is not None
            else {"heart": 0, "sunflower": 0, "hug": 0, "sparkle": 0, "smile": 0},
        }
