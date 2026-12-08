"""Application tracking models."""
from __future__ import annotations

import secrets
from datetime import datetime

from app.extensions import db
from app.models.user import utcnow


class Application(db.Model):
    __tablename__ = "applications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(db.String(30), nullable=False, default="draft")
    reference_no = db.Column(db.String(30), unique=True, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    progress_percent = db.Column(db.Integer, nullable=False, default=10)

    submitted_at = db.Column(db.DateTime, nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)
    last_activity_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="applications")
    scheme = db.relationship("GovernmentScheme", back_populates="applications")
    history = db.relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.created_at.desc()",
    )

    STATUS_META = {
        "draft": ("Draft", 10, "secondary", "Not submitted yet"),
        "documents_pending": ("Documents pending", 30, "warning", "Collect the required documents"),
        "ready_to_submit": ("Ready to submit", 50, "info", "Documents ready - submit on the portal"),
        "submitted": ("Submitted", 65, "primary", "Application submitted on the official portal"),
        "under_review": ("Under review", 80, "info", "Awaiting a decision from the department"),
        "approved": ("Approved", 100, "success", "Application approved"),
        "rejected": ("Rejected", 100, "danger", "Application rejected"),
        "withdrawn": ("Withdrawn", 0, "secondary", "Withdrawn by the citizen"),
    }

    @staticmethod
    def new_reference() -> str:
        return f"SS-{datetime.utcnow().year}-{secrets.token_hex(3).upper()}"

    @property
    def status_label(self) -> str:
        return self.STATUS_META.get(self.status, (self.status.title(), 0, "secondary", ""))[0]

    @property
    def status_badge(self) -> str:
        return self.STATUS_META.get(self.status, (self.status, 0, "secondary", ""))[2]

    @property
    def status_hint(self) -> str:
        return self.STATUS_META.get(self.status, (self.status, 0, "secondary", ""))[3]

    @property
    def is_open(self) -> bool:
        return self.status not in {"approved", "rejected", "withdrawn"}

    def set_status(self, new_status: str, note: str | None = None, changed_by_id: int | None = None):
        if new_status not in self.STATUS_META:
            raise ValueError(f"Unknown application status: {new_status}")
        self.status = new_status
        self.progress_percent = self.STATUS_META[new_status][1]
        self.last_activity_at = utcnow()
        if new_status == "submitted" and not self.submitted_at:
            self.submitted_at = utcnow()
        if new_status in {"approved", "rejected"}:
            self.decided_at = utcnow()
        self.history.append(
            ApplicationStatusHistory(
                status=new_status,
                note=note,
                changed_by_id=changed_by_id,
            )
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "reference_no": self.reference_no,
            "status": self.status,
            "status_label": self.status_label,
            "progress_percent": self.progress_percent,
            "scheme": {
                "id": self.scheme_id,
                "name": self.scheme.name if self.scheme else None,
                "slug": self.scheme.slug if self.scheme else None,
            },
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "last_activity_at": self.last_activity_at.isoformat() if self.last_activity_at else None,
            "notes": self.notes,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Application {self.reference_no} {self.status}>"


class ApplicationStatusHistory(db.Model):
    __tablename__ = "application_status_history"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer, db.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = db.Column(db.String(30), nullable=False)
    note = db.Column(db.Text, nullable=True)
    changed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    application = db.relationship("Application", back_populates="history")
    changed_by = db.relationship("User", foreign_keys=[changed_by_id])

    @property
    def status_label(self) -> str:
        return Application.STATUS_META.get(self.status, (self.status.title(),))[0]

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StatusHistory {self.status}>"
