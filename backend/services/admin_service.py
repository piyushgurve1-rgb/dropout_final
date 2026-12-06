"""Business logic for Admin dashboard statistics, CRUD, analytics, and exports."""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from backend.models.schema import (
    AcademicRecord,
    InterventionNote,
    Notification,
    Prediction,
    Programme,
    Student,
    Teacher,
    TeacherStudentAssignment,
    User,
    db,
)
from backend.services.validation import (
    validate_academic_payload,
    validate_student_profile_payload,
)
from config import Config
from ml.predict import predict_dropout, predict_performance


def _sanitize_csv_cell(val: Any) -> str:
    text = "" if val is None else str(val)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def serialize_student_admin(student: Student) -> dict[str, Any]:
    """Serialize full student record including academic record, assigned teacher, and latest risk."""
    data = student.to_profile_dict()
    rec = student.latest_academic_record()
    pred = student.latest_prediction()
    teacher_names = [
        a.teacher.user.full_name
        for a in student.assignments
        if a.teacher and a.teacher.user
    ]
    data["assigned_teachers"] = teacher_names
    data["assigned_teacher_ids"] = [a.teacher_id for a in student.assignments]
    data["academic"] = rec.to_dict() if rec else None
    if pred:
        data["latest_prediction"] = {
            "id": pred.id,
            "dropout_probability": pred.dropout_probability,
            "dropout_probability_pct": round(pred.dropout_probability * 100, 2),
            "risk_category": pred.risk_category,
            "predicted_sgpa": pred.predicted_sgpa,
            "model_name": pred.model_name,
            "contributing_factors": json.loads(pred.contributing_factors_json or "[]"),
            "suggested_interventions": json.loads(pred.suggested_interventions_json or "[]"),
            "created_at": pred.created_at.isoformat() if pred.created_at else None,
        }
    else:
        data["latest_prediction"] = None
    return data


def _record_prediction_for_student(student: Student, rec: AcademicRecord, actor_user_id: int) -> None:
    try:
        ml_payload = rec.to_ml_feature_dict(student)
        drop_res = predict_dropout(ml_payload)
        perf_res = predict_performance(ml_payload)
        db.session.add(
            Prediction(
                student_db_id=student.id,
                generated_by_user_id=actor_user_id,
                model_name=drop_res["model_name"],
                model_version="prototype-v1",
                dropout_probability=drop_res["dropout_probability"],
                risk_category=drop_res["risk_category"],
                predicted_sgpa=perf_res.get("predicted_current_sem_sgpa"),
                contributing_factors_json=json.dumps(drop_res["contributing_factors"]),
                suggested_interventions_json=json.dumps(drop_res["suggested_interventions"]),
                feature_snapshot_json=json.dumps(ml_payload),
            )
        )
    except Exception:
        # Never break CRUD if optional prediction artifacts are absent in minimal test environments
        pass


def get_admin_dashboard_stats() -> dict[str, Any]:
    students = Student.query.filter_by(is_active=True).all()
    risk_counts = {"High Risk": 0, "Moderate Risk": 0, "Low Risk": 0, "Not Computed": 0}
    prog_breakdown: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "high": 0, "moderate": 0, "low": 0, "sgpas": [], "attendances": []}
    )
    attendances: list[float] = []
    sgpas: list[float] = []
    cgpas: list[float] = []
    total_backlogs = 0

    for st in students:
        rec = st.latest_academic_record()
        pred = st.latest_prediction()
        cat = pred.risk_category if pred else "Not Computed"
        risk_counts[cat] = risk_counts.get(cat, 0) + 1

        pb = prog_breakdown[st.programme]
        pb["total"] += 1
        if cat == "High Risk":
            pb["high"] += 1
        elif cat == "Moderate Risk":
            pb["moderate"] += 1
        elif cat == "Low Risk":
            pb["low"] += 1

        if rec:
            attendances.append(rec.attendance_pct)
            sgpas.append(rec.current_sem_sgpa)
            cgpas.append(rec.current_cgpa)
            total_backlogs += rec.active_backlogs
            pb["sgpas"].append(rec.current_sem_sgpa)
            pb["attendances"].append(rec.attendance_pct)

    programme_analytics = []
    for prog_name, stats in sorted(prog_breakdown.items()):
        programme_analytics.append(
            {
                "programme": prog_name,
                "total_students": stats["total"],
                "high_risk": stats["high"],
                "moderate_risk": stats["moderate"],
                "low_risk": stats["low"],
                "avg_sgpa": round(sum(stats["sgpas"]) / len(stats["sgpas"]), 2) if stats["sgpas"] else 0.0,
                "avg_attendance": round(sum(stats["attendances"]) / len(stats["attendances"]), 2) if stats["attendances"] else 0.0,
            }
        )

    model_meta = {}
    meta_path = Path(Config.MODEL_METADATA_PATH)
    if meta_path.exists():
        model_meta = json.loads(meta_path.read_text(encoding="utf-8"))

    return {
        "summary": {
            "total_students": len(students),
            "total_teachers": Teacher.query.count(),
            "total_programmes": Programme.query.filter_by(is_active=True).count(),
            "active_users": User.query.filter_by(is_active=True).count(),
            "high_risk_count": risk_counts["High Risk"],
            "moderate_risk_count": risk_counts["Moderate Risk"],
            "low_risk_count": risk_counts["Low Risk"],
            "unpredicted_count": risk_counts["Not Computed"],
            "avg_attendance_pct": round(sum(attendances) / len(attendances), 2) if attendances else 0.0,
            "avg_sgpa": round(sum(sgpas) / len(sgpas), 2) if sgpas else 0.0,
            "avg_cgpa": round(sum(cgpas) / len(cgpas), 2) if cgpas else 0.0,
            "total_active_backlogs": total_backlogs,
        },
        "risk_distribution": risk_counts,
        "programme_analytics": programme_analytics,
        "performance_analytics": {
            "pass_fail_prediction_available": False,
            "pass_fail_notice": "Pass/Fail statistics from ML are disabled because the dataset lacks verified pass/fail labels. Recorded SGPA/CGPA and backlog metrics are shown instead.",
            "students_with_backlogs": sum(1 for s in students if s.latest_academic_record() and s.latest_academic_record().active_backlogs > 0),
            "students_below_75_attendance": sum(1 for s in students if s.latest_academic_record() and s.latest_academic_record().attendance_pct < 75.0),
        },
        "model_summary": {
            "selected_model": model_meta.get("selected_model"),
            "selected_threshold": model_meta.get("selected_threshold"),
            "test_metrics": model_meta.get("test_metrics"),
            "dataset_notice": model_meta.get("dataset_notice"),
        },
    }


def create_student_record(payload: dict[str, Any], actor_user_id: int) -> Student:
    profile = validate_student_profile_payload(payload, partial=False)
    academic = validate_academic_payload(payload)

    if Student.query.filter_by(student_id=profile["student_id"]).first():
        raise ValueError(f"Duplicate Student ID '{profile['student_id']}'. Student ID must be unique.")
    if Student.query.filter_by(email=profile["email"]).first() or User.query.filter_by(email=profile["email"]).first():
        raise ValueError(f"Email '{profile['email']}' is already registered.")

    username = str(payload.get("username") or profile["student_id"]).strip().lower()
    if User.query.filter_by(username=username).first():
        raise ValueError(f"Username '{username}' is already taken.")

    raw_password = str(payload.get("password") or "Student@123")
    if len(raw_password) < 8:
        raise ValueError("Initial student password must be at least 8 characters.")

    prog_obj = Programme.query.filter_by(
        programme_name=profile["programme"], specialization=profile["specialization"]
    ).first()

    s_user = User(
        username=username,
        email=profile["email"],
        role="student",
        full_name=profile["full_name"],
        is_active=True,
    )
    s_user.set_password(raw_password)
    db.session.add(s_user)
    db.session.flush()

    student = Student(
        user_id=s_user.id,
        student_id=profile["student_id"],
        full_name=profile["full_name"],
        email=profile["email"],
        mobile_number=profile["mobile_number"],
        programme_id=prog_obj.id if prog_obj else None,
        programme=profile["programme"],
        specialization=profile["specialization"],
        branch=profile["branch"],
        admission_year=profile["admission_year"],
        current_semester=profile["current_semester"],
        is_active=True,
    )
    db.session.add(student)
    db.session.flush()

    rec = AcademicRecord(
        student_db_id=student.id,
        semester=academic.get("semester", student.current_semester),
        attendance_pct=academic["attendance_pct"],
        previous_sem_sgpa=academic["previous_sem_sgpa"],
        current_sem_sgpa=academic["current_sem_sgpa"],
        current_cgpa=academic["current_cgpa"],
        active_backlogs=academic["active_backlogs"],
        backlogs_cleared=academic["backlogs_cleared"],
        failed_subjects_last_sem=academic["failed_subjects_last_sem"],
        internal_marks_pct=academic["internal_marks_pct"],
        assignment_completion_pct=academic["assignment_completion_pct"],
        study_hours_per_week=academic["study_hours_per_week"],
        lms_login_days_per_month=academic["lms_login_days_per_month"],
        library_visits_per_month=academic["library_visits_per_month"],
        mentor_meetings_last_sem=academic["mentor_meetings_last_sem"],
        fee_payment_status=academic["fee_payment_status"],
        scholarship_status=academic["scholarship_status"],
        commute_distance_km=academic["commute_distance_km"],
        hostel_status=academic["hostel_status"],
        internet_access=academic["internet_access"],
        updated_by_user_id=actor_user_id,
    )
    db.session.add(rec)

    if payload.get("teacher_id"):
        teacher = db.session.get(Teacher, int(payload["teacher_id"]))
        if teacher:
            db.session.add(
                TeacherStudentAssignment(
                    teacher_id=teacher.id,
                    student_db_id=student.id,
                    assigned_by_user_id=actor_user_id,
                )
            )

    _record_prediction_for_student(student, rec, actor_user_id)
    db.session.commit()
    return student


def update_student_record(student: Student, payload: dict[str, Any], actor_user_id: int) -> Student:
    profile = validate_student_profile_payload(payload, partial=True)

    if "student_id" in profile and profile["student_id"] != student.student_id:
        if Student.query.filter_by(student_id=profile["student_id"]).first():
            raise ValueError(f"Duplicate Student ID '{profile['student_id']}'.")
        student.student_id = profile["student_id"]

    if "email" in profile and profile["email"] != student.email:
        if Student.query.filter_by(email=profile["email"]).first():
            raise ValueError(f"Email '{profile['email']}' is already used by another student.")
        student.email = profile["email"]
        if student.user:
            student.user.email = profile["email"]

    for key in ("full_name", "mobile_number", "programme", "specialization", "branch", "admission_year", "current_semester"):
        if key in profile:
            setattr(student, key, profile[key])
    if "full_name" in profile and student.user:
        student.user.full_name = profile["full_name"]

    prog_obj = Programme.query.filter_by(
        programme_name=student.programme, specialization=student.specialization
    ).first()
    student.programme_id = prog_obj.id if prog_obj else None

    if "is_active" in payload:
        student.is_active = bool(payload["is_active"])
        if student.user:
            student.user.is_active = student.is_active

    # If academic metrics are provided, append a new AcademicRecord snapshot
    academic_keys_present = any(k in payload for k in ("attendance_pct", "current_sem_sgpa", "current_cgpa"))
    if academic_keys_present:
        academic = validate_academic_payload(payload)
        rec = AcademicRecord(
            student_db_id=student.id,
            semester=academic.get("semester", student.current_semester),
            attendance_pct=academic["attendance_pct"],
            previous_sem_sgpa=academic["previous_sem_sgpa"],
            current_sem_sgpa=academic["current_sem_sgpa"],
            current_cgpa=academic["current_cgpa"],
            active_backlogs=academic["active_backlogs"],
            backlogs_cleared=academic["backlogs_cleared"],
            failed_subjects_last_sem=academic["failed_subjects_last_sem"],
            internal_marks_pct=academic["internal_marks_pct"],
            assignment_completion_pct=academic["assignment_completion_pct"],
            study_hours_per_week=academic["study_hours_per_week"],
            lms_login_days_per_month=academic["lms_login_days_per_month"],
            library_visits_per_month=academic["library_visits_per_month"],
            mentor_meetings_last_sem=academic["mentor_meetings_last_sem"],
            fee_payment_status=academic["fee_payment_status"],
            scholarship_status=academic["scholarship_status"],
            commute_distance_km=academic["commute_distance_km"],
            hostel_status=academic["hostel_status"],
            internet_access=academic["internet_access"],
            updated_by_user_id=actor_user_id,
        )
        db.session.add(rec)
        _record_prediction_for_student(student, rec, actor_user_id)

    db.session.commit()
    return student


def export_students_csv(students: list[Student]) -> str:
    """Export sanitized student analytics report as CSV."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Student ID",
        "Full Name",
        "Email",
        "Programme",
        "Specialization",
        "Semester",
        "Attendance (%)",
        "Prev SGPA",
        "Current SGPA",
        "CGPA",
        "Active Backlogs",
        "Fee Status",
        "Risk Category",
        "Dropout Probability (%)",
        "Assigned Teachers",
    ])
    for st in students:
        rec = st.latest_academic_record()
        pred = st.latest_prediction()
        teachers = "; ".join(
            a.teacher.user.full_name for a in st.assignments if a.teacher and a.teacher.user
        )
        writer.writerow([
            _sanitize_csv_cell(st.student_id),
            _sanitize_csv_cell(st.full_name),
            _sanitize_csv_cell(st.email),
            _sanitize_csv_cell(st.programme),
            _sanitize_csv_cell(st.specialization),
            st.current_semester,
            rec.attendance_pct if rec else "",
            rec.previous_sem_sgpa if rec else "",
            rec.current_sem_sgpa if rec else "",
            rec.current_cgpa if rec else "",
            rec.active_backlogs if rec else "",
            _sanitize_csv_cell(rec.fee_payment_status if rec else ""),
            _sanitize_csv_cell(pred.risk_category if pred else "Not Computed"),
            round(pred.dropout_probability * 100, 2) if pred else "",
            _sanitize_csv_cell(teachers),
        ])
    return buffer.getvalue()
