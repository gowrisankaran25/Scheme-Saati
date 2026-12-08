"""Chat orchestration service: sessions, persistence and agent invocation."""
from __future__ import annotations

import logging
import time

from flask import current_app

from app.agents import run_agent
from app.agents.language import SUPPORTED
from app.agents.orchestrator import decorate_trace
from app.agents.responses import compose as offline_compose
from app.agents.responses import suggestions as offline_suggestions
from app.extensions import db
from app.models import ChatMessage, ChatSession, GovernmentScheme
from app.utils.security import sanitize_filename
from app.utils.validators import clean_text

logger = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 1200


class ChatServiceError(Exception):
    pass


def _validate_language(language: str | None, fallback: str = "en") -> str:
    return language if language in SUPPORTED else (fallback if fallback in SUPPORTED else "en")


def get_or_create_session(user, session_id: int | None, language: str) -> ChatSession:
    if session_id:
        session = ChatSession.query.filter_by(id=session_id, user_id=user.id).first()
        if session:
            return session
    session = ChatSession(user_id=user.id, language=language, title="New conversation")
    db.session.add(session)
    db.session.flush()
    return session


def last_discussed_scheme_id(session: ChatSession) -> int | None:
    message = (
        ChatMessage.query.filter_by(session_id=session.id, role="assistant")
        .order_by(ChatMessage.id.desc())
        .first()
    )
    if not message or not message.sources:
        return None
    first = message.sources[0]
    scheme_id = first.get("scheme_id") if isinstance(first, dict) else None
    return scheme_id if isinstance(scheme_id, int) else None


def _recent_history(session: ChatSession, limit: int = 8) -> list[dict]:
    messages = (
        ChatMessage.query.filter_by(session_id=session.id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {"role": message.role, "content": message.content[:800]}
        for message in reversed(messages)
    ]


def _coerce_language(user, language: str | None) -> str:
    default = getattr(user, "preferred_language", "en") or "en"
    return _validate_language(language, default)


def handle_message(
    user,
    message: str,
    *,
    language: str | None = None,
    session_id: int | None = None,
    source: str = "web",
) -> dict:
    started = time.perf_counter()
    message = clean_text(message, MAX_MESSAGE_CHARS)
    if not message:
        raise ChatServiceError("Please type a question first.")
    if len(message) < 2:
        raise ChatServiceError("Please write a slightly longer question.")

    language = _coerce_language(user, language)
    session = get_or_create_session(user, session_id, language)
    is_first = session.title in {"New conversation", None, ""}

    user_message = ChatMessage(
        session_id=session.id,
        role="user",
        content=message,
        language=language,
    )
    db.session.add(user_message)
    db.session.flush()

    history = _recent_history(session, limit=9)
    last_scheme_id = last_discussed_scheme_id(session)

    state = {
        "message": message,
        "language": language,
        "user_id": user.id,
        "session_id": session.id,
        "source": source,
        "history": history,
        "last_scheme_id": last_scheme_id,
        "trace": [],
        "summaries": {},
        "errors": [],
    }

    try:
        result = run_agent(state)
    except Exception as exc:  # noqa: BLE001 - always return a usable response
        logger.exception("Agent graph failed: %s", exc)
        result = {
            **state,
            "answer": (
                "I hit a temporary problem while reasoning about your question. "
                "Your profile and data are safe. Please try again in a moment, "
                "or browse the scheme library."
            ),
            "suggestions": offline_suggestions(state),
            "sources": [],
            "provider": "offline",
            "trace": [],
            "summaries": {},
            "errors": [str(exc)],
        }

    answer = (result.get("answer") or "").strip()
    if not answer:
        answer = offline_compose(result)
    trace = decorate_trace(result.get("trace") or [], result.get("summaries") or {})

    # Extract focus details for the UI.
    assessments = result.get("assessments") or []
    focus_id = result.get("focus_scheme_id")
    focus = next((a for a in assessments if a.scheme.id == focus_id), None)
    missing_fields = focus.missing if focus else []

    latency_ms = int((time.perf_counter() - started) * 1000)
    assistant_message = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=answer,
        language=result.get("language", language),
        intent=result.get("intent"),
        sources=result.get("sources") or [],
        agent_trace=trace,
        provider=(result.get("provider") or "offline")[:30],
        latency_ms=latency_ms,
    )
    db.session.add(assistant_message)

    if is_first:
        session.title = message[:70]
    session.language = result.get("language", language)
    db.session.commit()

    focus_payload = None
    if focus:
        scheme = focus.scheme
        focus_payload = {
            "id": scheme.id,
            "slug": scheme.slug,
            "name": scheme.name,
            "verdict": focus.verdict,
            "verdict_label": focus.meta["short"],
            "score": focus.score,
            "official_url": scheme.official_url,
            "data_status": scheme.data_status,
        }

    return {
        "ok": True,
        "session_id": session.id,
        "message_id": assistant_message.id,
        "answer": answer,
        "sources": result.get("sources") or [],
        "suggestions": result.get("suggestions") or [],
        "trace": trace,
        "intent": result.get("intent"),
        "language": session.language,
        "provider": result.get("provider") or "offline",
        "focus_scheme": focus_payload,
        "missing_fields": missing_fields,
        "latency_ms": latency_ms,
        "llm_error": result.get("llm_error"),
    }


def session_messages(user, session_id: int) -> list[dict]:
    session = ChatSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not session:
        return []
    return [message.to_dict() for message in session.messages]


def list_sessions(user, limit: int = 10) -> list[ChatSession]:
    return (
        ChatSession.query.filter_by(user_id=user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(limit)
        .all()
    )
