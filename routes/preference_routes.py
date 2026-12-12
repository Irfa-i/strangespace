"""Anonymous session mood preferences routes."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from routes import handle_domain_error, rate_limited
from services.message_service import ServiceError
from services.preference_service import get_preferences, update_preferences
from services.validation_service import ValidationError

preference_bp = Blueprint("preferences", __name__, url_prefix="/api")


@preference_bp.get("/preferences")
def read_preferences():
    return jsonify({"success": True, "preferences": get_preferences(g.anon_session_hash)}), 200


@preference_bp.put("/preferences")
@rate_limited("react")
def write_preferences():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON request body required."}), 400

    try:
        prefs = update_preferences(g.anon_session_hash, data.get("preferred_mood"))
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return jsonify({"success": True, "preferences": prefs}), 200
