"""Central application and ML configuration."""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class Config:
    """Base configuration with secure defaults."""

    BASE_DIR = BASE_DIR
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-in-production-9f4e2a1c8b7d")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'instance' / 'database.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Configurable dropout risk classification thresholds (prototype defaults)
    # Low Risk: prob < RISK_LOW_THRESHOLD (35%)
    # Moderate Risk: RISK_LOW_THRESHOLD <= prob <= RISK_HIGH_THRESHOLD (35% - 65%)
    # High Risk: prob > RISK_HIGH_THRESHOLD (65%)
    RISK_LOW_THRESHOLD = _get_float_env("RISK_LOW_THRESHOLD", 0.35)
    RISK_HIGH_THRESHOLD = _get_float_env("RISK_HIGH_THRESHOLD", 0.65)

    # Dataset & ML Artifact paths
    DATASET_PATH = str(BASE_DIR / os.getenv("DATASET_PATH", "data/Indian_College_Student_Dropout_Synthetic_5000.xlsx"))
    MODEL_PATH = str(BASE_DIR / os.getenv("MODEL_PATH", "models/dropout_model.joblib"))
    MODEL_METADATA_PATH = str(BASE_DIR / os.getenv("MODEL_METADATA_PATH", "models/model_metadata.json"))
    PERFORMANCE_MODEL_PATH = str(BASE_DIR / os.getenv("PERFORMANCE_MODEL_PATH", "models/performance_model.joblib"))
    PERFORMANCE_METADATA_PATH = str(BASE_DIR / os.getenv("PERFORMANCE_METADATA_PATH", "models/performance_metadata.json"))
    REPORTS_DIR = str(BASE_DIR / "reports")

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


class TestingConfig(Config):
    """Configuration used by automated pytest suite."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-secret-key-for-automated-testing"
    WTF_CSRF_ENABLED = True
