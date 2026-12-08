"""Landing, dashboard, saved schemes and notification routes."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Application, GovernmentScheme, Notification, SavedScheme
from app.schemes.eligibility import evaluate_all, evaluate_scheme, summarise
from app.services.i18n import SUPPORTED_LANGUAGES
from app.utils.audit import log_action

main_bp = Blueprint("main", __name__)


def _safe_back(default_endpoint: str = "main.dashboard") -> str:
    target = request.referrer
    if target:
        parsed = urlparse(target)
        if not parsed.netloc and target.startswith("/") and not target.startswith("//"):
            return target
        if parsed.netloc and parsed.netloc == request.host:
            return target
    return url_for(default_endpoint)


@main_bp.route("/")
def index():
    schemes = GovernmentScheme.query.filter_by(status="active")
    total_schemes = schemes.count()
    states = (
        db.session.query(GovernmentScheme.state)
        .filter(GovernmentScheme.state.isnot(None))
        .distinct()
        .count()
    )
    featured = (
        schemes.order_by(
            GovernmentScheme.data_status.desc(),
            GovernmentScheme.view_count.desc(),
            GovernmentScheme.name.asc(),
        )
        .limit(3)
        .all()
    )
    featured_categories = (
        db.session.query(GovernmentScheme.category)
        .filter(GovernmentScheme.status == "active")
        .distinct()
        .count()
    )
    return render_template(
        "landing.html",
        total_schemes=total_schemes,
        states_count=states,
        languages_count=len(SUPPORTED_LANGUAGES),
        categories_count=featured_categories,
        featured=featured,
    )


@main_bp.route("/dashboard")
@login_required
def dashboard():
    profile = current_user.profile
    context = profile.to_eligibility_context() if profile else {}
    has_profile = bool(profile and profile.completion_percent >= 35)

    assessments = evaluate_all(context) if has_profile else []
    counts = summarise(assessments) if assessments else {
        "total": 0,
        "counts": {"eligible": 0, "potentially_eligible": 0, "ineligible": 0},
        "actionable": 0,
    }
    actionable = [a for a in assessments if a.is_actionable]
    recommended = actionable[:6]

    saved = (
        SavedScheme.query.filter_by(user_id=current_user.id)
        .order_by(SavedScheme.created_at.desc())
        .limit(4)
        .all()
    )
    applications = (
        Application.query.filter_by(user_id=current_user.id)
        .order_by(Application.last_activity_at.desc())
        .limit(5)
        .all()
    )
    open_applications = [app for app in applications if app.is_open]
    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    total_schemes = GovernmentScheme.query.filter_by(status="active").count()

    chart = {
        "eligible": counts["counts"]["eligible"],
        "potential": counts["counts"]["potentially_eligible"],
        "ineligible": counts["counts"]["ineligible"],
    }

    return render_template(
        "dashboard.html",
        profile=profile,
        has_profile=has_profile,
        counts=counts,
        chart=chart,
        recommended=recommended,
        saved=saved,
        applications=applications,
        open_applications=open_applications,
        notifications=notifications,
        total_schemes=total_schemes,
        now=datetime.utcnow(),
    )


@main_bp.route("/saved-schemes")
@login_required
def saved_schemes():
    rows = (
        SavedScheme.query.filter_by(user_id=current_user.id)
        .join(GovernmentScheme)
        .order_by(SavedScheme.created_at.desc())
        .all()
    )
    context = (
        current_user.profile.to_eligibility_context()
        if current_user.profile
        else {}
    )
    assessments = {
        row.scheme.id: evaluate_scheme(row.scheme, context) for row in rows
    }
    return render_template("saved.html", saved=rows, assessments=assessments)


@main_bp.route("/notifications")
@login_required
def notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(60)
        .all()
    )
    return render_template("notifications.html", notifications=items)


@main_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id: int):
    notification = Notification.query.filter_by(
        id=notification_id, user_id=current_user.id
    ).first_or_404()
    if not notification.is_read:
        notification.mark_read()
        db.session.commit()
    if notification.link:
        return redirect(notification.link)
    return redirect(_safe_back("main.notifications"))


@main_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True, "read_at": datetime.utcnow()}
    )
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("main.notifications"))


@main_bp.route("/language/<lang>")
def switch_language(lang: str):
    if lang not in SUPPORTED_LANGUAGES:
        flash("That language is not supported.", "warning")
        return redirect(_safe_back("main.index"))
    session["lang"] = lang
    if current_user.is_authenticated and current_user.preferred_language != lang:
        current_user.preferred_language = lang
        db.session.commit()
    return redirect(_safe_back("main.index"))
