"""AI assistant page and JSON chat endpoints."""
from __future__ import annotations

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.chatbot.service import (
    ChatServiceError,
    handle_message,
    list_sessions,
    session_messages,
)
from app.extensions import db
from app.models import ChatSession
from app.utils.decorators import rate_limit

chatbot_bp = Blueprint("chatbot", __name__)


@chatbot_bp.route("/")
@login_required
def assistant():
    sessions = list_sessions(current_user, limit=12)
    requested = request.args.get("session", type=int)
    active = None
    if requested:
        active = ChatSession.query.filter_by(id=requested, user_id=current_user.id).first()
    if active is None:
        active = sessions[0] if sessions else None
    messages = session_messages(current_user, active.id) if active else []
    return render_template(
        "chatbot/assistant.html",
        sessions=sessions,
        active_session=active,
        messages=messages,
    )


@chatbot_bp.route("/new", methods=["POST"])
@login_required
def new_session():
    session = ChatSession(user_id=current_user.id, title="New conversation")
    db.session.add(session)
    db.session.commit()
    return redirect(url_for("chatbot.assistant", session=session.id))


@chatbot_bp.route("/session/<int:session_id>/delete", methods=["POST"])
@login_required
def delete_session(session_id: int):
    session = ChatSession.query.filter_by(id=session_id, user_id=current_user.id).first()
    if session:
        db.session.delete(session)
        db.session.commit()
    return redirect(url_for("chatbot.assistant"))


@chatbot_bp.route("/api/chat", methods=["POST"])
@login_required
@rate_limit("chat", limit=30, window_seconds=60)
def chat_api():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    language = payload.get("language")
    session_id = payload.get("session_id")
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
            source="web",
        )
    except ChatServiceError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception:  # noqa: BLE001
        from flask import current_app

        current_app.logger.exception("Unhandled chat error")
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "The assistant is temporarily unavailable. Please try again.",
                }
            ),
            500,
        )
    return jsonify(result)
