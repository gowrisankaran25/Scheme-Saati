"""Registration, login, logout and citizen profile routes."""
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
from flask_login import current_user, login_required, login_user, logout_user

from app.auth.forms import (
    ChangePasswordForm,
    LoginForm,
    ProfileForm,
    RegistrationForm,
    populate_profile_form,
    yes_no_to_bool,
)
from app.extensions import db
from app.models import CitizenProfile, User
from app.services.notifications import create_notification, notify_welcome
from app.utils.audit import log_action
from app.utils.decorators import rate_limit
from app.utils.security import validate_password_strength
from app.utils.validators import ValidationError, clean_text, normalise_phone

auth_bp = Blueprint("auth", __name__)

BOOL_FIELDS = (
    "is_student", "has_aadhaar", "has_bank_account", "is_bpl", "owns_pucca_house",
    "is_street_vendor", "is_artisan", "has_business", "is_woman_head",
)


def _safe_next(target: str | None) -> str | None:
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.netloc or parsed.scheme:
        return None
    if not target.startswith("/") or target.startswith("//"):
        return None
    return target


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit("register", limit=6, window_seconds=300)
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = RegistrationForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please sign in.", "warning")
            return render_template("auth/register.html", form=form)

        problems = validate_password_strength(form.password.data)
        if problems:
            for problem in problems:
                flash(problem, "warning")
            return render_template("auth/register.html", form=form)

        try:
            phone = normalise_phone(form.phone.data)
        except ValidationError as exc:
            flash(str(exc), "warning")
            return render_template("auth/register.html", form=form)

        user = User(
            email=email,
            full_name=clean_text(form.full_name.data, 150),
            phone=phone,
            role="citizen",
            preferred_language=session.get("lang", "en"),
            terms_accepted_at=datetime.utcnow(),
        )
        user.set_password(form.password.data)
        user.profile = CitizenProfile(full_name=form.full_name.data)
        db.session.add(user)
        db.session.commit()

        notify_welcome(user)
        log_action("user.register", entity="User", entity_id=user.id)
        login_user(user)
        session["lang"] = user.preferred_language or "en"
        flash("Welcome to Scheme Saathi. Add a few profile details to get accurate matches.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
@rate_limit("login", limit=12, window_seconds=300)
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.is_locked:
            minutes = int((user.locked_until - datetime.utcnow()).total_seconds() // 60) + 1
            flash(f"Too many failed attempts. Try again in {minutes} minute(s).", "danger")
            log_action("auth.locked_login_attempt", entity="User", entity_id=user.id, actor_id=user.id)
            return render_template("auth/login.html", form=form)

        if not user or not user.check_password(form.password.data):
            if user:
                user.register_failed_login(
                    current_app_config("LOGIN_MAX_ATTEMPTS", 8),
                    current_app_config("LOGIN_LOCK_MINUTES", 15),
                )
                db.session.commit()
            flash("Email or password is incorrect.", "danger")
            log_action(
                "auth.failed_login",
                entity="User",
                entity_id=user.id if user else None,
                actor_id=user.id if user else None,
            )
            return render_template("auth/login.html", form=form)

        if not user.is_active:
            flash("This account has been disabled. Contact the administrator.", "danger")
            return render_template("auth/login.html", form=form)

        user.reset_login_failures()
        db.session.commit()
        login_user(user, remember=form.remember.data)
        session["lang"] = user.preferred_language or "en"
        log_action("auth.login", entity="User", entity_id=user.id)
        next_url = _safe_next(request.args.get("next"))
        return redirect(next_url or url_for("main.dashboard"))

    return render_template("auth/login.html", form=form)


def current_app_config(key: str, default):
    from flask import current_app

    return current_app.config.get(key, default)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_action("auth.logout", entity="User", entity_id=current_user.id)
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user
    profile = user.profile
    if profile is None:
        profile = CitizenProfile(user_id=user.id, full_name=user.full_name)
        db.session.add(profile)
        db.session.commit()

    form = ProfileForm()
    if form.validate_on_submit():
        try:
            phone = normalise_phone(form.phone.data)
        except ValidationError as exc:
            flash(str(exc), "warning")
            return render_template("auth/profile.html", form=form, profile=profile)

        user.full_name = form.full_name.data.strip()
        user.phone = phone
        profile.full_name = form.full_name.data.strip()
        profile.date_of_birth = form.date_of_birth.data
        for field in (
            "gender", "state", "district", "area_type", "occupation", "employment_sector",
            "annual_income", "category", "family_size", "landholding_acres", "education_level",
            "disability_percent", "marital_status", "ration_card_type",
        ):
            value = getattr(form, field).data
            setattr(profile, field, value if value not in ("", None) else None)
        for field in BOOL_FIELDS:
            setattr(profile, field, yes_no_to_bool(getattr(form, field).data))
        db.session.commit()

        if profile.completion_percent >= 80:
            create_notification(
                user.id,
                "eligibility",
                "Profile looks complete",
                "Your profile is detailed enough for accurate eligibility checks. "
                "Run the checker to see your matches.",
                "/eligibility",
                dedupe_hours=24 * 7,
            )
        log_action("profile.update", entity="CitizenProfile", entity_id=profile.id)
        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    if request.method == "GET":
        populate_profile_form(form, user, profile)

    from app.documents.services import checklist_progress
    from app.models import SavedScheme

    saved_count = SavedScheme.query.filter_by(user_id=user.id).count()
    return render_template(
        "auth/profile.html",
        form=form,
        profile=profile,
        saved_count=saved_count,
    )


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
@rate_limit("change_password", limit=6, window_seconds=300)
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Your current password is incorrect.", "danger")
            return render_template("auth/change_password.html", form=form)
        problems = validate_password_strength(form.new_password.data)
        if problems:
            for problem in problems:
                flash(problem, "warning")
            return render_template("auth/change_password.html", form=form)
        current_user.set_password(form.new_password.data)
        db.session.commit()
        log_action("auth.password_changed", entity="User", entity_id=current_user.id)
        flash("Password updated successfully.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("auth/change_password.html", form=form)
