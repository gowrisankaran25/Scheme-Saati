"""In-app notifications and follow-up reminders."""
from __future__ import annotations

from datetime import datetime, timedelta

from app.extensions import db
from app.models import Application, Notification, UploadedDocument, User


def create_notification(
    user_id: int,
    category: str,
    title: str,
    message: str,
    link: str | None = None,
    *,
    scheduled_for: datetime | None = None,
    dedupe_hours: int | None = None,
    commit: bool = True,
) -> Notification | None:
    if dedupe_hours:
        since = datetime.utcnow() - timedelta(hours=dedupe_hours)
        existing = (
            Notification.query.filter(
                Notification.user_id == user_id,
                Notification.title == title,
                Notification.created_at >= since,
            ).first()
        )
        if existing:
            return existing
    notification = Notification(
        user_id=user_id,
        category=category,
        title=title,
        message=message,
        link=link,
        scheduled_for=scheduled_for,
    )
    db.session.add(notification)
    if commit:
        db.session.commit()
    return notification


def notify_welcome(user: User) -> None:
    create_notification(
        user.id,
        "system",
        "Welcome to Scheme Saathi",
        "Complete your profile to see schemes you may be eligible for. "
        "You can change the language at any time.",
        "/auth/profile",
        dedupe_hours=24,
    )


def notify_document_processed(document: UploadedDocument) -> None:
    if document.status == "extracted":
        title = "Document text extracted"
        message = (
            f"'{document.doc_type_label}' was processed. Review the extracted fields - "
            "this is not an official verification."
        )
    elif document.status == "ocr_unavailable":
        title = "Document needs manual review"
        message = (
            f"'{document.doc_type_label}' was uploaded, but text extraction is not available "
            "on this server. You can still keep it in your checklist."
        )
    else:
        title = "Document needs review"
        message = f"'{document.doc_type_label}' could not be read clearly. Please check the file."
    create_notification(
        document.user_id,
        "document",
        title,
        message,
        "/documents",
        dedupe_hours=1,
    )


def notify_scheme_saved(user: User, scheme) -> None:
    create_notification(
        user.id,
        "eligibility",
        "Scheme saved",
        f"{scheme.name} was added to your saved schemes. Review the document checklist before applying.",
        f"/schemes/{scheme.slug}",
        dedupe_hours=1,
    )


def notify_application_update(application: Application, note: str | None = None) -> None:
    create_notification(
        application.user_id,
        "application",
        f"Application {application.status_label.lower()}",
        note or f"{application.scheme.name}: {application.status_hint}.",
        f"/applications/{application.id}",
        dedupe_hours=1,
    )


def scan_reminders(inactive_days: int = 7) -> dict:
    """Create follow-up reminders for stale applications and open checklists.

    Intended to be run by a scheduler (cron / APScheduler / `flask notify-scan`).
    """
    now = datetime.utcnow()
    threshold = now - timedelta(days=inactive_days)
    created = 0

    stale_applications = (
        Application.query.filter(
            Application.status.notin_(["approved", "rejected", "withdrawn"]),
            Application.last_activity_at <= threshold,
        )
        .limit(500)
        .all()
    )
    for application in stale_applications:
        notification = create_notification(
            application.user_id,
            "reminder",
            "Follow up on your application",
            f"{application.scheme.name} has had no update for {inactive_days} days. "
            "Check the official portal and record what you find.",
            f"/applications/{application.id}",
            dedupe_hours=24 * 5,
            commit=False,
        )
        if notification and notification.id is None:
            created += 1

    users_missing_docs = (
        db.session.query(User.id)
        .join(UploadedDocument, UploadedDocument.user_id == User.id, isouter=True)
        .filter(User.role == "citizen", UploadedDocument.id.is_(None))
        .limit(300)
        .all()
    )
    for (user_id,) in users_missing_docs:
        notification = create_notification(
            user_id,
            "document",
            "Prepare your documents",
            "Keep your Aadhaar, income certificate and bank passbook ready. "
            "Uploading them helps you complete checklists faster.",
            "/documents",
            dedupe_hours=24 * 14,
            commit=False,
        )
        if notification and notification.id is None:
            created += 1

    db.session.commit()
    return {"reminders_created": created, "stale_applications": len(stale_applications)}
