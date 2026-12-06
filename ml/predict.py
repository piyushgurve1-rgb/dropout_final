"""Inference, input validation, risk categorization, and explainability module."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from config import Config

REQUIRED_DROPOUT_NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "attendance_pct": (0.0, 100.0),
    "previous_sem_sgpa": (0.0, 10.0),
    "current_sem_sgpa": (0.0, 10.0),
    "current_cgpa": (0.0, 10.0),
    "active_backlogs": (0.0, 30.0),
    "failed_subjects_last_sem": (0.0, 20.0),
    "internal_marks_pct": (0.0, 100.0),
    "assignment_completion_pct": (0.0, 100.0),
    "study_hours_per_week": (0.0, 100.0),
    "lms_login_days_per_month": (0.0, 31.0),
    "library_visits_per_month": (0.0, 60.0),
    "mentor_meetings_last_sem": (0.0, 30.0),
    "commute_distance_km": (0.0, 150.0),
}


@lru_cache(maxsize=2)
def load_dropout_artifacts(
    model_path: str = Config.MODEL_PATH,
    metadata_path: str = Config.MODEL_METADATA_PATH,
) -> tuple[Any, dict[str, Any]]:
    """Load trained dropout pipeline and metadata from disk."""
    m_path = Path(model_path)
    meta_path = Path(metadata_path)
    if not m_path.exists() or not meta_path.exists():
        raise FileNotFoundError(
            f"Trained dropout model artifacts not found at {m_path} / {meta_path}. Run python -m ml.train_model first."
        )
    pipeline = joblib.load(m_path)
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    return pipeline, metadata


@lru_cache(maxsize=2)
def load_performance_artifacts(
    model_path: str = Config.PERFORMANCE_MODEL_PATH,
    metadata_path: str = Config.PERFORMANCE_METADATA_PATH,
) -> tuple[Any, dict[str, Any]] | None:
    """Load optional SGPA performance estimation pipeline and metadata."""
    m_path = Path(model_path)
    meta_path = Path(metadata_path)
    if not m_path.exists() or not meta_path.exists():
        return None
    return joblib.load(m_path), json.loads(meta_path.read_text(encoding="utf-8"))


def classify_risk(
    probability: float,
    low_threshold: float = Config.RISK_LOW_THRESHOLD,
    high_threshold: float = Config.RISK_HIGH_THRESHOLD,
) -> str:
    """Classify dropout probability into Low, Moderate, or High risk using configurable thresholds."""
    if probability < low_threshold:
        return "Low Risk"
    if probability <= high_threshold:
        return "Moderate Risk"
    return "High Risk"


def validate_dropout_input(payload: dict[str, Any], metadata: dict[str, Any]) -> dict[str, Any]:
    """Validate and coerce prediction payload strictly against trained model features."""
    required_features: list[str] = metadata["features"]
    missing = [f for f in required_features if f not in payload or payload[f] is None or str(payload[f]).strip() == ""]
    if missing:
        raise ValueError(f"Missing required model feature(s): {', '.join(missing)}")

    cleaned: dict[str, Any] = {}
    for num_col in metadata["numeric_features"]:
        try:
            val = float(payload[num_col])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Feature '{num_col}' must be a valid number.") from exc
        if pd.isna(val) or val == float("inf") or val == float("-inf"):
            raise ValueError(f"Feature '{num_col}' must be finite.")
        low, high = REQUIRED_DROPOUT_NUMERIC_RANGES.get(num_col, (0.0, 1e6))
        if val < low or val > high:
            raise ValueError(f"Feature '{num_col}' ({val}) must be between {low} and {high}.")
        cleaned[num_col] = val

    cat_choices: dict[str, list[str]] = metadata.get("categorical_choices", {})
    for cat_col in metadata["categorical_features"]:
        val = str(payload[cat_col]).strip()
        allowed = cat_choices.get(cat_col)
        if allowed and val not in allowed:
            raise ValueError(f"Invalid value '{val}' for '{cat_col}'. Allowed: {', '.join(allowed)}")
        cleaned[cat_col] = val

    return cleaned


def _compute_contributing_factors(
    pipeline: Any,
    cleaned_row: dict[str, Any],
    base_prob: float,
    metadata: dict[str, Any],
) -> list[dict[str, Any]]:
    """Estimate per-student contributing factors by single-feature baseline perturbation.

    Reports statistical sensitivity relative to training medians; does not prove causation.
    """
    baselines = metadata.get("feature_baselines", {})
    features = metadata["features"]
    impacts: list[dict[str, Any]] = []

    perturbed_rows: list[dict[str, Any]] = []
    perturbed_names: list[str] = []

    for col in metadata["numeric_features"]:
        if col not in baselines:
            continue
        med = float(baselines[col]["median"])
        row_copy = dict(cleaned_row)
        if abs(float(row_copy[col]) - med) < 1e-6:
            continue
        row_copy[col] = med
        perturbed_rows.append(row_copy)
        perturbed_names.append(col)

    if perturbed_rows:
        df_pert = pd.DataFrame(perturbed_rows)[features]
        probs = pipeline.predict_proba(df_pert)[:, 1]
        for col, pert_prob in zip(perturbed_names, probs):
            delta = base_prob - float(pert_prob)
            if abs(delta) >= 0.005:
                impacts.append(
                    {
                        "feature": col,
                        "value": cleaned_row[col],
                        "baseline_median": baselines[col]["median"],
                        "probability_delta": round(delta, 4),
                        "direction": "increases_risk" if delta > 0 else "reduces_risk",
                    }
                )

    impacts.sort(key=lambda item: abs(item["probability_delta"]), reverse=True)
    return impacts[:5]


def _suggest_interventions(
    risk_category: str,
    cleaned: dict[str, Any],
    factors: list[dict[str, Any]],
) -> list[str]:
    """Generate practical academic support recommendations based on risk and indicators."""
    suggestions: list[str] = []
    if cleaned["attendance_pct"] < 75:
        suggestions.append("Schedule weekly attendance check-ins and identify barriers to class participation.")
    if cleaned["active_backlogs"] >= 1 or cleaned["failed_subjects_last_sem"] >= 1:
        suggestions.append("Assign targeted remedial coaching and backlog-clearance study plan.")
    if cleaned["current_sem_sgpa"] < 6.0 or cleaned["internal_marks_pct"] < 45:
        suggestions.append("Arrange faculty academic advising and structured peer tutoring for core subjects.")
    if cleaned["assignment_completion_pct"] < 70 or cleaned["lms_login_days_per_month"] < 8:
        suggestions.append("Monitor coursework deadlines and LMS engagement bi-weekly.")
    if cleaned["fee_payment_status"] in ("Pending", "Partially Paid"):
        suggestions.append("Connect student with financial aid / scholarship counselling desk.")
    if cleaned["mentor_meetings_last_sem"] < 1:
        suggestions.append("Initiate proactive 1-on-1 faculty mentor session.")

    if not suggestions:
        if risk_category == "High Risk":
            suggestions.append("Conduct comprehensive faculty mentor review within 7 days.")
        elif risk_category == "Moderate Risk":
            suggestions.append("Schedule mid-semester academic check-in with assigned faculty mentor.")
        else:
            suggestions.append("Maintain regular academic monitoring and positive reinforcement.")
    return suggestions


def predict_dropout(
    payload: dict[str, Any],
    low_threshold: float = Config.RISK_LOW_THRESHOLD,
    high_threshold: float = Config.RISK_HIGH_THRESHOLD,
) -> dict[str, Any]:
    """Run validated dropout risk prediction for a single student record."""
    pipeline, metadata = load_dropout_artifacts()
    cleaned = validate_dropout_input(payload, metadata)
    df_row = pd.DataFrame([cleaned])[metadata["features"]]

    prob = float(pipeline.predict_proba(df_row)[0, 1])
    risk_category = classify_risk(prob, low_threshold=low_threshold, high_threshold=high_threshold)
    binary_flag = int(prob >= float(metadata.get("selected_threshold", 0.5)))
    factors = _compute_contributing_factors(pipeline, cleaned, prob, metadata)
    interventions = _suggest_interventions(risk_category, cleaned, factors)

    return {
        "dropout_probability": round(prob, 4),
        "dropout_probability_pct": round(prob * 100, 2),
        "risk_category": risk_category,
        "model_alert_flag": binary_flag,
        "decision_threshold": metadata.get("selected_threshold"),
        "risk_cutoffs": {
            "low_below": low_threshold,
            "high_above": high_threshold,
            "prototype_notice": "Initial prototype thresholds; not validated institutional cutoffs.",
        },
        "contributing_factors": factors,
        "suggested_interventions": interventions,
        "causation_disclaimer": metadata.get(
            "causation_disclaimer",
            "Contributing factors reflect statistical model sensitivity and do not prove causation.",
        ),
        "model_name": metadata.get("selected_model"),
    }


def predict_performance(payload: dict[str, Any]) -> dict[str, Any]:
    """Estimate current-semester SGPA using pre-result indicators; pass/fail explicitly unavailable."""
    loaded = load_performance_artifacts()
    if loaded is None:
        return {
            "sgpa_prediction_available": False,
            "pass_fail_prediction_available": False,
            "message": "Performance estimation model has not been trained yet.",
        }
    pipeline, metadata = loaded
    required = metadata["features"]
    missing = [f for f in required if f not in payload or payload[f] is None or str(payload[f]).strip() == ""]
    if missing:
        raise ValueError(f"Missing required performance feature(s): {', '.join(missing)}")

    cleaned: dict[str, Any] = {}
    for col in metadata["numeric_features"]:
        val = float(payload[col])
        low, high = REQUIRED_DROPOUT_NUMERIC_RANGES.get(col, (0.0, 1e6))
        if val < low or val > high:
            raise ValueError(f"Feature '{col}' ({val}) must be between {low} and {high}.")
        cleaned[col] = val
    for col in metadata["categorical_features"]:
        cleaned[col] = str(payload[col]).strip()

    df_row = pd.DataFrame([cleaned])[required]
    pred_sgpa = float(pipeline.predict(df_row)[0])
    pred_sgpa = max(0.0, min(10.0, pred_sgpa))

    return {
        "sgpa_prediction_available": True,
        "predicted_current_sem_sgpa": round(pred_sgpa, 2),
        "pass_fail_prediction_available": False,
        "pass_fail_notice": "Pass/Fail prediction is unavailable because the dataset contains no verified pass/fail labels.",
        "model_name": metadata.get("selected_model"),
        "limitations": metadata.get("limitations"),
    }
