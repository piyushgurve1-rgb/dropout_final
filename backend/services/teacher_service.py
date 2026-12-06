"""Teacher service enforcing assigned-student scope, academic updates, and interventions."""
from __future__ import annotations

import json
from typing import Any

from backend.models.schema import (
    AcademicRecord,
    InterventionNote,
    Notification,
    Prediction,
    Student,
    Teacher,
    TeacherStudentAssignment,
    db,
)
from backend.services.validation import validate_academic_payload
from ml.predict import predict_dropout, predict_performance


def get_teacher_for_user(user_id: int) -> Teacher | None:
    return Teacher.query.filter_by(user_id=user_id).first()


def teacher_can_access_student(teacher: Teacher, student_db_id: int) -> bool:
    if teacher.can_view_all_students:
        return True
    return (
        TeacherStudentAssignment.query.filter_by(
            teacher_id=teacher.id, student_db_id=student_db_id
        ).first()
        is not None
    )


def get_scoped_students(teacher: Teacher) -> list[Student]:
    if teacher.can_view_all_students:
        return Student.query.filter_by(is_active=True).order_by(Student.student_id.asc()).all()
    assigned_ids = [a.student_db_id for a in teacher.assignments]
    if not assigned_ids:
        return []
    return (
        Student.query.filter(Student.id.in_(assigned_ids), Student.is_active.is_(True))
        .order_by(Student.student_id.asc())
        .all()
    )


def serialize_prediction(pred: Prediction | None) -> dict[str, Any] | None:
    if pred is None:
        return None
    return {
        "id": pred.id,
        "model_name": pred.model_name,
        "dropout_probability": pred.dropout_probability,
        "dropout_probability_pct": round(pred.dropout_probability * 100, 2),
        "risk_category": pred.risk_category,
        "predicted_sgpa": pred.predicted_sgpa,
        "pass_fail_prediction_available": False,
        "contributing_factors": json.loads(pred.contributing_factors_json or "[]"),
        "suggested_interventions": json.loads(pred.suggested_interventions_json or "[]"),
        "causation_disclaimer": "Contributing factors reflect statistical model sensitivity and do not prove causation.",
        "created_at": pred.created_at.isoformat() if pred.created_at else None,
    }


def serialize_student_for_teacher(student: Student, include_history: bool = False) -> dict[str, Any]:
    rec = student.latest_academic_record()
    pred = student.latest_prediction()
    payload: dict[str, Any] = student.to_profile_dict()
    payload["academic"] = rec.to_dict() if rec else None
    payload["latest_prediction"] = serialize_prediction(pred)
    payload["open_interventions_count"] = sum(
        1 for n in student.intervention_notes if n.status != "Resolved"
    )
    if include_history:
        # Chronological history (oldest -> newest) for Chart.js improvement tracking
        payload["academic_history"] = [r.to_dict() for r in reversed(student.academic_records)]
        payload["prediction_history"] = [
            serialize_prediction(p) for p in reversed(student.predictions)
        ]
        payload["intervention_notes"] = [n.to_dict() for n in student.intervention_notes]
    return payload


def update_student_academic_metrics(
    student: Student, payload: dict[str, Any], actor_user_id: int
) -> dict[str, Any]:
    cleaned = validate_academic_payload(payload)
    semester = cleaned.get("semester", student.current_semester)
    student.current_semester = semester

    rec = AcademicRecord(
        student_db_id=student.id,
        semester=semester,
        attendance_pct=cleaned["attendance_pct"],
        previous_sem_sgpa=cleaned["previous_sem_sgpa"],
        current_sem_sgpa=cleaned["current_sem_sgpa"],
        current_cgpa=cleaned["current_cgpa"],
        active_backlogs=cleaned["active_backlogs"],
        backlogs_cleared=cleaned["backlogs_cleared"],
        failed_subjects_last_sem=cleaned["failed_subjects_last_sem"],
        internal_marks_pct=cleaned["internal_marks_pct"],
        assignment_completion_pct=cleaned["assignment_completion_pct"],
        study_hours_per_week=cleaned["study_hours_per_week"],
        lms_login_days_per_month=cleaned["lms_login_days_per_month"],
        library_visits_per_month=cleaned["library_visits_per_month"],
        mentor_meetings_last_sem=cleaned["mentor_meetings_last_sem"],
        fee_payment_status=cleaned["fee_payment_status"],
        scholarship_status=cleaned["scholarship_status"],
        commute_distance_km=cleaned["commute_distance_km"],
        hostel_status=cleaned["hostel_status"],
        internet_access=cleaned["internet_access"],
        updated_by_user_id=actor_user_id,
    )
    db.session.add(rec)
    db.session.flush()

    ml_input = rec.to_ml_feature_dict(student)
    drop_pred = predict_dropout(ml_input)
    perf_pred = predict_performance(ml_input)

    pred = Prediction(
        student_db_id=student.id,
        generated_by_user_id=actor_user_id,
        model_name=drop_pred["model_name"],
        model_version="prototype-v1",
        dropout_probability=drop_pred["dropout_probability"],
        risk_category=drop_pred["risk_category"],
        predicted_sgpa=perf_pred.get("predicted_current_sem_sgpa"),
        contributing_factors_json=json.dumps(drop_pred["contributing_factors"]),
        suggested_interventions_json=json.dumps(drop_pred["suggested_interventions"]),
        feature_snapshot_json=json.dumps(ml_input),
    )
    db.session.add(pred)
    db.session.commit()
    return serialize_student_for_teacher(student, include_history=True)


def add_intervention_note(
    teacher: Teacher, student: Student, payload: dict[str, Any], actor_user_id: int
) -> InterventionNote:
    note_text = str(payload.get("note") or "").strip()
    if not note_text:
        raise ValueError("Intervention note text is required.")

    note = InterventionNote(
        student_db_id=student.id,
        teacher_id=teacher.id,
        author_user_id=actor_user_id,
        category=str(payload.get("category") or "Academic Advising").strip(),
        note=note_text,
        action_plan=str(payload.get("action_plan") or "").strip() or None,
        follow_up_date=str(payload.get("follow_up_date") or "").strip() or None,
        status=str(payload.get("status") or "Open").strip(),
    )
    db.session.add(note)

    # Optional constructive student-safe feedback notice (strictly no dropout terminology)
    student_feedback = str(payload.get("student_feedback") or "").strip()
    if student_feedback:
        db.session.add(
            Notification(
                student_db_id=student.id,
                sender_user_id=actor_user_id,
                title=f"Mentor Feedback from {teacher.user.full_name if teacher.user else 'Faculty'}",
                message=student_feedback,
                notice_type="Mentor Feedback",
            )
        )

    db.session.commit()
    return note
