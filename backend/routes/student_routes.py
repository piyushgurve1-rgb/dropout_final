"""Student REST APIs and dashboard page route (zero dropout risk exposure)."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template

from backend.auth.security import get_current_user, role_required
from backend.services.student_service import (
    get_student_dashboard_payload,
    get_student_for_user,
    mark_notice_read,
)

student_bp = Blueprint("student", __name__)


@student_bp.get("/student")
@role_required("student")
def student_dashboard_page():
    return render_template("student_dashboard.html")


@student_bp.get("/api/student/dashboard")
@role_required("student")
def student_dashboard():
    user = get_current_user()
    assert user is not None
    student = get_student_for_user(user.id)
    if student is None:
        return jsonify({"error": "Student profile not found."}), 404
    return jsonify(get_student_dashboard_payload(student)), 200


@student_bp.get("/api/student/profile")
@role_required("student")
def student_profile():
    user = get_current_user()
    assert user is not None
    student = get_student_for_user(user.id)
    if student is None:
        return jsonify({"error": "Student profile not found."}), 404
    return jsonify({"profile": student.to_profile_dict()}), 200


@student_bp.get("/api/student/academic-records")
@role_required("student")
def student_academic_records():
    user = get_current_user()
    assert user is not None
    student = get_student_for_user(user.id)
    if student is None:
        return jsonify({"error": "Student profile not found."}), 404
    return jsonify(
        {
            "latest_academic": student.latest_academic_record().to_dict()
            if student.latest_academic_record()
            else None,
            "academic_history": [r.to_dict() for r in reversed(student.academic_records)],
        }
    ), 200


@student_bp.get("/api/student/performance-analytics")
@role_required("student")
def student_performance_analytics():
    user = get_current_user()
    assert user is not None
    student = get_student_for_user(user.id)
    if student is None:
        return jsonify({"error": "Student profile not found."}), 404
    payload = get_student_dashboard_payload(student)
    return jsonify(
        {
            "academic_history": payload["academic_history"],
            "performance_outlook": payload["performance_outlook"],
            "improvement_suggestions": payload["improvement_suggestions"],
        }
    ), 200


@student_bp.post("/api/student/notices/<int:notice_id>/read")
@role_required("student")
def mark_student_notice_read(notice_id: int):
    user = get_current_user()
    assert user is not None
    student = get_student_for_user(user.id)
    if student is None:
        return jsonify({"error": "Student profile not found."}), 404
    notice = mark_notice_read(student, notice_id)
    if notice is None:
        return jsonify({"error": "Notice not found."}), 404
    return jsonify({"message": "Notice marked as read.", "notice": notice.to_dict()}), 200
