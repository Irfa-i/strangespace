"""Message in a Bottle 2.0 routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from routes import handle_domain_error, rate_limited
from services.bottle_service import get_bottle_stats, release_bottle
from services.delivery_service import discover_bottle_message
from services.message_service import ServiceError
from services.validation_service import ValidationError

bottle_bp = Blueprint("bottles", __name__, url_prefix="/api/bottles")


@bottle_bp.post("/release")
@rate_limited("submit")
def release():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    if str(data.get("website", "")).strip():
        return jsonify({"success": False, "code": "BOT_DETECTED", "message": "Submission rejected."}), 400

    try:
        msg, reply_code = release_bottle(
            raw_text=data.get("message_text"),
            raw_mood=data.get("mood"),
            sender_session_hash=g.anon_session_hash,
            session_salt=current_app.config["SESSION_SALT"],
            max_length=current_app.config["MAX_MESSAGE_LENGTH"],
            default_max_deliveries=current_app.config["DEFAULT_MAX_DELIVERIES"],
            expiry_days=current_app.config["MESSAGE_EXPIRY_DAYS"],
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": "Your message bottle has been submitted for review before setting sail.",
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


@bottle_bp.post("/discover")
@rate_limited("discover")
def discover():
    discovered = discover_bottle_message(g.anon_session_hash)
    if discovered is None:
        return (
            jsonify(
                {
                    "success": False,
                    "code": "NO_MESSAGE_AVAILABLE",
                    "message": "The digital ocean is calm right now. Release a bottle or return soon.",
                }
            ),
            404,
        )
    return jsonify({"success": True, "data": discovered}), 200


@bottle_bp.get("/stats")
def stats():
    return jsonify({"success": True, "stats": get_bottle_stats()}), 200
