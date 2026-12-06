"""Tests for Student portal endpoints and strict exclusion of dropout risk exposure."""
import json
import pytest

from backend import create_app
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=6, run_predictions=True)
    with app.test_client() as c:
        yield c


def _login_student(client) -> str:
    res = client.post("/api/auth/login", json={"username": "student1", "password": "Student@123"})
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def test_student_dashboard_and_strict_no_dropout_leakage(client):
    csrf = _login_student(client)

    page = client.get("/student")
    assert page.status_code == 200
    html_text = page.data.decode("utf-8").lower()
    assert "dropout" not in html_text
    assert "risk category" not in html_text

    endpoints = [
        "/api/auth/me",
        "/api/student/dashboard",
        "/api/student/profile",
        "/api/student/academic-records",
        "/api/student/performance-analytics",
    ]
    forbidden_substrings = [
        "dropout_probability",
        "dropout_probability_pct",
        "risk_category",
        "contributing_factors",
        "suggested_interventions",
        "intervention_notes",
        "high risk",
        "moderate risk",
        "low risk",
    ]

    for ep in endpoints:
        resp = client.get(ep)
        assert resp.status_code == 200
        raw = json.dumps(resp.get_json()).lower()
        for bad in forbidden_substrings:
            assert bad not in raw, f"Forbidden dropout risk field '{bad}' leaked in {ep}"

    # Verify student sees academic metrics, SGPA outlook, and notices
    dash = client.get("/api/student/dashboard").get_json()
    assert dash["profile"]["student_id"]
    assert dash["latest_academic"]["attendance_pct"] is not None
    assert dash["performance_outlook"]["pass_fail_prediction_available"] is False
    assert len(dash["notices"]) >= 1

    # Mark first notice read
    notice_id = dash["notices"][0]["id"]
    read_res = client.post(
        f"/api/student/notices/{notice_id}/read",
        headers={"X-CSRF-Token": csrf},
    )
    assert read_res.status_code == 200
    assert read_res.get_json()["notice"]["is_read"] is True


def test_student_cannot_access_other_roles(client):
    _login_student(client)
    assert client.get("/admin").status_code == 403
    assert client.get("/teacher").status_code == 403
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/api/teacher/students").status_code == 403
