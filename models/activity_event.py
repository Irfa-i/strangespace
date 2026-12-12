"""Anonymised activity event model for Stranger Universe aggregate stream."""

from __future__ import annotations

import json
import uuid
from models import db, utcnow


class ActivityEvent(db.Model):
    __tablename__ = "activity_events"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_type = db.Column(db.String(50), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    anonymised_event_data = db.Column(db.Text, nullable=True)

    def to_public_dict(self) -> dict:
        parsed = {}
        if self.anonymised_event_data:
            try:
                parsed = json.loads(self.anonymised_event_data)
            except ValueError:
                parsed = {}
        return {
            "event_type": self.event_type,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "data": parsed,
        }
