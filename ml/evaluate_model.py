"""Model evaluation helpers for dropout classification and performance regression."""
from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)


def compute_classification_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute comprehensive binary classification metrics at a given probability threshold."""
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "confusion_matrix": {
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
            "matrix": [[tn, fp], [fn, tp]],
        },
        "classification_report": classification_report(
            y_true,
            y_pred,
            target_names=["Continued (0)", "Dropped Out (1)"],
            digits=4,
            zero_division=0,
        ),
    }


def select_best_threshold(
    y_val: np.ndarray,
    val_prob: np.ndarray,
    min_recall: float = 0.65,
) -> dict[str, Any]:
    """Select an operating threshold on validation data only.

    Prioritizes F1-score among thresholds meeting minimum dropout recall;
    falls back to best overall F1 if none meet min_recall.
    """
    candidates = np.round(np.linspace(0.15, 0.85, 71), 2)
    best_meeting_recall: dict[str, Any] | None = None
    best_overall_f1: dict[str, Any] | None = None

    for thr in candidates:
        metrics = compute_classification_metrics(y_val, val_prob, threshold=float(thr))
        if best_overall_f1 is None or metrics["f1_score"] > best_overall_f1["f1_score"]:
            best_overall_f1 = metrics
        if metrics["recall"] >= min_recall:
            if best_meeting_recall is None or metrics["f1_score"] > best_meeting_recall["f1_score"]:
                best_meeting_recall = metrics

    return best_meeting_recall if best_meeting_recall is not None else best_overall_f1  # type: ignore[return-value]


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute regression evaluation metrics for SGPA estimation."""
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(root_mean_squared_error(y_true, y_pred)), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
    }
