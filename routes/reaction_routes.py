"""Anonymous emoji reaction routes."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from routes import handle_domain_error, rate_limited
from services.message_service import ServiceError, add_reaction
from services.validation_service import ValidationError

reaction_bp = Blueprint("reactions", __name__, url_prefix="/api")


@reaction_bp.post("/reactions")
@rate_limited("react")
def create_reaction():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    try:
        counts = add_reaction(
            public_id=data.get("message_id"),
            reaction_type=data.get("reaction_type"),
            session_hash=g.anon_session_hash,
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return jsonify({"success": True, "reactions": counts}), 200
