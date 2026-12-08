"""Notification and reminder model."""
from __future__ import annotations

from app.extensions import db
from app.models.user import utcnow


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category = db.Column(db.String(30), nullable=False, default="system")
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.String(800), nullable=False)
    link = db.Column(db.String(400), nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    read_at = db.Column(db.DateTime, nullable=True)
    scheduled_for = db.Column(db.DateTime, nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")

    CATEGORY_ICONS = {
        "eligibility": "bi-check2-circle",
        "document": "bi-file-earmark-text",
        "application": "bi-clipboard-check",
        "reminder": "bi-bell",
        "system": "bi-info-circle",
    }

    @property
    def icon(self) -> str:
        return self.CATEGORY_ICONS.get(self.category, "bi-bell")

    def mark_read(self) -> None:
        self.is_read = True
        self.read_at = utcnow()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "title": self.title,
            "message": self.message,
            "link": self.link,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Notification {self.id} {self.category}>"
