"""Flask route registration, page views, session cookies, CSRF, and rate-limit helpers."""

from __future__ import annotations

import hmac
from functools import wraps
from urllib.parse import urlparse
from flask import Blueprint, current_app, g, jsonify, render_template, request

from services.message_service import (
    ServiceError,
    generate_anonymous_token,
    generate_csrf_token,
    hash_session_token,
    sign_anonymous_token,
    verify_anonymous_cookie,
    verify_csrf_token,
)
from services.rate_limit_service import hash_rate_limit_actor, rate_limiter
from services.validation_service import ValidationError

pages_bp = Blueprint("pages", __name__)


def _allowed_origins() -> set[str]:
    configured = set(current_app.config.get("CORS_ALLOWED_ORIGINS") or [])
    host_origin = request.host_url.rstrip("/")
    configured.add(host_origin)
    if request.host:
        configured.add(f"https://{request.host}")
        configured.add(f"http://{request.host}")
    return configured


def resolve_cookie_secure() -> bool:
    configured = current_app.config.get("SESSION_COOKIE_SECURE")
    if configured is None:
        return bool(request.is_secure)
    return bool(configured)


def init_request_session() -> None:
    """Attach verified anonymous session hash (or create a fresh one) to flask.g."""
    cookie_name = current_app.config["ANONYMOUS_COOKIE_NAME"]
    secret_key = current_app.config["SECRET_KEY"]
    salt = current_app.config["SESSION_SALT"]
    max_age = current_app.config["ANONYMOUS_SESSION_MAX_AGE"]

    raw_cookie = request.cookies.get(cookie_name)
    token = verify_anonymous_cookie(raw_cookie, secret_key, max_age)

    if token is None:
        token = generate_anonymous_token()
        g.anon_cookie_value = sign_anonymous_token(token, secret_key)
        g.set_anon_cookie = True
    else:
        g.anon_cookie_value = None
        g.set_anon_cookie = False

    g.anon_session_hash = hash_session_token(token, salt)
    g.csrf_token = generate_csrf_token(g.anon_session_hash, secret_key)


def apply_session_cookie_and_headers(response):
    """Set HTTP-only anonymous session cookie and defensive security headers."""
    if getattr(g, "set_anon_cookie", False) and getattr(g, "anon_cookie_value", None):
        response.set_cookie(
            current_app.config["ANONYMOUS_COOKIE_NAME"],
            g.anon_cookie_value,
            max_age=current_app.config["ANONYMOUS_SESSION_MAX_AGE"],
            httponly=True,
            samesite=current_app.config["SESSION_COOKIE_SAMESITE"],
            secure=resolve_cookie_secure(),
            path="/",
        )

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'self'",
    )
    return response


def check_browser_csrf() -> tuple[bool, tuple | None]:
    """Protect cookie-authenticated POST endpoints from cross-origin CSRF."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return True, None

    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")
    allowed = _allowed_origins()

    if origin and origin.rstrip("/") not in allowed:
        return False, (
            jsonify({"success": False, "code": "CSRF_ORIGIN_MISMATCH", "message": "Untrusted request origin."}),
            403,
        )

    if not origin and referer:
        parsed = urlparse(referer)
        ref_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        if ref_origin not in allowed:
            return False, (
                jsonify({"success": False, "code": "CSRF_ORIGIN_MISMATCH", "message": "Untrusted request referer."}),
                403,
            )

    if current_app.config.get("CSRF_REQUIRED_ON_BROWSER") and (origin or referer):
        csrf_header = request.headers.get("X-CSRF-Token")
        if not verify_csrf_token(csrf_header, g.anon_session_hash, current_app.config["SECRET_KEY"]):
            return False, (
                jsonify({"success": False, "code": "INVALID_CSRF_TOKEN", "message": "Missing or invalid CSRF token."}),
                403,
            )

    return True, None


def rate_limited(action: str):
    """Decorator enforcing per-action hashed rate limits on API endpoints."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            ok_csrf, csrf_resp = check_browser_csrf()
            if not ok_csrf:
                return csrf_resp

            limits = current_app.config.get("RATE_LIMITS", {})
            limit, window = limits.get(action, (30, 60))
            raw_actor = f"{g.anon_session_hash}:{request.remote_addr or 'local'}"
            actor_hash = hash_rate_limit_actor(raw_actor, current_app.config["SESSION_SALT"])
            allowed, retry_after = rate_limiter.check(action, actor_hash, limit, window)
            if not allowed:
                resp = jsonify(
                    {
                        "success": False,
                        "code": "RATE_LIMITED",
                        "message": "Please pause for a moment before trying again.",
                        "retry_after": retry_after,
                    }
                )
                resp.status_code = 429
                resp.headers["Retry-After"] = str(retry_after)
                return resp

            return fn(*args, **kwargs)
        return wrapper
    return decorator


def require_admin_token():
    """Verify admin moderation token via constant-time comparison."""
    expected = current_app.config.get("ADMIN_MODERATION_TOKEN", "")
    provided = request.headers.get("X-Admin-Token", "")
    if not provided:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            provided = auth_header[7:].strip()
    return bool(expected) and hmac.compare_digest(provided, expected)


def handle_domain_error(err: ValidationError | ServiceError):
    payload = {"success": False, "code": err.code, "message": err.message}
    if isinstance(err, ServiceError) and err.extra:
        payload.update(err.extra)
    return jsonify(payload), err.status_code


@pages_bp.route("/")
@pages_bp.route("/index.html")
def home_page():
    return render_template("index.html")


@pages_bp.route("/receive")
@pages_bp.route("/receive.html")
def receive_page():
    return render_template("receive.html")


@pages_bp.route("/send")
@pages_bp.route("/send.html")
def send_page():
    return render_template("send.html")


@pages_bp.route("/bottle")
@pages_bp.route("/bottle.html")
def bottle_page():
    return render_template("bottle.html")


@pages_bp.route("/universe")
@pages_bp.route("/universe.html")
def universe_page():
    return render_template("universe.html")


@pages_bp.route("/about")
@pages_bp.route("/about.html")
def about_page():
    return render_template("about.html")


@pages_bp.route("/privacy")
@pages_bp.route("/privacy.html")
def privacy_page():
    return render_template("privacy.html")


@pages_bp.route("/guidelines")
@pages_bp.route("/guidelines.html")
def guidelines_page():
    return render_template("guidelines.html")


def register_routes(app) -> None:
    from routes.message_routes import message_bp
    from routes.delivery_routes import delivery_bp
    from routes.reaction_routes import reaction_bp
    from routes.reply_routes import reply_bp
    from routes.bottle_routes import bottle_bp
    from routes.chain_routes import chain_bp
    from routes.universe_routes import universe_bp
    from routes.preference_routes import preference_bp
    from routes.admin_routes import admin_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(message_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(reaction_bp)
    app.register_blueprint(reply_bp)
    app.register_blueprint(bottle_bp)
    app.register_blueprint(chain_bp)
    app.register_blueprint(universe_bp)
    app.register_blueprint(preference_bp)
    app.register_blueprint(admin_bp)
