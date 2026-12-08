"""Scheme discovery helpers shared by web routes, API and agents."""
from __future__ import annotations

from sqlalchemy import or_

from app.extensions import db
from app.models import GovernmentScheme, SavedScheme
from app.services.rag import get_retriever

CATEGORIES = {
    "agriculture": {"label": "Agriculture & farmers", "icon": "bi-flower1"},
    "health": {"label": "Health & insurance", "icon": "bi-heart-pulse"},
    "education": {"label": "Education & scholarships", "icon": "bi-mortarboard"},
    "housing": {"label": "Housing", "icon": "bi-house-door"},
    "employment": {"label": "Employment & livelihood", "icon": "bi-briefcase"},
    "social-security": {"label": "Social security & pensions", "icon": "bi-people"},
    "women-child": {"label": "Women & child", "icon": "bi-gender-female"},
    "business": {"label": "Business & entrepreneurship", "icon": "bi-shop"},
    "utilities": {"label": "Utilities & energy", "icon": "bi-lightning-charge"},
    "food-security": {"label": "Food security", "icon": "bi-basket"},
    "skills": {"label": "Skills & training", "icon": "bi-tools"},
    "insurance": {"label": "Insurance", "icon": "bi-shield-check"},
}


def category_label(slug: str) -> str:
    return CATEGORIES.get(slug, {}).get("label", (slug or "Other").replace("-", " ").title())


def category_icon(slug: str) -> str:
    return CATEGORIES.get(slug, {}).get("icon", "bi-grid")


def list_schemes(
    *,
    query: str = "",
    state: str = "",
    category: str = "",
    level: str = "",
    page: int = 1,
    per_page: int = 9,
):
    q = GovernmentScheme.query.filter(GovernmentScheme.status == "active")
    if query:
        needle = f"%{query.strip()}%"
        q = q.filter(
            or_(
                GovernmentScheme.name.ilike(needle),
                GovernmentScheme.short_description.ilike(needle),
                GovernmentScheme.description.ilike(needle),
                GovernmentScheme.department.ilike(needle),
                GovernmentScheme.target_beneficiaries.ilike(needle),
            )
        )
    if state:
        q = q.filter(
            or_(
                GovernmentScheme.level == "central",
                GovernmentScheme.state == state,
            )
        )
    if category:
        q = q.filter(GovernmentScheme.category == category)
    if level:
        q = q.filter(GovernmentScheme.level == level)
    q = q.order_by(
        GovernmentScheme.data_status.desc(),
        GovernmentScheme.view_count.desc(),
        GovernmentScheme.name.asc(),
    )
    return q.paginate(page=page, per_page=per_page, error_out=False)


def semantic_search(query: str, limit: int = 8, filters: dict | None = None) -> list[dict]:
    return get_retriever().search(query, limit=limit, filters=filters)


def get_scheme(slug: str) -> GovernmentScheme | None:
    return GovernmentScheme.query.filter_by(slug=slug, status="active").first()


def record_view(scheme: GovernmentScheme) -> None:
    scheme.view_count = (scheme.view_count or 0) + 1
    db.session.commit()


def is_saved(user, scheme_id: int) -> bool:
    if not user or not user.is_authenticated:
        return False
    return (
        SavedScheme.query.filter_by(user_id=user.id, scheme_id=scheme_id).first() is not None
    )


def saved_ids(user) -> set[int]:
    if not user or not user.is_authenticated:
        return set()
    rows = db.session.query(SavedScheme.scheme_id).filter_by(user_id=user.id).all()
    return {row[0] for row in rows}


def save_scheme(user, scheme: GovernmentScheme, notes: str | None = None) -> bool:
    existing = SavedScheme.query.filter_by(user_id=user.id, scheme_id=scheme.id).first()
    if existing:
        return False
    db.session.add(SavedScheme(user_id=user.id, scheme_id=scheme.id, notes=notes))
    db.session.commit()
    return True


def unsave_scheme(user, scheme: GovernmentScheme) -> bool:
    existing = SavedScheme.query.filter_by(user_id=user.id, scheme_id=scheme.id).first()
    if not existing:
        return False
    db.session.delete(existing)
    db.session.commit()
    return True


def saved_schemes(user) -> list[SavedScheme]:
    return (
        SavedScheme.query.filter_by(user_id=user.id)
        .join(GovernmentScheme)
        .order_by(SavedScheme.created_at.desc())
        .all()
    )


def available_states() -> list[str]:
    rows = (
        db.session.query(GovernmentScheme.state)
        .filter(GovernmentScheme.state.isnot(None))
        .distinct()
        .order_by(GovernmentScheme.state)
        .all()
    )
    return [row[0] for row in rows if row[0]]
