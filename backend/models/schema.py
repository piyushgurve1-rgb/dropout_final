"""SQLAlchemy ORM database models for Student Performance and Dropout Risk System."""
from __future__ import annotations

from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(db.Model):
    """System user account supporting Admin, Teacher, and Student roles."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)  # admin | teacher | student
    full_name = db.Column(db.String(150), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    teacher_profile = db.relationship(
        "Teacher", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    student_profile = db.relationship(
        "Student", back_populates="user", uselist=False
    )

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "full_name": self.full_name,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Programme(db.Model):
    """Academic programme and specialization/branch catalog."""

    __tablename__ = "programmes"

    id = db.Column(db.Integer, primary_key=True)
    programme_name = db.Column(db.String(80), nullable=False, index=True)
    specialization = db.Column(db.String(120), nullable=False)
    branch_code = db.Column(db.String(40), nullable=True)
    duration_years = db.Column(db.Integer, default=3, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("programme_name", "specialization", name="uq_programme_specialization"),
    )

    students = db.relationship("Student", back_populates="programme_ref")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "programme_name": self.programme_name,
            "specialization": self.specialization,
            "branch_code": self.branch_code,
            "duration_years": self.duration_years,
            "is_active": self.is_active,
        }


class Teacher(db.Model):
    """Faculty/mentor profile linked to a teacher User account."""

    __tablename__ = "teachers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    department = db.Column(db.String(120), nullable=False)
    designation = db.Column(db.String(100), default="Assistant Professor", nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    can_view_all_students = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="teacher_profile")
    assignments = db.relationship(
        "TeacherStudentAssignment", back_populates="teacher", cascade="all, delete-orphan"
    )
    intervention_notes = db.relationship("InterventionNote", back_populates="teacher")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "employee_id": self.employee_id,
            "full_name": self.user.full_name if self.user else None,
            "username": self.user.username if self.user else None,
            "email": self.user.email if self.user else None,
            "is_active": self.user.is_active if self.user else False,
            "department": self.department,
            "designation": self.designation,
            "phone": self.phone,
            "can_view_all_students": self.can_view_all_students,
            "assigned_student_count": len(self.assignments),
        }


class Student(db.Model):
    """Student registration record separated from ML model feature history."""

    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True)
    student_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    mobile_number = db.Column(db.String(20), nullable=False)
    programme_id = db.Column(db.Integer, db.ForeignKey("programmes.id", ondelete="SET NULL"), nullable=True)
    programme = db.Column(db.String(80), nullable=False, index=True)
    specialization = db.Column(db.String(120), nullable=False)
    branch = db.Column(db.String(120), nullable=False)
    admission_year = db.Column(db.Integer, nullable=False)
    current_semester = db.Column(db.Integer, default=2, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="student_profile")
    programme_ref = db.relationship("Programme", back_populates="students")
    academic_records = db.relationship(
        "AcademicRecord",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="desc(AcademicRecord.recorded_at), desc(AcademicRecord.id)",
    )
    assignments = db.relationship(
        "TeacherStudentAssignment", back_populates="student", cascade="all, delete-orphan"
    )
    predictions = db.relationship(
        "Prediction",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="desc(Prediction.created_at), desc(Prediction.id)",
    )
    intervention_notes = db.relationship(
        "InterventionNote",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="desc(InterventionNote.created_at), desc(InterventionNote.id)",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="desc(Notification.created_at), desc(Notification.id)",
    )

    def latest_academic_record(self) -> AcademicRecord | None:
        return self.academic_records[0] if self.academic_records else None

    def latest_prediction(self) -> Prediction | None:
        return self.predictions[0] if self.predictions else None

    def to_profile_dict(self) -> dict:
        """Return safe registration/profile fields without internal risk analytics."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "student_id": self.student_id,
            "full_name": self.full_name,
            "email": self.email,
            "mobile_number": self.mobile_number,
            "programme_id": self.programme_id,
            "programme": self.programme,
            "specialization": self.specialization,
            "branch": self.branch,
            "admission_year": self.admission_year,
            "current_semester": self.current_semester,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AcademicRecord(db.Model):
    """Time-stamped academic, engagement, and support metrics for a student."""

    __tablename__ = "academic_records"

    id = db.Column(db.Integer, primary_key=True)
    student_db_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    semester = db.Column(db.Integer, default=2, nullable=False)
    attendance_pct = db.Column(db.Float, nullable=False)
    previous_sem_sgpa = db.Column(db.Float, nullable=False)
    current_sem_sgpa = db.Column(db.Float, nullable=False)
    current_cgpa = db.Column(db.Float, nullable=False)
    active_backlogs = db.Column(db.Integer, default=0, nullable=False)
    backlogs_cleared = db.Column(db.Integer, default=0, nullable=False)
    failed_subjects_last_sem = db.Column(db.Integer, default=0, nullable=False)
    internal_marks_pct = db.Column(db.Float, nullable=False)
    assignment_completion_pct = db.Column(db.Float, nullable=False)
    study_hours_per_week = db.Column(db.Float, nullable=False)
    lms_login_days_per_month = db.Column(db.Integer, nullable=False)
    library_visits_per_month = db.Column(db.Integer, nullable=False)
    mentor_meetings_last_sem = db.Column(db.Integer, nullable=False)
    fee_payment_status = db.Column(db.String(30), nullable=False)
    scholarship_status = db.Column(db.String(20), nullable=False)
    commute_distance_km = db.Column(db.Float, nullable=False)
    hostel_status = db.Column(db.String(30), nullable=False)
    internet_access = db.Column(db.String(30), nullable=False)
    updated_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = db.relationship("Student", back_populates="academic_records")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "student_db_id": self.student_db_id,
            "semester": self.semester,
            "attendance_pct": self.attendance_pct,
            "previous_sem_sgpa": self.previous_sem_sgpa,
            "current_sem_sgpa": self.current_sem_sgpa,
            "current_cgpa": self.current_cgpa,
            "active_backlogs": self.active_backlogs,
            "backlogs_cleared": self.backlogs_cleared,
            "failed_subjects_last_sem": self.failed_subjects_last_sem,
            "internal_marks_pct": self.internal_marks_pct,
            "assignment_completion_pct": self.assignment_completion_pct,
            "study_hours_per_week": self.study_hours_per_week,
            "lms_login_days_per_month": self.lms_login_days_per_month,
            "library_visits_per_month": self.library_visits_per_month,
            "mentor_meetings_last_sem": self.mentor_meetings_last_sem,
            "fee_payment_status": self.fee_payment_status,
            "scholarship_status": self.scholarship_status,
            "commute_distance_km": self.commute_distance_km,
            "hostel_status": self.hostel_status,
            "internet_access": self.internet_access,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
        }

    def to_ml_feature_dict(self, student: Student) -> dict:
        """Extract strictly the 19 features expected by the trained ML dropout model."""
        return {
            "programme": student.programme,
            "specialization": student.specialization,
            "attendance_pct": self.attendance_pct,
            "previous_sem_sgpa": self.previous_sem_sgpa,
            "current_sem_sgpa": self.current_sem_sgpa,
            "current_cgpa": self.current_cgpa,
            "active_backlogs": self.active_backlogs,
            "failed_subjects_last_sem": self.failed_subjects_last_sem,
            "internal_marks_pct": self.internal_marks_pct,
            "assignment_completion_pct": self.assignment_completion_pct,
            "study_hours_per_week": self.study_hours_per_week,
            "lms_login_days_per_month": self.lms_login_days_per_month,
            "library_visits_per_month": self.library_visits_per_month,
            "mentor_meetings_last_sem": self.mentor_meetings_last_sem,
            "fee_payment_status": self.fee_payment_status,
            "scholarship_status": self.scholarship_status,
            "commute_distance_km": self.commute_distance_km,
            "hostel_status": self.hostel_status,
            "internet_access": self.internet_access,
        }


class TeacherStudentAssignment(db.Model):
    """Mapping assigning students to faculty mentors/teachers."""

    __tablename__ = "teacher_student_assignments"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False, index=True)
    student_db_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("teacher_id", "student_db_id", name="uq_teacher_student"),
    )

    teacher = db.relationship("Teacher", back_populates="assignments")
    student = db.relationship("Student", back_populates="assignments")


class Prediction(db.Model):
    """Stored dropout and performance predictions (never exposed to students)."""

    __tablename__ = "predictions"

    id = db.Column(db.Integer, primary_key=True)
    student_db_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    generated_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    model_name = db.Column(db.String(80), nullable=False)
    model_version = db.Column(db.String(80), nullable=True)
    dropout_probability = db.Column(db.Float, nullable=False)
    risk_category = db.Column(db.String(30), nullable=False, index=True)
    predicted_sgpa = db.Column(db.Float, nullable=True)
    contributing_factors_json = db.Column(db.Text, nullable=True)
    suggested_interventions_json = db.Column(db.Text, nullable=True)
    feature_snapshot_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    student = db.relationship("Student", back_populates="predictions")


class InterventionNote(db.Model):
    """Faculty mentoring and intervention notes for a student."""

    __tablename__ = "intervention_notes"

    id = db.Column(db.Integer, primary_key=True)
    student_db_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    author_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    category = db.Column(db.String(60), default="Academic Advising", nullable=False)
    note = db.Column(db.Text, nullable=False)
    action_plan = db.Column(db.Text, nullable=True)
    follow_up_date = db.Column(db.String(30), nullable=True)
    status = db.Column(db.String(30), default="Open", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student = db.relationship("Student", back_populates="intervention_notes")
    teacher = db.relationship("Teacher", back_populates="intervention_notes")

    def to_dict(self) -> dict:
        author_name = (
            self.teacher.user.full_name
            if self.teacher and self.teacher.user
            else "Faculty / Admin"
        )
        return {
            "id": self.id,
            "student_db_id": self.student_db_id,
            "teacher_id": self.teacher_id,
            "author_name": author_name,
            "category": self.category,
            "note": self.note,
            "action_plan": self.action_plan,
            "follow_up_date": self.follow_up_date,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Notification(db.Model):
    """Academic notices and constructive feedback visible to students."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    student_db_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    sender_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notice_type = db.Column(db.String(40), default="Academic Notice", nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    student = db.relationship("Student", back_populates="notifications")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "student_db_id": self.student_db_id,
            "title": self.title,
            "message": self.message,
            "notice_type": self.notice_type,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
