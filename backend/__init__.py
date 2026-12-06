"""Backend package initialization and Flask application factory."""
from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException

from backend.auth.security import enforce_csrf, get_csrf_token, get_current_user
from backend.models.schema import User, db
from backend.routes.admin_routes import admin_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.ml_routes import ml_bp
from backend.routes.student_routes import student_bp
from backend.routes.teacher_routes import teacher_bp
from config import Config


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:
    """Enable SQLite foreign key constraint enforcement."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder="../frontend/templates",
        static_folder="../frontend/static",
    )
    app.config.from_object(config_class)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger(__name__)

    db.init_app(app)

    @app.before_request
    def _csrf_guard():
        return enforce_csrf()

    @app.after_request
    def _prevent_stale_csrf_cache(response):
        if response.mimetype == "text/html" or request.path.startswith("/api/auth/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.context_processor
    def _inject_template_globals():
        return {
            "csrf_token": get_csrf_token(),
            "current_user": get_current_user(),
            "risk_low_threshold": app.config["RISK_LOW_THRESHOLD"],
            "risk_high_threshold": app.config["RISK_HIGH_THRESHOLD"],
        }

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(ml_bp)

    @app.get("/api/health")
    def health_check():
        return jsonify({"status": "ok", "service": "student-performance-system"}), 200

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Requested resource was not found."}), 404
        return (
            render_template(
                "error.html",
                code=404,
                title="Page Not Found",
                message="The requested page could not be found.",
            ),
            404,
        )

    @app.errorhandler(500)
    def internal_error(err):
        logger.exception("Unhandled server error: %s", err)
        db.session.rollback()
        return jsonify({"error": "An internal server error occurred."}), 500

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": err.description}), err.code
        return err

    with app.app_context():
        db.create_all()
        if not app.config.get("TESTING", False) and User.query.count() == 0:
            from backend.services.seed_service import seed_initial_data

            seed_initial_data(sample_students=80, run_predictions=True)

    @app.cli.command("init-db")
    def init_db_command():
        """Initialize database tables and seed prototype records."""
        from backend.services.seed_service import seed_initial_data

        db.create_all()
        counts = seed_initial_data(sample_students=80, run_predictions=True)
        print(f"Database initialized: {counts}")

    return app
