"""Integration tests for templates, static assets, redirects, error pages, and form separation."""
import re
import pytest

from backend import create_app
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=4, run_predictions=False)
    with app.test_client() as c:
        yield c


def test_static_assets_and_role_redirects(client):
    for asset in (
        "/static/css/styles.css",
        "/static/js/common.js",
        "/static/js/login.js",
        "/static/js/admin.js",
        "/static/js/teacher.js",
        "/static/js/student.js",
    ):
        res = client.get(asset)
        assert res.status_code == 200, f"Static asset {asset} failed to serve"

    # Unauthenticated / redirects to /login
    root_res = client.get("/", follow_redirects=False)
    assert root_res.status_code == 302
    assert "/login" in root_res.location

    login_html = client.get("/login").data.decode("utf-8")
    assert 'id="themeToggleBtn"' in login_html

    # Unknown route renders friendly 404 HTML, /api unknown returns JSON 404
    assert client.get("/nonexistent-page").status_code == 404
    api_404 = client.get("/api/nonexistent-endpoint")
    assert api_404.status_code == 404
    assert "error" in api_404.get_json()


def test_prediction_form_contains_only_model_features(client):
    client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    html = client.get("/admin").data.decode("utf-8")

    # Extract only the #mlPredictForm block
    match = re.search(r'<form id="mlPredictForm">(.*?)</form>', html, re.DOTALL)
    assert match is not None
    ml_form_html = match.group(1)

    input_names = set(re.findall(r'name="([^"]+)"', ml_form_html))
    expected_19 = {
        "programme",
        "specialization",
        "attendance_pct",
        "previous_sem_sgpa",
        "current_sem_sgpa",
        "current_cgpa",
        "active_backlogs",
        "failed_subjects_last_sem",
        "internal_marks_pct",
        "assignment_completion_pct",
        "study_hours_per_week",
        "lms_login_days_per_month",
        "library_visits_per_month",
        "mentor_meetings_last_sem",
        "fee_payment_status",
        "scholarship_status",
        "commute_distance_km",
        "hostel_status",
        "internet_access",
    }
    assert input_names == expected_19
    for forbidden in ("student_id", "full_name", "email", "mobile_number", "branch", "admission_year", "outcome_status"):
        assert forbidden not in input_names
