"""Anonymous reply model storing moderated replies and hashed retrieval codes."""

from __future__ import annotations

import uuid
from models import db, utcnow

VALID_REPLY_STATUSES = ("pending", "approved", "rejected", "expired", "deleted")


class MessageReply(db.Model):
    __tablename__ = "message_replies"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    public_id = db.Column(
        db.String(36),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: str(uuid.uuid4()),
    )
    parent_message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reply_text = db.Column(db.Text, nullable=False)
    retrieval_code_hash = db.Column(db.String(64), nullable=False, index=True)
    sender_session_hash = db.Column(db.String(64), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    retrieved_at = db.Column(db.DateTime(timezone=True), nullable=True)

    __table_args__ = (
        db.UniqueConstraint(
            "parent_message_id",
            "sender_session_hash",
            name="uq_reply_parent_sender",
        ),
    )

    def to_public_dict(self) -> dict:
        """Serialize only safe public fields (never retrieval_code_hash or session hashes)."""
        return {
            "reply_id": self.public_id,
            "reply_text": self.reply_text,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
        }
