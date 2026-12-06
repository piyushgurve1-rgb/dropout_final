"""Authentication routes: login, logout, current user, CSRF token, and password change."""
from __future__ import annotations

import re
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

from backend.auth.security import (
    ROLE_HOME_MAP,
    get_csrf_token,
    get_current_user,
    login_required,
    rotate_csrf_token,
)
from backend.models.schema import User, db

auth_bp = Blueprint("auth", __name__)


def _validate_password_strength(password: str) -> str | None:
    if len(password) < 8:
        return "New password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "New password must include both letters and numbers."
    return None


@auth_bp.get("/")
def index():
    user = get_current_user()
    if user is None:
        return redirect(url_for("auth.login_page"))
    return redirect(ROLE_HOME_MAP.get(user.role, url_for("auth.login_page")))


@auth_bp.get("/login")
def login_page():
    user = get_current_user()
    if user is not None:
        return redirect(ROLE_HOME_MAP.get(user.role, "/"))
    return render_template("login.html", csrf_token=get_csrf_token())


@auth_bp.get("/api/auth/csrf")
def csrf_token_endpoint():
    return jsonify({"csrf_token": get_csrf_token()}), 200


@auth_bp.post("/api/auth/login")
def login():
    data = request.get_json(silent=True)
    if data is None:
        data = request.form.to_dict()

    identifier = str(data.get("username") or data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    if not identifier or not password:
        return jsonify({"error": "Username/email and password are required."}), 400

    user = User.query.filter(
        (db.func.lower(User.username) == identifier) | (db.func.lower(User.email) == identifier)
    ).first()

    if user is None or not user.check_password(password):
        return jsonify({"error": "Invalid username or password."}), 401

    if not user.is_active:
        return jsonify({"error": "Your account has been deactivated. Contact college administration."}), 403

    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    session["role"] = user.role
    new_csrf = rotate_csrf_token()

    return jsonify(
        {
            "message": "Login successful.",
            "user": user.to_dict(),
            "redirect_url": ROLE_HOME_MAP.get(user.role, "/"),
            "csrf_token": new_csrf,
        }
    ), 200


@auth_bp.post("/api/auth/logout")
@login_required
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully.", "redirect_url": "/login"}), 200


@auth_bp.get("/api/auth/me")
@login_required
def current_user_endpoint():
    user = get_current_user()
    assert user is not None
    payload: dict = {
        "user": user.to_dict(),
        "csrf_token": get_csrf_token(),
        "redirect_url": ROLE_HOME_MAP.get(user.role, "/"),
    }
    if user.role == "teacher" and user.teacher_profile:
        payload["teacher_profile"] = user.teacher_profile.to_dict()
    elif user.role == "student" and user.student_profile:
        # Strictly return safe profile fields only — never expose risk predictions.
        payload["student_profile"] = user.student_profile.to_profile_dict()
    return jsonify(payload), 200


@auth_bp.post("/api/auth/change-password")
@login_required
def change_password():
    user = get_current_user()
    assert user is not None

    data = request.get_json(silent=True) or {}
    current_password = str(data.get("current_password") or "")
    new_password = str(data.get("new_password") or "")

    if not current_password or not new_password:
        return jsonify({"error": "Current password and new password are required."}), 400

    if not user.check_password(current_password):
        return jsonify({"error": "Current password is incorrect."}), 400

    err = _validate_password_strength(new_password)
    if err:
        return jsonify({"error": err}), 400

    user.set_password(new_password)
    db.session.commit()
    return jsonify({"message": "Password updated successfully."}), 200
