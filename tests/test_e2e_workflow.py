"""Full cross-role end-to-end workflow test (Admin -> Teacher -> ML -> Student)."""
import json
import pytest

from backend import create_app
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=4, run_predictions=True)
    with app.test_client() as c:
        yield c


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def _logout(client, csrf_token: str) -> None:
    res = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert res.status_code == 200


def test_complete_end_to_end_system_workflow(client):
    # 1. Admin login
    admin_csrf = _login(client, "admin", "Admin@123")
    admin_headers = {"X-CSRF-Token": admin_csrf}

    # 2. Admin creates teacher
    t_res = client.post(
        "/api/admin/teachers",
        json={
            "employee_id": "EMP9001",
            "full_name": "Prof. Kavita Deshmukh",
            "username": "e2e_teacher",
            "email": "kavita.d@college.edu",
            "department": "Computer Engineering",
            "password": "Teacher@123",
        },
        headers=admin_headers,
    )
    assert t_res.status_code == 201
    teacher_id = t_res.get_json()["teacher"]["id"]

    # 3. Admin creates student (initial at-risk profile)
    s_res = client.post(
        "/api/admin/students",
        json={
            "student_id": "E2E202501",
            "full_name": "Raghav Joshi",
            "email": "raghav.joshi@student.college.edu",
            "mobile_number": "9811122233",
            "programme": "B.Tech",
            "specialization": "CSE",
            "branch": "B.Tech - CSE",
            "admission_year": 2024,
            "current_semester": 2,
            "attendance_pct": 52.0,
            "previous_sem_sgpa": 5.0,
            "current_sem_sgpa": 4.4,
            "current_cgpa": 4.7,
            "active_backlogs": 3,
            "backlogs_cleared": 0,
            "failed_subjects_last_sem": 3,
            "internal_marks_pct": 38.0,
            "assignment_completion_pct": 40.0,
            "study_hours_per_week": 4.0,
            "lms_login_days_per_month": 4,
            "library_visits_per_month": 0,
            "mentor_meetings_last_sem": 0,
            "fee_payment_status": "Pending",
            "scholarship_status": "No",
            "commute_distance_km": 28.0,
            "hostel_status": "Day Scholar",
            "internet_access": "Limited",
        },
        headers=admin_headers,
    )
    assert s_res.status_code == 201
    student_db_id = s_res.get_json()["student"]["id"]
    initial_prob = s_res.get_json()["student"]["latest_prediction"]["dropout_probability"]

    # 4. Admin assigns student to new teacher
    a_res = client.post(
        "/api/admin/assignments",
        json={"teacher_id": teacher_id, "student_db_id": student_db_id},
        headers=admin_headers,
    )
    assert a_res.status_code == 201
    _logout(client, admin_csrf)

    # 5. Teacher logs in
    t_csrf = _login(client, "e2e_teacher", "Teacher@123")
    t_headers = {"X-CSRF-Token": t_csrf}

    assigned = client.get("/api/teacher/students").get_json()["students"]
    assert len(assigned) == 1
    assert assigned[0]["student_id"] == "E2E202501"

    # 6. Teacher updates student academic progress
    upd_res = client.put(
        f"/api/teacher/students/{student_db_id}/academic",
        json={
            "semester": 3,
            "attendance_pct": 86.0,
            "previous_sem_sgpa": 4.4,
            "current_sem_sgpa": 7.8,
            "current_cgpa": 6.4,
            "active_backlogs": 0,
            "backlogs_cleared": 3,
            "failed_subjects_last_sem": 0,
            "internal_marks_pct": 76.0,
            "assignment_completion_pct": 90.0,
            "study_hours_per_week": 15.0,
            "lms_login_days_per_month": 20,
            "library_visits_per_month": 5,
            "mentor_meetings_last_sem": 3,
            "fee_payment_status": "Paid",
            "scholarship_status": "Yes",
            "commute_distance_km": 10.0,
            "hostel_status": "Hostel",
            "internet_access": "Reliable",
        },
        headers=t_headers,
    )
    assert upd_res.status_code == 200

    # 7. Teacher generates ML dropout prediction via ML API
    pred_res = client.post(
        "/api/ml/predict-dropout",
        json={"student_db_id": student_db_id},
        headers=t_headers,
    )
    assert pred_res.status_code == 200
    pred_data = pred_res.get_json()
    assert pred_data["dropout_probability"] < initial_prob

    # 8. Teacher views risk analysis & adds intervention + student-safe feedback
    detail_res = client.get(f"/api/teacher/students/{student_db_id}").get_json()["student"]
    assert len(detail_res["academic_history"]) == 2
    assert len(detail_res["prediction_history"]) >= 2

    note_res = client.post(
        f"/api/teacher/students/{student_db_id}/interventions",
        json={
            "category": "Academic Advising",
            "note": "Cleared all backlogs and raised attendance to 86%.",
            "student_feedback": "Excellent progress in Semester 3 coursework and attendance!",
        },
        headers=t_headers,
    )
    assert note_res.status_code == 201
    _logout(client, t_csrf)

    # 9. Student logs in
    s_csrf = _login(client, "e2e202501", "Student@123")
    s_headers = {"X-CSRF-Token": s_csrf}

    # 10. Student views progress & notices
    dash = client.get("/api/student/dashboard")
    assert dash.status_code == 200
    dash_json = dash.get_json()
    assert dash_json["profile"]["student_id"] == "E2E202501"
    assert len(dash_json["academic_history"]) == 2
    assert dash_json["latest_academic"]["attendance_pct"] == 86.0
    assert any("Excellent progress" in n["message"] for n in dash_json["notices"])
    assert dash_json["performance_outlook"]["pass_fail_prediction_available"] is False

    # 11. Verify student CANNOT access dropout prediction or risk info anywhere
    serialized = json.dumps(dash_json).lower()
    for term in ("dropout_probability", "risk_category", "contributing_factors", "high risk", "low risk"):
        assert term not in serialized

    assert client.post("/api/ml/predict-dropout", json={"student_db_id": student_db_id}, headers=s_headers).status_code == 403
    assert client.get("/api/ml/metadata", headers=s_headers).status_code == 403
    assert client.get("/api/admin/students", headers=s_headers).status_code == 403
    assert client.get(f"/api/teacher/students/{student_db_id}", headers=s_headers).status_code == 403
