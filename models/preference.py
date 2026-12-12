"""Anonymous user mood preference model."""

from __future__ import annotations

import uuid
from models import db, utcnow


class UserPreference(db.Model):
    __tablename__ = "user_preferences"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    anonymous_session_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    preferred_mood = db.Column(db.String(40), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
