"""Idempotent database seeding service for prototype evaluation."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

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
from config import Config
from ml.predict import load_dropout_artifacts, predict_dropout, predict_performance

logger = logging.getLogger(__name__)

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Rohan", "Karthik", "Pranav", "Siddharth", "Arjun",
    "Diya", "Ananya", "Ishita", "Meera", "Priya", "Sneha", "Neha", "Kavya",
    "Harsh", "Yash", "Manish", "Nikhil", "Pooja", "Shruti", "Tanvi", "Riya",
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Kulkarni", "Nair", "Iyer", "Reddy", "Deshmukh",
    "Gupta", "Joshi", "Rao", "Singh", "Mehta", "Agarwal", "Chatterjee", "Bose",
]

DEFAULT_PROGRAMMES: dict[str, list[str]] = {
    "B.Com": ["Accounting", "General", "Taxation"],
    "B.Des": ["Communication Design", "Product Design"],
    "B.Pharm": ["Pharmacy"],
    "B.Sc": ["Biotechnology", "Chemistry", "Computer Science", "Mathematics", "Physics"],
    "B.Tech": ["AIML", "CSE", "Civil", "ECE", "Electrical", "IT", "Mechanical"],
    "BA": ["Economics", "English", "Political Science", "Psychology"],
    "BBA": ["Finance", "General", "Marketing"],
    "BCA": ["Cloud Computing", "Data Science", "General"],
}

DURATION_MAP = {
    "B.Tech": 4,
    "B.Des": 4,
    "B.Pharm": 4,
}


def _seed_programmes() -> dict[tuple[str, str], Programme]:
    meta_path = Path(Config.MODEL_METADATA_PATH)
    mapping = DEFAULT_PROGRAMMES
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        mapping = meta.get("programme_specializations", DEFAULT_PROGRAMMES)

    prog_lookup: dict[tuple[str, str], Programme] = {}
    for prog_name, specs in mapping.items():
        for spec in specs:
            existing = Programme.query.filter_by(programme_name=prog_name, specialization=spec).first()
            if existing is None:
                code = f"{prog_name.replace('.', '').upper()}-{spec[:4].upper()}"
                existing = Programme(
                    programme_name=prog_name,
                    specialization=spec,
                    branch_code=code,
                    duration_years=DURATION_MAP.get(prog_name, 3),
                    is_active=True,
                )
                db.session.add(existing)
                db.session.flush()
            prog_lookup[(prog_name, spec)] = existing
    return prog_lookup


def _get_or_create_user(username: str, email: str, role: str, full_name: str, password: str) -> tuple[User, bool]:
    existing = User.query.filter_by(username=username).first()
    if existing:
        return existing, False
    user = User(username=username, email=email, role=role, full_name=full_name, is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user, True


def seed_initial_data(sample_students: int = 80, run_predictions: bool = True) -> dict[str, int]:
    """Seed programmes, default Admin/Teacher/Student accounts, and sample cohort records."""
    prog_lookup = _seed_programmes()

    admin_user, _ = _get_or_create_user(
        "admin", "admin@college.edu", "admin", "Dr. Vikramaditya Rao (Admin)", "Admin@123"
    )

    t1_user, _ = _get_or_create_user(
        "teacher1", "ananya.sharma@college.edu", "teacher", "Dr. Ananya Sharma", "Teacher@123"
    )
    teacher1 = Teacher.query.filter_by(employee_id="EMP1001").first()
    if teacher1 is None:
        teacher1 = Teacher(
            user_id=t1_user.id,
            employee_id="EMP1001",
            department="Engineering & Computer Applications",
            designation="Associate Professor",
            phone="9820100001",
            can_view_all_students=False,
        )
        db.session.add(teacher1)
        db.session.flush()

    t2_user, _ = _get_or_create_user(
        "teacher2", "rajesh.kulkarni@college.edu", "teacher", "Prof. Rajesh Kulkarni", "Teacher@123"
    )
    teacher2 = Teacher.query.filter_by(employee_id="EMP1002").first()
    if teacher2 is None:
        teacher2 = Teacher(
            user_id=t2_user.id,
            employee_id="EMP1002",
            department="Science, Commerce & Management",
            designation="Assistant Professor",
            phone="9820100002",
            can_view_all_students=False,
        )
        db.session.add(teacher2)
        db.session.flush()

    # Global college notice (strictly academic — no dropout or risk terms)
    if Notification.query.filter_by(student_db_id=None).first() is None:
        db.session.add(
            Notification(
                student_db_id=None,
                sender_user_id=admin_user.id,
                title="Mid-Semester Attendance & Internal Assessment Reminder",
                message=(
                    "Students are advised to maintain at least 75% attendance and submit "
                    "pending coursework assignments before internal marks lock."
                ),
                notice_type="Academic Notice",
            )
        )

    students_added = 0
    if Student.query.count() == 0 and sample_students > 0:
        dataset_path = Path(Config.DATASET_PATH)
        if dataset_path.exists():
            df = pd.read_excel(dataset_path, sheet_name="Student_Data")
            # Ensure deterministic diverse sample prioritizing a B.Tech student first for student1/teacher1
            btech_first = df[df["programme"] == "B.Tech"].head(1)
            remaining_df = df.drop(btech_first.index).head(max(0, sample_students - len(btech_first)))
            sample_df = pd.concat([btech_first, remaining_df], ignore_index=True)

            models_ready = False
            if run_predictions:
                try:
                    load_dropout_artifacts()
                    models_ready = True
                except FileNotFoundError:
                    models_ready = False

            for idx, row in sample_df.iterrows():
                sid = str(row["student_id"]).strip()
                fname = FIRST_NAMES[idx % len(FIRST_NAMES)]
                lname = LAST_NAMES[(idx // len(FIRST_NAMES)) % len(LAST_NAMES)]
                full_name = f"{fname} {lname}"
                username = "student1" if idx == 0 else sid.lower()
                email = f"{sid.lower()}@student.college.edu"
                mobile = f"98{(10000000 + idx):08d}"

                s_user, _ = _get_or_create_user(username, email, "student", full_name, "Student@123")
                prog = str(row["programme"]).strip()
                spec = str(row["specialization"]).strip()
                prog_row = prog_lookup.get((prog, spec))

                student = Student(
                    user_id=s_user.id,
                    student_id=sid,
                    full_name=full_name,
                    email=email,
                    mobile_number=mobile,
                    programme_id=prog_row.id if prog_row else None,
                    programme=prog,
                    specialization=spec,
                    branch=f"{prog} - {spec}",
                    admission_year=int(row["admission_year"]),
                    current_semester=int(row.get("semester_at_prediction", 2)),
                    is_active=True,
                )
                db.session.add(student)
                db.session.flush()

                record = AcademicRecord(
                    student_db_id=student.id,
                    semester=student.current_semester,
                    attendance_pct=float(row["attendance_pct"]),
                    previous_sem_sgpa=float(row["previous_sem_sgpa"]),
                    current_sem_sgpa=float(row["current_sem_sgpa"]),
                    current_cgpa=float(row["current_cgpa"]),
                    active_backlogs=int(row["active_backlogs"]),
                    backlogs_cleared=1 if float(row["previous_sem_sgpa"]) >= 6.5 and int(row["active_backlogs"]) == 0 else 0,
                    failed_subjects_last_sem=int(row["failed_subjects_last_sem"]),
                    internal_marks_pct=float(row["internal_marks_pct"]),
                    assignment_completion_pct=float(row["assignment_completion_pct"]),
                    study_hours_per_week=float(row["study_hours_per_week"]),
                    lms_login_days_per_month=int(row["lms_login_days_per_month"]),
                    library_visits_per_month=int(row["library_visits_per_month"]),
                    mentor_meetings_last_sem=int(row["mentor_meetings_last_sem"]),
                    fee_payment_status=str(row["fee_payment_status"]).strip(),
                    scholarship_status=str(row["scholarship_status"]).strip(),
                    commute_distance_km=float(row["commute_distance_km"]),
                    hostel_status=str(row["hostel_status"]).strip(),
                    internet_access=str(row["internet_access"]).strip(),
                    updated_by_user_id=admin_user.id,
                )
                db.session.add(record)

                assigned_teacher = teacher1 if prog in ("B.Tech", "BCA", "B.Des") else teacher2
                db.session.add(
                    TeacherStudentAssignment(
                        teacher_id=assigned_teacher.id,
                        student_db_id=student.id,
                        assigned_by_user_id=admin_user.id,
                    )
                )

                if models_ready:
                    ml_payload = record.to_ml_feature_dict(student)
                    pred = predict_dropout(ml_payload)
                    perf = predict_performance(ml_payload)
                    db.session.add(
                        Prediction(
                            student_db_id=student.id,
                            generated_by_user_id=admin_user.id,
                            model_name=pred["model_name"],
                            model_version="prototype-v1",
                            dropout_probability=pred["dropout_probability"],
                            risk_category=pred["risk_category"],
                            predicted_sgpa=perf.get("predicted_current_sem_sgpa"),
                            contributing_factors_json=json.dumps(pred["contributing_factors"]),
                            suggested_interventions_json=json.dumps(pred["suggested_interventions"]),
                            feature_snapshot_json=json.dumps(ml_payload),
                        )
                    )
                    if pred["risk_category"] == "High Risk" and idx < 15:
                        db.session.add(
                            InterventionNote(
                                student_db_id=student.id,
                                teacher_id=assigned_teacher.id,
                                author_user_id=assigned_teacher.user_id,
                                category="Attendance & Academic Support",
                                note="Initial mentor check-in scheduled to review attendance and coursework progress.",
                                action_plan=pred["suggested_interventions"][0],
                                status="Open",
                            )
                        )
                students_added += 1

    db.session.commit()
    logger.info("Seeded database successfully (students added: %d).", students_added)
    return {
        "programmes": Programme.query.count(),
        "users": User.query.count(),
        "teachers": Teacher.query.count(),
        "students": Student.query.count(),
    }
