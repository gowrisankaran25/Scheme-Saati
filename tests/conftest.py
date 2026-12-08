"""Shared pytest fixtures for Scheme Saathi."""
from __future__ import annotations

import io
import os

import pytest
from PIL import Image

from app import create_app
from app.extensions import db
from app.utils.seed import seed_database


@pytest.fixture()
def app(tmp_path):
    application = create_app("testing")
    application.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        UPLOAD_FOLDER=str(tmp_path / "uploads"),
        SERVER_NAME=None,
    )
    os.makedirs(application.config["UPLOAD_FOLDER"], exist_ok=True)

    with application.app_context():
        db.create_all()
        seed_database()

    yield application

    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def runner(app):
    return app.test_cli_runner()


def login(client, email: str = "demo@schemesaathi.local", password: str = "Demo@12345"):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


@pytest.fixture()
def citizen(client):
    login(client)
    return client


@pytest.fixture()
def admin(client):
    login(client, "admin@schemesaathi.local", "Admin@12345")
    return client


@pytest.fixture()
def png_bytes(width: int = 200, height: int = 100) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (250, 250, 250)).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer.getvalue()


@pytest.fixture()
def sample_pdf_bytes() -> bytes:
    """A minimal one-page PDF produced with PyMuPDF."""
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Aadhaar card sample\nName: Test Citizen\nNumber: XXXX XXXX 1234")
    payload = document.tobytes()
    document.close()
    return payload
