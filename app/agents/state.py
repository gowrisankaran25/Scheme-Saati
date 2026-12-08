"""Typed state shared by every agent in the graph."""
from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # --- request ------------------------------------------------------------
    message: str
    message_en: str
    language: str
    user_id: int | None
    session_id: int | None
    source: str
    history: list[dict]

    # --- profile ------------------------------------------------------------
    profile: dict
    profile_missing: list[str]
    profile_completion: int

    # --- routing / retrieval ------------------------------------------------
    intent: str
    last_scheme_id: int | None
    mentioned_scheme_id: int | None
    retrieved: list[dict]
    focus_scheme_id: int | None

    # --- agent outputs ------------------------------------------------------
    assessments: list[Any]
    assessment_payload: list[dict]
    summary_counts: dict
    checklist: list[dict]
    guidance: dict
    followup: dict

    # --- response -----------------------------------------------------------
    answer: str
    suggestions: list[str]
    sources: list[dict]
    provider: str
    llm_error: str | None
    trace: list[dict]
    summaries: dict
    errors: list[str]
    latency_ms: int
