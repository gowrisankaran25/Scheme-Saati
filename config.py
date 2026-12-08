"""Application configuration for Scheme Saathi.

All secrets and environment specific values are read from the environment
(see `.env.example`).  The defaults are safe for local development only.
"""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_DIR = Path(os.environ.get("DATABASE_DIR", BASE_DIR / "database"))
UPLOAD_DIR = Path(os.environ.get("UPLOAD_FOLDER", BASE_DIR / "uploads"))
DATABASE_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _default_database_uri() -> str:
    if os.environ.get("DATABASE_URL"):
        url = os.environ["DATABASE_URL"]
        # Railway/Heroku provide postgres:// or postgresql:// URLs. SQLAlchemy
        # needs the psycopg (v3) driver prefix unless one is already present.
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url
    return "sqlite:///" + (DATABASE_DIR / "scheme_saathi.db").as_posix()


class Config:
    """Base configuration shared by every environment."""

    APP_NAME = "Scheme Saathi"
    APP_TAGLINE = "Your AI companion for government schemes"

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-this-in-production")

    SQLALCHEMY_DATABASE_URI = _default_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "future": True,
    }

    # --- Session / security -------------------------------------------------
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=_int("SESSION_HOURS", 12))
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None  # tied to session lifetime
    WTF_CSRF_SSL_STRICT = not _bool("DEBUG", False)

    # Failed logins / basic brute-force protection
    LOGIN_MAX_ATTEMPTS = _int("LOGIN_MAX_ATTEMPTS", 8)
    LOGIN_LOCK_MINUTES = _int("LOGIN_LOCK_MINUTES", 15)

    # --- Uploads ------------------------------------------------------------
    UPLOAD_FOLDER = str(UPLOAD_DIR)
    MAX_CONTENT_LENGTH = _int("MAX_UPLOAD_MB", 8) * 1024 * 1024
    ALLOWED_UPLOAD_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}
    ALLOWED_UPLOAD_MIMES = {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/webp",
    }
    MAX_DOCUMENTS_PER_USER = _int("MAX_DOCUMENTS_PER_USER", 40)

    # --- Product defaults ---------------------------------------------------
    DEFAULT_LANGUAGE = os.environ.get("DEFAULT_LANGUAGE", "en")
    SUPPORTED_LANGUAGES = {"en": "English", "ta": "தமிழ்", "hi": "हिन्दी"}
    SCHEME_DATA_STATUS = {
        "sample": "Curated sample dataset - verify on the official portal",
        "verified": "Checked against the official source by an administrator",
    }
    DISCLAIMER = (
        "Scheme Saathi is an informational assistant. It does not approve, "
        "submit or guarantee any government benefit. Always confirm details on "
        "the official government portal before applying."
    )

    # --- AI ----------------------------------------------------------------
    LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "none").strip().lower()
    LLM_API_KEY = os.environ.get("LLM_API_KEY", "").strip()
    LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "").strip()
    LLM_TIMEOUT = _int("LLM_TIMEOUT", 25)
    LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
    LLM_MAX_SCHEMES_IN_CONTEXT = _int("LLM_MAX_SCHEMES_IN_CONTEXT", 6)
    EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "hashing").strip().lower()
    ENABLE_LANGGRAPH = _bool("ENABLE_LANGGRAPH", False)

    # --- OCR ---------------------------------------------------------------
    TESSERACT_CMD = os.environ.get("TESSERACT_CMD", "").strip()
    OCR_LANGUAGE = os.environ.get("OCR_LANGUAGE", "eng")

    # --- Seed accounts ------------------------------------------------------
    SEED_ADMIN_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "admin@schemesaathi.local")
    SEED_ADMIN_PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "Admin@12345")
    SEED_DEMO_EMAIL = os.environ.get("SEED_DEMO_EMAIL", "demo@schemesaathi.local")
    SEED_DEMO_PASSWORD = os.environ.get("SEED_DEMO_PASSWORD", "Demo@12345")

    # Optional key for the read/write JSON API (documented in docs/API.md)
    PUBLIC_API_KEY = os.environ.get("PUBLIC_API_KEY", "").strip()
    API_WRITE_ENABLED = _bool("API_WRITE_ENABLED", True)
    RATE_LIMIT_ENABLED = _bool("RATE_LIMIT_ENABLED", True)


class DevelopmentConfig(Config):
    DEBUG = True
    TEMPLATES_AUTO_RELOAD = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATE_LIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SECRET_KEY = "test-secret"
    SEED_ADMIN_PASSWORD = "Admin@12345"
    SEED_DEMO_PASSWORD = "Demo@12345"
    LLM_PROVIDER = "none"
    UPLOAD_FOLDER = str(Path(os.environ.get("TMP", "/tmp")) / "scheme_saathi_test_uploads")


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", True)
    PREFERRED_URL_SCHEME = "https"


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None):
    name = (name or os.environ.get("FLASK_ENV") or "development").lower()
    return CONFIG_MAP.get(name, DevelopmentConfig)
