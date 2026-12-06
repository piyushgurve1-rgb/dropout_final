"""Tests for Teacher APIs, assigned-student scope enforcement, academic updates, and interventions."""
import pytest

from backend import create_app
from backend.models.schema import Student, Teacher, TeacherStudentAssignment, db
from backend.services.seed_service import seed_initial_data
from config import TestingConfig


@pytest.fixture
def client():
    app = create_app(TestingConfig)
    with app.app_context():
        seed_initial_data(sample_students=10, run_predictions=True)
    with app.test_client() as c:
        yield c


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def test_teacher_scope_enforcement_and_student_block(client):
    # Student blocked from teacher endpoints
    _login(client, "student1", "Student@123")
    assert client.get("/teacher").status_code == 403
    assert client.get("/api/teacher/dashboard").status_code == 403
    csrf_s = client.get("/api/auth/csrf").get_json()["csrf_token"]
    client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_s})

    # Teacher1 logs in
    csrf_t = _login(client, "teacher1", "Teacher@123")
    headers = {"X-CSRF-Token": csrf_t}

    teacher_page = client.get("/teacher")
    assert teacher_page.status_code == 200
    t_html = teacher_page.data.decode("utf-8")
    assert "cohort" not in t_html.lower()
    assert "Mentor Group Overview" in t_html
    assert 'id="themeToggleBtn"' in t_html
    list_res = client.get("/api/teacher/students").get_json()
    assigned_ids = {s["id"] for s in list_res["students"]}
    assert len(assigned_ids) >= 1

    # Find a student assigned to teacher2 (not teacher1)
    with client.application.app_context():
        t1 = Teacher.query.filter_by(employee_id="EMP1001").first()
        t2 = Teacher.query.filter_by(employee_id="EMP1002").first()
        other_assign = TeacherStudentAssignment.query.filter(
            TeacherStudentAssignment.teacher_id == t2.id,
            ~TeacherStudentAssignment.student_db_id.in_(
                [a.student_db_id for a in t1.assignments]
            ),
        ).first()
        if other_assign is None:
            # Ensure one unassigned student exists in test DB
            extra_st = Student.query.filter(~Student.id.in_(list(assigned_ids))).first()
            unassigned_id = extra_st.id
        else:
            unassigned_id = other_assign.student_db_id

    # Accessing unassigned student must fail with 403
    assert client.get(f"/api/teacher/students/{unassigned_id}").status_code == 403
    assert (
        client.post(
            f"/api/teacher/students/{unassigned_id}/interventions",
            json={"note": "Unauthorized note"},
            headers=headers,
        ).status_code
        == 403
    )


def test_teacher_update_academic_and_interventions(client):
    csrf = _login(client, "teacher1", "Teacher@123")
    headers = {"X-CSRF-Token": csrf}

    students = client.get("/api/teacher/students").get_json()["students"]
    target_st = students[0]
    sid = target_st["id"]

    # Update academic metrics & verify prediction updates and history grows
    updated_payload = {
        "semester": 3,
        "attendance_pct": 88.5,
        "previous_sem_sgpa": 7.2,
        "current_sem_sgpa": 8.1,
        "current_cgpa": 7.65,
        "active_backlogs": 0,
        "backlogs_cleared": 1,
        "failed_subjects_last_sem": 0,
        "internal_marks_pct": 80.0,
        "assignment_completion_pct": 92.0,
        "study_hours_per_week": 16.0,
        "lms_login_days_per_month": 22,
        "library_visits_per_month": 6,
        "mentor_meetings_last_sem": 3,
        "fee_payment_status": "Paid",
        "scholarship_status": "Yes",
        "commute_distance_km": 5.0,
        "hostel_status": "Hostel",
        "internet_access": "Reliable",
    }
    upd_res = client.put(
        f"/api/teacher/students/{sid}/academic", json=updated_payload, headers=headers
    )
    assert upd_res.status_code == 200
    detail = upd_res.get_json()["student"]
    assert len(detail["academic_history"]) == 2
    assert len(detail["prediction_history"]) == 2
    assert detail["latest_prediction"]["risk_category"] in ("Low Risk", "Moderate Risk", "High Risk")

    # Record intervention note + student-safe feedback
    note_res = client.post(
        f"/api/teacher/students/{sid}/interventions",
        json={
            "category": "Academic Advising",
            "note": "Discussed study timetable and attendance consistency.",
            "action_plan": "Maintain >85% attendance.",
            "student_feedback": "Great improvement in attendance this month!",
        },
        headers=headers,
    )
    assert note_res.status_code == 201
    note_id = note_res.get_json()["intervention"]["id"]

    patch_res = client.patch(
        f"/api/teacher/interventions/{note_id}",
        json={"status": "Resolved"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["intervention"]["status"] == "Resolved"

    # Direct feedback notice endpoint sends message to assigned student's portal
    direct_res = client.post(
        f"/api/teacher/students/{sid}/notices",
        json={"title": "Scholarship Form Reminder", "message": "Please submit your scholarship form."},
        headers=headers,
    )
    assert direct_res.status_code == 201
    assert direct_res.get_json()["notice"]["notice_type"] == "Mentor Feedback"
    assert direct_res.get_json()["notice"]["student_db_id"] == sid
