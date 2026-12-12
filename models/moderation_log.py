"""Moderation log and anonymous report models."""

from __future__ import annotations

import uuid
from models import db, utcnow


class ModerationLog(db.Model):
    __tablename__ = "moderation_logs"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    moderation_status = db.Column(db.String(20), nullable=False, index=True)
    reason = db.Column(db.String(255), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    moderation_method = db.Column(db.String(40), nullable=False, default="manual")


class MessageReport(db.Model):
    __tablename__ = "message_reports"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    message_id = db.Column(
        db.String(36),
        db.ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reporter_session_hash = db.Column(db.String(64), nullable=False, index=True)
    reason = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint(
            "message_id",
            "reporter_session_hash",
            name="uq_report_message_session",
        ),
    )
