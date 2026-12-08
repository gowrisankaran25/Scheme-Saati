"""Government scheme, eligibility criteria and saved scheme models."""
from __future__ import annotations

from datetime import datetime

from app.extensions import db
from app.models.user import utcnow


class GovernmentScheme(db.Model):
    __tablename__ = "government_schemes"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(120), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    name_ta = db.Column(db.String(220), nullable=True)
    name_hi = db.Column(db.String(220), nullable=True)

    short_description = db.Column(db.String(400), nullable=False)
    description = db.Column(db.Text, nullable=False)
    department = db.Column(db.String(200), nullable=False)
    level = db.Column(db.String(20), nullable=False, default="central")  # central | state
    state = db.Column(db.String(80), nullable=True)
    category = db.Column(db.String(50), nullable=False, index=True)

    target_beneficiaries = db.Column(db.Text, nullable=True)
    benefits = db.Column(db.Text, nullable=True)
    eligibility_summary = db.Column(db.Text, nullable=True)
    application_process = db.Column(db.JSON, nullable=False, default=list)
    application_mode = db.Column(db.String(40), nullable=True)  # online | offline | both

    income_limit = db.Column(db.Integer, nullable=True)
    age_min = db.Column(db.Integer, nullable=True)
    age_max = db.Column(db.Integer, nullable=True)

    official_url = db.Column(db.String(400), nullable=False)
    source_name = db.Column(db.String(120), nullable=False, default="myScheme.gov.in")
    source_url = db.Column(db.String(400), nullable=False)

    data_status = db.Column(db.String(20), nullable=False, default="sample")  # sample | verified
    verified_at = db.Column(db.DateTime, nullable=True)
    verified_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    last_checked_at = db.Column(db.DateTime, nullable=True)

    status = db.Column(db.String(20), nullable=False, default="active")  # active | inactive
    tags = db.Column(db.JSON, nullable=False, default=list)
    view_count = db.Column(db.Integer, nullable=False, default=0)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    criteria = db.relationship(
        "EligibilityCriteria",
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="EligibilityCriteria.sort_order",
    )
    required_documents = db.relationship(
        "RequiredDocument",
        back_populates="scheme",
        cascade="all, delete-orphan",
        order_by="RequiredDocument.sort_order",
    )
    verified_by = db.relationship("User", foreign_keys=[verified_by_id])
    saved_by = db.relationship("SavedScheme", back_populates="scheme", cascade="all, delete-orphan")
    applications = db.relationship(
        "Application", back_populates="scheme", cascade="all, delete-orphan"
    )

    @property
    def display_name(self) -> str:
        from flask import session

        lang = session.get("lang", "en") if session else "en"
        if lang == "ta" and self.name_ta:
            return self.name_ta
        if lang == "hi" and self.name_hi:
            return self.name_hi
        return self.name

    @property
    def is_verified(self) -> bool:
        return self.data_status == "verified"

    @property
    def location_label(self) -> str:
        if self.level == "state" and self.state:
            return f"State · {self.state}"
        return "Central government"

    @property
    def can_apply_online(self) -> bool:
        return (self.application_mode or "").lower() in {"online", "both"}

    @property
    def hard_rules(self):
        return [c for c in self.criteria if c.is_hard]

    @property
    def tags_list(self) -> list[str]:
        return list(self.tags or [])

    def to_dict(self, include_criteria: bool = False) -> dict:
        data = {
            "id": self.id,
            "slug": self.slug,
            "name": self.name,
            "name_ta": self.name_ta,
            "name_hi": self.name_hi,
            "short_description": self.short_description,
            "description": self.description,
            "department": self.department,
            "level": self.level,
            "state": self.state,
            "category": self.category,
            "target_beneficiaries": self.target_beneficiaries,
            "benefits": self.benefits,
            "eligibility_summary": self.eligibility_summary,
            "application_process": self.application_process or [],
            "application_mode": self.application_mode,
            "income_limit": self.income_limit,
            "age_min": self.age_min,
            "age_max": self.age_max,
            "official_url": self.official_url,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "data_status": self.data_status,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
            "status": self.status,
            "tags": self.tags or [],
            "required_documents": [
                {
                    "name": d.name,
                    "description": d.description,
                    "mandatory": d.mandatory,
                    "accepted_formats": d.accepted_formats,
                }
                for d in self.required_documents
            ],
        }
        if include_criteria:
            data["eligibility_rules"] = [c.to_dict() for c in self.criteria]
        return data

    def __repr__(self) -> str:  # pragma: no cover
        return f"<GovernmentScheme {self.slug}>"


class EligibilityCriteria(db.Model):
    __tablename__ = "eligibility_criteria"

    id = db.Column(db.Integer, primary_key=True)
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False
    )
    field = db.Column(db.String(60), nullable=False)
    operator = db.Column(db.String(20), nullable=False)  # eq, neq, in, nin, gte, lte, truthy, falsy
    value = db.Column(db.JSON, nullable=True)
    label = db.Column(db.String(300), nullable=False)
    help_text = db.Column(db.String(400), nullable=True)
    is_hard = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    scheme = db.relationship("GovernmentScheme", back_populates="criteria")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "field": self.field,
            "operator": self.operator,
            "value": self.value,
            "label": self.label,
            "help_text": self.help_text,
            "is_hard": self.is_hard,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Criteria {self.field} {self.operator} {self.value!r}>"


class EligibilityCheck(db.Model):
    """Audit trail of every eligibility assessment (used for analytics)."""

    __tablename__ = "eligibility_checks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False
    )
    verdict = db.Column(db.String(30), nullable=False)  # eligible | potentially_eligible | ineligible
    score = db.Column(db.Integer, nullable=False, default=0)
    reasons = db.Column(db.JSON, nullable=False, default=list)
    missing_fields = db.Column(db.JSON, nullable=False, default=list)
    source = db.Column(db.String(30), nullable=False, default="dashboard")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<EligibilityCheck scheme={self.scheme_id} {self.verdict}>"


class SavedScheme(db.Model):
    __tablename__ = "saved_schemes"
    __table_args__ = (db.UniqueConstraint("user_id", "scheme_id", name="uq_saved_user_scheme"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False
    )
    notes = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="saved_schemes")
    scheme = db.relationship("GovernmentScheme", back_populates="saved_by")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<SavedScheme user={self.user_id} scheme={self.scheme_id}>"
