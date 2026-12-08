"""Multi-agent graph and assistant service tests."""
from __future__ import annotations

from app.agents import run_agent
from app.models import User


def _state(message: str, language: str | None = None, **extra):
    return {
        "message": message,
        "language": language,
        "user_id": extra.pop("user_id", None),
        "session_id": None,
        "history": [],
        "trace": [],
        "summaries": {},
        "errors": [],
        **extra,
    }


def test_discovery_intent_runs_full_graph(app):
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        result = run_agent(_state("Which schemes can help a farmer in Tamil Nadu?", "en", user_id=user.id))
    assert result["intent"] == "discovery"
    nodes = [step["node"] for step in result["trace"]]
    for expected in ("language", "intent", "profile", "discovery", "eligibility"):
        assert expected in nodes
    assert result["provider"] == "offline"
    assert result["answer"]


def test_documents_intent_focuses_the_named_scheme(app):
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        result = run_agent(_state("What documents do I need for PM Kisan?", "en", user_id=user.id))
    assert result["intent"] == "documents"
    assert result["focus_scheme_id"] is not None
    assert any(item["scheme"].slug == "pm-kisan" for item in result["retrieved"])


def test_guidance_never_claims_submission(app):
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        result = run_agent(_state("How do I apply for Ayushman Bharat?", "en", user_id=user.id))
    answer = result["answer"].lower()
    assert result["intent"] == "application"
    assert "submit" not in answer or "never" in answer or "official portal" in answer
    assert "official" in answer


def test_tamil_language_detection(app):
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        result = run_agent(_state("எனக்கு என்ன திட்டங்கள் கிடைக்கும்?", None, user_id=user.id))
    assert result["language"] == "ta"
    assert any("\u0b80" <= char <= "\u0bff" for char in result["answer"])


def test_unknown_question_falls_back_to_greeting(app):
    with app.app_context():
        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        result = run_agent(_state("hello there", "en", user_id=user.id))
    assert result["intent"] in {"greeting", "discovery", "general"}
    assert result["answer"]


def test_chat_service_persists_conversation(app):
    with app.app_context():
        from app.chatbot.service import handle_message
        from app.models import ChatMessage, ChatSession, User

        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        first = handle_message(user, "Which schemes suit me?", language="en")
        second = handle_message(
            user,
            "What documents do I need for PM Kisan?",
            language="en",
            session_id=first["session_id"],
        )
        assert second["session_id"] == first["session_id"]
        messages = ChatMessage.query.filter_by(session_id=first["session_id"]).all()
        assert len(messages) == 4
        assert messages[-1].role == "assistant"
        assert messages[-1].agent_trace
        assert ChatSession.query.filter_by(id=first["session_id"]).count() == 1


def test_short_message_is_rejected(app):
    with app.app_context():
        from app.chatbot.service import ChatServiceError, handle_message
        from app.models import User

        user = User.query.filter_by(email="demo@schemesaathi.local").first()
        try:
            handle_message(user, " ", language="en")
        except ChatServiceError:
            pass
        else:  # pragma: no cover
            raise AssertionError("Expected a ChatServiceError for an empty message.")
