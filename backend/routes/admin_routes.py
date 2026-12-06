"""Admin REST APIs and dashboard page route."""
from __future__ import annotations

from flask import Blueprint, Response, jsonify, render_template, request

from backend.auth.security import get_current_user, role_required
from backend.models.schema import (
    Notification,
    Programme,
    Student,
    Teacher,
    TeacherStudentAssignment,
    User,
    db,
)
from backend.services.admin_service import (
    create_student_record,
    export_students_csv,
    get_admin_dashboard_stats,
    serialize_student_admin,
    update_student_record,
)

admin_bp = Blueprint("admin", __name__)


@admin_bp.get("/admin")
@role_required("admin")
def admin_dashboard_page():
    return render_template("admin_dashboard.html")


@admin_bp.get("/api/admin/dashboard")
@role_required("admin")
def admin_dashboard_stats():
    return jsonify(get_admin_dashboard_stats()), 200


@admin_bp.get("/api/admin/students")
@role_required("admin")
def list_students():
    q = (request.args.get("q") or "").strip().lower()
    programme = (request.args.get("programme") or "").strip()
    risk = (request.args.get("risk") or "").strip()

    query = Student.query
    if programme:
        query = query.filter(Student.programme == programme)
    students = query.order_by(Student.id.desc()).all()

    results = []
    for st in students:
        item = serialize_student_admin(st)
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


@admin_bp.post("/api/admin/students")
@role_required("admin")
def create_student():
    actor = get_current_user()
    assert actor is not None
    payload = request.get_json(silent=True) or {}
    try:
        student = create_student_record(payload, actor.id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "Student record created successfully.", "student": serialize_student_admin(student)}), 201


@admin_bp.get("/api/admin/students/<int:student_db_id>")
@role_required("admin")
def get_student(student_db_id: int):
    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    data = serialize_student_admin(student)
    data["academic_history"] = [r.to_dict() for r in student.academic_records]
    data["intervention_notes"] = [n.to_dict() for n in student.intervention_notes]
    return jsonify({"student": data}), 200


@admin_bp.put("/api/admin/students/<int:student_db_id>")
@role_required("admin")
def update_student(student_db_id: int):
    actor = get_current_user()
    assert actor is not None
    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    payload = request.get_json(silent=True) or {}
    try:
        updated = update_student_record(student, payload, actor.id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "Student record updated.", "student": serialize_student_admin(updated)}), 200


@admin_bp.delete("/api/admin/students/<int:student_db_id>")
@role_required("admin")
def delete_student(student_db_id: int):
    student = db.session.get(Student, student_db_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    linked_user = student.user
    db.session.delete(student)
    if linked_user is not None:
        db.session.delete(linked_user)
    db.session.commit()
    return jsonify({"message": "Student record deleted."}), 200


@admin_bp.get("/api/admin/teachers")
@role_required("admin")
def list_teachers():
    teachers = Teacher.query.order_by(Teacher.id.desc()).all()
    return jsonify({"teachers": [t.to_dict() for t in teachers]}), 200


@admin_bp.post("/api/admin/teachers")
@role_required("admin")
def create_teacher():
    payload = request.get_json(silent=True) or {}
    full_name = str(payload.get("full_name") or "").strip()
    username = str(payload.get("username") or "").strip().lower()
    email = str(payload.get("email") or "").strip().lower()
    employee_id = str(payload.get("employee_id") or "").strip()
    department = str(payload.get("department") or "").strip()
    designation = str(payload.get("designation") or "Assistant Professor").strip()
    phone = str(payload.get("phone") or "").strip()
    password = str(payload.get("password") or "Teacher@123")
    can_view_all = bool(payload.get("can_view_all_students", False))

    if not all([full_name, username, email, employee_id, department]):
        return jsonify({"error": "Full name, username, email, employee ID, and department are required."}), 400
    if len(password) < 8:
        return jsonify({"error": "Teacher password must be at least 8 characters."}), 400
    if User.query.filter((User.username == username) | (User.email == email)).first():
        return jsonify({"error": "Username or email is already registered."}), 400
    if Teacher.query.filter_by(employee_id=employee_id).first():
        return jsonify({"error": f"Employee ID '{employee_id}' already exists."}), 400

    user = User(username=username, email=email, role="teacher", full_name=full_name, is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    teacher = Teacher(
        user_id=user.id,
        employee_id=employee_id,
        department=department,
        designation=designation,
        phone=phone,
        can_view_all_students=can_view_all,
    )
    db.session.add(teacher)
    db.session.commit()
    return jsonify({"message": "Teacher created successfully.", "teacher": teacher.to_dict()}), 201


@admin_bp.put("/api/admin/teachers/<int:teacher_id>")
@role_required("admin")
def update_teacher(teacher_id: int):
    teacher = db.session.get(Teacher, teacher_id)
    if teacher is None:
        return jsonify({"error": "Teacher not found."}), 404
    payload = request.get_json(silent=True) or {}

    if "full_name" in payload and teacher.user:
        teacher.user.full_name = str(payload["full_name"]).strip() or teacher.user.full_name
    if "email" in payload and teacher.user:
        new_email = str(payload["email"]).strip().lower()
        if new_email and new_email != teacher.user.email:
            if User.query.filter_by(email=new_email).first():
                return jsonify({"error": "Email already in use."}), 400
            teacher.user.email = new_email
    if "department" in payload:
        teacher.department = str(payload["department"]).strip() or teacher.department
    if "designation" in payload:
        teacher.designation = str(payload["designation"]).strip() or teacher.designation
    if "phone" in payload:
        teacher.phone = str(payload["phone"]).strip()
    if "can_view_all_students" in payload:
        teacher.can_view_all_students = bool(payload["can_view_all_students"])
    if "is_active" in payload and teacher.user:
        teacher.user.is_active = bool(payload["is_active"])

    db.session.commit()
    return jsonify({"message": "Teacher updated.", "teacher": teacher.to_dict()}), 200


@admin_bp.delete("/api/admin/teachers/<int:teacher_id>")
@role_required("admin")
def delete_teacher(teacher_id: int):
    teacher = db.session.get(Teacher, teacher_id)
    if teacher is None:
        return jsonify({"error": "Teacher not found."}), 404
    user = teacher.user
    db.session.delete(teacher)
    if user is not None:
        db.session.delete(user)
    db.session.commit()
    return jsonify({"message": "Teacher deleted."}), 200


@admin_bp.get("/api/admin/programmes")
@role_required("admin")
def list_programmes():
    progs = Programme.query.order_by(Programme.programme_name.asc(), Programme.specialization.asc()).all()
    return jsonify({"programmes": [p.to_dict() for p in progs]}), 200


@admin_bp.post("/api/admin/programmes")
@role_required("admin")
def create_programme():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("programme_name") or "").strip()
    spec = str(payload.get("specialization") or "").strip()
    code = str(payload.get("branch_code") or "").strip()
    duration = int(payload.get("duration_years") or 3)

    if not name or not spec:
        return jsonify({"error": "Programme name and specialization are required."}), 400
    if Programme.query.filter_by(programme_name=name, specialization=spec).first():
        return jsonify({"error": f"Programme '{name} - {spec}' already exists."}), 400

    prog = Programme(
        programme_name=name,
        specialization=spec,
        branch_code=code or f"{name.replace('.', '').upper()}-{spec[:4].upper()}",
        duration_years=duration,
        is_active=True,
    )
    db.session.add(prog)
    db.session.commit()
    return jsonify({"message": "Programme added.", "programme": prog.to_dict()}), 201


@admin_bp.put("/api/admin/programmes/<int:prog_id>")
@role_required("admin")
def update_programme(prog_id: int):
    prog = db.session.get(Programme, prog_id)
    if prog is None:
        return jsonify({"error": "Programme not found."}), 404
    payload = request.get_json(silent=True) or {}
    if "branch_code" in payload:
        prog.branch_code = str(payload["branch_code"]).strip()
    if "duration_years" in payload:
        prog.duration_years = int(payload["duration_years"])
    if "is_active" in payload:
        prog.is_active = bool(payload["is_active"])
    db.session.commit()
    return jsonify({"message": "Programme updated.", "programme": prog.to_dict()}), 200


@admin_bp.delete("/api/admin/programmes/<int:prog_id>")
@role_required("admin")
def delete_programme(prog_id: int):
    prog = db.session.get(Programme, prog_id)
    if prog is None:
        return jsonify({"error": "Programme not found."}), 404
    db.session.delete(prog)
    db.session.commit()
    return jsonify({"message": "Programme deleted."}), 200


@admin_bp.get("/api/admin/assignments")
@role_required("admin")
def list_assignments():
    rows = TeacherStudentAssignment.query.order_by(TeacherStudentAssignment.id.desc()).all()
    items = []
    for a in rows:
        items.append(
            {
                "id": a.id,
                "teacher_id": a.teacher_id,
                "teacher_name": a.teacher.user.full_name if a.teacher and a.teacher.user else None,
                "employee_id": a.teacher.employee_id if a.teacher else None,
                "student_db_id": a.student_db_id,
                "student_id": a.student.student_id if a.student else None,
                "student_name": a.student.full_name if a.student else None,
                "programme": a.student.programme if a.student else None,
                "assigned_at": a.assigned_at.isoformat() if a.assigned_at else None,
            }
        )
    return jsonify({"assignments": items}), 200


@admin_bp.post("/api/admin/assignments")
@role_required("admin")
def assign_student():
    actor = get_current_user()
    assert actor is not None
    payload = request.get_json(silent=True) or {}
    teacher_id = payload.get("teacher_id")
    student_db_id = payload.get("student_db_id")

    if not teacher_id or not student_db_id:
        return jsonify({"error": "Both teacher_id and student_db_id are required."}), 400

    teacher = db.session.get(Teacher, int(teacher_id))
    student = db.session.get(Student, int(student_db_id))
    if not teacher or not student:
        return jsonify({"error": "Teacher or student not found."}), 404

    existing = TeacherStudentAssignment.query.filter_by(
        teacher_id=teacher.id, student_db_id=student.id
    ).first()
    if existing:
        return jsonify({"message": "Student is already assigned to this teacher.", "assignment_id": existing.id}), 200

    assignment = TeacherStudentAssignment(
        teacher_id=teacher.id,
        student_db_id=student.id,
        assigned_by_user_id=actor.id,
    )
    db.session.add(assignment)
    db.session.commit()
    return jsonify({"message": "Student assigned to teacher successfully.", "assignment_id": assignment.id}), 201


@admin_bp.delete("/api/admin/assignments/<int:assignment_id>")
@role_required("admin")
def remove_assignment(assignment_id: int):
    row = db.session.get(TeacherStudentAssignment, assignment_id)
    if row is None:
        return jsonify({"error": "Assignment not found."}), 404
    db.session.delete(row)
    db.session.commit()
    return jsonify({"message": "Assignment removed."}), 200


@admin_bp.get("/api/admin/users")
@role_required("admin")
def list_users():
    q = (request.args.get("q") or "").strip().lower()
    role = (request.args.get("role") or "").strip().lower()
    query = User.query
    if role:
        query = query.filter(User.role == role)
    users = query.order_by(User.id.desc()).all()
    if q:
        users = [
            u for u in users
            if q in f"{u.username} {u.full_name} {u.email}".lower()
        ]
    return jsonify({"users": [u.to_dict() for u in users], "total": len(users)}), 200


@admin_bp.patch("/api/admin/users/<int:user_id>/status")
@role_required("admin")
def toggle_user_status(user_id: int):
    actor = get_current_user()
    assert actor is not None
    target = db.session.get(User, user_id)
    if target is None:
        return jsonify({"error": "User not found."}), 404
    if target.id == actor.id:
        return jsonify({"error": "Administrators cannot deactivate their own account."}), 400

    payload = request.get_json(silent=True) or {}
    if "is_active" not in payload:
        return jsonify({"error": "Field 'is_active' is required."}), 400

    target.is_active = bool(payload["is_active"])
    if target.student_profile:
        target.student_profile.is_active = target.is_active
    db.session.commit()
    return jsonify({"message": "User account status updated.", "user": target.to_dict()}), 200


@admin_bp.post("/api/admin/notices")
@role_required("admin")
def publish_notice():
    actor = get_current_user()
    assert actor is not None
    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title") or "").strip()
    message = str(payload.get("message") or "").strip()
    student_db_id = payload.get("student_db_id")

    if not title or not message:
        return jsonify({"error": "Notice title and message are required."}), 400

    notice = Notification(
        student_db_id=int(student_db_id) if student_db_id else None,
        sender_user_id=actor.id,
        title=title,
        message=message,
        notice_type=str(payload.get("notice_type") or "Academic Notice"),
    )
    db.session.add(notice)
    db.session.commit()
    return jsonify({"message": "Academic notice published.", "notice": notice.to_dict()}), 201


@admin_bp.get("/api/admin/reports/export")
@role_required("admin")
def export_report_csv():
    students = Student.query.filter_by(is_active=True).order_by(Student.student_id.asc()).all()
    csv_body = export_students_csv(students)
    return Response(
        csv_body,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=college_academic_risk_report.csv"},
    )


@admin_bp.patch("/api/admin/profile")
@role_required("admin")
def update_admin_profile():
    actor = get_current_user()
    assert actor is not None
    payload = request.get_json(silent=True) or {}
    full_name = str(payload.get("full_name") or "").strip()
    email = str(payload.get("email") or "").strip().lower()

    if not full_name:
        return jsonify({"error": "Full name cannot be empty."}), 400
    if len(full_name) > 150:
        return jsonify({"error": "Full name must be 150 characters or fewer."}), 400

    actor.full_name = full_name
    if email and email != actor.email:
        if "@" not in email or "." not in email.split("@")[-1]:
            return jsonify({"error": "Please provide a valid email address."}), 400
        if User.query.filter(User.email == email, User.id != actor.id).first():
            return jsonify({"error": "Email is already used by another account."}), 400
        actor.email = email

    db.session.commit()
    return jsonify({"message": "Admin profile updated.", "user": actor.to_dict()}), 200
