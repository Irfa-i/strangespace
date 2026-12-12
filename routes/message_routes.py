"""Message submission, public statistics, reporting, and moderation routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from routes import handle_domain_error, rate_limited, require_admin_token
from services.message_service import (
    ServiceError,
    get_public_stats,
    list_pending_messages,
    report_message,
    review_message,
    submit_message,
)
from services.reply_service import list_pending_replies, review_reply
from services.validation_service import ValidationError

message_bp = Blueprint("messages", __name__, url_prefix="/api")


@message_bp.post("/messages")
@rate_limited("submit")
def create_message():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    if str(data.get("website", "")).strip():
        return jsonify({"success": False, "code": "BOT_DETECTED", "message": "Submission rejected."}), 400

    try:
        msg, reply_code = submit_message(
            raw_text=data.get("message_text"),
            raw_mood=data.get("mood"),
            sender_session_hash=g.anon_session_hash,
            max_length=current_app.config["MAX_MESSAGE_LENGTH"],
            default_max_deliveries=current_app.config["DEFAULT_MAX_DELIVERIES"],
            expiry_days=current_app.config["MESSAGE_EXPIRY_DAYS"],
            session_salt=current_app.config["SESSION_SALT"],
            user_agent=request.headers.get("User-Agent", ""),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": "Your message has been submitted for review.",
                "data": {
                    "public_id": msg.public_id,
                    "status": msg.status,
                    "mood": msg.mood,
                    "reply_retrieval_code": reply_code,
                },
            }
        ),
        201,
    )


@message_bp.get("/messages/stats")
def stats():
    return jsonify({"success": True, "stats": get_public_stats()}), 200


@message_bp.post("/messages/report")
@rate_limited("report")
def report():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    try:
        report_message(
            public_id=data.get("message_id"),
            raw_reason=data.get("reason"),
            reporter_session_hash=g.anon_session_hash,
            quarantine_threshold=current_app.config["REPORT_QUARANTINE_THRESHOLD"],
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": "Thank you. This message has been flagged for review.",
            }
        ),
        200,
    )


@message_bp.get("/moderation/pending")
def moderation_queue():
    if not require_admin_token():
        return jsonify({"success": False, "code": "UNAUTHORIZED", "message": "Moderator authorization required."}), 401
    items = list_pending_messages()
    return jsonify({"success": True, "pending": items}), 200


@message_bp.post("/moderation/<public_id>/review")
def moderation_review(public_id: str):
    if not require_admin_token():
        return jsonify({"success": False, "code": "UNAUTHORIZED", "message": "Moderator authorization required."}), 401

    data = request.get_json(silent=True) or {}
    try:
        msg = review_message(
            public_id=public_id,
            decision=str(data.get("decision", "")),
            reason=str(data.get("reason", "")),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": f"Message marked as {msg.status}.",
                "data": {"public_id": msg.public_id, "status": msg.status},
            }
        ),
        200,
    )


@message_bp.get("/moderation/replies/pending")
def moderation_replies_queue():
    if not require_admin_token():
        return jsonify({"success": False, "code": "UNAUTHORIZED", "message": "Moderator authorization required."}), 401
    return jsonify({"success": True, "pending": list_pending_replies()}), 200


@message_bp.post("/moderation/replies/<reply_id>/review")
def moderation_reply_review(reply_id: str):
    if not require_admin_token():
        return jsonify({"success": False, "code": "UNAUTHORIZED", "message": "Moderator authorization required."}), 401

    data = request.get_json(silent=True) or {}
    try:
        reply = review_reply(
            public_reply_id=reply_id,
            decision=str(data.get("decision", "")),
            reason=str(data.get("reason", "")),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": f"Reply marked as {reply.status}.",
                "data": {"reply_id": reply.public_id, "status": reply.status},
            }
        ),
        200,
    )
