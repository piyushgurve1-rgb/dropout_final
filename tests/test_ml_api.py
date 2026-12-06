"""Tests for ML prediction REST APIs, validation, teacher scoping, and student restriction."""
import pytest

from backend import create_app
from backend.models.schema import Student, Teacher, TeacherStudentAssignment
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=8, run_predictions=True)
    with app.test_client() as c:
        yield c


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def _sample_features() -> dict:
    return {
        "programme": "B.Tech",
        "specialization": "CSE",
        "attendance_pct": 58.0,
        "previous_sem_sgpa": 5.4,
        "current_sem_sgpa": 4.9,
        "current_cgpa": 5.1,
        "active_backlogs": 3,
        "failed_subjects_last_sem": 2,
        "internal_marks_pct": 42.0,
        "assignment_completion_pct": 50.0,
        "study_hours_per_week": 6.0,
        "lms_login_days_per_month": 5,
        "library_visits_per_month": 1,
        "mentor_meetings_last_sem": 0,
        "fee_payment_status": "Pending",
        "scholarship_status": "No",
        "commute_distance_km": 22.0,
        "hostel_status": "Day Scholar",
        "internet_access": "Limited",
    }


def test_ml_endpoints_strictly_block_students(client):
    csrf = _login(client, "student1", "Student@123")
    headers = {"X-CSRF-Token": csrf}

    assert client.post("/api/ml/predict-dropout", json=_sample_features(), headers=headers).status_code == 403
    assert client.post("/api/ml/predict-performance", json=_sample_features(), headers=headers).status_code == 403
    assert client.get("/api/ml/metadata").status_code == 403
    assert client.get("/api/ml/health").status_code == 403


def test_ml_predict_metadata_health_and_validation(client):
    csrf = _login(client, "admin", "Admin@123")
    headers = {"X-CSRF-Token": csrf}

    health = client.get("/api/ml/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ready"
    assert health.get_json()["pass_fail_prediction_available"] is False

    meta = client.get("/api/ml/metadata")
    assert meta.status_code == 200
    assert len(meta.get_json()["dropout_model"]["features"]) == 19

    # Missing required feature -> 400
    bad = _sample_features()
    del bad["attendance_pct"]
    assert client.post("/api/ml/predict-dropout", json=bad, headers=headers).status_code == 400

    # Valid dropout + performance prediction
    drop_res = client.post("/api/ml/predict-dropout", json=_sample_features(), headers=headers)
    assert drop_res.status_code == 200
    drop_body = drop_res.get_json()
    assert 0.0 <= drop_body["dropout_probability"] <= 1.0
    assert drop_body["risk_category"] in ("Low Risk", "Moderate Risk", "High Risk")

    perf_res = client.post("/api/ml/predict-performance", json=_sample_features(), headers=headers)
    assert perf_res.status_code == 200
    assert perf_res.get_json()["pass_fail_prediction_available"] is False


def test_teacher_ml_student_scope_check(client):
    csrf = _login(client, "teacher1", "Teacher@123")
    headers = {"X-CSRF-Token": csrf}

    with client.application.app_context():
        t1 = Teacher.query.filter_by(employee_id="EMP1001").first()
        assigned_ids = {a.student_db_id for a in t1.assignments}
        assigned_id = next(iter(assigned_ids))
        unassigned = Student.query.filter(~Student.id.in_(list(assigned_ids))).first()

    ok_res = client.post(
        "/api/ml/predict-dropout", json={"student_db_id": assigned_id}, headers=headers
    )
    assert ok_res.status_code == 200

    if unassigned is not None:
        blocked = client.post(
            "/api/ml/predict-dropout", json={"student_db_id": unassigned.id}, headers=headers
        )
        assert blocked.status_code == 403
