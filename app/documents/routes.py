"""Secure document upload, OCR processing and checklist routes."""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required

from app.documents.forms import ReviewDocumentForm, UploadDocumentForm
from app.documents.services import build_checklist, checklist_progress
from app.extensions import db
from app.models import GovernmentScheme, SavedScheme, UploadedDocument
from app.services.notifications import notify_document_processed
from app.services.ocr import ocr_status, process_document
from app.utils.audit import log_action
from app.utils.decorators import rate_limit
from app.utils.security import (
    extension_of,
    is_allowed_extension,
    safe_stored_name,
    sanitize_filename,
    sniff_is_valid,
)

documents_bp = Blueprint("documents", __name__)


def _user_root() -> Path:
    return Path(current_app.config["UPLOAD_FOLDER"]) / f"user_{current_user.id}"


def _owned_document(document_id: int) -> UploadedDocument:
    document = UploadedDocument.query.filter_by(
        id=document_id, user_id=current_user.id
    ).first()
    if not document:
        abort(404)
    return document


def _scheme_choices():
    schemes = (
        GovernmentScheme.query.filter_by(status="active")
        .order_by(GovernmentScheme.name.asc())
        .all()
    )
    return [(0, "Not linked to a scheme")] + [(s.id, s.name) for s in schemes]


@documents_bp.route("/")
@login_required
def index():
    form = UploadDocumentForm()
    form.scheme_id.choices = _scheme_choices()
    documents = (
        UploadedDocument.query.filter_by(user_id=current_user.id)
        .order_by(UploadedDocument.created_at.desc())
        .all()
    )
    saved = (
        SavedScheme.query.filter_by(user_id=current_user.id)
        .join(GovernmentScheme)
        .order_by(SavedScheme.created_at.desc())
        .limit(4)
        .all()
    )
    checklists = [
        {"scheme": row.scheme, "progress": checklist_progress(current_user, row.scheme)}
        for row in saved
    ]
    return render_template(
        "documents/index.html",
        form=form,
        documents=documents,
        checklists=checklists,
        ocr=ocr_status(),
        quota=current_app.config["MAX_DOCUMENTS_PER_USER"],
    )


@documents_bp.route("/upload", methods=["POST"])
@login_required
@rate_limit("document_upload", limit=12, window_seconds=300)
def upload():
    form = UploadDocumentForm()
    form.scheme_id.choices = _scheme_choices()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "warning")
        return redirect(url_for("documents.index"))

    count = UploadedDocument.query.filter_by(user_id=current_user.id).count()
    if count >= current_app.config["MAX_DOCUMENTS_PER_USER"]:
        flash("You have reached the document limit. Delete an old file before uploading another.", "warning")
        return redirect(url_for("documents.index"))

    upload_file = form.file.data
    filename = sanitize_filename(upload_file.filename)
    extension = extension_of(filename)
    if not is_allowed_extension(filename):
        flash("Only PDF, JPG, PNG or WEBP files are accepted.", "danger")
        return redirect(url_for("documents.index"))

    header = upload_file.stream.read(16)
    upload_file.stream.seek(0)
    if not sniff_is_valid(header, extension):
        flash("The file content does not match its extension. Please upload a genuine document.", "danger")
        return redirect(url_for("documents.index"))

    scheme_id = form.scheme_id.data or None
    if scheme_id and not db.session.get(GovernmentScheme, scheme_id):
        scheme_id = None

    user_dir = _user_root()
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = safe_stored_name(filename)
    path = user_dir / stored_name
    upload_file.save(path)

    if path.stat().st_size == 0:
        path.unlink(missing_ok=True)
        flash("The uploaded file was empty.", "danger")
        return redirect(url_for("documents.index"))

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    relative = path.relative_to(Path(current_app.config["UPLOAD_FOLDER"])).as_posix()

    document = UploadedDocument(
        user_id=current_user.id,
        scheme_id=scheme_id,
        doc_type=form.doc_type.data,
        original_filename=filename,
        stored_filename=stored_name,
        storage_path=relative,
        mime_type=upload_file.mimetype,
        size_bytes=path.stat().st_size,
        sha256=digest,
        status="processing",
        consent_given=True,
    )
    db.session.add(document)
    db.session.commit()

    try:
        result = process_document(path, current_app.config.get("OCR_LANGUAGE", "eng"))
        document.status = result["status"]
        document.ocr_backend = result.get("ocr_backend")
        document.extracted_text = result.get("text") or None
        document.extracted_fields = result.get("fields") or {}
        document.confidence = result.get("confidence")
        notes = list(result.get("warnings") or [])
        if result.get("message"):
            notes.append(result["message"])
        document.review_notes = "\n".join(notes) or None
        if result.get("fields", {}).get("detected_doc_type") and form.doc_type.data == "other":
            document.doc_type = result["fields"]["detected_doc_type"]
        db.session.commit()
    except Exception:  # noqa: BLE001 - the file is kept for manual review
        current_app.logger.exception("Document processing failed for %s", document.id)
        document.status = "needs_review"
        document.review_notes = "Automatic processing failed. The file is stored for manual review."
        db.session.commit()

    notify_document_processed(document)
    log_action(
        "document.upload",
        entity="UploadedDocument",
        entity_id=document.id,
        details={"status": document.status, "backend": document.ocr_backend},
    )
    flash("Document uploaded. Extracted text is advisory, not official verification.", "success")
    return redirect(url_for("documents.detail", document_id=document.id))


@documents_bp.route("/<int:document_id>")
@login_required
def detail(document_id: int):
    document = _owned_document(document_id)
    form = ReviewDocumentForm(
        doc_type=document.doc_type,
        note=document.review_notes if document.is_reviewed else "",
    )
    linked_scheme = document.scheme
    checklist = (
        checklist_progress(current_user, linked_scheme) if linked_scheme else None
    )
    return render_template(
        "documents/detail.html",
        document=document,
        form=form,
        linked_scheme=linked_scheme,
        checklist=checklist,
    )


@documents_bp.route("/<int:document_id>/download")
@login_required
def download(document_id: int):
    document = _owned_document(document_id)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / document.storage_path
    if not path.exists():
        abort(404)
    log_action("document.download", entity="UploadedDocument", entity_id=document.id)
    return send_file(
        path,
        as_attachment=True,
        download_name=document.original_filename,
        mimetype=document.mime_type or "application/octet-stream",
    )


@documents_bp.route("/<int:document_id>/review", methods=["POST"])
@login_required
def review(document_id: int):
    document = _owned_document(document_id)
    form = ReviewDocumentForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "warning")
        return redirect(url_for("documents.detail", document_id=document.id))
    document.doc_type = form.doc_type.data
    document.is_reviewed = True
    document.reviewed_at = datetime.utcnow()
    note = (form.note.data or "").strip()
    document.review_notes = (
        (note + "\n\n" if note else "")
        + "Reviewed by the account owner. This is not official government verification."
    )
    db.session.commit()
    log_action("document.review", entity="UploadedDocument", entity_id=document.id)
    flash("Review saved. This does not constitute official verification.", "success")
    return redirect(url_for("documents.detail", document_id=document.id))


@documents_bp.route("/<int:document_id>/delete", methods=["POST"])
@login_required
def delete(document_id: int):
    document = _owned_document(document_id)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / document.storage_path
    try:
        path.unlink(missing_ok=True)
    except OSError:
        current_app.logger.warning("Could not delete file %s", path)
    db.session.delete(document)
    db.session.commit()
    log_action("document.delete", entity="UploadedDocument", entity_id=document_id)
    flash("Document deleted permanently.", "info")
    return redirect(url_for("documents.index"))
