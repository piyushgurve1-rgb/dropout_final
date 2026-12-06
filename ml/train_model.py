"""Train, tune, compare, and evaluate ML models on the synthetic student dataset.

Produces:
    - models/dropout_model.joblib
    - models/model_metadata.json
    - models/performance_model.joblib
    - models/performance_metadata.json
    - reports/model_evaluation.txt
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight

from config import Config
from ml.evaluate_model import (
    compute_classification_metrics,
    compute_regression_metrics,
    select_best_threshold,
)

RANDOM_STATE = 42

EXCLUDED_COLUMNS = [
    "student_id",
    "outcome_status",
    "dropout_within_12_months",
    "semester_at_prediction",
    "academic_year",
    "admission_year",
]

DROPOUT_NUMERIC_FEATURES = [
    "attendance_pct",
    "previous_sem_sgpa",
    "current_sem_sgpa",
    "current_cgpa",
    "active_backlogs",
    "failed_subjects_last_sem",
    "internal_marks_pct",
    "assignment_completion_pct",
    "study_hours_per_week",
    "lms_login_days_per_month",
    "library_visits_per_month",
    "mentor_meetings_last_sem",
    "commute_distance_km",
]

DROPOUT_CATEGORICAL_FEATURES = [
    "programme",
    "specialization",
    "fee_payment_status",
    "scholarship_status",
    "hostel_status",
    "internet_access",
]

DROPOUT_ALL_FEATURES = DROPOUT_NUMERIC_FEATURES + DROPOUT_CATEGORICAL_FEATURES

# Performance regression features: pre-result / continuous-assessment indicators only
# Excludes current_sem_sgpa (target), current_cgpa, active_backlogs, failed_subjects_last_sem, and dropout outcomes.
PERFORMANCE_NUMERIC_FEATURES = [
    "attendance_pct",
    "previous_sem_sgpa",
    "internal_marks_pct",
    "assignment_completion_pct",
    "study_hours_per_week",
    "lms_login_days_per_month",
    "library_visits_per_month",
    "mentor_meetings_last_sem",
    "commute_distance_km",
]

PERFORMANCE_CATEGORICAL_FEATURES = DROPOUT_CATEGORICAL_FEATURES
PERFORMANCE_ALL_FEATURES = PERFORMANCE_NUMERIC_FEATURES + PERFORMANCE_CATEGORICAL_FEATURES


def build_preprocessor(num_cols: list[str], cat_cols: list[str]) -> ColumnTransformer:
    """Build Scikit-learn ColumnTransformer for numeric and categorical features."""
    num_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    cat_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", num_pipe, num_cols),
            ("cat", cat_pipe, cat_cols),
        ],
        remainder="drop",
    )


def _extract_feature_importance(pipeline: Pipeline, feature_names: list[str]) -> list[dict[str, Any]]:
    """Extract global feature importances or absolute standardized coefficients."""
    model = pipeline.named_steps["classifier"]
    if hasattr(model, "feature_importances_"):
        raw = np.asarray(model.feature_importances_, dtype=float)
        kind = "impurity_importance"
    elif hasattr(model, "coef_"):
        raw = np.abs(np.asarray(model.coef_, dtype=float)).ravel()
        kind = "abs_coefficient"
    else:
        return []

    total = raw.sum() or 1.0
    pairs = sorted(
        zip(feature_names, raw / total),
        key=lambda item: item[1],
        reverse=True,
    )
    return [
        {"feature": name, "importance": round(float(val), 4), "type": kind}
        for name, val in pairs[:15]
    ]


def train_dropout_models(df: pd.DataFrame) -> dict[str, Any]:
    """Train and tune 5 classifiers using stratified 60/20/20 split and validation selection."""
    X = df[DROPOUT_ALL_FEATURES].copy()
    y = df["dropout_within_12_months"].astype(int).to_numpy()

    # Stratified 60% train, 20% validation, 20% untouched test
    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=RANDOM_STATE
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=0.25, stratify=y_train_val, random_state=RANDOM_STATE
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)

    model_specs: dict[str, tuple[Any, dict[str, list[Any]], bool]] = {
        "LogisticRegression": (
            LogisticRegression(class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE),
            {"classifier__C": [0.05, 0.1, 0.5, 1.0, 2.0, 5.0]},
            False,
        ),
        "DecisionTree": (
            DecisionTreeClassifier(class_weight="balanced", random_state=RANDOM_STATE),
            {
                "classifier__max_depth": [3, 4, 5, 6, 8, 10],
                "classifier__min_samples_leaf": [10, 20, 35, 50],
            },
            False,
        ),
        "RandomForest": (
            RandomForestClassifier(class_weight="balanced", random_state=RANDOM_STATE, n_jobs=-1),
            {
                "classifier__n_estimators": [120, 200, 300],
                "classifier__max_depth": [5, 7, 10, 14, None],
                "classifier__min_samples_leaf": [3, 5, 10, 20],
            },
            False,
        ),
        "GradientBoosting": (
            GradientBoostingClassifier(random_state=RANDOM_STATE),
            {
                "classifier__n_estimators": [100, 150, 200],
                "classifier__learning_rate": [0.03, 0.05, 0.1],
                "classifier__max_depth": [2, 3, 4],
                "classifier__subsample": [0.8, 1.0],
            },
            True,
        ),
        "HistGradientBoosting": (
            HistGradientBoostingClassifier(class_weight="balanced", random_state=RANDOM_STATE),
            {
                "classifier__max_iter": [100, 150, 200],
                "classifier__learning_rate": [0.03, 0.05, 0.1],
                "classifier__max_depth": [3, 5, 7],
                "classifier__min_samples_leaf": [15, 30, 50],
            },
            False,
        ),
    }

    comparison_results: list[dict[str, Any]] = []
    fitted_models: dict[str, tuple[Pipeline, dict[str, Any]]] = {}

    for name, (estimator, param_grid, needs_sample_weight) in model_specs.items():
        pipe = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor(DROPOUT_NUMERIC_FEATURES, DROPOUT_CATEGORICAL_FEATURES)),
                ("classifier", estimator),
            ]
        )

        total_combos = 1
        for vals in param_grid.values():
            total_combos *= len(vals)
        n_iter = min(10, total_combos)

        search = RandomizedSearchCV(
            estimator=pipe,
            param_distributions=param_grid,
            n_iter=n_iter,
            scoring="average_precision",
            cv=cv,
            random_state=RANDOM_STATE,
            n_jobs=-1,
            refit=True,
        )

        fit_kwargs: dict[str, Any] = {}
        if needs_sample_weight:
            # Sample weights computed strictly on training split only
            fit_kwargs["classifier__sample_weight"] = compute_sample_weight("balanced", y_train)

        search.fit(X_train, y_train, **fit_kwargs)
        best_pipe = search.best_estimator_

        val_prob = best_pipe.predict_proba(X_val)[:, 1]
        val_default = compute_classification_metrics(y_val, val_prob, threshold=0.5)
        val_tuned = select_best_threshold(y_val, val_prob, min_recall=0.65)

        comparison_results.append(
            {
                "model_name": name,
                "best_params": {k.replace("classifier__", ""): v for k, v in search.best_params_.items()},
                "cv_pr_auc": round(float(search.best_score_), 4),
                "val_roc_auc": val_tuned["roc_auc"],
                "val_pr_auc": val_tuned["pr_auc"],
                "val_f1_at_0_5": val_default["f1_score"],
                "val_recall_at_0_5": val_default["recall"],
                "val_precision_at_0_5": val_default["precision"],
                "val_selected_threshold": val_tuned["threshold"],
                "val_f1_at_selected_threshold": val_tuned["f1_score"],
                "val_recall_at_selected_threshold": val_tuned["recall"],
                "val_precision_at_selected_threshold": val_tuned["precision"],
            }
        )
        fitted_models[name] = (best_pipe, val_tuned)

    # Select best model by validation PR-AUC + F1 balance (never accuracy alone, never test set)
    comparison_results.sort(
        key=lambda r: (r["val_pr_auc"], r["val_f1_at_selected_threshold"], r["val_recall_at_selected_threshold"]),
        reverse=True,
    )
    best_row = comparison_results[0]
    best_name = best_row["model_name"]
    best_pipeline, best_val_metrics = fitted_models[best_name]
    selected_threshold = float(best_val_metrics["threshold"])

    # Final untouched test set evaluation
    test_prob = best_pipeline.predict_proba(X_test)[:, 1]
    test_metrics = compute_classification_metrics(y_test, test_prob, threshold=selected_threshold)

    # Fairness / programme-level error review on test set
    test_eval_df = X_test.copy()
    test_eval_df["y_true"] = y_test
    test_eval_df["y_prob"] = test_prob
    test_eval_df["y_pred"] = (test_prob >= selected_threshold).astype(int)
    programme_breakdown: dict[str, dict[str, Any]] = {}
    for prog, grp in test_eval_df.groupby("programme"):
        programme_breakdown[str(prog)] = {
            "count": int(len(grp)),
            "actual_dropouts": int(grp["y_true"].sum()),
            "predicted_dropouts": int(grp["y_pred"].sum()),
            "recall": round(float(recall_score_safe(grp["y_true"].to_numpy(), grp["y_pred"].to_numpy())), 4),
            "precision": round(float(precision_score_safe(grp["y_true"].to_numpy(), grp["y_pred"].to_numpy())), 4),
        }

    preprocessor = best_pipeline.named_steps["preprocessor"]
    transformed_names = list(preprocessor.get_feature_names_out())
    cleaned_names = [n.replace("num__", "").replace("cat__", "") for n in transformed_names]
    top_features = _extract_feature_importance(best_pipeline, cleaned_names)

    # Baseline medians and ranges for explanation context & validation
    feature_baselines = {
        col: {
            "median": round(float(X_train[col].median()), 4),
            "min": round(float(df[col].min()), 4),
            "max": round(float(df[col].max()), 4),
        }
        for col in DROPOUT_NUMERIC_FEATURES
    }
    categorical_choices = {
        col: sorted(df[col].dropna().astype(str).unique().tolist())
        for col in DROPOUT_CATEGORICAL_FEATURES
    }
    programme_specializations = (
        df.groupby("programme")["specialization"]
        .unique()
        .apply(lambda arr: sorted(arr.tolist()))
        .to_dict()
    )

    return {
        "pipeline": best_pipeline,
        "best_model_name": best_name,
        "selected_threshold": selected_threshold,
        "split_sizes": {"train": len(X_train), "validation": len(X_val), "test": len(X_test)},
        "comparison_results": comparison_results,
        "validation_metrics": best_val_metrics,
        "test_metrics": test_metrics,
        "programme_breakdown": programme_breakdown,
        "top_features": top_features,
        "feature_baselines": feature_baselines,
        "categorical_choices": categorical_choices,
        "programme_specializations": programme_specializations,
    }


def recall_score_safe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    return tp / (tp + fn) if (tp + fn) > 0 else 0.0


def precision_score_safe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    return tp / (tp + fp) if (tp + fp) > 0 else 0.0


def train_performance_model(df: pd.DataFrame) -> dict[str, Any]:
    """Train a separate regression model to estimate current_sem_sgpa from pre-result indicators.

    NOTE: No verified pass/fail label exists in the dataset, so pass/fail prediction is NOT trained.
    """
    X = df[PERFORMANCE_ALL_FEATURES].copy()
    y = df["current_sem_sgpa"].astype(float).to_numpy()
    strat_target = df["dropout_within_12_months"].astype(int).to_numpy()

    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X, y, test_size=0.20, stratify=strat_target, random_state=RANDOM_STATE
    )
    strat_tv, _ = train_test_split(
        strat_target, test_size=0.20, stratify=strat_target, random_state=RANDOM_STATE
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=0.25, stratify=strat_tv, random_state=RANDOM_STATE
    )

    candidates = {
        "Ridge": Ridge(alpha=1.0, random_state=RANDOM_STATE),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=150, max_depth=10, min_samples_leaf=5, random_state=RANDOM_STATE, n_jobs=-1
        ),
    }

    best_name = ""
    best_pipe: Pipeline | None = None
    best_val: dict[str, float] | None = None
    reg_results: list[dict[str, Any]] = []

    for name, reg in candidates.items():
        pipe = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor(PERFORMANCE_NUMERIC_FEATURES, PERFORMANCE_CATEGORICAL_FEATURES)),
                ("regressor", reg),
            ]
        )
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        metrics = compute_regression_metrics(y_val, val_pred)
        reg_results.append({"model_name": name, "val_metrics": metrics})
        if best_val is None or metrics["rmse"] < best_val["rmse"]:
            best_val = metrics
            best_name = name
            best_pipe = pipe

    assert best_pipe is not None
    test_pred = best_pipe.predict(X_test)
    test_metrics = compute_regression_metrics(y_test, test_pred)

    return {
        "pipeline": best_pipe,
        "best_model_name": best_name,
        "comparison": reg_results,
        "validation_metrics": best_val,
        "test_metrics": test_metrics,
    }


def run_training_pipeline(
    dataset_path: str | Path = Config.DATASET_PATH,
    model_path: str | Path = Config.MODEL_PATH,
    metadata_path: str | Path = Config.MODEL_METADATA_PATH,
    perf_model_path: str | Path = Config.PERFORMANCE_MODEL_PATH,
    perf_metadata_path: str | Path = Config.PERFORMANCE_METADATA_PATH,
    reports_dir: str | Path = Config.REPORTS_DIR,
) -> dict[str, Any]:
    """Execute full ML training, evaluation, and artifact persistence."""
    dataset_path = Path(dataset_path)
    model_path = Path(model_path)
    metadata_path = Path(metadata_path)
    perf_model_path = Path(perf_model_path)
    perf_metadata_path = Path(perf_metadata_path)
    reports_dir = Path(reports_dir)

    model_path.parent.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_excel(dataset_path, sheet_name="Student_Data")
    # Clean verification: ensure no duplicates and exact schema
    df = df.drop_duplicates(subset=["student_id"]).reset_index(drop=True)

    dropout_res = train_dropout_models(df)
    perf_res = train_performance_model(df)

    trained_at = datetime.now(timezone.utc).isoformat()

    joblib.dump(dropout_res["pipeline"], model_path)
    joblib.dump(perf_res["pipeline"], perf_model_path)

    metadata = {
        "model_type": "binary_dropout_classifier",
        "selected_model": dropout_res["best_model_name"],
        "trained_at_utc": trained_at,
        "dataset_notice": (
            "PROTOTYPE ONLY: Trained on Indian_College_Student_Dropout_Synthetic_5000.xlsx "
            "(5,000 synthetic simulated undergraduate records measured at end of Semester 2). "
            "Metrics reflect fit to the synthetic simulation, NOT validated real-world accuracy. "
            "Validation on actual institutional historical records is required before deployment."
        ),
        "target_column": "dropout_within_12_months",
        "excluded_columns": EXCLUDED_COLUMNS,
        "features": DROPOUT_ALL_FEATURES,
        "numeric_features": DROPOUT_NUMERIC_FEATURES,
        "categorical_features": DROPOUT_CATEGORICAL_FEATURES,
        "categorical_choices": dropout_res["categorical_choices"],
        "programme_specializations": dropout_res["programme_specializations"],
        "feature_baselines": dropout_res["feature_baselines"],
        "split_sizes": dropout_res["split_sizes"],
        "selected_threshold": dropout_res["selected_threshold"],
        "risk_thresholds_prototype": {
            "low_max_exclusive": Config.RISK_LOW_THRESHOLD,
            "moderate_range_inclusive": [Config.RISK_LOW_THRESHOLD, Config.RISK_HIGH_THRESHOLD],
            "high_min_exclusive": Config.RISK_HIGH_THRESHOLD,
            "note": "Initial prototype thresholds; not validated institutional cutoffs.",
        },
        "model_comparison_validation": dropout_res["comparison_results"],
        "validation_metrics": dropout_res["validation_metrics"],
        "test_metrics": dropout_res["test_metrics"],
        "programme_test_breakdown": dropout_res["programme_breakdown"],
        "top_global_features": dropout_res["top_features"],
        "causation_disclaimer": "Feature importance indicates statistical association in synthetic training data and does not prove causation.",
        "performance_module": {
            "pass_fail_prediction_available": False,
            "pass_fail_reason": "Dataset lacks legitimate verified semester pass/fail target labels; pass/fail predictions are not fabricated.",
            "sgpa_estimator_available": True,
            "sgpa_estimator_model": perf_res["best_model_name"],
            "sgpa_estimator_test_metrics": perf_res["test_metrics"],
        },
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    perf_metadata = {
        "model_type": "sgpa_estimation_regressor",
        "selected_model": perf_res["best_model_name"],
        "trained_at_utc": trained_at,
        "target_column": "current_sem_sgpa",
        "features": PERFORMANCE_ALL_FEATURES,
        "numeric_features": PERFORMANCE_NUMERIC_FEATURES,
        "categorical_features": PERFORMANCE_CATEGORICAL_FEATURES,
        "validation_metrics": perf_res["validation_metrics"],
        "test_metrics": perf_res["test_metrics"],
        "comparison": perf_res["comparison"],
        "pass_fail_prediction_available": False,
        "limitations": (
            "Estimated from same-semester synthetic continuous-assessment indicators "
            "(excluding current_cgpa and backlogs). Does not predict future-semester grades or verified pass/fail outcomes."
        ),
    }
    perf_metadata_path.write_text(json.dumps(perf_metadata, indent=2), encoding="utf-8")

    # Write human-readable evaluation report
    cm = dropout_res["test_metrics"]["confusion_matrix"]
    report_lines = [
        "======================================================================",
        "STUDENT DROPOUT RISK & PERFORMANCE MODEL EVALUATION REPORT",
        "======================================================================",
        f"Generated UTC: {trained_at}",
        f"Dataset: {dataset_path.name} (n = {len(df)}, synthetic)",
        "",
        "WARNING / PROTOTYPE LIMITATION:",
        "The training dataset is 100% synthetic (5,000 simulated Indian college",
        "undergraduate records at end of Semester 2). Reported evaluation metrics",
        "measure fit to the simulation and DO NOT guarantee real-world accuracy.",
        "Validation on real institutional cohort data is required before deployment.",
        "",
        "DATA SPLIT (STRATIFIED):",
        f"  Train: {dropout_res['split_sizes']['train']} | Validation: {dropout_res['split_sizes']['validation']} | Test (untouched): {dropout_res['split_sizes']['test']}",
        "",
        f"EXCLUDED FEATURES (Leakage / Metadata / Constant): {', '.join(EXCLUDED_COLUMNS)}",
        f"INPUT FEATURES ({len(DROPOUT_ALL_FEATURES)}): {', '.join(DROPOUT_ALL_FEATURES)}",
        "",
        "MODEL COMPARISON (VALIDATION SET):",
    ]
    for row in dropout_res["comparison_results"]:
        report_lines.append(
            f"  - {row['model_name']:22s} | CV PR-AUC={row['cv_pr_auc']:.4f} | "
            f"Val ROC-AUC={row['val_roc_auc']:.4f} | Val PR-AUC={row['val_pr_auc']:.4f} | "
            f"Thr={row['val_selected_threshold']:.2f} | Val Recall={row['val_recall_at_selected_threshold']:.4f} | "
            f"Val Precision={row['val_precision_at_selected_threshold']:.4f} | Val F1={row['val_f1_at_selected_threshold']:.4f}"
        )

    tm = dropout_res["test_metrics"]
    report_lines.extend(
        [
            "",
            f"SELECTED MODEL: {dropout_res['best_model_name']} (Threshold = {dropout_res['selected_threshold']:.2f} chosen on validation set)",
            "",
            "FINAL EVALUATION ON UNTOUCHED TEST SET:",
            f"  Accuracy  : {tm['accuracy']:.4f}",
            f"  Precision : {tm['precision']:.4f}",
            f"  Recall    : {tm['recall']:.4f}",
            f"  F1-score  : {tm['f1_score']:.4f}",
            f"  ROC-AUC   : {tm['roc_auc']:.4f}",
            f"  PR-AUC    : {tm['pr_auc']:.4f}",
            f"  Confusion Matrix: TN={cm['tn']}, FP={cm['fp']} (False Positives), FN={cm['fn']} (False Negatives), TP={cm['tp']}",
            "",
            "CLASSIFICATION REPORT (TEST SET):",
            tm["classification_report"],
            "PROGRAMME-LEVEL TEST BREAKDOWN:",
        ]
    )
    for prog, stats in dropout_res["programme_breakdown"].items():
        report_lines.append(
            f"  - {prog:8s}: n={stats['count']:3d}, actual_dropouts={stats['actual_dropouts']:2d}, "
            f"predicted_dropouts={stats['predicted_dropouts']:2d}, recall={stats['recall']:.4f}, precision={stats['precision']:.4f}"
        )

    report_lines.extend(
        [
            "",
            "SEPARATE PERFORMANCE PREDICTION MODULE:",
            "  Pass/Fail Prediction: UNAVAILABLE (no verified pass/fail label exists in dataset).",
            f"  SGPA Estimator Model: {perf_res['best_model_name']}",
            f"  SGPA Test Metrics   : MAE={perf_res['test_metrics']['mae']:.4f}, RMSE={perf_res['test_metrics']['rmse']:.4f}, R2={perf_res['test_metrics']['r2']:.4f}",
            "  Limitation: Predicts Semester 2 SGPA from same-semester continuous indicators (excluding CGPA/backlogs).",
        ]
    )

    eval_txt_path = reports_dir / "model_evaluation.txt"
    eval_txt_path.write_text("\n".join(report_lines), encoding="utf-8")

    return metadata


if __name__ == "__main__":
    meta = run_training_pipeline()
    print(f"Selected Dropout Model: {meta['selected_model']}")
    print(f"Test Metrics: {meta['test_metrics']}")
    print(f"Performance SGPA Metrics: {meta['performance_module']}")
