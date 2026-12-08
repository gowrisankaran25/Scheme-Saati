"""Flask CLI commands for setup, seeding and operations."""
from __future__ import annotations

import json
from pathlib import Path

import click
from flask import Flask, current_app
from flask.cli import with_appcontext

from app.extensions import db


def register_cli(app: Flask) -> None:
    app.cli.add_command(init_db)
    app.cli.add_command(seed)
    app.cli.add_command(reset_demo)
    app.cli.add_command(create_admin)
    app.cli.add_command(notify_scan)
    app.cli.add_command(ocr_status_cmd)
    app.cli.add_command(export_schema)
    app.cli.add_command(list_routes)


@click.command("init-db")
@with_appcontext
def init_db() -> None:
    """Create all database tables and the upload directories."""
    from app import models  # noqa: F401  (register metadata)

    db.create_all()
    upload_root = Path(current_app.config["UPLOAD_FOLDER"])
    upload_root.mkdir(parents=True, exist_ok=True)
    (upload_root / ".gitkeep").touch(exist_ok=True)
    click.secho(f"Database ready: {current_app.config['SQLALCHEMY_DATABASE_URI']}", fg="green")
    click.echo(f"Uploads folder: {upload_root}")


@click.command("seed")
@click.option("--reset/--no-reset", default=False, help="Replace existing rules and documents.")
@with_appcontext
def seed(reset: bool) -> None:
    """Load the curated scheme library and demo accounts."""
    from app.utils.seed import seed_database

    db.create_all()
    summary = seed_database(reset=reset)
    click.secho("Seed complete.", fg="green", bold=True)
    for key, value in summary.items():
        click.echo(f"  {key}: {value}")
    click.echo("")
    click.echo("Demo login  : demo@schemesaathi.local / Demo@12345")
    click.echo("Admin login : admin@schemesaathi.local / Admin@12345")
    click.secho(
        "All seeded schemes are sample data. Verify each one on its official portal.",
        fg="yellow",
    )


@click.command("reset-demo")
@with_appcontext
def reset_demo() -> None:
    """Recreate the demo citizen's engagement data without touching the library."""
    from app.models import Application, Notification, SavedScheme, User
    from app.utils.seed import _ensure_demo_user

    user = _ensure_demo_user()
    db.session.commit()
    SavedScheme.query.filter_by(user_id=user.id).delete()
    Notification.query.filter_by(user_id=user.id).delete()
    for application in Application.query.filter_by(user_id=user.id).all():
        db.session.delete(application)
    db.session.commit()
    from app.utils.seed import seed_database

    seed_database()
    click.secho(f"Demo data reset for {user.email}", fg="green")


@click.command("create-admin")
@click.option("--email", prompt=True)
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
@click.option("--name", default="Scheme Saathi Administrator")
@with_appcontext
def create_admin(email: str, password: str, name: str) -> None:
    """Create or promote an administrator account."""
    from datetime import datetime

    from app.models import AdminUser, User
    from app.utils.security import validate_password_strength

    problems = validate_password_strength(password)
    if problems:
        for problem in problems:
            click.secho(f"  - {problem}", fg="red")
        raise click.ClickException("Password does not meet the policy.")

    email = email.strip().lower()
    user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(
            email=email,
            full_name=name,
            role="admin",
            email_verified=True,
            terms_accepted_at=datetime.utcnow(),
        )
        db.session.add(user)
    else:
        user.role = "admin"
    user.set_password(password)
    db.session.flush()
    if not user.admin_record:
        db.session.add(AdminUser(user_id=user.id, admin_level="manager", department="Scheme Saathi"))
    db.session.commit()
    click.secho(f"Administrator ready: {email}", fg="green")


@click.command("notify-scan")
@click.option("--days", default=7, show_default=True, help="Inactivity threshold in days.")
@with_appcontext
def notify_scan(days: int) -> None:
    """Create follow-up reminders for stale applications and empty checklists."""
    from app.services.notifications import scan_reminders

    result = scan_reminders(inactive_days=days)
    click.secho(
        f"Reminders created: {result['reminders_created']} "
        f"(stale applications: {result['stale_applications']})",
        fg="green",
    )


@click.command("ocr-status")
@with_appcontext
def ocr_status_cmd() -> None:
    """Report which document extraction backends are available."""
    from app.services.ocr import ocr_status

    status = ocr_status()
    click.echo(json.dumps(status, indent=2, default=str))
    if status.get("available"):
        click.secho("Tesseract is available.", fg="green")
    else:
        click.secho(
            "Tesseract is not available. Image OCR degrades to manual review; "
            "PDF text layers are still extracted with PyMuPDF.",
            fg="yellow",
        )


@click.command("export-schema")
@click.option("--output", default="docs/schema.json", show_default=True)
@with_appcontext
def export_schema(output: str) -> None:
    """Write the SQL schema and model summary as JSON for documentation."""
    from sqlalchemy import inspect

    from app import models  # noqa: F401

    inspector = inspect(db.engine)
    payload = {"tables": {}, "models": {}}
    for table in sorted(inspector.get_table_names()):
        payload["tables"][table] = [
            {
                "name": column["name"],
                "type": str(column["type"]),
                "nullable": column["nullable"],
                "primary_key": column["primary_key"],
            }
            for column in inspector.get_columns(table)
        ]
    for name in dir(models):
        obj = getattr(models, name)
        if hasattr(obj, "__tablename__"):
            payload["models"][name] = obj.__tablename__
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    click.secho(f"Schema exported to {path}", fg="green")


@click.command("routes")
@with_appcontext
def list_routes() -> None:
    """List every registered URL rule."""
    rules = sorted(current_app.url_map.iter_rules(), key=lambda r: str(r))
    for rule in rules:
        methods = ",".join(sorted(rule.methods - {"HEAD", "OPTIONS"}))
        click.echo(f"{methods:18} {rule}")
    click.echo(f"\n{len(rules)} routes registered.")
