"""Anonymous session mood preferences service."""

from __future__ import annotations

from models import UserPreference, db, utcnow
from services.validation_service import validate_mood


def get_preferences(session_hash: str) -> dict:
    """Fetch stored mood preference for the current anonymous session."""
    pref = db.session.query(UserPreference).filter_by(anonymous_session_hash=session_hash).first()
    return {
        "preferred_mood": pref.preferred_mood if pref else None,
        "updated_at": pref.updated_at.isoformat() if pref and pref.updated_at else None,
    }


def update_preferences(session_hash: str, raw_mood: object) -> dict:
    """Set or clear the preferred mood for the current anonymous session."""
    mood = validate_mood(raw_mood)
    now = utcnow()

    pref = db.session.query(UserPreference).filter_by(anonymous_session_hash=session_hash).first()
    if pref is None:
        pref = UserPreference(
            anonymous_session_hash=session_hash,
            preferred_mood=mood,
            created_at=now,
            updated_at=now,
        )
        db.session.add(pref)
    else:
        pref.preferred_mood = mood
        pref.updated_at = now

    db.session.commit()
    return {
        "preferred_mood": pref.preferred_mood,
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None,
    }
