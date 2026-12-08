"""Application factory for Scheme Saathi."""
from __future__ import annotations

import logging
import os
from datetime import date, datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request, session, url_for
from flask_login import current_user

from config import get_config

BASE_DIR = Path(__file__).resolve().parent.parent


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
        instance_relative_config=False,
    )
    app.config.from_object(get_config(config_name))

    resolved_env = (config_name or os.environ.get("FLASK_ENV") or "development").lower()
    if (
        resolved_env == "production"
        and app.config.get("SECRET_KEY") == "dev-secret-change-this-in-production"
    ):
        raise RuntimeError("SECRET_KEY must be set to a strong random value in production.")

    _configure_logging(app)

    # Extensions ---------------------------------------------------------
    from app.extensions import csrf, db, login_manager

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Models must be imported before create_all / seeding -----------------
    from app import models  # noqa: F401

    # Blueprints ----------------------------------------------------------
    from app.admin.routes import admin_bp
    from app.api.routes import api_bp
    from app.applications.routes import applications_bp
    from app.auth.routes import auth_bp
    from app.chatbot.routes import chatbot_bp
    from app.documents.routes import documents_bp
    from app.main.routes import main_bp
    from app.schemes.routes import schemes_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(schemes_bp)
    app.register_blueprint(chatbot_bp, url_prefix="/assistant")
    app.register_blueprint(documents_bp, url_prefix="/documents")
    app.register_blueprint(applications_bp, url_prefix="/applications")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api/v1")

    # CLI & template helpers ---------------------------------------------
    from app.cli import register_cli
    from app.utils.formatting import register_filters

    register_cli(app)
    register_filters(app)
    _register_jinja_helpers(app)
    _register_security_headers(app)
    _register_error_handlers(app)

    @app.before_request
    def _before_request():
        # Keep sessions permanent (rolling expiry) and remember language.
        if "lang" not in session:
            session["lang"] = app.config["DEFAULT_LANGUAGE"]
        session.permanent = True

    return app


def _configure_logging(app: Flask) -> None:
    level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app.logger.setLevel(level)


def _register_jinja_helpers(app: Flask) -> None:
    from app.services.i18n import SUPPORTED_LANGUAGES, language_code, translate
    from app.schemes.services import category_icon, category_label

    app.jinja_env.globals["category_label"] = category_label
    app.jinja_env.globals["category_icon"] = category_icon

    @app.context_processor
    def inject_globals():  # pragma: no cover - executed per request
        lang = language_code()
        unread = 0
        if current_user.is_authenticated:
            try:
                from app.models import Notification

                unread = Notification.query.filter_by(
                    user_id=current_user.id, is_read=False
                ).count()
            except Exception:  # database not ready yet
                unread = 0
        return {
            "t": translate,
            "current_lang": lang,
            "supported_languages": SUPPORTED_LANGUAGES,
            "unread_notifications": unread,
            "APP_NAME": app.config["APP_NAME"],
            "APP_TAGLINE": app.config["APP_TAGLINE"],
            "DISCLAIMER": app.config["DISCLAIMER"],
            "today": date.today(),
            "now": datetime.utcnow(),
            "llm_mode": app.config.get("LLM_PROVIDER", "none"),
        }

    app.jinja_env.globals["supported_languages"] = SUPPORTED_LANGUAGES

    @app.template_global()
    def asset(filename: str) -> str:
        """Static URL with a file-mtime cache buster.

        Without it, a returning visitor can keep an old ``app.js`` from the
        browser cache after a deploy (the exact failure that silently breaks
        the chat form).
        """
        try:
            version = int((Path(app.static_folder) / filename).stat().st_mtime)
        except OSError:
            version = 0
        return url_for("static", filename=filename, v=version)


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def _set_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), camera=(), microphone=(self)"
        )
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        # Read-only public API, consumed by the GitHub Pages project site.
        if request.path.startswith("/api/v1/"):
            response.headers.setdefault("Access-Control-Allow-Origin", "*")
            response.headers.setdefault("Access-Control-Allow-Methods", "GET, OPTIONS")
            response.headers.setdefault("Access-Control-Allow-Headers", "Content-Type")
            response.headers.setdefault("Vary", "Origin")
        if not app.debug:
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "img-src 'self' data:; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
                "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "connect-src 'self'; "
                "frame-ancestors 'self'; base-uri 'self'; form-action 'self'",
            )
        return response


def _wants_json() -> bool:
    return bool(
        request.path.startswith("/api/")
        or request.accept_mimetypes.best == "application/json"
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    )


def _register_error_handlers(app: Flask) -> None:
    from flask_wtf.csrf import CSRFError

    def _render(code: int, title: str, message: str):
        if _wants_json():
            return jsonify({"ok": False, "error": title, "message": message, "status": code}), code
        return render_template(f"errors/{code}.html", code=code, title=title, message=message), code

    @app.errorhandler(400)
    def bad_request(error):  # noqa: ANN001
        return _render(400, "Bad request", "The request could not be understood.")

    @app.errorhandler(403)
    def forbidden(error):  # noqa: ANN001
        return _render(403, "Access denied", "You do not have permission to view this page.")

    @app.errorhandler(404)
    def not_found(error):  # noqa: ANN001
        return _render(404, "Page not found", "The page you are looking for does not exist.")

    @app.errorhandler(413)
    def too_large(error):  # noqa: ANN001
        return _render(
            413,
            "File too large",
            f"The upload exceeds the {app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)} MB limit.",
        )

    @app.errorhandler(429)
    def too_many(error):  # noqa: ANN001
        return _render(
            429,
            "Too many requests",
            "You have made too many requests. Please wait a moment and try again.",
        )

    @app.errorhandler(500)
    def server_error(error):  # noqa: ANN001
        app.logger.exception("Unhandled server error: %s", error)
        app.extensions["sqlalchemy"].session.rollback() if "sqlalchemy" in app.extensions else None
        return _render(
            500,
            "Something went wrong",
            "An unexpected error occurred. Our team has been notified.",
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):  # noqa: ANN001
        return _render(
            400,
            "Security check failed",
            "Your form session expired or the security token was invalid. Please reload and try again.",
        )
