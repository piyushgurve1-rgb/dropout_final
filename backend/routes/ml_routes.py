"""Machine Learning REST APIs for dropout prediction, SGPA estimation, metadata, and health."""
from __future__ import annotations

import json
from flask import Blueprint, current_app, jsonify, request

from backend.auth.security import get_current_user, role_required
from backend.models.schema import Prediction, Student, db
from backend.services.teacher_service import get_teacher_for_user, teacher_can_access_student
from ml.predict import (
    load_dropout_artifacts,
    load_performance_artifacts,
    predict_dropout,
    predict_performance,
)

ml_bp = Blueprint("ml", __name__)


def _resolve_feature_payload(user, data: dict) -> tuple[dict, Student | None, tuple | None]:
    """Resolve 19 model features from direct input or a scoped student_db_id."""
    student_obj = None
    student_db_id = data.get("student_db_id")

    if student_db_id is not None:
        student_obj = db.session.get(Student, int(student_db_id))
        if student_obj is None:
            return {}, None, (jsonify({"error": "Student not found."}), 404)
        if user.role == "teacher":
            teacher = get_teacher_for_user(user.id)
            if teacher is None or not teacher_can_access_student(teacher, student_obj.id):
                return {}, None, (jsonify({"error": "Forbidden: student outside assigned teacher scope."}), 403)
        rec = student_obj.latest_academic_record()
        if rec is None:
            return {}, None, (jsonify({"error": "Student has no academic record yet."}), 400)
        base_features = rec.to_ml_feature_dict(student_obj)
        # Allow simulation overrides if supplied alongside student_db_id
        for k, v in data.items():
            if k in base_features and v is not None and str(v).strip() != "":
                base_features[k] = v
        return base_features, student_obj, None

    return data, None, None


@ml_bp.post("/api/ml/predict-dropout")
@role_required("admin", "teacher")
def api_predict_dropout():
    """Run dropout probability prediction (strictly blocked for students)."""
    user = get_current_user()
    assert user is not None
    data = request.get_json(silent=True) or {}

    features_payload, student_obj, err_resp = _resolve_feature_payload(user, data)
    if err_resp is not None:
        return err_resp

    low_thr = float(current_app.config.get("RISK_LOW_THRESHOLD", 0.35))
    high_thr = float(current_app.config.get("RISK_HIGH_THRESHOLD", 0.65))

    try:
        result = predict_dropout(features_payload, low_threshold=low_thr, high_threshold=high_thr)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 503

    if student_obj is not None and data.get("save", True):
        perf_sgpa = None
        try:
            perf_res = predict_performance(features_payload)
            perf_sgpa = perf_res.get("predicted_current_sem_sgpa")
        except Exception:
            perf_sgpa = None
        db.session.add(
            Prediction(
                student_db_id=student_obj.id,
                generated_by_user_id=user.id,
                model_name=result["model_name"],
                model_version="prototype-v1",
                dropout_probability=result["dropout_probability"],
                risk_category=result["risk_category"],
                predicted_sgpa=perf_sgpa,
                contributing_factors_json=json.dumps(result["contributing_factors"]),
                suggested_interventions_json=json.dumps(result["suggested_interventions"]),
                feature_snapshot_json=json.dumps(features_payload),
            )
        )
        db.session.commit()

    return jsonify(result), 200


@ml_bp.post("/api/ml/predict-performance")
@role_required("admin", "teacher")
def api_predict_performance():
    """Estimate current SGPA when supported; pass/fail explicitly marked unavailable."""
    user = get_current_user()
    assert user is not None
    data = request.get_json(silent=True) or {}

    features_payload, _, err_resp = _resolve_feature_payload(user, data)
    if err_resp is not None:
        return err_resp

    try:
        result = predict_performance(features_payload)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result), 200


@ml_bp.get("/api/ml/metadata")
@role_required("admin", "teacher")
def api_ml_metadata():
    """Expose trained model schema, evaluation metrics, thresholds, and notices."""
    try:
        _, metadata = load_dropout_artifacts()
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 503

    perf_loaded = load_performance_artifacts()
    perf_meta = perf_loaded[1] if perf_loaded else None

    return jsonify(
        {
            "dropout_model": {
                "selected_model": metadata.get("selected_model"),
                "selected_threshold": metadata.get("selected_threshold"),
                "features": metadata.get("features"),
                "numeric_features": metadata.get("numeric_features"),
                "categorical_features": metadata.get("categorical_features"),
                "categorical_choices": metadata.get("categorical_choices"),
                "programme_specializations": metadata.get("programme_specializations"),
                "test_metrics": metadata.get("test_metrics"),
                "dataset_notice": metadata.get("dataset_notice"),
                "causation_disclaimer": metadata.get("causation_disclaimer"),
                "risk_thresholds": {
                    "low_below": current_app.config["RISK_LOW_THRESHOLD"],
                    "high_above": current_app.config["RISK_HIGH_THRESHOLD"],
                    "prototype_notice": "Initial prototype thresholds; not validated institutional cutoffs.",
                },
            },
            "performance_model": perf_meta,
        }
    ), 200


@ml_bp.get("/api/ml/health")
@role_required("admin", "teacher")
def api_ml_health():
    """Verify trained ML pipelines can be loaded and are ready for inference."""
    try:
        _, meta = load_dropout_artifacts()
        perf = load_performance_artifacts()
        return jsonify(
            {
                "status": "ready",
                "dropout_model_loaded": True,
                "selected_model": meta.get("selected_model"),
                "sgpa_estimator_loaded": perf is not None,
                "pass_fail_prediction_available": False,
            }
        ), 200
    except FileNotFoundError as exc:
        return jsonify({"status": "unavailable", "error": str(exc)}), 503
