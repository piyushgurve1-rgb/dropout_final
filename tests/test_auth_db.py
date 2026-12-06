"""Tests for database schema, seeding, session authentication, CSRF, and password security."""
import pytest

from backend import create_app
from backend.models.schema import AcademicRecord, Programme, Student, Teacher, User, db
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=6, run_predictions=False)
    with app.test_client() as c:
        yield c


def test_seed_creates_roles_programmes_and_hashed_passwords(client):
    with client.application.app_context():
        assert Programme.query.count() == 28
        admin = User.query.filter_by(username="admin").first()
        teacher = User.query.filter_by(username="teacher1").first()
        student_user = User.query.filter_by(username="student1").first()

        assert admin is not None and admin.role == "admin"
        assert teacher is not None and teacher.role == "teacher"
        assert student_user is not None and student_user.role == "student"

        assert admin.password_hash != "Admin@123"
        assert admin.check_password("Admin@123")
        assert Teacher.query.count() == 2
        assert Student.query.count() == 6
        assert AcademicRecord.query.count() == 6


def test_login_page_and_auth_flows(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert b"Sign In to Portal" in resp.data
    assert "no-store" in (resp.headers.get("Cache-Control") or "")

    # Unauthenticated /api/auth/me must return 401
    assert client.get("/api/auth/me").status_code == 401

    # Because /login issued a session CSRF token, POST /api/auth/login without it is blocked (403)
    no_csrf_login = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert no_csrf_login.status_code == 403

    csrf_init = client.get("/api/auth/csrf").get_json()["csrf_token"]

    # Invalid password with valid CSRF returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "wrong"},
        headers={"X-CSRF-Token": csrf_init},
    )
    assert bad_login.status_code == 401

    # Valid login sets session and rotates CSRF token
    ok_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "Admin@123"},
        headers={"X-CSRF-Token": csrf_init},
    )
    assert ok_login.status_code == 200
    body = ok_login.get_json()
    assert body["user"]["role"] == "admin"
    assert body["redirect_url"] == "/admin"
    csrf_token = body["csrf_token"]

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["user"]["username"] == "admin"

    # Mutating endpoint without CSRF token must be rejected (403)
    no_csrf_logout = client.post("/api/auth/logout")
    assert no_csrf_logout.status_code == 403

    # With valid CSRF token it succeeds
    ok_logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert ok_logout.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_change_password_and_inactive_account_blocked(client):
    login_res = client.post("/api/auth/login", json={"username": "teacher1", "password": "Teacher@123"})
    assert login_res.status_code == 200
    csrf_token = login_res.get_json()["csrf_token"]

    weak = client.post(
        "/api/auth/change-password",
        json={"current_password": "Teacher@123", "new_password": "short"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert weak.status_code == 400

    ok = client.post(
        "/api/auth/change-password",
        json={"current_password": "Teacher@123", "new_password": "NewPass@2026"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert ok.status_code == 200

    client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})

    relogin = client.post("/api/auth/login", json={"username": "teacher1", "password": "NewPass@2026"})
    assert relogin.status_code == 200

    with client.application.app_context():
        u = User.query.filter_by(username="teacher1").first()
        u.is_active = False
        db.session.commit()

    # Inactive user loses session access
    assert client.get("/api/auth/me").status_code == 401
    blocked = client.post("/api/auth/login", json={"username": "teacher1", "password": "NewPass@2026"})
    assert blocked.status_code == 403
