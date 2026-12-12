"""Database initialization and model exports for StrangerSpace."""

from __future__ import annotations

from datetime import datetime, timezone
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()


def utcnow() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(timezone.utc)


from models.message import Message, VALID_MESSAGE_STATUSES  # noqa: E402
from models.delivery import Delivery  # noqa: E402
from models.reaction import Reaction, SUPPORTED_REACTIONS  # noqa: E402
from models.moderation_log import ModerationLog, MessageReport  # noqa: E402
from models.reply import MessageReply, VALID_REPLY_STATUSES  # noqa: E402
from models.chain import MessageChain  # noqa: E402
from models.bottle import BottleJourney, VALID_BOTTLE_STATUSES  # noqa: E402
from models.daily_surprise import DailySurprise  # noqa: E402
from models.preference import UserPreference  # noqa: E402
from models.activity_event import ActivityEvent  # noqa: E402
from models.admin_user import (  # noqa: E402
    AbuseSignal,
    AdminAuditLog,
    AdminUser,
    SessionRestriction,
    VALID_ADMIN_ROLES,
)

__all__ = [
    "db",
    "migrate",
    "utcnow",
    "Message",
    "VALID_MESSAGE_STATUSES",
    "Delivery",
    "Reaction",
    "SUPPORTED_REACTIONS",
    "ModerationLog",
    "MessageReport",
    "MessageReply",
    "VALID_REPLY_STATUSES",
    "MessageChain",
    "BottleJourney",
    "VALID_BOTTLE_STATUSES",
    "DailySurprise",
    "UserPreference",
    "ActivityEvent",
    "AdminUser",
    "AdminAuditLog",
    "AbuseSignal",
    "SessionRestriction",
    "VALID_ADMIN_ROLES",
]
