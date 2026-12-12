"""Admin authentication, RBAC audit logs, and progressive abuse protection models."""

from __future__ import annotations

import uuid
from werkzeug.security import check_password_hash, generate_password_hash
from models import db, utcnow

VALID_ADMIN_ROLES = ("moderator", "admin", "superadmin")


class AdminUser(db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="moderator")
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def to_safe_dict(self) -> dict:
        return {
            "username": self.username,
            "role": self.role,
            "is_active": bool(self.is_active),
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }


class AdminAuditLog(db.Model):
    __tablename__ = "admin_audit_logs"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    admin_user_id = db.Column(
        db.String(36),
        db.ForeignKey("admin_users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admin_username = db.Column(db.String(64), nullable=True)
    action = db.Column(db.String(64), nullable=False, index=True)
    target_type = db.Column(db.String(40), nullable=False)
    target_public_id = db.Column(db.String(64), nullable=True, index=True)
    details = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AbuseSignal(db.Model):
    __tablename__ = "abuse_signals"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_hash = db.Column(db.String(64), nullable=False, index=True)
    signal_type = db.Column(db.String(40), nullable=False, index=True)
    severity = db.Column(db.Integer, nullable=False, default=1)
    details = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class SessionRestriction(db.Model):
    __tablename__ = "session_restrictions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    strike_count = db.Column(db.Integer, nullable=False, default=0)
    restricted_until = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    reason = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
