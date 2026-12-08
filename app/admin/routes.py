"""Administrator dashboard, scheme management, analytics and audit views."""
from __future__ import annotations

import json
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
from flask_login import current_user
from sqlalchemy import or_

from app.admin.forms import SchemeForm, criteria_to_text, documents_to_text, parse_process, process_to_text
from app.extensions import db
from app.models import (
    AdminUser,
    Application,
    AuditLog,
    ChatMessage,
    ChatSession,
    GovernmentScheme,
    Notification,
    UploadedDocument,
    User,
)
from app.services import analytics
from app.services.rag import invalidate_retriever
from app.schemes.eligibility import FIELD_SPECS
from app.schemes.services import CATEGORIES, category_label
from app.utils.audit import log_action
from app.utils.validators import slugify

admin_bp = Blueprint("admin", __name__)

VALID_OPERATORS = {"eq", "neq", "in", "nin", "gte", "lte", "gt", "lt", "between", "truthy", "falsy", "contains", "any_of"}


@admin_bp.before_request
def _require_admin():
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login", next=request.path))
    if not current_user.is_admin:
        abort(403)
    return None


def _alert_count() -> int:
    return Notification.query.filter_by(user_id=current_user.id, is_read=False).count()


@admin_bp.route("/")
def dashboard():
    data = analytics.overview()
    freshness = analytics.data_freshness()
    sample_count = sum(1 for item in freshness if item["data_status"] == "sample")
    stale_count = sum(
        1
        for item in freshness
        if item["data_status"] == "verified" and item["verified_at"] and (datetime.utcnow() - item["verified_at"]).days > 180
    )
    health = {
        "database": "ok",
        "llm": "configured" if _llm_configured() else "offline mode",
        "ocr": _ocr_label(),
        "schemes_active": data["totals"]["active_schemes"],
    }
    return render_template(
        "admin/dashboard.html",
        data=data,
        top_schemes=analytics.top_schemes(6),
        recent_users=analytics.recent_users(6),
        sample_count=sample_count,
        stale_count=stale_count,
        health=health,
        freshness=freshness[:8],
        unread=_alert_count(),
    )


def _llm_configured() -> bool:
    from flask import current_app

    return current_app.config.get("LLM_PROVIDER", "none") != "none" and bool(
        current_app.config.get("LLM_API_KEY") or current_app.config.get("LLM_PROVIDER") == "ollama"
    )


def _ocr_label() -> str:
    from app.services.ocr import ocr_status

    status = ocr_status()
    return "tesseract ready" if status["available"] else "manual review (no tesseract)"


@admin_bp.route("/schemes")
def schemes():
    q = (request.args.get("q") or "").strip()
    status = request.args.get("status", "")
    data_status = request.args.get("data_status", "")
    page = max(request.args.get("page", 1, type=int) or 1, 1)

    query = GovernmentScheme.query
    if q:
        needle = f"%{q}%"
        query = query.filter(
            or_(
                GovernmentScheme.name.ilike(needle),
                GovernmentScheme.department.ilike(needle),
                GovernmentScheme.slug.ilike(needle),
            )
        )
    if status:
        query = query.filter(GovernmentScheme.status == status)
    if data_status:
        query = query.filter(GovernmentScheme.data_status == data_status)
    pagination = query.order_by(GovernmentScheme.name.asc()).paginate(
        page=page, per_page=20, error_out=False
    )
    return render_template(
        "admin/schemes.html",
        pagination=pagination,
        schemes=pagination.items,
        q=q,
        selected_status=status,
        selected_data_status=data_status,
        category_label=category_label,
        counts={
            "total": GovernmentScheme.query.count(),
            "active": GovernmentScheme.query.filter_by(status="active").count(),
            "verified": GovernmentScheme.query.filter_by(data_status="verified").count(),
            "sample": GovernmentScheme.query.filter_by(data_status="sample").count(),
        },
    )


def _empty_form_values() -> dict:
    return {
        "criteria_json": json.dumps(
            [
                {
                    "field": "age",
                    "operator": "gte",
                    "value": 18,
                    "label": "Applicant is 18 years or older",
                    "is_hard": True,
                }
            ],
            indent=2,
        ),
        "documents_json": json.dumps(
            [{"name": "Aadhaar card", "description": "Identity proof", "mandatory": True}],
            indent=2,
        ),
        "application_process": "Open the official portal | Use the link on this page.\nSubmit the form | Complete verification through the department.",
        "tags": "",
    }


def _parse_criteria(raw: str) -> list[dict]:
    try:
        data = json.loads(raw or "[]")
    except ValueError as exc:
        raise ValueError(f"Eligibility rules are not valid JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("Provide at least one eligibility rule as a JSON array.")
    cleaned = []
    for index, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("field"):
            raise ValueError(f"Rule {index + 1} needs a 'field'.")
        field = item["field"]
        operator = item.get("operator", "eq")
        if operator not in VALID_OPERATORS:
            raise ValueError(f"Rule {index + 1}: unsupported operator '{operator}'.")
        if operator == "any_of":
            value = item.get("value")
            if not isinstance(value, list) or not value:
                raise ValueError(f"Rule {index + 1}: any_of needs a list of sub-conditions.")
            for sub in value:
                if not isinstance(sub, dict) or sub.get("field") not in FIELD_SPECS:
                    raise ValueError(f"Rule {index + 1}: any_of contains an unknown field.")
        elif field not in FIELD_SPECS:
            raise ValueError(f"Rule {index + 1}: unknown field '{field}'.")
        cleaned.append(
            {
                "field": field,
                "operator": operator,
                "value": item.get("value"),
                "label": (item.get("label") or field.replace("_", " ").title())[:300],
                "is_hard": bool(item.get("is_hard", True)),
                "help_text": (item.get("help_text") or "")[:400] or None,
            }
        )
    return cleaned


def _parse_documents(raw: str) -> list[dict]:
    try:
        data = json.loads(raw or "[]")
    except ValueError as exc:
        raise ValueError(f"Required documents are not valid JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("Provide at least one required document as a JSON array.")
    cleaned = []
    for index, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("name"):
            raise ValueError(f"Document {index + 1} needs a name.")
        cleaned.append(
            {
                "name": item["name"][:200],
                "description": (item.get("description") or "")[:500],
                "mandatory": bool(item.get("mandatory", True)),
            }
        )
    return cleaned


def _apply_form(scheme: GovernmentScheme, form: SchemeForm, criteria: list[dict], documents: list[dict]) -> None:
    from app.models import EligibilityCriteria, RequiredDocument

    scheme.name = form.name.data.strip()
    scheme.name_ta = (form.name_ta.data or "").strip() or None
    scheme.name_hi = (form.name_hi.data or "").strip() or None
    scheme.short_description = form.short_description.data.strip()
    scheme.description = form.description.data.strip()
    scheme.department = form.department.data.strip()
    scheme.level = form.level.data
    scheme.state = form.state.data if form.level.data == "state" else None
    scheme.category = form.category.data
    scheme.target_beneficiaries = (form.target_beneficiaries.data or "").strip() or None
    scheme.benefits = (form.benefits.data or "").strip() or None
    scheme.eligibility_summary = (form.eligibility_summary.data or "").strip() or None
    scheme.income_limit = form.income_limit.data
    scheme.age_min = form.age_min.data
    scheme.age_max = form.age_max.data
    scheme.application_mode = form.application_mode.data
    scheme.official_url = form.official_url.data.strip()
    scheme.source_name = form.source_name.data.strip()
    scheme.source_url = form.source_url.data.strip()
    scheme.status = form.status.data
    scheme.tags = [tag.strip() for tag in (form.tags.data or "").split(",") if tag.strip()]
    scheme.application_process = parse_process(form.application_process.data or "")

    for criterion in list(scheme.criteria):
        db.session.delete(criterion)
    for document in list(scheme.required_documents):
        db.session.delete(document)
    db.session.flush()

    for index, item in enumerate(criteria):
        scheme.criteria.append(
            EligibilityCriteria(
                field=item["field"],
                operator=item["operator"],
                value=item["value"],
                label=item["label"],
                help_text=item["help_text"],
                is_hard=item["is_hard"],
                sort_order=index,
            )
        )
    for index, item in enumerate(documents):
        scheme.required_documents.append(
            RequiredDocument(
                name=item["name"],
                description=item["description"],
                mandatory=item["mandatory"],
                sort_order=index,
            )
        )


@admin_bp.route("/schemes/new", methods=["GET", "POST"])
def new_scheme():
    form = SchemeForm()
    if request.method == "GET":
        for key, value in _empty_form_values().items():
            getattr(form, key).data = value
        form.status.data = "active"
        form.level.data = "central"
        form.application_mode.data = "online"
        form.source_name.data = "myScheme.gov.in"

    if form.validate_on_submit():
        try:
            criteria = _parse_criteria(form.criteria_json.data)
            documents = _parse_documents(form.documents_json.data)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("admin/scheme_form.html", form=form, scheme=None)

        slug = slugify(form.slug.data or form.name.data)
        if not slug:
            flash("Provide a valid slug.", "warning")
            return render_template("admin/scheme_form.html", form=form, scheme=None)
        base_slug, counter = slug, 2
        while GovernmentScheme.query.filter_by(slug=slug).first():
            slug = f"{base_slug}-{counter}"
            counter += 1

        scheme = GovernmentScheme(slug=slug, data_status="sample")
        _apply_form(scheme, form, criteria, documents)
        db.session.add(scheme)
        db.session.commit()
        invalidate_retriever()
        log_action("admin.scheme_create", entity="GovernmentScheme", entity_id=scheme.id)
        flash("Scheme created as sample data. Verify it before relying on it.", "success")
        return redirect(url_for("admin.schemes"))

    return render_template("admin/scheme_form.html", form=form, scheme=None)


@admin_bp.route("/schemes/<int:scheme_id>/edit", methods=["GET", "POST"])
def edit_scheme(scheme_id: int):
    scheme = db.session.get(GovernmentScheme, scheme_id) or abort(404)
    form = SchemeForm()
    if request.method == "GET":
        form.name.data = scheme.name
        form.name_ta.data = scheme.name_ta
        form.name_hi.data = scheme.name_hi
        form.slug.data = scheme.slug
        form.short_description.data = scheme.short_description
        form.description.data = scheme.description
        form.department.data = scheme.department
        form.level.data = scheme.level
        form.state.data = scheme.state or ""
        form.category.data = scheme.category
        form.target_beneficiaries.data = scheme.target_beneficiaries
        form.benefits.data = scheme.benefits
        form.eligibility_summary.data = scheme.eligibility_summary
        form.income_limit.data = scheme.income_limit
        form.age_min.data = scheme.age_min
        form.age_max.data = scheme.age_max
        form.application_mode.data = scheme.application_mode or "online"
        form.official_url.data = scheme.official_url
        form.source_name.data = scheme.source_name
        form.source_url.data = scheme.source_url
        form.tags.data = ", ".join(scheme.tags or [])
        form.application_process.data = process_to_text(scheme.application_process)
        form.criteria_json.data = criteria_to_text(scheme.criteria)
        form.documents_json.data = documents_to_text(scheme.required_documents)
        form.status.data = scheme.status

    if form.validate_on_submit():
        try:
            criteria = _parse_criteria(form.criteria_json.data)
            documents = _parse_documents(form.documents_json.data)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("admin/scheme_form.html", form=form, scheme=scheme)

        slug = slugify(form.slug.data or form.name.data)
        conflict = GovernmentScheme.query.filter(
            GovernmentScheme.slug == slug, GovernmentScheme.id != scheme.id
        ).first()
        if conflict:
            flash("That slug is already used by another scheme.", "warning")
            return render_template("admin/scheme_form.html", form=form, scheme=scheme)
        scheme.slug = slug
        _apply_form(scheme, form, criteria, documents)
        db.session.commit()
        invalidate_retriever()
        log_action("admin.scheme_edit", entity="GovernmentScheme", entity_id=scheme.id)
        flash("Scheme updated. Cached search index refreshed.", "success")
        return redirect(url_for("admin.schemes"))

    return render_template("admin/scheme_form.html", form=form, scheme=scheme)


@admin_bp.route("/schemes/<int:scheme_id>/verify", methods=["POST"])
def verify_scheme(scheme_id: int):
    scheme = db.session.get(GovernmentScheme, scheme_id) or abort(404)
    scheme.data_status = "verified"
    scheme.verified_at = datetime.utcnow()
    scheme.last_checked_at = datetime.utcnow()
    scheme.verified_by_id = current_user.id
    db.session.commit()
    invalidate_retriever()
    log_action("admin.scheme_verify", entity="GovernmentScheme", entity_id=scheme.id)
    flash(f"'{scheme.name}' marked as verified against the official source.", "success")
    return redirect(request.referrer or url_for("admin.schemes"))


@admin_bp.route("/schemes/<int:scheme_id>/unverify", methods=["POST"])
def unverify_scheme(scheme_id: int):
    scheme = db.session.get(GovernmentScheme, scheme_id) or abort(404)
    scheme.data_status = "sample"
    scheme.verified_at = None
    scheme.verified_by_id = None
    db.session.commit()
    invalidate_retriever()
    log_action("admin.scheme_unverify", entity="GovernmentScheme", entity_id=scheme.id)
    flash(f"'{scheme.name}' marked as sample data.", "info")
    return redirect(request.referrer or url_for("admin.schemes"))


@admin_bp.route("/schemes/<int:scheme_id>/toggle", methods=["POST"])
def toggle_scheme(scheme_id: int):
    scheme = db.session.get(GovernmentScheme, scheme_id) or abort(404)
    scheme.status = "inactive" if scheme.status == "active" else "active"
    db.session.commit()
    invalidate_retriever()
    log_action("admin.scheme_toggle", entity="GovernmentScheme", entity_id=scheme.id, details={"status": scheme.status})
    flash(f"Scheme marked {scheme.status}.", "info")
    return redirect(request.referrer or url_for("admin.schemes"))


@admin_bp.route("/users")
def users():
    q = (request.args.get("q") or "").strip()
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    query = User.query.filter(User.role == "citizen")
    if q:
        needle = f"%{q}%"
        query = query.filter(or_(User.email.ilike(needle), User.full_name.ilike(needle)))
    pagination = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    return render_template("admin/users.html", pagination=pagination, users=pagination.items, q=q)


@admin_bp.route("/users/<int:user_id>")
def user_detail(user_id: int):
    user = db.session.get(User, user_id) or abort(404)
    if user.is_admin and user.id != current_user.id:
        flash("Administrator accounts are not listed in the citizen directory.", "info")
        return redirect(url_for("admin.users"))
    applications = (
        Application.query.filter_by(user_id=user.id)
        .order_by(Application.last_activity_at.desc())
        .limit(10)
        .all()
    )
    document_stats = {
        "total": UploadedDocument.query.filter_by(user_id=user.id).count(),
        "reviewed": UploadedDocument.query.filter_by(user_id=user.id, is_reviewed=True).count(),
    }
    chat_count = (
        ChatMessage.query.join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatSession.user_id == user.id)
        .count()
    )
    return render_template(
        "admin/user_detail.html",
        user=user,
        applications=applications,
        document_stats=document_stats,
        chat_count=chat_count,
    )


@admin_bp.route("/analytics")
def analytics_view():
    data = analytics.overview()
    return render_template(
        "admin/analytics.html",
        data=data,
        top_schemes=analytics.top_schemes(10),
        freshness=analytics.data_freshness(),
        category_label=category_label,
    )


@admin_bp.route("/audit")
def audit():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    pagination = AuditLog.query.order_by(AuditLog.created_at.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    return render_template("admin/audit.html", pagination=pagination, logs=pagination.items)


@admin_bp.route("/freshness")
def freshness():
    items = analytics.data_freshness()
    return render_template(
        "admin/freshness.html",
        items=items,
        categories=CATEGORIES,
    )
