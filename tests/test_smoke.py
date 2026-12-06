"""Initial configuration and health check tests."""
from __future__ import annotations

from backend import create_app
from config import TestingConfig


def test_health_endpoint():
    app = create_app(TestingConfig)
    client = app.test_client()
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"


def test_risk_thresholds_configured():
    assert 0.0 < TestingConfig.RISK_LOW_THRESHOLD < TestingConfig.RISK_HIGH_THRESHOLD < 1.0
