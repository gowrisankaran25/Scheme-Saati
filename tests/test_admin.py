"""Admin dashboard, scheme management, RBAC and audit tests."""
from __future__ import annotations

import json

from app.models import AuditLog, GovernmentScheme

SCHEME_PAYLOAD = {
    "name": "Test Support Scheme",
    "slug": "test-support-scheme",
    "short_description": "A test-only scheme used by the automated suite.",
    "description": "This record exists only for tests and is never presented as official data.",
    "department": "Department of Testing",
    "level": "central",
    "state": "",
    "category": "health",
    "application_mode": "online",
    "official_url": "https://example.gov.in",
    "source_name": "Test source",
    "source_url": "https://example.gov.in/source",
    "tags": "test, health",
    "application_process": "Open the portal | Visit the official portal.",
    "criteria_json": json.dumps(
        [{"field": "age", "operator": "gte", "value": 18, "label": "Adult", "is_hard": True}]
    ),
    "documents_json": json.dumps(
        [{"name": "Aadhaar card", "description": "Identity", "mandatory": True}]
    ),
    "status": "active",
}


def test_admin_dashboard_renders(admin):
    response = admin.get("/admin/")
    assert response.status_code == 200
    assert b"Sample data" in response.data or b"sample" in response.data.lower()


def test_admin_scheme_pages_render(admin):
    for path in ("/admin/schemes", "/admin/schemes/new", "/admin/users", "/admin/analytics", "/admin/audit", "/admin/freshness"):
        response = admin.get(path)
        assert response.status_code == 200, path


def test_admin_can_create_and_edit_scheme(admin, app):
    created = admin.post("/admin/schemes/new", data=SCHEME_PAYLOAD, follow_redirects=False)
    assert created.status_code == 302
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="test-support-scheme").first()
        assert scheme is not None
        assert scheme.data_status == "sample"
        assert len(scheme.required_documents) == 1
        scheme_id = scheme.id

    edit = admin.post(
        f"/admin/schemes/{scheme_id}/edit",
        data={**SCHEME_PAYLOAD, "name": "Test Support Scheme Updated"},
        follow_redirects=False,
    )
    assert edit.status_code == 302
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="test-support-scheme").first()
        assert scheme.name == "Test Support Scheme Updated"


def test_admin_duplicate_slug_is_rejected(admin):
    response = admin.post(
        "/admin/schemes/new",
        data={**SCHEME_PAYLOAD, "slug": "pm-kisan", "name": "Duplicate"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"slug" in response.data.lower()


def test_admin_invalid_criteria_json_is_rejected(admin):
    response = admin.post(
        "/admin/schemes/new",
        data={**SCHEME_PAYLOAD, "criteria_json": "{not json}"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"json" in response.data.lower()


def test_verify_unverify_and_toggle(admin, app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        scheme_id = scheme.id
        assert scheme.data_status == "sample"

    verified = admin.post(f"/admin/schemes/{scheme_id}/verify", follow_redirects=False)
    assert verified.status_code == 302
    with app.app_context():
        scheme = GovernmentScheme.query.get(scheme_id)
        assert scheme.data_status == "verified"
        assert scheme.verified_at is not None
        assert AuditLog.query.filter_by(action="admin.scheme_verify").count() >= 1

    unverified = admin.post(f"/admin/schemes/{scheme_id}/unverify", follow_redirects=False)
    assert unverified.status_code == 302
    with app.app_context():
        assert GovernmentScheme.query.get(scheme_id).data_status == "sample"

    admin.post(f"/admin/schemes/{scheme_id}/toggle", follow_redirects=False)
    with app.app_context():
        assert GovernmentScheme.query.get(scheme_id).status == "inactive"
    admin.post(f"/admin/schemes/{scheme_id}/toggle", follow_redirects=False)
    with app.app_context():
        assert GovernmentScheme.query.get(scheme_id).status == "active"


def test_admin_user_detail_renders(admin):
    response = admin.get("/admin/users/2")
    assert response.status_code == 200
    assert b"demo@schemesaathi.local" in response.data


def test_citizen_cannot_mutate_admin_state(client, app):
    client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
    )
    with app.app_context():
        scheme_id = GovernmentScheme.query.filter_by(slug="pm-kisan").first().id

    for path in (
        f"/admin/schemes/{scheme_id}/verify",
        f"/admin/schemes/{scheme_id}/unverify",
        f"/admin/schemes/{scheme_id}/toggle",
    ):
        assert client.post(path, follow_redirects=False).status_code == 403
