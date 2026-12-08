"""Versioned JSON API (`/api/v1`).

The API is read-mostly and intentionally conservative: it exposes the curated
scheme library, the rule-based eligibility engine and the citizen's own records.
It never submits a government application and never claims official verification.
"""
from __future__ import annotations

import json
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user

from app.agents.language import SUPPORTED, detect_language
from app.documents.services import checklist_progress
from app.extensions import db
from app.models import (
    Application,
    ChatSession,
    GovernmentScheme,
    Notification,
    SavedScheme,
    UploadedDocument,
)
from app.schemes.eligibility import (
    FIELD_SPECS,
    VERDICTS,
    aggregate_missing,
    evaluate_all,
    evaluate_scheme,
    summarise,
)
from app.schemes.services import (
    CATEGORIES,
    available_states,
    category_label,
    list_schemes,
    save_scheme,
    unsave_scheme,
    is_saved,
)
from app.services import analytics
from app.utils.decorators import api_login_required, rate_limit
from app.utils.security import mask_aadhaar

api_bp = Blueprint("api", __name__)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _error(message: str, status: int = 400, code: str = "bad_request"):
    return (
        jsonify({"ok": False, "error": code, "message": message, "status": status}),
        status,
    )


def _paginated(pagination, serializer) -> dict:
    return {
        "items": [serializer(item) for item in pagination.items],
        "page": pagination.page,
        "pages": pagination.pages,
        "per_page": pagination.per_page,
        "total": pagination.total,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }


def _profile_context() -> tuple[dict, object | None]:
    if not current_user.is_authenticated or not current_user.profile:
        return {}, None
    profile = current_user.profile
    return profile.to_eligibility_context(), profile


def _payload_context(allow_body: bool = True) -> tuple[dict, list[str]]:
    """Start from the saved profile, then apply only known body overrides."""
    context, _ = _profile_context()
    applied: list[str] = []
    if allow_body and request.method in {"POST", "PUT", "PATCH"}:
        body = request.get_json(silent=True) or {}
        body = body.get("profile", body) if isinstance(body, dict) else {}
        if isinstance(body, dict):
            for field, spec in FIELD_SPECS.items():
                if field not in body:
                    continue
                value = body[field]
                if value in (None, ""):
                    context.pop(field, None)
                    continue
                # Keep the engine's expected primitive types.
                if spec["type"] == "number":
                    try:
                        value = float(value) if "." in str(value) else int(value)
                    except (TypeError, ValueError):
                        continue
                elif spec["type"] == "boolean":
                    if isinstance(value, str):
                        value = value.strip().lower() in {"1", "true", "yes", "y"}
                    else:
                        value = bool(value)
                elif spec["type"] == "choice" and value not in spec.get("choices", []):
                    continue
                context[field] = value
                applied.append(field)
    return context, applied


def _assessment_payload(assessment) -> dict:
    data = assessment.to_dict()
    data["scheme"] = {
        "id": assessment.scheme.id,
        "slug": assessment.scheme.slug,
        "name": assessment.scheme.name,
        "category": assessment.scheme.category,
        "level": assessment.scheme.level,
        "state": assessment.scheme.state,
        "data_status": assessment.scheme.data_status,
        "official_url": assessment.scheme.official_url,
        "source_name": assessment.scheme.source_name,
        "source_url": assessment.scheme.source_url,
    }
    return data


# --------------------------------------------------------------------------
# discovery
# --------------------------------------------------------------------------
@api_bp.get("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "app": current_app.config["APP_NAME"],
            "time": datetime.utcnow().isoformat() + "Z",
            "data_status": "sample",
            "llm_provider": current_app.config.get("LLM_PROVIDER", "none"),
            "schemes": GovernmentScheme.query.filter_by(status="active").count(),
        }
    )


@api_bp.get("/stats")
def stats():
    data = analytics.overview()
    return jsonify(
        {
            "ok": True,
            "totals": data["totals"],
            "by_category": data["by_category"],
            "by_level": data["by_level"],
            "verdicts": data["verdicts"],
        }
    )


@api_bp.get("/categories")
def categories():
    counts = {
        slug: GovernmentScheme.query.filter_by(status="active", category=slug).count()
        for slug in CATEGORIES
    }
    return jsonify(
        {
            "ok": True,
            "categories": [
                {
                    "slug": slug,
                    "label": meta["label"],
                    "icon": meta.get("icon"),
                    "description": meta.get("description"),
                    "count": counts.get(slug, 0),
                }
                for slug, meta in CATEGORIES.items()
            ],
            "states": available_states(),
        }
    )


@api_bp.get("/schemes")
@rate_limit("api_schemes", limit=120, window_seconds=60)
def schemes():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    pagination = list_schemes(
        query=(request.args.get("q") or "").strip(),
        state=(request.args.get("state") or "").strip(),
        category=(request.args.get("category") or "").strip(),
        level=(request.args.get("level") or "").strip(),
        page=page,
        per_page=min(request.args.get("per_page", 20, type=int) or 20, 50),
    )
    return jsonify(
        {
            "ok": True,
            "data_status_note": "Sample data unless an administrator marked a record verified.",
            **_paginated(pagination, lambda s: s.to_dict()),
        }
    )


@api_bp.get("/schemes/<slug>")
def scheme_detail(slug: str):
    scheme = GovernmentScheme.query.filter_by(slug=slug, status="active").first()
    if not scheme:
        return _error("Scheme not found.", 404, "not_found")
    return jsonify({"ok": True, "scheme": scheme.to_dict(include_criteria=True)})


@api_bp.get("/schemes/<slug>/checklist")
@api_login_required
def scheme_checklist(slug: str):
    scheme = GovernmentScheme.query.filter_by(slug=slug).first()
    if not scheme:
        return _error("Scheme not found.", 404, "not_found")
    progress = checklist_progress(current_user, scheme)
    return jsonify({"ok": True, "scheme": scheme.slug, **progress})


# --------------------------------------------------------------------------
# eligibility
# --------------------------------------------------------------------------
@api_bp.route("/eligibility", methods=["GET", "POST"])
@api_login_required
@rate_limit("api_eligibility", limit=60, window_seconds=60)
def eligibility():
    context, applied = _payload_context()
    if not context:
        return _error(
            "Add profile details first, or send a 'profile' object in the request body.",
            422,
            "profile_required",
        )
    assessments = evaluate_all(context)
    verdict = request.args.get("verdict", "")
    if verdict in VERDICTS:
        assessments = [a for a in assessments if a.verdict == verdict]
    counts = summarise(assessments)
    limit = min(request.args.get("limit", 50, type=int) or 50, 100)
    return jsonify(
        {
            "ok": True,
            "verdicts": VERDICTS,
            "summary": counts,
            "missing_fields": aggregate_missing(assessments),
            "applied_overrides": applied,
            "results": [_assessment_payload(a) for a in assessments[:limit]],
            "disclaimer": "Rule-based guidance only. Verify on the official portal.",
        }
    )


@api_bp.get("/eligibility/<slug>")
@api_login_required
def eligibility_single(slug: str):
    scheme = GovernmentScheme.query.filter_by(slug=slug, status="active").first()
    if not scheme:
        return _error("Scheme not found.", 404, "not_found")
    context, _ = _payload_context(allow_body=False)
    if not context:
        return _error("Add profile details first.", 422, "profile_required")
    assessment = evaluate_scheme(scheme, context)
    return jsonify({"ok": True, "result": _assessment_payload(assessment)})


# --------------------------------------------------------------------------
# citizen records
# --------------------------------------------------------------------------
@api_bp.get("/me")
@api_login_required
def me():
    if not current_user.is_authenticated:
        return _error("A user session is required for /me.", 401, "authentication_required")
    profile = current_user.profile
    return jsonify(
        {
            "ok": True,
            "user": {
                "id": current_user.id,
                "email": current_user.email,
                "full_name": current_user.full_name,
                "phone_masked": mask_aadhaar(current_user.phone) if current_user.phone else None,
                "preferred_language": current_user.preferred_language,
                "is_admin": current_user.is_admin,
            },
            "profile": (
                {
                    **profile.to_eligibility_context(),
                    "completion_percent": profile.completion_percent,
                    "missing_fields": profile.missing_fields,
                }
                if profile
                else None
            ),
            "counts": {
                "saved": SavedScheme.query.filter_by(user_id=current_user.id).count(),
                "applications": Application.query.filter_by(user_id=current_user.id).count(),
                "documents": UploadedDocument.query.filter_by(user_id=current_user.id).count(),
                "unread_notifications": Notification.query.filter_by(
                    user_id=current_user.id, is_read=False
                ).count(),
            },
        }
    )


@api_bp.get("/saved-schemes")
@api_login_required
def saved_schemes():
    rows = (
        SavedScheme.query.filter_by(user_id=current_user.id)
        .join(GovernmentScheme)
        .order_by(SavedScheme.created_at.desc())
        .all()
    )
    context, _ = _profile_context()
    return jsonify(
        {
            "ok": True,
            "items": [
                {
                    **row.scheme.to_dict(),
                    "saved_at": row.created_at.isoformat() if row.created_at else None,
                    "verdict": (
                        evaluate_scheme(row.scheme, context).verdict if context else None
                    ),
                }
                for row in rows
            ],
        }
    )


@api_bp.route("/saved-schemes/<slug>", methods=["PUT", "DELETE"])
@api_login_required
def saved_scheme_toggle(slug: str):
    scheme = GovernmentScheme.query.filter_by(slug=slug, status="active").first()
    if not scheme:
        return _error("Scheme not found.", 404, "not_found")
    if request.method == "DELETE":
        unsave_scheme(current_user, scheme)
        return jsonify({"ok": True, "saved": False, "slug": scheme.slug})
    save_scheme(current_user, scheme)
    return jsonify({"ok": True, "saved": True, "slug": scheme.slug})


@api_bp.get("/applications")
@api_login_required
def applications():
    rows = (
        Application.query.filter_by(user_id=current_user.id)
        .order_by(Application.last_activity_at.desc())
        .all()
    )
    return jsonify({"ok": True, "items": [app.to_dict() for app in rows]})


@api_bp.get("/documents")
@api_login_required
def documents():
    rows = (
        UploadedDocument.query.filter_by(user_id=current_user.id)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    return jsonify(
        {
            "ok": True,
            "items": [doc.to_dict() for doc in rows],
            "note": "File extraction is advisory. It is not official government verification.",
        }
    )


@api_bp.get("/notifications")
@api_login_required
def notifications():
    rows = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
        .all()
    )
    return jsonify({"ok": True, "items": [item.to_dict() for item in rows]})


# --------------------------------------------------------------------------
# assistant
# --------------------------------------------------------------------------
@api_bp.post("/chat")
@api_login_required
@rate_limit("api_chat", limit=20, window_seconds=60)
def chat():
    from app.chatbot.service import ChatServiceError, handle_message

    body = request.get_json(silent=True) or {}
    message = (body.get("message") or "").strip()
    if not message:
        return _error("Send a 'message' field.", 422, "validation_error")
    language = body.get("language")
    if language and language not in SUPPORTED:
        language = detect_language(message, fallback="en")
    session_id = body.get("session_id")
    try:
        session_id = int(session_id) if session_id else None
    except (TypeError, ValueError):
        session_id = None
    try:
        result = handle_message(
            current_user,
            message,
            language=language,
            session_id=session_id,
            source="api",
        )
    except ChatServiceError as exc:
        return _error(str(exc), 422, "validation_error")
    return jsonify(result)


@api_bp.get("/chat/sessions")
@api_login_required
def chat_sessions():
    rows = (
        ChatSession.query.filter_by(user_id=current_user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(25)
        .all()
    )
    return jsonify(
        {
            "ok": True,
            "items": [
                {
                    "id": row.id,
                    "title": row.title,
                    "language": row.language,
                    "message_count": len(row.messages),
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                }
                for row in rows
            ],
        }
    )


@api_bp.get("/field-specs")
def field_specs():
    """Expose the rule vocabulary so integrators can build matching forms."""
    return jsonify({"ok": True, "fields": FIELD_SPECS, "verdicts": list(VERDICTS)})


@api_bp.errorhandler(404)
def api_not_found(error):  # noqa: ANN001
    return _error("Endpoint not found.", 404, "not_found")


@api_bp.errorhandler(405)
def api_method_not_allowed(error):  # noqa: ANN001
    return _error("Method not allowed for this endpoint.", 405, "method_not_allowed")
