"""Seed the database with the curated scheme library and demo accounts."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models import (
    AdminUser,
    Application,
    CitizenProfile,
    EligibilityCriteria,
    GovernmentScheme,
    Notification,
    RequiredDocument,
    SavedScheme,
    User,
)

logger = logging.getLogger(__name__)

SEED_PATH = Path(__file__).resolve().parents[2] / "database" / "schemes_seed.json"

VALID_OPERATORS = {
    "eq", "neq", "in", "nin", "gte", "lte", "gt", "lt", "between",
    "truthy", "falsy", "contains", "any_of",
}


def load_seed_payload() -> dict:
    if not SEED_PATH.exists():
        raise FileNotFoundError(f"Seed dataset not found: {SEED_PATH}")
    with SEED_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def validate_payload(payload: dict) -> None:
    from app.schemes.eligibility import FIELD_SPECS

    seen = set()
    for scheme in payload.get("schemes", []):
        slug = scheme.get("slug")
        if not slug or slug in seen:
            raise ValueError(f"Duplicate or missing slug: {slug}")
        seen.add(slug)
        for key in ("name", "description", "department", "category", "official_url", "source_url"):
            if not scheme.get(key):
                raise ValueError(f"{slug}: missing required field '{key}'")
        for criterion in scheme.get("criteria", []):
            operator = criterion.get("operator", "eq")
            if operator not in VALID_OPERATORS:
                raise ValueError(f"{slug}: unsupported operator '{operator}'")
            if operator == "any_of":
                for sub in criterion.get("value", []):
                    if sub.get("field") not in FIELD_SPECS:
                        raise ValueError(f"{slug}: unknown sub-field '{sub.get('field')}'")
                    if sub.get("operator", "eq") not in VALID_OPERATORS - {"any_of"}:
                        raise ValueError(f"{slug}: unsupported sub-operator '{sub.get('operator')}'")
            elif criterion.get("field") not in FIELD_SPECS:
                raise ValueError(f"{slug}: unknown field '{criterion.get('field')}'")


def _upsert_scheme(payload: dict, replace: bool) -> GovernmentScheme:
    slug = payload["slug"]
    scheme = GovernmentScheme.query.filter_by(slug=slug).first()
    created = scheme is None
    if scheme is None:
        scheme = GovernmentScheme(slug=slug)
        db.session.add(scheme)

    for field in (
        "name", "name_ta", "name_hi", "short_description", "description", "department",
        "level", "state", "category", "target_beneficiaries", "benefits",
        "eligibility_summary", "application_mode", "official_url", "source_name",
        "source_url", "income_limit", "age_min", "age_max", "tags",
    ):
        if field in payload:
            setattr(scheme, field, payload[field])

    scheme.application_process = payload.get("application_process", [])
    scheme.data_status = "sample"
    scheme.status = "active"
    scheme.verified_at = None
    scheme.verified_by_id = None
    if created:
        scheme.last_checked_at = None

    if replace or created:
        for criterion in list(scheme.criteria):
            db.session.delete(criterion)
        for document in list(scheme.required_documents):
            db.session.delete(document)
        db.session.flush()

        for index, item in enumerate(payload.get("criteria", [])):
            db.session.add(
                EligibilityCriteria(
                    scheme=scheme,
                    field=item["field"],
                    operator=item.get("operator", "eq"),
                    value=item.get("value"),
                    label=item.get("label") or item["field"].replace("_", " ").title(),
                    help_text=item.get("help_text"),
                    is_hard=bool(item.get("is_hard", True)),
                    sort_order=index,
                )
            )
        for index, doc in enumerate(payload.get("required_documents", [])):
            db.session.add(
                RequiredDocument(
                    scheme=scheme,
                    name=doc["name"],
                    description=doc.get("description"),
                    mandatory=bool(doc.get("mandatory", True)),
                    accepted_formats=doc.get("accepted_formats", "PDF, JPG, PNG"),
                    sort_order=index,
                )
            )
    return scheme


def _ensure_admin() -> User:
    email = current_app.config["SEED_ADMIN_EMAIL"].lower()
    user = User.query.filter_by(email=email).first()
    if user:
        if user.role != "admin":
            user.role = "admin"
        return user
    user = User(
        email=email,
        full_name="Scheme Saathi Administrator",
        role="admin",
        email_verified=True,
        terms_accepted_at=datetime.utcnow(),
    )
    user.set_password(current_app.config["SEED_ADMIN_PASSWORD"])
    db.session.add(user)
    db.session.flush()
    db.session.add(
        AdminUser(user_id=user.id, admin_level="superadmin", department="Scheme Saathi")
    )
    logger.info("Created seed administrator: %s", email)
    return user


def _ensure_demo_user() -> User:
    email = current_app.config["SEED_DEMO_EMAIL"].lower()
    user = User.query.filter_by(email=email).first()
    if user:
        return user
    user = User(
        email=email,
        full_name="Lakshmi Rajendran",
        phone="9876543210",
        role="citizen",
        preferred_language="ta",
        email_verified=True,
        terms_accepted_at=datetime.utcnow(),
    )
    user.set_password(current_app.config["SEED_DEMO_PASSWORD"])
    db.session.add(user)
    db.session.flush()

    profile = CitizenProfile(
        user_id=user.id,
        full_name="Lakshmi Rajendran",
        date_of_birth=date(1990, 6, 15),
        gender="female",
        state="Tamil Nadu",
        district="Madurai",
        area_type="rural",
        occupation="farmer",
        employment_sector="unorganised",
        annual_income=96000,
        category="obc",
        family_size=5,
        landholding_acres=1.2,
        education_level="school",
        is_student=False,
        disability_percent=0,
        marital_status="married",
        has_aadhaar=True,
        has_bank_account=True,
        is_bpl=True,
        owns_pucca_house=False,
        ration_card_type="phh",
        is_street_vendor=False,
        is_artisan=False,
        has_business=False,
        is_woman_head=True,
    )
    db.session.add(profile)
    return user


def seed_database(*, reset: bool = False) -> dict:
    payload = load_seed_payload()
    validate_payload(payload)

    if reset:
        GovernmentScheme.query.delete()
        db.session.commit()
        db.session.expunge_all()

    created = updated = 0
    for item in payload["schemes"]:
        exists = GovernmentScheme.query.filter_by(slug=item["slug"]).first()
        _upsert_scheme(item, replace=reset)
        if exists:
            updated += 1
        else:
            created += 1
    db.session.commit()

    admin = _ensure_admin()
    demo = _ensure_demo_user()
    db.session.commit()

    # Demo engagement data so dashboards are not empty on first run.
    if demo.profile:
        saved_slugs = ["pm-kisan", "ayushman-bharat-pmjay"]
        for slug in saved_slugs:
            scheme = GovernmentScheme.query.filter_by(slug=slug).first()
            if scheme and not SavedScheme.query.filter_by(user_id=demo.id, scheme_id=scheme.id).first():
                db.session.add(SavedScheme(user_id=demo.id, scheme_id=scheme.id))
        db.session.commit()

        if not Application.query.filter_by(user_id=demo.id).first():
            scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
            if scheme:
                application = Application(
                    user_id=demo.id,
                    scheme_id=scheme.id,
                    reference_no=Application.new_reference(),
                    status="documents_pending",
                    progress_percent=30,
                    notes="Collecting the land record from the village office.",
                    last_activity_at=datetime.utcnow() - timedelta(days=2),
                )
                application.history.append(
                    __import__("app.models", fromlist=["ApplicationStatusHistory"]).ApplicationStatusHistory(
                        status="draft",
                        note="Started tracking after the eligibility check.",
                        changed_by_id=demo.id,
                    )
                )
                db.session.add(application)
                db.session.commit()

        if not Notification.query.filter_by(user_id=demo.id).first():
            db.session.add_all(
                [
                    Notification(
                        user_id=demo.id,
                        category="eligibility",
                        title="New schemes matched to your profile",
                        message="We found schemes for farmers and BPL households in Tamil Nadu. Open your dashboard to review them.",
                        link="/dashboard",
                    ),
                    Notification(
                        user_id=demo.id,
                        category="document",
                        title="Documents to keep ready",
                        message="Aadhaar, land record and bank passbook are commonly requested for the schemes you matched.",
                        link="/documents",
                    ),
                ]
            )
            db.session.commit()

    from app.services.rag import invalidate_retriever

    invalidate_retriever()

    summary = {
        "schemes_created": created,
        "schemes_updated": updated,
        "total_schemes": GovernmentScheme.query.count(),
        "admin": admin.email,
        "demo_user": demo.email,
        "data_status": payload.get("dataset", {}).get("data_status", "sample"),
    }
    logger.info("Seed complete: %s", summary)
    return summary
