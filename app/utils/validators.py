"""Input validation and normalisation helpers."""
from __future__ import annotations

import json
import re
from datetime import date, datetime


class ValidationError(ValueError):
    """Raised when user supplied data cannot be normalised."""


def parse_date(value) -> date | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("/", "-")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def age_from_dob(dob: date | None, today: date | None = None) -> int | None:
    if not dob:
        return None
    today = today or date.today()
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return years


def normalise_phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) != 10:
        raise ValidationError("Enter a valid 10-digit Indian mobile number.")
    if not re.match(r"^[6-9]", digits):
        raise ValidationError("Indian mobile numbers usually start with 6, 7, 8 or 9.")
    return digits


def is_valid_email(value: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$", value or ""))


def clean_text(value: str | None, max_length: int = 2000) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()[:max_length]


def safe_json_loads(raw, default=None):
    if raw is None:
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def clamp(value, low, high):
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return None


def parse_yes_no(value) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if str(value).strip().lower() in {"yes", "y", "true", "1"}:
        return True
    if str(value).strip().lower() in {"no", "n", "false", "0"}:
        return False
    return None


def slugify(value: str) -> str:
    value = (value or "").lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")[:80]


def normalise_state(value: str | None) -> str | None:
    if not value:
        return None
    value = clean_text(value, 80)
    aliases = {
        "tamilnadu": "Tamil Nadu",
        "tamil nadu": "Tamil Nadu",
        "tn": "Tamil Nadu",
        "pondicherry": "Puducherry",
        "bengaluru": "Karnataka",
        "bangalore": "Karnataka",
        "bombay": "Maharashtra",
        "mumbai": "Maharashtra",
        "delhi": "Delhi",
        "new delhi": "Delhi",
    }
    return aliases.get(value.lower(), value)
