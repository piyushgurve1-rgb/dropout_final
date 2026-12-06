"""Dataset inspection, data quality checks, and Exploratory Data Analysis (EDA).

Generates:
    - reports/eda_report.png
    - reports/eda_summary.json
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from config import Config

EXCLUDED_COLUMNS = [
    "student_id",
    "outcome_status",
    "dropout_within_12_months",
    "semester_at_prediction",
    "academic_year",
    "admission_year",
]

TARGET_COLUMN = "dropout_within_12_months"


def compute_iqr_outliers(df: pd.DataFrame, cols: list[str]) -> dict[str, dict[str, Any]]:
    """Compute IQR outlier bounds and counts for numerical columns without altering valid tails."""
    outliers: dict[str, dict[str, Any]] = {}
    for col in cols:
        series = df[col].dropna()
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        count = int(((series < lower) | (series > upper)).sum())
        outliers[col] = {
            "q1": round(q1, 4),
            "q3": round(q3, 4),
            "iqr": round(iqr, 4),
            "lower_bound": round(lower, 4),
            "upper_bound": round(upper, 4),
            "outlier_count": count,
            "outlier_pct": round((count / len(series)) * 100, 2) if len(series) else 0.0,
            "min": round(float(series.min()), 4),
            "max": round(float(series.max()), 4),
        }
    return outliers


def run_eda(
    dataset_path: str | Path = Config.DATASET_PATH,
    reports_dir: str | Path = Config.REPORTS_DIR,
) -> dict[str, Any]:
    """Inspect all workbook sheets, analyze quality & outliers, and generate EDA visuals."""
    dataset_path = Path(dataset_path)
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    xl = pd.ExcelFile(dataset_path)
    sheets = xl.sheet_names
    df = pd.read_excel(dataset_path, sheet_name="Student_Data")
    col_guide = pd.read_excel(dataset_path, sheet_name="Column_Guide") if "Column_Guide" in sheets else None
    ds_summary = pd.read_excel(dataset_path, sheet_name="Dataset_Summary") if "Dataset_Summary" in sheets else None
    modeling_notes = pd.read_excel(dataset_path, sheet_name="Modeling_Notes") if "Modeling_Notes" in sheets else None

    missing_counts = {col: int(cnt) for col, cnt in df.isnull().sum().items()}
    exact_duplicates = int(df.duplicated().sum())
    duplicate_student_ids = int(df["student_id"].duplicated().sum()) if "student_id" in df.columns else 0
    constant_columns = [col for col in df.columns if df[col].nunique(dropna=False) <= 1]

    target_counts = df[TARGET_COLUMN].value_counts().to_dict()
    target_distribution = {
        "continued_0": int(target_counts.get(0, 0)),
        "dropped_out_1": int(target_counts.get(1, 0)),
        "dropout_rate_pct": round(float(df[TARGET_COLUMN].mean() * 100), 2),
    }

    # Verify outcome_status 1-to-1 correspondence with target
    outcome_matches_target = bool(
        ((df["outcome_status"] == "Dropped Out") == (df[TARGET_COLUMN] == 1)).all()
    )

    candidate_features = [c for c in df.columns if c not in EXCLUDED_COLUMNS]
    num_features = [c for c in candidate_features if pd.api.types.is_numeric_dtype(df[c])]
    cat_features = [c for c in candidate_features if not pd.api.types.is_numeric_dtype(df[c])]

    outliers = compute_iqr_outliers(df, num_features)
    correlations = {
        col: round(float(val), 4)
        for col, val in df[num_features + [TARGET_COLUMN]].corr()[TARGET_COLUMN].drop(TARGET_COLUMN).sort_values().items()
    }

    # Check if any legitimate pass/fail target exists in the dataset
    has_pass_fail_target = any(
        col in df.columns for col in ["pass_fail", "final_result", "semester_result", "passed"]
    )

    # Generate multi-panel EDA report figure
    sns.set_theme(style="whitegrid", palette="deep")
    fig, axes = plt.subplots(3, 2, figsize=(15, 16))
    fig.suptitle(
        "Exploratory Data Analysis — Synthetic Indian College Student Dataset (n = 5,000)\n"
        "[Prototype Synthetic Simulation — Not Actual Institutional Records]",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )

    # 1. Target distribution
    ax = axes[0, 0]
    counts = df[TARGET_COLUMN].value_counts().sort_index()
    bars = ax.bar(["Continued (0)", "Dropped Out (1)"], [counts.get(0, 0), counts.get(1, 0)], color=["#1e40af", "#dc2626"])
    ax.set_title("Target Distribution (dropout_within_12_months)")
    ax.set_ylabel("Student Count")
    for b in bars:
        h = b.get_height()
        ax.annotate(f"{int(h)} ({h/len(df)*100:.1f}%)", (b.get_x() + b.get_width() / 2, h), ha="center", va="bottom", fontsize=10)

    # 2. Dropout rate by Programme
    ax = axes[0, 1]
    prog_rates = df.groupby("programme")[TARGET_COLUMN].mean().sort_values(ascending=False) * 100
    sns.barplot(x=prog_rates.values, y=prog_rates.index, ax=ax, color="#2563eb")
    ax.set_title("Dropout Rate (%) by Programme")
    ax.set_xlabel("Dropout Rate (%)")
    ax.set_ylabel("Programme")

    # 3. Attendance distribution by outcome
    ax = axes[1, 0]
    sns.kdeplot(data=df, x="attendance_pct", hue="outcome_status", fill=True, common_norm=False, ax=ax, palette={"Continued": "#1e40af", "Dropped Out": "#dc2626"})
    ax.set_title("Attendance % Distribution by Outcome")
    ax.set_xlabel("Attendance (%)")

    # 4. Current Semester SGPA vs Outcome
    ax = axes[1, 1]
    sns.boxplot(data=df, x="outcome_status", y="current_sem_sgpa", hue="outcome_status", legend=False, ax=ax, palette={"Continued": "#3b82f6", "Dropped Out": "#ef4444"})
    ax.set_title("Current Semester SGPA by Outcome")
    ax.set_xlabel("Outcome Status")
    ax.set_ylabel("Current Semester SGPA (0-10)")

    # 5. Active Backlogs vs Dropout Rate
    ax = axes[2, 0]
    backlog_rates = df.groupby("active_backlogs")[TARGET_COLUMN].agg(["count", "mean"])
    backlog_rates["pct"] = backlog_rates["mean"] * 100
    sns.barplot(x=backlog_rates.index.astype(str), y=backlog_rates["pct"], ax=ax, color="#0f4c81")
    ax.set_title("Dropout Rate (%) by Active Backlogs")
    ax.set_xlabel("Active Backlogs")
    ax.set_ylabel("Dropout Rate (%)")

    # 6. Top numerical correlations with target
    ax = axes[2, 1]
    corr_series = pd.Series(correlations).sort_values()
    colors = ["#dc2626" if v > 0 else "#1e40af" for v in corr_series.values]
    ax.barh(corr_series.index, corr_series.values, color=colors)
    ax.axvline(0, color="#64748b", linewidth=1)
    ax.set_title("Pearson Correlation with Dropout Target")
    ax.set_xlabel("Correlation Coefficient")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    eda_img_path = reports_dir / "eda_report.png"
    fig.savefig(eda_img_path, dpi=150)
    plt.close(fig)

    summary = {
        "dataset_path": str(dataset_path),
        "sheets": sheets,
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "missing_values_total": int(sum(missing_counts.values())),
        "missing_by_column": missing_counts,
        "exact_duplicate_rows": exact_duplicates,
        "duplicate_student_ids": duplicate_student_ids,
        "constant_columns": constant_columns,
        "outcome_status_duplicates_target": outcome_matches_target,
        "excluded_columns": EXCLUDED_COLUMNS,
        "numeric_features": num_features,
        "categorical_features": cat_features,
        "target_distribution": target_distribution,
        "correlations_with_target": correlations,
        "outliers_iqr": outliers,
        "has_legitimate_pass_fail_target": has_pass_fail_target,
        "workbook_metadata": {
            "column_guide_rows": int(len(col_guide)) if col_guide is not None else 0,
            "dataset_summary": ds_summary.to_dict(orient="records") if ds_summary is not None else [],
            "modeling_notes": modeling_notes.to_dict(orient="records") if modeling_notes is not None else [],
        },
        "eda_plot_path": str(eda_img_path),
    }

    summary_path = reports_dir / "eda_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_eda()
    print(f"EDA complete: {result['rows']} rows, {result['columns']} cols")
    print(f"Target distribution: {result['target_distribution']}")
    print(f"Excluded columns: {result['excluded_columns']}")
    print(f"Numeric features ({len(result['numeric_features'])}): {result['numeric_features']}")
    print(f"Categorical features ({len(result['categorical_features'])}): {result['categorical_features']}")
    print(f"Saved plot: {result['eda_plot_path']}")
