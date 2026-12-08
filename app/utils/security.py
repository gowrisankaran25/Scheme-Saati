"""Security helpers: passwords, upload validation, safe redirects."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from flask import current_app, request


def client_ip() -> str:
    # Only trust proxy headers when explicitly running behind a trusted proxy.
    if current_app.config.get("TRUST_PROXY_HEADERS"):
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


PASSWORD_MIN_LENGTH = 8


def validate_password_strength(password: str) -> list[str]:
    """Return a list of human readable problems (empty list = acceptable)."""
    problems: list[str] = []
    if len(password or "") < PASSWORD_MIN_LENGTH:
        problems.append(f"Use at least {PASSWORD_MIN_LENGTH} characters.")
    if not re.search(r"[A-Z]", password or ""):
        problems.append("Include at least one uppercase letter.")
    if not re.search(r"[a-z]", password or ""):
        problems.append("Include at least one lowercase letter.")
    if not re.search(r"\d", password or ""):
        problems.append("Include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", password or ""):
        problems.append("Include at least one symbol (for example ! or @).")
    common = {"password", "12345678", "qwerty123", "admin123", "iloveyou"}
    if (password or "").lower() in common:
        problems.append("That password is too common.")
    return problems


def password_score(password: str) -> int:
    """0-100 heuristic used by the registration strength meter."""
    score = 0
    password = password or ""
    score += min(len(password) * 6, 42)
    if re.search(r"[A-Z]", password):
        score += 12
    if re.search(r"[a-z]", password):
        score += 12
    if re.search(r"\d", password):
        score += 12
    if re.search(r"[^A-Za-z0-9]", password):
        score += 12
    if len(password) >= 12:
        score += 10
    return min(score, 100)


# --- Upload validation -----------------------------------------------------

MAGIC_SIGNATURES = {
    "pdf": [b"%PDF-"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "webp": [b"RIFF"],
}


def extension_of(filename: str) -> str:
    return Path(filename or "").suffix.lower().lstrip(".")


def is_allowed_extension(filename: str) -> bool:
    return extension_of(filename) in current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]


def sniff_is_valid(head: bytes, ext: str) -> bool:
    signatures = MAGIC_SIGNATURES.get(ext.lower())
    if not signatures:
        return False
    if ext.lower() == "webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return any(head.startswith(sig) for sig in signatures)


def safe_stored_name(original: str) -> str:
    ext = extension_of(original)
    return f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex


def sanitize_filename(name: str, max_length: int = 120) -> str:
    name = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return (cleaned or "document")[:max_length]


def mask_aadhaar(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) < 4:
        return "XXXX XXXX XXXX"
    return f"XXXX XXXX {digits[-4:]}"
