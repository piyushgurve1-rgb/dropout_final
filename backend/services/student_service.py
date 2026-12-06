"""Student portal service strictly excluding all dropout risk and internal analytics."""
from __future__ import annotations

from typing import Any

from backend.models.schema import Notification, Student, db
from ml.predict import predict_performance


def get_student_for_user(user_id: int) -> Student | None:
    return Student.query.filter_by(user_id=user_id, is_active=True).first()


def _build_study_improvement_suggestions(rec_dict: dict[str, Any] | None) -> list[str]:
    """Generate positive, student-safe academic study tips without exposing risk scores."""
    if not rec_dict:
        return ["Keep attending classes regularly and stay in touch with your faculty mentor."]

    tips: list[str] = []
    if rec_dict["attendance_pct"] < 75:
        tips.append("Aim to raise class attendance above 75% to satisfy semester eligibility norms.")
    if rec_dict["assignment_completion_pct"] < 80:
        tips.append("Prioritize pending coursework assignments to strengthen continuous assessment scores.")
    if rec_dict["internal_marks_pct"] < 55:
        tips.append("Review weak topics early and join faculty office hours before internal exams.")
    if rec_dict["active_backlogs"] > 0:
        tips.append("Dedicate weekly revision blocks toward clearing your active backlog subject(s).")
    if rec_dict["study_hours_per_week"] < 10:
        tips.append("Try building a structured 10–14 hours/week self-study schedule.")
    if not tips:
        tips.append("Strong academic momentum—continue consistent attendance and coursework completion.")
    return tips


def get_student_dashboard_payload(student: Student) -> dict[str, Any]:
    """Return profile, academic records, progress series, SGPA estimate, and notices only."""
    latest = student.latest_academic_record()
    latest_dict = latest.to_dict() if latest else None

    mentors = [
        {
            "full_name": a.teacher.user.full_name,
            "email": a.teacher.user.email,
            "department": a.teacher.department,
        }
        for a in student.assignments
        if a.teacher and a.teacher.user
    ]

    sgpa_estimate: dict[str, Any] = {
        "sgpa_prediction_available": False,
        "pass_fail_prediction_available": False,
        "pass_fail_notice": "Pass/Fail outcome predictions are not available.",
    }
    if latest is not None:
        try:
            perf = predict_performance(latest.to_ml_feature_dict(student))
            sgpa_estimate = {
                "sgpa_prediction_available": perf.get("sgpa_prediction_available", False),
                "estimated_sgpa": perf.get("predicted_current_sem_sgpa"),
                "pass_fail_prediction_available": False,
                "pass_fail_notice": perf.get(
                    "pass_fail_notice",
                    "Pass/Fail prediction is unavailable because verified pass/fail labels are absent.",
                ),
                "limitations": perf.get("limitations"),
            }
        except Exception:
            pass

    # Chronological academic history for progress charts (strictly no prediction/risk records)
    history = [r.to_dict() for r in reversed(student.academic_records)]

    notices = (
        Notification.query.filter(
            (Notification.student_db_id == student.id) | (Notification.student_db_id.is_(None))
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )

    return {
        "profile": student.to_profile_dict(),
        "mentors": mentors,
        "latest_academic": latest_dict,
        "academic_history": history,
        "performance_outlook": sgpa_estimate,
        "improvement_suggestions": _build_study_improvement_suggestions(latest_dict),
        "notices": [n.to_dict() for n in notices],
    }


def mark_notice_read(student: Student, notice_id: int) -> Notification | None:
    notice = db.session.get(Notification, notice_id)
    if notice is None:
        return None
    if notice.student_db_id is not None and notice.student_db_id != student.id:
        return None
    notice.is_read = True
    db.session.commit()
    return notice
