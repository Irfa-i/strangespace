"""Application configuration for StrangerSpace Stage 2."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str | None) -> str:
    if not raw_url:
        try:
            INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
            probe = INSTANCE_DIR / ".write_probe"
            probe.touch()
            probe.unlink(missing_ok=True)
            db_path = (INSTANCE_DIR / "strangerspace.db").as_posix()
        except OSError:
            # Read-only filesystem fallback (e.g., serverless platforms)
            db_path = (Path(tempfile.gettempdir()) / "strangerspace.db").as_posix()
        return f"sqlite:///{db_path}"
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config:
    """Base configuration shared across environments."""

    ENV_NAME = os.getenv("FLASK_ENV", "development").lower()
    IS_PRODUCTION = ENV_NAME == "production"

    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-only-strangerspace-secret-change-in-prod"
    SESSION_SALT = os.getenv("SESSION_SALT") or "dev-only-strangerspace-salt-change-in-prod"
    ADMIN_MODERATION_TOKEN = os.getenv("ADMIN_MODERATION_TOKEN") or "dev-only-moderation-token"

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(
        os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or os.getenv("POSTGRES_PRISMA_URL")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    if SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
        SQLALCHEMY_ENGINE_OPTIONS = {
            "connect_args": {"timeout": 15, "check_same_thread": False}
        }
    else:
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Cookie & Session Security
    ANONYMOUS_COOKIE_NAME = "ss_anon_session"
    ADMIN_COOKIE_NAME = "ss_admin_session"
    ANONYMOUS_SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days
    ADMIN_SESSION_MAX_AGE = 60 * 60 * 8            # 8 hours
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    _raw_secure = os.getenv("SESSION_COOKIE_SECURE", "").strip().lower()
    SESSION_COOKIE_SECURE = True if _raw_secure == "true" else (False if _raw_secure == "false" else None)

    # Request size & CSRF & CORS
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(64 * 1024)))
    CSRF_ENFORCE_ORIGIN = True
    CSRF_REQUIRED_ON_BROWSER = True
    CORS_ALLOWED_ORIGINS = _parse_origins(os.getenv("CORS_ALLOWED_ORIGINS"))

    # AI Services Configuration
    AI_MODERATION_PROVIDER = os.getenv("AI_MODERATION_PROVIDER", "local").lower()
    AI_API_KEY = os.getenv("AI_API_KEY", "")
    AI_MODEL = os.getenv("AI_MODEL", "omni-moderation-latest")
    AI_REQUEST_TIMEOUT = float(os.getenv("AI_REQUEST_TIMEOUT", "4.0"))
    MOOD_CONFIDENCE_THRESHOLD = float(os.getenv("MOOD_CONFIDENCE_THRESHOLD", "0.35"))
    EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local_semantic").lower()
    BACKGROUND_AI_ASYNC = os.getenv("BACKGROUND_AI_ASYNC", "true").lower() == "true"

    # Domain Rules & Retention
    AUTO_SEED_ON_EMPTY = os.getenv("AUTO_SEED_ON_EMPTY", "true").lower() == "true"
    MAX_MESSAGE_LENGTH = 500
    DEFAULT_MAX_DELIVERIES = 1
    MESSAGE_EXPIRY_DAYS = int(os.getenv("MESSAGE_EXPIRY_DAYS", "30"))
    REPLY_EXPIRY_DAYS = int(os.getenv("REPLY_EXPIRY_DAYS", "14"))
    MAX_CHAIN_DEPTH = int(os.getenv("MAX_CHAIN_DEPTH", "10"))
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "UTC")
    DAILY_SURPRISE_REVEAL_HOUR = int(os.getenv("DAILY_SURPRISE_REVEAL_HOUR", "0"))
    REPORT_QUARANTINE_THRESHOLD = 3
    RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "90"))

    # Rate Limits (count, window_seconds)
    RATE_LIMITS = {
        "submit": (8, 600),          # 8 submissions per 10 minutes
        "discover": (30, 60),        # 30 discoveries per minute
        "react": (60, 60),           # 60 reactions per minute
        "report": (10, 600),         # 10 reports per 10 minutes
        "reply_submit": (6, 600),    # 6 replies per 10 minutes
        "reply_retrieve": (12, 600), # 12 retrieval attempts per 10 minutes
        "reply_delete": (10, 600),   # 10 reply deletions per 10 minutes
        "admin_login": (5, 300),     # 5 admin login attempts per 5 minutes
    }


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"check_same_thread": False}
    }
    SESSION_COOKIE_SECURE = False
    CSRF_REQUIRED_ON_BROWSER = False
    BACKGROUND_AI_ASYNC = False
    AUTO_SEED_ON_EMPTY = False
    SECRET_KEY = "test-secret-key"
    SESSION_SALT = "test-session-salt"
    ADMIN_MODERATION_TOKEN = "test-admin-token"


class ProductionConfig(Config):
    IS_PRODUCTION = True
    DEBUG = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
