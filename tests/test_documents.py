"""Document upload, extraction and checklist tests."""
from __future__ import annotations

import io

from app.models import UploadedDocument


def _upload(client, content: bytes, filename: str, doc_type: str = "aadhaar", scheme_id: str = "0"):
    return client.post(
        "/documents/upload",
        data={
            "doc_type": doc_type,
            "scheme_id": scheme_id,
            "consent": "y",
            "file": (io.BytesIO(content), filename),
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def test_document_page_requires_login(client):
    response = client.get("/documents/", follow_redirects=False)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_upload_png_is_stored_and_listed(citizen, app, png_bytes):
    response = _upload(citizen, png_bytes, "aadhaar-card.png")
    assert response.status_code == 302
    with app.app_context():
        document = UploadedDocument.query.first()
        assert document is not None
        assert document.original_filename == "aadhaar-card.png"
        assert document.consent_given is True
        assert document.status in {"extracted", "needs_review", "ocr_unavailable", "uploaded"}
        assert document.sha256
    listing = citizen.get("/documents/")
    assert b"aadhaar-card.png" in listing.data


def test_upload_rejects_fake_image(citizen):
    response = _upload(citizen, b"this is not a real png", "fake.png")
    assert response.status_code == 302
    follow = citizen.get("/documents/")
    assert b"does not match" in follow.data or b"genuine" in follow.data


def test_upload_requires_consent(citizen, app, png_bytes):
    response = citizen.post(
        "/documents/upload",
        data={"doc_type": "aadhaar", "scheme_id": "0", "file": (io.BytesIO(png_bytes), "no-consent.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        assert UploadedDocument.query.count() == 0


def test_document_detail_and_download_are_private(citizen, app, png_bytes):
    _upload(citizen, png_bytes, "private.png")
    with app.app_context():
        document_id = UploadedDocument.query.first().id
    detail = citizen.get(f"/documents/{document_id}")
    assert detail.status_code == 200
    download = citizen.get(f"/documents/{document_id}/download")
    assert download.status_code == 200
    assert download.headers["Content-Disposition"].startswith("attachment")


def test_other_citizen_cannot_read_document(client, app, png_bytes):
    # Upload as the demo citizen using a separate client/session.
    demo_client = app.test_client()
    demo_client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
    )
    _upload(demo_client, png_bytes, "owned.png")
    with app.app_context():
        document_id = UploadedDocument.query.first().id

    second = app.test_client()
    second.post(
        "/auth/register",
        data={
            "full_name": "Other Citizen",
            "email": "other@example.com",
            "password": "Other@12345",
            "confirm_password": "Other@12345",
            "accept_terms": "y",
        },
    )
    assert second.get(f"/documents/{document_id}").status_code == 404
    assert second.get(f"/documents/{document_id}/download").status_code == 404


def test_delete_document(citizen, app, png_bytes):
    _upload(citizen, png_bytes, "delete-me.png")
    with app.app_context():
        document_id = UploadedDocument.query.first().id
    response = citizen.post(f"/documents/{document_id}/delete", follow_redirects=False)
    assert response.status_code == 302
    with app.app_context():
        assert UploadedDocument.query.count() == 0


def test_checklist_matches_uploaded_document(citizen, app, png_bytes):
    with app.app_context():
        from app.documents.services import checklist_progress
        from app.models import GovernmentScheme, User

        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        before = checklist_progress(user, scheme)
        assert before["total"] > 0

    _upload(citizen, png_bytes, "aadhaar.png", doc_type="aadhaar")

    with app.app_context():
        from app.documents.services import checklist_progress
        from app.models import GovernmentScheme, User

        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        after = checklist_progress(user, scheme)
        assert after["done"] >= 1
        assert after["percent"] > before["percent"]
