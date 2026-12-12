"""Background task runner for non-blocking AI embedding/classification jobs."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger("strangerspace.background")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ss-ai")


def enqueue_embedding_job(app, message_id: str) -> None:
    """Compute and cache a message's semantic embedding asynchronously (or sync in tests)."""
    def _run():
        with app.app_context():
            try:
                from models import Message, db
                from services.message_matching_service import ensure_message_embedding

                msg = db.session.get(Message, message_id)
                if msg and not msg.embedding_json:
                    ensure_message_embedding(msg)
                    db.session.commit()
            except Exception as exc:  # pragma: no cover - defensive background guard
                logger.warning("Background embedding job failed: %s", type(exc).__name__)
            finally:
                from models import db
                db.session.remove()

    if app.config.get("TESTING") or not app.config.get("BACKGROUND_AI_ASYNC", True):
        _run()
    else:
        _executor.submit(_run)
