"""Kindness chain model linking inspired anonymous messages."""

from __future__ import annotations

import uuid
from models import db, utcnow


class MessageChain(db.Model):
    __tablename__ = "message_chains"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    parent_message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    child_message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.CheckConstraint("parent_message_id != child_message_id", name="ck_chain_no_self_link"),
    )
