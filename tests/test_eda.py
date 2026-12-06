"""Tests for dataset inspection and EDA outputs (Milestone 2)."""
from __future__ import annotations

from pathlib import Path

from ml.eda import EXCLUDED_COLUMNS, run_eda


def test_eda_runs_and_generates_artifacts(tmp_path):
    summary = run_eda(reports_dir=tmp_path)
    assert summary["rows"] == 5000
    assert summary["columns"] == 25
    assert summary["missing_values_total"] == 0
    assert summary["exact_duplicate_rows"] == 0
    assert summary["duplicate_student_ids"] == 0
    assert summary["outcome_status_duplicates_target"] is True
    assert "semester_at_prediction" in summary["constant_columns"]
    for col in ["student_id", "outcome_status", "dropout_within_12_months", "semester_at_prediction"]:
        assert col in EXCLUDED_COLUMNS
    assert (tmp_path / "eda_report.png").exists()
    assert (tmp_path / "eda_summary.json").exists()
