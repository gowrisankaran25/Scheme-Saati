"""Aggregated analytics for the administrator dashboard."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func

from app.extensions import db
from app.models import (
    Application,
    AuditLog,
    ChatMessage,
    EligibilityCheck,
    GovernmentScheme,
    SavedScheme,
    UploadedDocument,
    User,
)


def _month_keys(months: int = 6) -> list[str]:
    today = datetime.utcnow().date().replace(day=1)
    keys = []
    for offset in range(months - 1, -1, -1):
        year = today.year
        month = today.month - offset
        while month <= 0:
            month += 12
            year -= 1
        keys.append(f"{year}-{month:02d}")
    return keys


def overview() -> dict:
    now = datetime.utcnow()
    last_30 = now - timedelta(days=30)
    today_start = datetime(now.year, now.month, now.day)

    total_users = User.query.filter_by(role="citizen").count()
    total_schemes = GovernmentScheme.query.count()
    active_schemes = GovernmentScheme.query.filter_by(status="active").count()
    verified_schemes = GovernmentScheme.query.filter_by(data_status="verified").count()
    total_applications = Application.query.count()
    checks_today = EligibilityCheck.query.filter(EligibilityCheck.created_at >= today_start).count()
    checks_30d = EligibilityCheck.query.filter(EligibilityCheck.created_at >= last_30).count()
    new_users_30d = User.query.filter(
        User.role == "citizen", User.created_at >= last_30
    ).count()
    documents = UploadedDocument.query.count()

    by_category = dict(
        db.session.query(GovernmentScheme.category, func.count(GovernmentScheme.id))
        .filter(GovernmentScheme.status == "active")
        .group_by(GovernmentScheme.category)
        .all()
    )
    by_level = dict(
        db.session.query(GovernmentScheme.level, func.count(GovernmentScheme.id))
        .group_by(GovernmentScheme.level)
        .all()
    )
    verdict_counts = dict(
        db.session.query(EligibilityCheck.verdict, func.count(EligibilityCheck.id))
        .filter(EligibilityCheck.created_at >= last_30)
        .group_by(EligibilityCheck.verdict)
        .all()
    )
    application_status = dict(
        db.session.query(Application.status, func.count(Application.id))
        .group_by(Application.status)
        .all()
    )
    document_status = dict(
        db.session.query(UploadedDocument.status, func.count(UploadedDocument.id))
        .group_by(UploadedDocument.status)
        .all()
    )

    return {
        "totals": {
            "users": total_users,
            "schemes": total_schemes,
            "active_schemes": active_schemes,
            "verified_schemes": verified_schemes,
            "applications": total_applications,
            "checks_today": checks_today,
            "checks_30d": checks_30d,
            "new_users_30d": new_users_30d,
            "documents": documents,
            "saved_schemes": SavedScheme.query.count(),
            "chat_messages": ChatMessage.query.count(),
            "audit_events": AuditLog.query.count(),
        },
        "by_category": by_category,
        "by_level": by_level,
        "verdicts": {
            "eligible": verdict_counts.get("eligible", 0),
            "potentially_eligible": verdict_counts.get("potentially_eligible", 0),
            "ineligible": verdict_counts.get("ineligible", 0),
        },
        "application_status": application_status,
        "document_status": document_status,
        "timeseries": timeseries(6),
    }


def timeseries(months: int = 6) -> dict:
    """Sign-ups, checks and applications per month for charts."""
    keys = _month_keys(months)
    start = datetime.strptime(keys[0] + "-01", "%Y-%m-%d")

    def bucket(rows) -> dict:
        counts = {key: 0 for key in keys}
        for created_at, _ in rows:
            if not created_at:
                continue
            key = created_at.strftime("%Y-%m")
            if key in counts:
                counts[key] += 1
        return counts

    signups = bucket(
        db.session.query(User.created_at, User.id)
        .filter(User.role == "citizen", User.created_at >= start)
        .all()
    )
    checks = bucket(
        db.session.query(EligibilityCheck.created_at, EligibilityCheck.id)
        .filter(EligibilityCheck.created_at >= start)
        .all()
    )
    applications = bucket(
        db.session.query(Application.created_at, Application.id)
        .filter(Application.created_at >= start)
        .all()
    )
    return {
        "labels": keys,
        "signups": [signups[k] for k in keys],
        "checks": [checks[k] for k in keys],
        "applications": [applications[k] for k in keys],
    }


def top_schemes(limit: int = 8) -> list[dict]:
    rows = (
        db.session.query(GovernmentScheme, func.count(SavedScheme.id).label("saves"))
        .outerjoin(SavedScheme, SavedScheme.scheme_id == GovernmentScheme.id)
        .group_by(GovernmentScheme.id)
        .order_by(GovernmentScheme.view_count.desc(), func.count(SavedScheme.id).desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "name": scheme.name,
            "views": scheme.view_count or 0,
            "saves": saves,
            "category": scheme.category,
            "data_status": scheme.data_status,
        }
        for scheme, saves in rows
    ]


def recent_users(limit: int = 8) -> list[User]:
    return (
        User.query.filter_by(role="citizen")
        .order_by(User.created_at.desc())
        .limit(limit)
        .all()
    )


def data_freshness() -> list[dict]:
    schemes = GovernmentScheme.query.order_by(GovernmentScheme.data_status, GovernmentScheme.name).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "data_status": s.data_status,
            "verified_at": s.verified_at,
            "source_name": s.source_name,
            "updated_at": s.updated_at,
        }
        for s in schemes
    ]
