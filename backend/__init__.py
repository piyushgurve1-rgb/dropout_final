"""Backend package initialization and Flask application factory."""
from __future__ import annotations

import logging
from flask import Flask, jsonify

from config import Config


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder="../frontend/templates",
        static_folder="../frontend/static",
    )
    app.config.from_object(config_class)

    logging.basicConfig(
        level=getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    @app.get("/api/health")
    def health_check():
        return jsonify({"status": "ok", "service": "student-performance-system"}), 200

    return app
