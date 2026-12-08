"""Scheme discovery, details, saving and eligibility routes."""
from __future__ import annotations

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

from app.documents.services import checklist_progress
from app.models import GovernmentScheme
from app.schemes.eligibility import (
    VERDICTS,
    aggregate_missing,
    evaluate_all,
    evaluate_scheme,
    persist_checks,
    summarise,
)
from app.schemes.services import (
    CATEGORIES,
    available_states,
    category_icon,
    category_label,
    get_scheme,
    is_saved,
    list_schemes,
    save_scheme,
    saved_ids,
    semantic_search,
    unsave_scheme,
)
from app.services.notifications import notify_scheme_saved
from app.services.rag import get_retriever
from app.utils.audit import log_action

schemes_bp = Blueprint("schemes", __name__)


@schemes_bp.route("/schemes")
def browse():
    query = (request.args.get("q") or "").strip()
    state = (request.args.get("state") or "").strip()
    category = (request.args.get("category") or "").strip()
    level = (request.args.get("level") or "").strip()
    page = max(request.args.get("page", 1, type=int) or 1, 1)

    pagination = list_schemes(
        query=query, state=state, category=category, level=level, page=page, per_page=9
    )

    context = (
        current_user.profile.to_eligibility_context()
        if current_user.is_authenticated and current_user.profile
        else {}
    )
    assessments = {}
    if context:
        assessments = {
            scheme.id: evaluate_scheme(scheme, context) for scheme in pagination.items
        }

    return render_template(
        "schemes/browse.html",
        pagination=pagination,
        schemes=pagination.items,
        query=query,
        selected_state=state,
        selected_category=category,
        selected_level=level,
        categories=CATEGORIES,
        states=available_states(),
        assessments=assessments,
        saved_ids=saved_ids(current_user),
        category_label=category_label,
        category_icon=category_icon,
        total=GovernmentScheme.query.filter_by(status="active").count(),
    )


@schemes_bp.route("/schemes/<slug>")
def detail(slug: str):
    scheme = get_scheme(slug)
    if not scheme:
        abort(404)
    scheme.view_count = (scheme.view_count or 0) + 1
    from app.extensions import db

    db.session.commit()

    context = (
        current_user.profile.to_eligibility_context()
        if current_user.is_authenticated and current_user.profile
        else {}
    )
    assessment = evaluate_scheme(scheme, context) if context else None
    checklist = (
        checklist_progress(current_user, scheme)
        if current_user.is_authenticated
        else None
    )
    similar = [
        item["scheme"]
        for item in get_retriever().search(scheme.name, limit=5)
        if item["scheme"].id != scheme.id
    ][:3]

    return render_template(
        "schemes/detail.html",
        scheme=scheme,
        assessment=assessment,
        checklist=checklist,
        similar=similar,
        saved=is_saved(current_user, scheme.id),
    )


@schemes_bp.route("/schemes/<slug>/save", methods=["POST"])
@login_required
def toggle_save(slug: str):
    scheme = get_scheme(slug)
    if not scheme:
        abort(404)
    if is_saved(current_user, scheme.id):
        unsave_scheme(current_user, scheme)
        flash("Scheme removed from your saved list.", "info")
        log_action("scheme.unsave", entity="GovernmentScheme", entity_id=scheme.id)
    else:
        save_scheme(current_user, scheme)
        notify_scheme_saved(current_user, scheme)
        flash("Scheme saved to your list.", "success")
        log_action("scheme.save", entity="GovernmentScheme", entity_id=scheme.id)
    return redirect(request.referrer or url_for("schemes.detail", slug=scheme.slug))


@schemes_bp.route("/eligibility", methods=["GET", "POST"])
@login_required
def eligibility():
    profile = current_user.profile
    if not profile or profile.completion_percent < 20:
        return render_template("eligibility.html", needs_profile=True, assessments=[], counts=None)

    context = profile.to_eligibility_context()
    if request.method == "POST":
        assessments = evaluate_all(context)
        persist_checks(current_user.id, assessments, source="eligibility")
        log_action("eligibility.run", entity="CitizenProfile", entity_id=profile.id)
        flash("Eligibility check completed and saved to your history.", "success")
        return redirect(url_for("schemes.eligibility"))

    assessments = evaluate_all(context)
    counts = summarise(assessments)
    verdict_filter = request.args.get("verdict", "")
    if verdict_filter in VERDICTS:
        assessments = [a for a in assessments if a.verdict == verdict_filter]

    return render_template(
        "eligibility.html",
        needs_profile=False,
        assessments=assessments,
        counts=counts,
        profile=profile,
        selected_verdict=verdict_filter,
        missing=aggregate_missing(assessments),
        verdicts=VERDICTS,
    )


@schemes_bp.route("/eligibility/semantic")
def semantic():
    """JSON helper used by the discovery page's 'smart search'."""
    from flask import jsonify

    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"ok": True, "results": []})
    results = semantic_search(query, limit=6)
    return jsonify(
        {
            "ok": True,
            "results": [
                {
                    "slug": item["scheme"].slug,
                    "name": item["scheme"].name,
                    "score": item["score"],
                    "category": category_label(item["scheme"].category),
                    "description": item["scheme"].short_description,
                }
                for item in results
            ],
        }
    )
