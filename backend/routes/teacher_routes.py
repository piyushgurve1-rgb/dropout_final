"""Teacher REST APIs and dashboard page route with strict student-scope enforcement."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from backend.auth.security import get_current_user, role_required
from backend.models.schema import InterventionNote, Notification, Student, db
from backend.services.teacher_service import (
    add_intervention_note,
    get_scoped_students,
    get_teacher_for_user,
    serialize_student_for_teacher,
    teacher_can_access_student,
    update_student_academic_metrics,
)

teacher_bp = Blueprint("teacher", __name__)


@teacher_bp.get("/teacher")
@role_required("teacher")
def teacher_dashboard_page():
    return render_template("teacher_dashboard.html")


@teacher_bp.get("/api/teacher/dashboard")
@role_required("teacher")
def teacher_dashboard_stats():
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not configured for this user."}), 404

    students = get_scoped_students(teacher)
    risk_counts = {"High Risk": 0, "Moderate Risk": 0, "Low Risk": 0, "Not Computed": 0}
    attendances: list[float] = []
    sgpas: list[float] = []
    open_notes = 0

    for st in students:
        pred = st.latest_prediction()
        cat = pred.risk_category if pred else "Not Computed"
        risk_counts[cat] = risk_counts.get(cat, 0) + 1
        rec = st.latest_academic_record()
        if rec:
            attendances.append(rec.attendance_pct)
            sgpas.append(rec.current_sem_sgpa)
        open_notes += sum(1 for n in st.intervention_notes if n.status != "Resolved")

    return jsonify(
        {
            "teacher": teacher.to_dict(),
            "summary": {
                "assigned_students": len(students),
                "high_risk": risk_counts["High Risk"],
                "moderate_risk": risk_counts["Moderate Risk"],
                "low_risk": risk_counts["Low Risk"],
                "avg_attendance_pct": round(sum(attendances) / len(attendances), 2) if attendances else 0.0,
                "avg_sgpa": round(sum(sgpas) / len(sgpas), 2) if sgpas else 0.0,
                "open_interventions": open_notes,
            },
            "risk_distribution": risk_counts,
        }
    ), 200


@teacher_bp.get("/api/teacher/students")
@role_required("teacher")
def list_assigned_students():
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    q = (request.args.get("q") or "").strip().lower()
    risk = (request.args.get("risk") or "").strip()
    programme = (request.args.get("programme") or "").strip()

    scoped = get_scoped_students(teacher)
    results = []
    for st in scoped:
        if programme and st.programme != programme:
            continue
        item = serialize_student_for_teacher(st, include_history=False)
        if q:
            haystack = f"{st.student_id} {st.full_name} {st.email} {st.programme} {st.specialization}".lower()
            if q not in haystack:
                continue
        if risk:
            pred_cat = item["latest_prediction"]["risk_category"] if item["latest_prediction"] else "Not Computed"
            if pred_cat != risk:
                continue
        results.append(item)

    return jsonify({"students": results, "total": len(results)}), 200


@teacher_bp.get("/api/teacher/students/<int:student_db_id>")
@role_required("teacher")
def get_student_detail(student_db_id: int):
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    if not teacher_can_access_student(teacher, student.id):
        return jsonify({"error": "Forbidden: student is outside your assigned mentoring scope."}), 403

    return jsonify({"student": serialize_student_for_teacher(student, include_history=True)}), 200


@teacher_bp.put("/api/teacher/students/<int:student_db_id>/academic")
@role_required("teacher")
def update_assigned_student_academic(student_db_id: int):
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    if not teacher_can_access_student(teacher, student.id):
        return jsonify({"error": "Forbidden: cannot modify records for unassigned students."}), 403

    payload = request.get_json(silent=True) or {}
    try:
        updated = update_student_academic_metrics(student, payload, user.id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "Academic record updated and risk refreshed.", "student": updated}), 200


@teacher_bp.post("/api/teacher/students/<int:student_db_id>/interventions")
@role_required("teacher")
def create_intervention(student_db_id: int):
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    if not teacher_can_access_student(teacher, student.id):
        return jsonify({"error": "Forbidden: cannot log interventions for unassigned students."}), 403

    payload = request.get_json(silent=True) or {}
    try:
        note = add_intervention_note(teacher, student, payload, user.id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "Intervention note recorded.", "intervention": note.to_dict()}), 201


@teacher_bp.patch("/api/teacher/interventions/<int:note_id>")
@role_required("teacher")
def update_intervention_status(note_id: int):
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    note = db.session.get(InterventionNote, note_id)
    if note is None:
        return jsonify({"error": "Intervention note not found."}), 404
    if not teacher_can_access_student(teacher, note.student_db_id):
        return jsonify({"error": "Forbidden: outside assigned mentoring scope."}), 403

    payload = request.get_json(silent=True) or {}
    status = str(payload.get("status") or "").strip()
    if status not in ("Open", "In Progress", "Resolved"):
        return jsonify({"error": "Status must be Open, In Progress, or Resolved."}), 400
    note.status = status
    db.session.commit()
    return jsonify({"message": "Intervention status updated.", "intervention": note.to_dict()}), 200


@teacher_bp.post("/api/teacher/students/<int:student_db_id>/notices")
@role_required("teacher")
def send_student_notice(student_db_id: int):
    """Send a constructive, student-safe feedback notice directly to an assigned student."""
    user = get_current_user()
    assert user is not None
    teacher = get_teacher_for_user(user.id)
    if teacher is None:
        return jsonify({"error": "Teacher profile not found."}), 404

    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    if not teacher_can_access_student(teacher, student.id):
        return jsonify({"error": "Forbidden: cannot send notices to unassigned students."}), 403

    payload = request.get_json(silent=True) or {}
    message = str(payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Feedback message is required."}), 400
    default_title = f"Mentor Feedback from {teacher.user.full_name if teacher.user else 'Faculty'}"
    title = str(payload.get("title") or default_title).strip() or default_title

    notice = Notification(
        student_db_id=student.id,
        sender_user_id=user.id,
        title=title,
        message=message,
        notice_type="Mentor Feedback",
    )
    db.session.add(notice)
    db.session.commit()
    return jsonify({"message": "Feedback sent to student portal.", "notice": notice.to_dict()}), 201
