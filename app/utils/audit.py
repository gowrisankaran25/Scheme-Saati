"""Persist security-relevant actions for the admin audit view."""
from __future__ import annotations

import logging

from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models import AuditLog
from app.utils.security import client_ip

logger = logging.getLogger(__name__)


def log_action(
    action: str,
    *,
    entity: str | None = None,
    entity_id: int | None = None,
    details: dict | None = None,
    actor_id: int | None = None,
    commit: bool = True,
) -> None:
    try:
        if actor_id is None and has_request_context() and getattr(current_user, "is_authenticated", False):
            actor_id = current_user.id
        db.session.add(
            AuditLog(
                actor_id=actor_id,
                action=action[:60],
                entity=entity,
                entity_id=entity_id,
                ip_address=client_ip() if has_request_context() else None,
                details=details or {},
            )
        )
        if commit:
            db.session.commit()
    except Exception:  # noqa: BLE001 - auditing must never break the request
        db.session.rollback()
        logger.exception("Could not write audit log for %s", action)
