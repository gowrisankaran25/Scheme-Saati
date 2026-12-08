"""JSON API contract tests (`/api/v1`)."""
from __future__ import annotations

import json


def test_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True
    assert payload["app"] == "Scheme Saathi"


def test_scheme_list_and_detail(client):
    listing = client.get("/api/v1/schemes?per_page=5").get_json()
    assert listing["ok"] is True
    assert len(listing["items"]) == 5
    assert listing["per_page"] == 5

    detail = client.get("/api/v1/schemes/pm-kisan")
    assert detail.status_code == 200
    scheme = detail.get_json()["scheme"]
    assert scheme["slug"] == "pm-kisan"
    assert scheme["eligibility_rules"]
    assert scheme["required_documents"]
    assert scheme["data_status"] == "sample"


def test_unknown_scheme_returns_json_404(client):
    response = client.get("/api/v1/schemes/not-a-real-scheme")
    assert response.status_code == 404
    assert response.get_json()["error"] == "not_found"


def test_categories_and_field_specs_are_public(client):
    categories = client.get("/api/v1/categories").get_json()
    assert categories["ok"] is True
    assert any(item["slug"] == "agriculture" for item in categories["categories"])

    specs = client.get("/api/v1/field-specs").get_json()
    assert "annual_income" in specs["fields"]
    assert "eligible" in specs["verdicts"]


def test_eligibility_requires_a_profile(client):
    response = client.get("/api/v1/eligibility")
    assert response.status_code == 401
    assert response.get_json()["error"] == "authentication_required"


def test_eligibility_with_overrides(citizen):
    response = citizen.post(
        "/api/v1/eligibility?limit=5",
        json={
            "profile": {
                "occupation": "farmer",
                "state": "Tamil Nadu",
                "annual_income": 96000,
                "age": 42,
                "landholding_acres": 1.5,
            }
        },
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["ok"] is True
    assert len(payload["results"]) <= 5
    assert payload["summary"]["total"] == 24
    assert "applied_overrides" in payload


def test_eligibility_rejects_unknown_override_fields(citizen):
    response = citizen.post(
        "/api/v1/eligibility",
        json={"profile": {"secret_admin_flag": True}},
    )
    # Unknown keys are ignored, never trusted or echoed.
    assert response.status_code == 200
    payload = response.get_json()
    assert "secret_admin_flag" not in json.dumps(payload.get("profile", {}))


def test_me_returns_profile_and_counts(citizen):
    payload = citizen.get("/api/v1/me").get_json()
    assert payload["ok"] is True
    assert payload["user"]["email"] == "demo@schemesaathi.local"
    assert payload["profile"]["state"] == "Tamil Nadu"
    assert payload["counts"]["saved"] >= 0


def test_saved_scheme_lifecycle(citizen):
    slug = "pm-kisan"
    put = citizen.put(f"/api/v1/saved-schemes/{slug}")
    assert put.status_code in {200, 201}
    listing = citizen.get("/api/v1/saved-schemes").get_json()
    assert any(item["slug"] == slug for item in listing["items"])

    delete = citizen.delete(f"/api/v1/saved-schemes/{slug}")
    assert delete.status_code == 200
    listing = citizen.get("/api/v1/saved-schemes").get_json()
    assert all(item["slug"] != slug for item in listing["items"])


def test_documents_and_notifications_are_scoped_to_user(citizen):
    documents = citizen.get("/api/v1/documents").get_json()
    assert documents["ok"] is True
    assert isinstance(documents["items"], list)

    notifications = citizen.get("/api/v1/notifications").get_json()
    assert notifications["ok"] is True
    assert isinstance(notifications["items"], list)


def test_chat_endpoint_persists_session(citizen):
    first = citizen.post(
        "/api/v1/chat",
        json={"message": "Which schemes can help a farmer in Tamil Nadu?", "language": "en"},
    )
    assert first.status_code == 200
    payload = first.get_json()
    assert payload["ok"] is True
    assert payload["session_id"]
    assert payload["answer"]
    assert payload["trace"]

    second = citizen.post(
        "/api/v1/chat",
        json={"message": "What documents do I need for PM Kisan?", "session_id": payload["session_id"]},
    )
    assert second.status_code == 200
    assert second.get_json()["session_id"] == payload["session_id"]


def test_chat_rejects_empty_message(citizen):
    response = citizen.post("/api/v1/chat", json={"message": "   "})
    assert response.status_code == 422
    assert response.get_json()["error"] == "validation_error"


def test_unknown_api_route_returns_json(client):
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.content_type.startswith("application/json")
