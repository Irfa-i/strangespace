"""Stranger Universe aggregate statistics and paginated activity routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from services.universe_service import get_universe_activity, get_universe_stats

universe_bp = Blueprint("universe", __name__, url_prefix="/api/universe")


@universe_bp.get("/stats")
def stats():
    return jsonify({"success": True, "stats": get_universe_stats()}), 200


@universe_bp.get("/activity")
def activity():
    try:
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit", 24))
    except ValueError:
        return jsonify({"success": False, "code": "INVALID_PAGINATION", "message": "Invalid pagination parameters."}), 400

    return jsonify({"success": True, **get_universe_activity(page=page, limit=limit)}), 200
