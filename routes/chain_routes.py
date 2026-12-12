"""Kindness Chain routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from routes import handle_domain_error, rate_limited
from services.chain_service import create_chain_message, get_chain_for_message
from services.message_service import ServiceError
from services.validation_service import ValidationError

chain_bp = Blueprint("chains", __name__, url_prefix="/api/chains")


@chain_bp.post("/create")
@rate_limited("submit")
def create():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    if str(data.get("website", "")).strip():
        return jsonify({"success": False, "code": "BOT_DETECTED", "message": "Submission rejected."}), 400

    try:
        child, reply_code = create_chain_message(
            parent_public_id=data.get("parent_message_id"),
            raw_text=data.get("message_text"),
            raw_mood=data.get("mood"),
            sender_session_hash=g.anon_session_hash,
            session_salt=current_app.config["SESSION_SALT"],
            max_length=current_app.config["MAX_MESSAGE_LENGTH"],
            default_max_deliveries=current_app.config["DEFAULT_MAX_DELIVERIES"],
            expiry_days=current_app.config["MESSAGE_EXPIRY_DAYS"],
            max_depth=current_app.config["MAX_CHAIN_DEPTH"],
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": "Your kindness chain message has been submitted for review.",
                "data": {
                    "public_id": child.public_id,
                    "status": child.status,
                    "mood": child.mood,
                    "reply_retrieval_code": reply_code,
                },
            }
        ),
        201,
    )


@chain_bp.get("/<public_id>")
def get_chain(public_id: str):
    try:
        chain_data = get_chain_for_message(public_id)
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return jsonify({"success": True, "data": chain_data}), 200
