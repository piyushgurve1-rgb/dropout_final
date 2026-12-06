"""Shared server-side validation for student registration and academic records."""
from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[0-9+\-\s]{10,15}$")

CATEGORICAL_OPTIONS: dict[str, tuple[str, ...]] = {
    "fee_payment_status": ("Paid", "Partially Paid", "Pending"),
    "scholarship_status": ("Yes", "No"),
    "hostel_status": ("Hostel", "Day Scholar"),
    "internet_access": ("Reliable", "Limited"),
}

NUMERIC_BOUNDS: dict[str, tuple[float, float, bool]] = {
    # field: (min, max, is_int)
    "admission_year": (2015, 2035, True),
    "current_semester": (1, 12, True),
    "attendance_pct": (0.0, 100.0, False),
    "previous_sem_sgpa": (0.0, 10.0, False),
    "current_sem_sgpa": (0.0, 10.0, False),
    "current_cgpa": (0.0, 10.0, False),
    "active_backlogs": (0, 30, True),
    "backlogs_cleared": (0, 30, True),
    "failed_subjects_last_sem": (0, 20, True),
    "internal_marks_pct": (0.0, 100.0, False),
    "assignment_completion_pct": (0.0, 100.0, False),
    "study_hours_per_week": (0.0, 100.0, False),
    "lms_login_days_per_month": (0, 31, True),
    "library_visits_per_month": (0, 60, True),
    "mentor_meetings_last_sem": (0, 30, True),
    "commute_distance_km": (0.0, 150.0, False),
}

REQUIRED_STUDENT_PROFILE_FIELDS = (
    "student_id",
    "full_name",
    "email",
    "mobile_number",
    "programme",
    "specialization",
    "branch",
    "admission_year",
    "current_semester",
)

REQUIRED_ACADEMIC_FIELDS = (
    "attendance_pct",
    "previous_sem_sgpa",
    "current_sem_sgpa",
    "current_cgpa",
    "active_backlogs",
    "backlogs_cleared",
    "failed_subjects_last_sem",
    "internal_marks_pct",
    "assignment_completion_pct",
    "study_hours_per_week",
    "lms_login_days_per_month",
    "library_visits_per_month",
    "mentor_meetings_last_sem",
    "fee_payment_status",
    "scholarship_status",
    "commute_distance_km",
    "hostel_status",
    "internet_access",
)


def _validate_numeric(payload: dict[str, Any], field: str) -> float | int:
    low, high, is_int = NUMERIC_BOUNDS[field]
    raw = payload.get(field)
    if raw is None or str(raw).strip() == "":
        raise ValueError(f"Field '{field}' is required.")
    try:
        num = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{field}' must be a valid number.") from exc
    if num != num or num in (float("inf"), float("-inf")):
        raise ValueError(f"Field '{field}' must be finite.")
    if num < low or num > high:
        raise ValueError(f"Field '{field}' must be between {low} and {high}.")
    if is_int:
        if not float(num).is_integer():
            raise ValueError(f"Field '{field}' must be a whole integer.")
        return int(num)
    return round(num, 2)


def validate_student_profile_payload(payload: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    """Validate personal and registration fields for creating/updating a student."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid JSON request body.")

    cleaned: dict[str, Any] = {}
    fields = (
        [f for f in REQUIRED_STUDENT_PROFILE_FIELDS if f in payload]
        if partial
        else list(REQUIRED_STUDENT_PROFILE_FIELDS)
    )

    for f in fields:
        if f in ("admission_year", "current_semester"):
            cleaned[f] = _validate_numeric(payload, f)
            continue
        val = str(payload.get(f) or "").strip()
        if not val:
            raise ValueError(f"Field '{f}' is required.")
        if f == "email" and not EMAIL_RE.match(val):
            raise ValueError("Please provide a valid email address.")
        if f == "mobile_number" and not MOBILE_RE.match(val):
            raise ValueError("Mobile number must contain 10 to 15 digits.")
        if f == "student_id" and len(val) < 3:
            raise ValueError("Student ID must be at least 3 characters.")
        cleaned[f] = val.lower() if f == "email" else val
    return cleaned


def validate_academic_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate all academic, engagement, and support fields."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid JSON request body.")

    cleaned: dict[str, Any] = {}
    for field in REQUIRED_ACADEMIC_FIELDS:
        if field in CATEGORICAL_OPTIONS:
            val = str(payload.get(field) or "").strip()
            allowed = CATEGORICAL_OPTIONS[field]
            if val not in allowed:
                raise ValueError(f"Field '{field}' must be one of: {', '.join(allowed)}.")
            cleaned[field] = val
        else:
            cleaned[field] = _validate_numeric(payload, field)

    if "semester" in payload and payload["semester"] is not None:
        cleaned["semester"] = _validate_numeric(
            {"current_semester": payload["semester"]}, "current_semester"
        )
    return cleaned
