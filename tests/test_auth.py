"""Authentication, registration and profile tests."""
from __future__ import annotations

from app.models import User


def test_landing_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Scheme Saathi" in response.data


def test_register_creates_citizen(client, app):
    response = client.post(
        "/auth/register",
        data={
            "full_name": "Meena Kumar",
            "email": "meena@example.com",
            "phone": "9876543210",
            "password": "Strong@1234",
            "confirm_password": "Strong@1234",
            "accept_terms": "y",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/profile")
    with app.app_context():
        user = User.query.filter_by(email="meena@example.com").first()
        assert user is not None
        assert user.role == "citizen"
        assert user.check_password("Strong@1234")
        assert user.password_hash != "Strong@1234"


def test_duplicate_email_is_rejected(client):
    response = client.post(
        "/auth/register",
        data={
            "full_name": "Duplicate User",
            "email": "demo@schemesaathi.local",
            "password": "Strong@1234",
            "confirm_password": "Strong@1234",
            "accept_terms": "y",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"already" in response.data.lower()


def test_login_success_and_failure(client):
    good = client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
        follow_redirects=False,
    )
    assert good.status_code == 302
    assert good.headers["Location"].endswith("/dashboard")

    client.post("/auth/logout", follow_redirects=True)
    bad = client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "wrong-password"},
        follow_redirects=True,
    )
    assert bad.status_code == 200
    assert b"correct" in bad.data.lower() or b"invalid" in bad.data.lower()


def test_protected_page_redirects_to_login(client):
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_profile_update(client, app):
    client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
    )
    response = client.post(
        "/auth/profile",
        data={
            "full_name": "Lakshmi Updated",
            "state": "Tamil Nadu",
            "district": "Madurai",
            "area_type": "rural",
            "occupation": "farmer",
            "annual_income": "96000",
            "category": "obc",
            "family_size": "5",
            "is_student": "no",
            "has_aadhaar": "yes",
            "has_bank_account": "yes",
            "is_bpl": "yes",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        assert user.profile.full_name == "Lakshmi Updated"
        assert user.profile.annual_income == 96000
        assert user.profile.is_student is False


def test_change_password(client):
    client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
    )
    response = client.post(
        "/auth/change-password",
        data={
            "current_password": "Demo@12345",
            "new_password": "Changed@12345",
            "confirm_password": "Changed@12345",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    client.post("/auth/logout")
    login = client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Changed@12345"},
        follow_redirects=False,
    )
    assert login.status_code == 302


def test_language_switch(client):
    response = client.get("/language/ta", follow_redirects=False)
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["lang"] == "ta"


def test_citizen_cannot_open_admin(client):
    client.post(
        "/auth/login",
        data={"email": "demo@schemesaathi.local", "password": "Demo@12345"},
    )
    response = client.get("/admin/")
    assert response.status_code == 403


def test_404_page(client):
    response = client.get("/this-page-does-not-exist")
    assert response.status_code == 404
    assert b"page" in response.data.lower()
