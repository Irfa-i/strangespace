"""Anonymous reply submission, hashed retrieval, and deletion routes."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from routes import handle_domain_error, rate_limited, require_admin_token
from services.message_service import ServiceError
from services.reply_service import delete_reply, retrieve_replies_by_code, submit_reply
from services.validation_service import ValidationError

reply_bp = Blueprint("replies", __name__, url_prefix="/api")


@reply_bp.post("/replies")
@rate_limited("reply_submit")
def create_reply():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    if str(data.get("website", "")).strip():
        return jsonify({"success": False, "code": "BOT_DETECTED", "message": "Submission rejected."}), 400

    try:
        reply = submit_reply(
            parent_public_id=data.get("parent_message_id"),
            raw_reply_text=data.get("reply_text"),
            sender_session_hash=g.anon_session_hash,
            session_salt=current_app.config["SESSION_SALT"],
            max_length=current_app.config["MAX_MESSAGE_LENGTH"],
            expiry_days=current_app.config["REPLY_EXPIRY_DAYS"],
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": "Your anonymous reply has been submitted for moderation review.",
                "data": {"reply_id": reply.public_id, "status": reply.status},
            }
        ),
        201,
    )


@reply_bp.post("/replies/retrieve")
@rate_limited("reply_retrieve")
def retrieve_replies():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    try:
        result = retrieve_replies_by_code(
            raw_code=data.get("retrieval_code"),
            session_salt=current_app.config["SESSION_SALT"],
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "parent_message": result["parent_message"],
                "replies": result["replies"],
            }
        ),
        200,
    )


@reply_bp.delete("/replies/<reply_id>")
@rate_limited("reply_delete")
def remove_reply(reply_id: str):
    data = request.get_json(silent=True) or {}
    raw_code = data.get("retrieval_code") or request.headers.get("X-Retrieval-Code")

    try:
        delete_reply(
            public_reply_id=reply_id,
            session_hash=g.anon_session_hash,
            raw_code=raw_code,
            session_salt=current_app.config["SESSION_SALT"],
            is_admin=require_admin_token(),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return jsonify({"success": True, "message": "Reply deleted."}), 200
