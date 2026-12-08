"""Jinja filters and display formatting helpers."""
from __future__ import annotations

from datetime import date, datetime, timezone


def inr(value, compact: bool = False) -> str:
    """Format a number using Indian digit grouping (1,23,456)."""
    if value is None or value == "":
        return "Not specified"
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return str(value)
    if compact:
        if amount >= 1_00_00_000:
            return f"₹{amount / 1_00_00_000:.2f} Cr"
        if amount >= 1_00_000:
            return f"₹{amount / 1_00_000:.2f} L"
        if amount >= 1_000:
            return f"₹{amount / 1_000:.1f} K"
    negative = amount < 0
    amount = abs(amount)
    whole = int(amount)
    decimals = f"{amount - whole:.2f}"[1:] if amount != whole else ""
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return f"{'-' if negative else ''}₹{s}{decimals}"


def human_date(value) -> str:
    if not value:
        return "—"
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        return str(value)
    return value.strftime("%d %b %Y")


def human_datetime(value) -> str:
    if not value:
        return "—"
    if not isinstance(value, datetime):
        return str(value)
    return value.strftime("%d %b %Y, %I:%M %p")


def timeago(value) -> str:
    if not value:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = now - value
    seconds = int(delta.total_seconds())
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} hr ago"
    if seconds < 604800:
        return f"{seconds // 86400} day(s) ago"
    return value.strftime("%d %b %Y")


def percent(value, digits: int = 0) -> str:
    try:
        return f"{float(value):.{digits}f}%"
    except (TypeError, ValueError):
        return "0%"


def truncate_words(value: str, count: int = 22) -> str:
    words = (value or "").split()
    if len(words) <= count:
        return value or ""
    return " ".join(words[:count]) + "…"


def register_filters(app) -> None:
    app.jinja_env.filters.update(
        {
            "inr": inr,
            "human_date": human_date,
            "human_datetime": human_datetime,
            "timeago": timeago,
            "percent": percent,
            "truncate_words": truncate_words,
        }
    )
