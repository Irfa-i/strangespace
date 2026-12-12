"""Authenticated admin moderation dashboard pages and RBAC API routes."""

from __future__ import annotations

from functools import wraps
from flask import Blueprint, current_app, g, jsonify, redirect, render_template, request, url_for

from models import db
from routes import check_browser_csrf, handle_domain_error, rate_limited, resolve_cookie_secure
from services.admin_service import (
    authenticate_admin,
    delete_message_by_admin,
    get_audit_logs,
    get_moderation_history,
    get_platform_analytics,
    query_admin_messages,
    record_admin_audit,
    sign_admin_session,
    verify_admin_session,
)
from services.message_service import ServiceError, review_message
from services.reply_service import list_pending_replies, review_reply
from services.validation_service import ValidationError

admin_bp = Blueprint("admin", __name__)


def _current_admin():
    cookie_name = current_app.config["ADMIN_COOKIE_NAME"]
    cookie_val = request.cookies.get(cookie_name)
    return verify_admin_session(
        cookie_val,
        current_app.config["SECRET_KEY"],
        current_app.config["ADMIN_SESSION_MAX_AGE"],
    )


def admin_required(*allowed_roles: str):
    """Require authenticated AdminUser session with matching RBAC role."""
    roles = set(allowed_roles) if allowed_roles else {"moderator", "admin", "superadmin"}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            ok_csrf, csrf_resp = check_browser_csrf()
            if not ok_csrf:
                return csrf_resp

            user = _current_admin()
            if not user:
                return jsonify({"success": False, "code": "UNAUTHORIZED", "message": "Admin authentication required."}), 401
            if user.role not in roles:
                return jsonify({"success": False, "code": "FORBIDDEN", "message": "Insufficient permissions for this action."}), 403
            g.admin_user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@admin_bp.get("/admin/login")
def admin_login_page():
    if _current_admin():
        return redirect(url_for("admin.admin_dashboard_page"))
    return render_template("admin_login.html")


@admin_bp.get("/admin")
def admin_dashboard_page():
    user = _current_admin()
    if not user:
        return redirect(url_for("admin.admin_login_page"))
    return render_template("admin.html", admin_user=user.to_safe_dict())


@admin_bp.post("/api/admin/login")
@rate_limited("admin_login")
def api_admin_login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "code": "INVALID_JSON", "message": "JSON credentials required."}), 400

    try:
        user = authenticate_admin(
            username=str(data.get("username", "")),
            raw_password=str(data.get("password", "")),
        )
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    signed = sign_admin_session(user.id, current_app.config["SECRET_KEY"])
    resp = jsonify({"success": True, "admin": user.to_safe_dict()})
    resp.set_cookie(
        current_app.config["ADMIN_COOKIE_NAME"],
        signed,
        max_age=current_app.config["ADMIN_SESSION_MAX_AGE"],
        httponly=True,
        samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
        secure=resolve_cookie_secure(),
        path="/",
    )
    return resp, 200


@admin_bp.post("/api/admin/logout")
def api_admin_logout():
    ok_csrf, csrf_resp = check_browser_csrf()
    if not ok_csrf:
        return csrf_resp

    user = _current_admin()
    if user:
        record_admin_audit(user, "admin_logout", "admin_user", user.username, "Signed out")
        db.session.commit()

    resp = jsonify({"success": True, "message": "Signed out."})
    resp.delete_cookie(current_app.config["ADMIN_COOKIE_NAME"], path="/")
    return resp, 200


@admin_bp.get("/api/admin/me")
@admin_required("moderator", "admin", "superadmin")
def api_admin_me():
    return jsonify({"success": True, "admin": g.admin_user.to_safe_dict()}), 200


@admin_bp.get("/api/admin/messages")
@admin_required("moderator", "admin", "superadmin")
def api_admin_messages():
    queue = request.args.get("queue", "pending")
    search = request.args.get("q", "")
    try:
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit", 30))
    except ValueError:
        return jsonify({"success": False, "code": "INVALID_PAGINATION", "message": "Invalid pagination."}), 400

    result = query_admin_messages(queue_type=queue, search=search, limit=limit, page=page)
    return jsonify({"success": True, **result}), 200


@admin_bp.post("/api/admin/messages/<public_id>/review")
@admin_required("moderator", "admin", "superadmin")
def api_admin_review_message(public_id: str):
    data = request.get_json(silent=True) or {}
    decision = str(data.get("decision", ""))
    reason = str(data.get("reason", ""))
    corrected_mood = data.get("mood")

    try:
        msg = review_message(
            public_id=public_id,
            decision=decision,
            reason=reason,
            corrected_mood=corrected_mood,
        )
        record_admin_audit(
            g.admin_user,
            f"review_message_{msg.status}",
            "message",
            msg.public_id,
            reason or f"Decision={msg.status}, mood={msg.mood}",
        )
        db.session.commit()
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)

    return (
        jsonify(
            {
                "success": True,
                "message": f"Message marked as {msg.status}.",
                "data": {"public_id": msg.public_id, "status": msg.status, "mood": msg.mood},
            }
        ),
        200,
    )


@admin_bp.delete("/api/admin/messages/<public_id>")
@admin_required("admin", "superadmin")
def api_admin_delete_message(public_id: str):
    data = request.get_json(silent=True) or {}
    reason = str(data.get("reason", ""))
    try:
        delete_message_by_admin(public_id, g.admin_user, reason=reason)
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)
    return jsonify({"success": True, "message": "Message deleted."}), 200


@admin_bp.get("/api/admin/replies/pending")
@admin_required("moderator", "admin", "superadmin")
def api_admin_pending_replies():
    return jsonify({"success": True, "pending": list_pending_replies()}), 200


@admin_bp.post("/api/admin/replies/<reply_id>/review")
@admin_required("moderator", "admin", "superadmin")
def api_admin_review_reply(reply_id: str):
    data = request.get_json(silent=True) or {}
    try:
        rep = review_reply(
            public_reply_id=reply_id,
            decision=str(data.get("decision", "")),
            reason=str(data.get("reason", "")),
        )
        record_admin_audit(
            g.admin_user,
            f"review_reply_{rep.status}",
            "reply",
            rep.public_id,
            str(data.get("reason", "")),
        )
        db.session.commit()
    except (ValidationError, ServiceError) as err:
        return handle_domain_error(err)
    return jsonify({"success": True, "data": {"reply_id": rep.public_id, "status": rep.status}}), 200


@admin_bp.get("/api/admin/history")
@admin_required("moderator", "admin", "superadmin")
def api_admin_history():
    return jsonify({"success": True, "history": get_moderation_history()}), 200


@admin_bp.get("/api/admin/analytics")
@admin_required("moderator", "admin", "superadmin")
def api_admin_analytics():
    return jsonify({"success": True, "analytics": get_platform_analytics()}), 200


@admin_bp.get("/api/admin/audit-logs")
@admin_required("admin", "superadmin")
def api_admin_audit_logs():
    return jsonify({"success": True, "logs": get_audit_logs()}), 200
