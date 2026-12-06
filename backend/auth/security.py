"""Authentication, RBAC decorators, and CSRF protection utilities."""
from __future__ import annotations

import hmac
import secrets
from functools import wraps
from typing import Callable

from flask import current_app, g, jsonify, redirect, render_template, request, session, url_for

from backend.models.schema import User, db

ROLE_HOME_MAP: dict[str, str] = {
    "admin": "/admin",
    "teacher": "/teacher",
    "student": "/student",
}


def get_csrf_token() -> str:
    """Return existing session CSRF token or generate a fresh one."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def rotate_csrf_token() -> str:
    """Generate a fresh CSRF token after authentication state change."""
    token = secrets.token_urlsafe(32)
    session["csrf_token"] = token
    return token


def _extract_submitted_csrf_token() -> str | None:
    header_token = request.headers.get("X-CSRF-Token")
    if header_token:
        return header_token.strip()
    if request.form and "csrf_token" in request.form:
        return str(request.form["csrf_token"]).strip()
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        if isinstance(payload, dict) and payload.get("csrf_token"):
            return str(payload["csrf_token"]).strip()
    return None


def enforce_csrf() -> tuple[dict, int] | None:
    """Validate CSRF token on mutating requests."""
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return None
    if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
        return None

    # Allow fresh unauthenticated JSON/API login when no session CSRF cookie exists yet,
    # while validating CSRF if a session token was already issued (e.g. from /login or /api/auth/csrf).
    session_token = session.get("csrf_token")
    if request.path == "/api/auth/login" and not session.get("user_id") and not session_token:
        return None

    submitted = _extract_submitted_csrf_token()
    if not session_token or not submitted or not hmac.compare_digest(str(session_token), str(submitted)):
        return jsonify({"error": "Invalid or missing CSRF token."}), 403
    return None


def get_current_user() -> User | None:
    """Resolve and cache the active authenticated User for the current request."""
    if hasattr(g, "_current_user"):
        return g._current_user

    user_id = session.get("user_id")
    if not user_id:
        g._current_user = None
        return None

    user = db.session.get(User, user_id)
    if user is None or not user.is_active:
        session.clear()
        g._current_user = None
        return None

    g._current_user = user
    return user


def _is_api_request() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def login_required(view: Callable) -> Callable:
    """Ensure request has an authenticated active user."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user is None:
            if _is_api_request():
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login_page"))
        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles: str) -> Callable:
    """Restrict access strictly to specified user roles."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if user is None:
                if _is_api_request():
                    return jsonify({"error": "Authentication required."}), 401
                return redirect(url_for("auth.login_page"))
            if user.role not in allowed_roles:
                if _is_api_request():
                    return jsonify({"error": "Forbidden: insufficient role permissions."}), 403
                return (
                    render_template(
                        "error.html",
                        code=403,
                        title="Access Denied",
                        message="You do not have permission to access this portal.",
                    ),
                    403,
                )
            return view(*args, **kwargs)

        return wrapped

    return decorator
