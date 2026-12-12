"""Random, mood-based, and daily surprise discovery routes + delivery history."""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from routes import handle_domain_error, rate_limited
from services.delivery_service import (
    discover_daily_surprise,
    discover_message_by_mood,
    discover_random_message,
)
from services.message_matching_service import discover_semantic_match
from services.message_service import ServiceError, get_my_deliveries
from services.preference_service import get_preferences
from services.validation_service import ValidationError

delivery_bp = Blueprint("deliveries", __name__, url_prefix="/api")


def _quiet_response(custom_message: str | None = None):
    return (
        jsonify(
            {
                "success": False,
                "code": "NO_MESSAGE_AVAILABLE",
                "message": custom_message or "The universe is quiet right now. Leave a message and come back soon.",
            }
        ),
        404,
    )


@delivery_bp.post("/messages/discover")
@rate_limited("discover")
def discover_legacy():
    discovered = discover_random_message(g.anon_session_hash)
    if discovered is None:
        return _quiet_response()
    return jsonify({"success": True, "data": discovered}), 200


@delivery_bp.get("/discover/random")
@rate_limited("discover")
def discover_random():
    discovered = discover_random_message(g.anon_session_hash)
    if discovered is None:
        return _quiet_response()
    return jsonify({"success": True, "data": discovered}), 200


@delivery_bp.get("/discover/mood/<mood>")
@rate_limited("discover")
def discover_by_mood(mood: str):
    try:
        discovered = discover_message_by_mood(g.anon_session_hash, mood)
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    if discovered is None:
        return _quiet_response(
            f"No messages are currently waiting in {mood}. Try another mood or random discovery."
        )
    return jsonify({"success": True, "data": discovered}), 200


@delivery_bp.get("/discover/daily")
@rate_limited("discover")
def discover_daily():
    try:
        discovered = discover_daily_surprise(
            g.anon_session_hash,
            tz_name=current_app.config.get("APP_TIMEZONE", "UTC"),
            reveal_hour=current_app.config.get("DAILY_SURPRISE_REVEAL_HOUR", 0),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    if discovered is None:
        return _quiet_response()
    return jsonify({"success": True, "data": discovered}), 200


@delivery_bp.get("/discover/recommended")
@rate_limited("discover")
def discover_recommended():
    mood_param = request.args.get("mood")
    query_param = request.args.get("q", "")
    if not mood_param:
        prefs = get_preferences(g.anon_session_hash)
        mood_param = prefs.get("preferred_mood")

    try:
        discovered = discover_semantic_match(
            g.anon_session_hash,
            preferred_mood=mood_param,
            query_text=query_param,
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    if discovered is None:
        return _quiet_response()
    return jsonify({"success": True, "data": discovered}), 200


@delivery_bp.get("/messages/my-deliveries")
def my_deliveries():
    items = get_my_deliveries(g.anon_session_hash)
    return jsonify({"success": True, "deliveries": items}), 200
