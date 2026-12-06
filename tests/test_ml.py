"""Tests for ML training outputs, validation, risk categorization, and inference."""
from pathlib import Path
import json

import pytest

from config import Config
from ml.predict import (
    classify_risk,
    load_dropout_artifacts,
    load_performance_artifacts,
    predict_dropout,
    predict_performance,
    validate_dropout_input,
)


def _sample_student_payload() -> dict:
    return {
        "programme": "B.Tech",
        "specialization": "CSE",
        "attendance_pct": 82.5,
        "previous_sem_sgpa": 7.4,
        "current_sem_sgpa": 7.6,
        "current_cgpa": 7.5,
        "active_backlogs": 0,
        "failed_subjects_last_sem": 0,
        "internal_marks_pct": 74.0,
        "assignment_completion_pct": 88.0,
        "study_hours_per_week": 14.0,
        "lms_login_days_per_month": 18,
        "library_visits_per_month": 5,
        "mentor_meetings_last_sem": 2,
        "fee_payment_status": "Paid",
        "scholarship_status": "No",
        "commute_distance_km": 8.0,
        "hostel_status": "Hostel",
        "internet_access": "Reliable",
    }


def _high_risk_student_payload() -> dict:
    return {
        "programme": "B.Tech",
        "specialization": "Mechanical",
        "attendance_pct": 42.0,
        "previous_sem_sgpa": 4.5,
        "current_sem_sgpa": 3.8,
        "current_cgpa": 4.2,
        "active_backlogs": 4,
        "failed_subjects_last_sem": 3,
        "internal_marks_pct": 34.0,
        "assignment_completion_pct": 35.0,
        "study_hours_per_week": 3.0,
        "lms_login_days_per_month": 2,
        "library_visits_per_month": 0,
        "mentor_meetings_last_sem": 0,
        "fee_payment_status": "Pending",
        "scholarship_status": "No",
        "commute_distance_km": 32.0,
        "hostel_status": "Day Scholar",
        "internet_access": "Limited",
    }


def test_trained_artifacts_and_metadata_exist():
    assert Path(Config.MODEL_PATH).exists()
    assert Path(Config.MODEL_METADATA_PATH).exists()
    assert Path(Config.PERFORMANCE_MODEL_PATH).exists()
    assert Path(Config.PERFORMANCE_METADATA_PATH).exists()
    assert Path(Config.REPORTS_DIR, "model_evaluation.txt").exists()

    meta = json.loads(Path(Config.MODEL_METADATA_PATH).read_text(encoding="utf-8"))
    for forbidden in ("student_id", "outcome_status", "dropout_within_12_months", "semester_at_prediction"):
        assert forbidden not in meta["features"]
    assert "synthetic" in meta["dataset_notice"].lower()
    assert "roc_auc" in meta["test_metrics"]
    assert "pr_auc" in meta["test_metrics"]


def test_classify_risk_thresholds():
    assert classify_risk(0.12) == "Low Risk"
    assert classify_risk(0.3499) == "Low Risk"
    assert classify_risk(0.35) == "Moderate Risk"
    assert classify_risk(0.65) == "Moderate Risk"
    assert classify_risk(0.6501) == "High Risk"


def test_validate_dropout_input_rejects_bad_inputs():
    _, meta = load_dropout_artifacts()

    missing_payload = _sample_student_payload()
    del missing_payload["attendance_pct"]
    with pytest.raises(ValueError, match="Missing required model feature"):
        validate_dropout_input(missing_payload, meta)

    range_payload = _sample_student_payload()
    range_payload["attendance_pct"] = 125.0
    with pytest.raises(ValueError, match="must be between"):
        validate_dropout_input(range_payload, meta)

    cat_payload = _sample_student_payload()
    cat_payload["fee_payment_status"] = "Waived"
    with pytest.raises(ValueError, match="Invalid value"):
        validate_dropout_input(cat_payload, meta)


def test_predict_dropout_returns_valid_structure():
    low_res = predict_dropout(_sample_student_payload())
    high_res = predict_dropout(_high_risk_student_payload())

    for res in (low_res, high_res):
        assert 0.0 <= res["dropout_probability"] <= 1.0
        assert res["risk_category"] in ("Low Risk", "Moderate Risk", "High Risk")
        assert isinstance(res["contributing_factors"], list)
        assert isinstance(res["suggested_interventions"], list) and len(res["suggested_interventions"]) >= 1
        assert "causation" in res["causation_disclaimer"].lower()

    assert high_res["dropout_probability"] > low_res["dropout_probability"]


def test_predict_performance_explicitly_blocks_pass_fail():
    loaded = load_performance_artifacts()
    assert loaded is not None
    res = predict_performance(_sample_student_payload())
    assert res["sgpa_prediction_available"] is True
    assert res["pass_fail_prediction_available"] is False
    assert 0.0 <= res["predicted_current_sem_sgpa"] <= 10.0
