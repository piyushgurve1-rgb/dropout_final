"""Tests for Admin REST APIs, dashboard, validation, CSV export, and RBAC."""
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


def _login_as(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def _valid_student_payload(student_id: str = "IND2025999", email: str = "newstudent@college.edu") -> dict:
    return {
        "student_id": student_id,
        "full_name": "Karan Malhotra",
        "email": email,
        "mobile_number": "9876543210",
        "programme": "B.Tech",
        "specialization": "CSE",
        "branch": "B.Tech - CSE",
        "admission_year": 2024,
        "current_semester": 2,
        "attendance_pct": 81.0,
        "previous_sem_sgpa": 7.4,
        "current_sem_sgpa": 7.6,
        "current_cgpa": 7.5,
        "active_backlogs": 0,
        "backlogs_cleared": 1,
        "failed_subjects_last_sem": 0,
        "internal_marks_pct": 76.0,
        "assignment_completion_pct": 88.0,
        "study_hours_per_week": 14.0,
        "lms_login_days_per_month": 19,
        "library_visits_per_month": 5,
        "mentor_meetings_last_sem": 2,
        "fee_payment_status": "Paid",
        "scholarship_status": "No",
        "commute_distance_km": 6.5,
        "hostel_status": "Hostel",
        "internet_access": "Reliable",
    }


def test_admin_rbac_blocks_teacher_and_student(client):
    _login_as(client, "teacher1", "Teacher@123")
    assert client.get("/api/admin/dashboard").status_code == 403
    assert client.get("/admin").status_code == 403

    csrf = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})

    _login_as(client, "student1", "Student@123")
    assert client.get("/api/admin/students").status_code == 403


def test_admin_dashboard_and_crud_workflows(client):
    csrf = _login_as(client, "admin", "Admin@123")
    headers = {"X-CSRF-Token": csrf}

    # Dashboard HTML + Stats JSON
    assert client.get("/admin").status_code == 200
    stats = client.get("/api/admin/dashboard").get_json()
    assert stats["summary"]["total_students"] == 6
    assert stats["performance_analytics"]["pass_fail_prediction_available"] is False

    # Create student + duplicate check + validation check
    bad_payload = _valid_student_payload()
    bad_payload["attendance_pct"] = 150.0
    assert client.post("/api/admin/students", json=bad_payload, headers=headers).status_code == 400

    create_st = client.post("/api/admin/students", json=_valid_student_payload(), headers=headers)
    assert create_st.status_code == 201
    new_st = create_st.get_json()["student"]
    assert new_st["student_id"] == "IND2025999"
    assert new_st["latest_prediction"] is not None

    dup_st = client.post("/api/admin/students", json=_valid_student_payload(email="other@college.edu"), headers=headers)
    assert dup_st.status_code == 400

    # Newly added student appears at top of /api/admin/users and can be searched
    users_res = client.get("/api/admin/users?q=ind2025999&role=student").get_json()
    assert len(users_res["users"]) == 1
    assert users_res["users"][0]["username"] == "ind2025999"

    # Create teacher + assign new student + delete assignment
    create_t = client.post(
        "/api/admin/teachers",
        json={
            "employee_id": "EMP2099",
            "full_name": "Prof. Meera Nair",
            "username": "meera_nair",
            "email": "meera.nair@college.edu",
            "department": "CSE",
            "password": "Password@123",
        },
        headers=headers,
    )
    assert create_t.status_code == 201
    new_teacher_id = create_t.get_json()["teacher"]["id"]

    assign_res = client.post(
        "/api/admin/assignments",
        json={"teacher_id": new_teacher_id, "student_db_id": new_st["id"]},
        headers=headers,
    )
    assert assign_res.status_code == 201

    # Add programme
    prog_res = client.post(
        "/api/admin/programmes",
        json={"programme_name": "B.Tech", "specialization": "Robotics", "duration_years": 4},
        headers=headers,
    )
    assert prog_res.status_code == 201

    # Export CSV report
    csv_res = client.get("/api/admin/reports/export")
    assert csv_res.status_code == 200
    assert b"IND2025999" in csv_res.data
    assert b"Risk Category" in csv_res.data

    # Delete student
    del_res = client.delete(f"/api/admin/students/{new_st['id']}", headers=headers)
    assert del_res.status_code == 200

    # Admin can update own full name and email
    assert client.patch("/api/admin/profile", json={"full_name": ""}, headers=headers).status_code == 400
    prof_res = client.patch(
        "/api/admin/profile",
        json={"full_name": "Prof. Piyush Gurve (Admin)", "email": "piyush.admin@college.edu"},
        headers=headers,
    )
    assert prof_res.status_code == 200
    assert prof_res.get_json()["user"]["full_name"] == "Prof. Piyush Gurve (Admin)"
