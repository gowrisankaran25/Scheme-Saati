"""Application tracking routes."""
from __future__ import annotations

from datetime import datetime

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app.applications.forms import NewApplicationForm, UpdateApplicationForm
from app.documents.services import checklist_progress
from app.extensions import db
from app.models import Application, ApplicationStatusHistory, GovernmentScheme
from app.services.notifications import notify_application_update
from app.utils.audit import log_action

applications_bp = Blueprint("applications", __name__)


def _scheme_choices():
    schemes = (
        GovernmentScheme.query.filter_by(status="active")
        .order_by(GovernmentScheme.name.asc())
        .all()
    )
    return [(scheme.id, scheme.name) for scheme in schemes]


@applications_bp.route("/")
@login_required
def index():
    applications = (
        Application.query.filter_by(user_id=current_user.id)
        .order_by(Application.last_activity_at.desc())
        .all()
    )
    open_count = sum(1 for app in applications if app.is_open)
    return render_template(
        "applications/index.html",
        applications=applications,
        open_count=open_count,
    )


@applications_bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    form = NewApplicationForm()
    form.scheme_id.choices = _scheme_choices()
    if request.method == "GET":
        requested_scheme = request.args.get("scheme", type=int)
        if requested_scheme:
            form.scheme_id.data = requested_scheme

    if form.validate_on_submit():
        scheme = db.session.get(GovernmentScheme, form.scheme_id.data)
        if not scheme or scheme.status != "active":
            flash("Please choose an active scheme.", "warning")
            return render_template("applications/new.html", form=form)

        existing = Application.query.filter(
            Application.user_id == current_user.id,
            Application.scheme_id == scheme.id,
            Application.status.notin_(["approved", "rejected", "withdrawn"]),
        ).first()
        if existing:
            flash("You are already tracking an open application for this scheme.", "info")
            return redirect(url_for("applications.detail", application_id=existing.id))

        application = Application(
            user_id=current_user.id,
            scheme_id=scheme.id,
            reference_no=Application.new_reference(),
            notes=(form.notes.data or "").strip() or None,
            last_activity_at=datetime.utcnow(),
        )
        application.set_status(
            form.status.data if form.status.data in Application.STATUS_META else "draft",
            note="Tracking started by the citizen. This is not an official government status.",
            changed_by_id=current_user.id,
        )
        db.session.add(application)
        db.session.commit()
        notify_application_update(application, "You started tracking this application in Scheme Saathi.")
        log_action("application.create", entity="Application", entity_id=application.id)
        flash("Application tracking started. Updates are recorded by you, not by the government.", "success")
        return redirect(url_for("applications.detail", application_id=application.id))

    return render_template("applications/new.html", form=form)


@applications_bp.route("/<int:application_id>")
@login_required
def detail(application_id: int):
    application = Application.query.filter_by(
        id=application_id, user_id=current_user.id
    ).first_or_404()
    form = UpdateApplicationForm(status=application.status)
    checklist = (
        checklist_progress(current_user, application.scheme)
        if application.scheme
        else None
    )
    return render_template(
        "applications/detail.html",
        application=application,
        form=form,
        checklist=checklist,
    )


@applications_bp.route("/<int:application_id>/update", methods=["POST"])
@login_required
def update(application_id: int):
    application = Application.query.filter_by(
        id=application_id, user_id=current_user.id
    ).first_or_404()
    form = UpdateApplicationForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "warning")
        return redirect(url_for("applications.detail", application_id=application.id))

    note = (form.note.data or "").strip() or None
    new_status = form.status.data
    if new_status == application.status and not note:
        flash("Choose a new stage or add a note before saving.", "info")
        return redirect(url_for("applications.detail", application_id=application.id))

    if application.status in {"approved", "rejected", "withdrawn"}:
        flash("This application is closed and cannot be updated. Create a new tracking entry if needed.", "warning")
        return redirect(url_for("applications.detail", application_id=application.id))

    application.set_status(new_status, note=note, changed_by_id=current_user.id)
    db.session.commit()
    notify_application_update(application, note)
    log_action(
        "application.update",
        entity="Application",
        entity_id=application.id,
        details={"status": new_status},
    )
    flash("Your tracking update was saved. This is not an official government status.", "success")
    return redirect(url_for("applications.detail", application_id=application.id))


@applications_bp.route("/<int:application_id>/withdraw", methods=["POST"])
@login_required
def withdraw(application_id: int):
    application = Application.query.filter_by(
        id=application_id, user_id=current_user.id
    ).first_or_404()
    if application.is_open:
        application.set_status(
            "withdrawn",
            note="Withdrawn by the citizen from Scheme Saathi tracking.",
            changed_by_id=current_user.id,
        )
        db.session.commit()
        log_action("application.withdraw", entity="Application", entity_id=application.id)
        flash("Application tracking closed as withdrawn.", "info")
    return redirect(url_for("applications.detail", application_id=application.id))
