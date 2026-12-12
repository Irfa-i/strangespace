"""StrangerSpace Stage 2 Flask application factory and CLI commands."""

from __future__ import annotations

import logging
import os
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path
import click
from flask import Flask, g, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

from config import CONFIG_MAP
from models import BottleJourney, Message, MessageReply, ModerationLog, db, migrate, utcnow
from routes import apply_session_cookie_and_headers, init_request_session, register_routes
from services.admin_service import create_admin_user
from services.message_service import record_activity_event
from services.seed_service import seed_starter_data


def _configure_logging(app: Flask) -> None:
    if app.logger.handlers:
        return
    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}'
    )
    handler.setFormatter(formatter)
    root_logger = logging.getLogger("strangerspace")
    root_logger.setLevel(logging.INFO if not app.debug else logging.DEBUG)
    if not root_logger.handlers:
        root_logger.addHandler(handler)


def create_app(config_name: str | None = None, config_overrides: dict | None = None) -> Flask:
    """Create and configure the StrangerSpace Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        static_url_path="/static",
    )

    default_env = (
        "production"
        if any(os.getenv(v) for v in ("RENDER", "RAILWAY_ENVIRONMENT", "VERCEL", "DYNO"))
        else "development"
    )
    env_key = (config_name or os.getenv("FLASK_ENV") or default_env).lower()
    cfg_class = CONFIG_MAP.get(env_key, CONFIG_MAP["development"])
    app.config.from_object(cfg_class)
    if config_overrides:
        app.config.update(config_overrides)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    _configure_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)

    allowed_origins = app.config.get("CORS_ALLOWED_ORIGINS") or []
    if allowed_origins:
        from flask_cors import CORS

        CORS(app, resources={r"/api/*": {"origins": allowed_origins}}, supports_credentials=True)

    @app.before_request
    def _before_request():
        init_request_session()

    @app.after_request
    def _after_request(response):
        return apply_session_cookie_and_headers(response)

    @app.context_processor
    def _inject_template_globals():
        return {"csrf_token": getattr(g, "csrf_token", "")}

    @app.errorhandler(404)
    def _not_found(_err):
        return jsonify({"success": False, "code": "NOT_FOUND", "message": "Resource not found."}), 404

    @app.errorhandler(413)
    def _payload_too_large(_err):
        return jsonify({"success": False, "code": "PAYLOAD_TOO_LARGE", "message": "Request payload exceeds size limit."}), 413

    @app.errorhandler(500)
    def _internal_error(err):
        logging.getLogger("strangerspace").error("Unhandled server error: %s path=%s", type(err).__name__, request.path)
        return jsonify({"success": False, "code": "INTERNAL_ERROR", "message": "An unexpected error occurred."}), 500

    @app.get("/health")
    @app.get("/api/health")
    def _health():
        return jsonify({"status": "ok"}), 200

    register_routes(app)
    _register_cli(app)

    if env_key != "testing" and "db" not in sys.argv:
        with app.app_context():
            db.create_all()
            if app.config.get("AUTO_SEED_ON_EMPTY", False):
                seed_starter_data(app, force=False)

    return app


def _register_cli(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_cmd():
        """Create database tables if they do not exist."""
        db.create_all()
        click.echo("StrangerSpace database initialized.")

    @app.cli.command("approve-pending")
    def approve_pending_cmd():
        """Approve all pending messages, bottles, and replies in the local moderation queue."""
        now = utcnow()
        pending = db.session.query(Message).filter(Message.status == "pending").all()
        for msg in pending:
            msg.status = "approved"
            if msg.approved_at is None:
                msg.approved_at = now
            bottle = db.session.query(BottleJourney).filter_by(message_id=msg.id).first()
            if bottle and bottle.status == "pending":
                bottle.status = "floating"
            db.session.add(
                ModerationLog(
                    message_id=msg.id,
                    moderation_status="approved",
                    reason="Approved via CLI moderation command.",
                    reviewed_at=now,
                    moderation_method="cli",
                )
            )
            record_activity_event("message_approved", {"mood": msg.mood, "is_bottle": bool(msg.is_bottle)})

        pending_replies = db.session.query(MessageReply).filter(MessageReply.status == "pending").all()
        for rep in pending_replies:
            rep.status = "approved"
            if rep.approved_at is None:
                rep.approved_at = now
            db.session.add(
                ModerationLog(
                    message_id=rep.parent_message_id,
                    moderation_status="approved",
                    reason="Reply approved via CLI moderation command.",
                    reviewed_at=now,
                    moderation_method="cli_reply",
                )
            )

        db.session.commit()
        click.echo(f"Approved {len(pending)} pending message(s) and {len(pending_replies)} pending reply(ies).")

    @app.cli.command("seed-demo")
    def seed_demo_cmd():
        """Seed curated approved messages, ocean bottles, and kindness chains."""
        created = seed_starter_data(app, force=True)
        click.echo(f"Seeded {created} curated starter message(s).")

    @app.cli.command("cleanup-retention")
    def cleanup_retention_cmd():
        """Purge expired/rejected/deleted records older than RETENTION_DAYS."""
        cutoff = utcnow() - timedelta(days=app.config["RETENTION_DAYS"])
        deleted_replies = (
            db.session.query(MessageReply)
            .filter(
                MessageReply.status.in_(("expired", "rejected", "deleted")),
                MessageReply.created_at < cutoff,
            )
            .delete(synchronize_session=False)
        )
        deleted = (
            db.session.query(Message)
            .filter(
                Message.status.in_(("expired", "rejected", "delivered")),
                Message.created_at < cutoff,
            )
            .delete(synchronize_session=False)
        )
        db.session.commit()
        click.echo(f"Removed {deleted} message(s) and {deleted_replies} reply(ies) past retention window.")

    @app.cli.command("create-admin")
    @click.option("--username", required=True, help="Admin username (min 3 chars)")
    @click.option("--password", required=True, help="Admin password (min 8 chars)")
    @click.option("--role", default="superadmin", show_default=True, help="Role: moderator | admin | superadmin")
    def create_admin_cmd(username: str, password: str, role: str):
        """Create a password-hashed admin or moderator account."""
        user = create_admin_user(username, password, role)
        click.echo(f"Created {user.role} account '{user.username}'.")

    @app.cli.command("backup-db")
    @click.option("--output", default="", help="Output backup SQLite path")
    def backup_db_cmd(output: str):
        """Create an atomic online SQLite database backup."""
        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        if not uri.startswith("sqlite:///"):
            raise click.ClickException("Use pg_dump for PostgreSQL database backups.")
        src_path = Path(uri.replace("sqlite:///", "", 1))
        if not src_path.exists():
            raise click.ClickException(f"Database file not found: {src_path}")
        dest = Path(output) if output else src_path.parent / f"backup_{utcnow().strftime('%Y%m%d_%H%M%S')}.db"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(src_path) as src_conn, sqlite3.connect(dest) as dst_conn:
            src_conn.backup(dst_conn)
        click.echo(f"Backup created at {dest}")

    @app.cli.command("restore-db")
    @click.option("--input", "input_path", required=True, help="SQLite backup file to restore from")
    def restore_db_cmd(input_path: str):
        """Restore the local SQLite database from a backup file."""
        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        if not uri.startswith("sqlite:///"):
            raise click.ClickException("Use psql/pg_restore for PostgreSQL restores.")
        src = Path(input_path)
        if not src.exists():
            raise click.ClickException(f"Backup file not found: {src}")
        dest = Path(uri.replace("sqlite:///", "", 1))
        db.session.remove()
        db.engine.dispose()
        with sqlite3.connect(src) as src_conn, sqlite3.connect(dest) as dst_conn:
            src_conn.backup(dst_conn)
        click.echo(f"Restored database from {src}")


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
