"""Graph assembly, execution and trace decoration."""
from __future__ import annotations

from flask import current_app

from app.agents import nodes
from app.agents.graph import END, StateGraph
from app.agents.state import AgentState

AGENT_META = {
    "language": {
        "label": "Multilingual Voice Agent",
        "icon": "bi-translate",
        "description": "Detects Tamil, Hindi or English input and prepares retrieval.",
    },
    "intent": {
        "label": "Orchestrator",
        "icon": "bi-diagram-3",
        "description": "Classifies intent and routes the request through the agent graph.",
    },
    "profile": {
        "label": "User Profiling Agent",
        "icon": "bi-person-vcard",
        "description": "Builds a structured eligibility profile without assumptions.",
    },
    "discovery": {
        "label": "Scheme Discovery Agent",
        "icon": "bi-search",
        "description": "Retrieves candidate schemes with semantic and keyword search.",
    },
    "eligibility": {
        "label": "Eligibility Assessment Agent",
        "icon": "bi-clipboard-check",
        "description": "Applies stored rules and explains every verdict.",
    },
    "documents": {
        "label": "Document Verification Agent",
        "icon": "bi-file-earmark-check",
        "description": "Builds the personalised checklist and flags uploaded files.",
    },
    "guidance": {
        "label": "Application Guidance Agent",
        "icon": "bi-signpost-split",
        "description": "Explains official steps. Never submits an application.",
    },
    "followup": {
        "label": "Follow-up Agent",
        "icon": "bi-bell",
        "description": "Summarises saved schemes, tracking progress and reminders.",
    },
    "synthesize": {
        "label": "Response Synthesis",
        "icon": "bi-stars",
        "description": "Produces a grounded answer in the citizen's language.",
    },
}


def _route_after_intent(state: dict) -> str:
    return "greeting" if state.get("intent") == "greeting" else "default"


def _route_after_profile(state: dict) -> str:
    return "tracking" if state.get("intent") == "tracking" else "default"


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("language", nodes.language_node)
    graph.add_node("intent", nodes.intent_node)
    graph.add_node("profile", nodes.profile_node)
    graph.add_node("discovery", nodes.discovery_node)
    graph.add_node("eligibility", nodes.eligibility_node)
    graph.add_node("documents", nodes.documents_node)
    graph.add_node("guidance", nodes.guidance_node)
    graph.add_node("followup", nodes.followup_node)
    graph.add_node("synthesize", nodes.synthesize_node)

    graph.set_entry_point("language")
    graph.add_edge("language", "intent")
    graph.add_conditional_edges(
        "intent", _route_after_intent, {"greeting": "synthesize", "default": "profile"}
    )
    graph.add_conditional_edges(
        "profile", _route_after_profile, {"tracking": "followup", "default": "discovery"}
    )
    graph.add_edge("discovery", "eligibility")
    graph.add_edge("eligibility", "documents")
    graph.add_edge("documents", "guidance")
    graph.add_edge("guidance", "followup")
    graph.add_edge("followup", "synthesize")
    graph.add_edge("synthesize", END)
    return graph.compile()


def get_graph():
    graph = current_app.extensions.get("agent_graph")
    if graph is None:
        graph = build_graph()
        current_app.extensions["agent_graph"] = graph
    return graph


def decorate_trace(raw_trace: list[dict], summaries: dict | None) -> list[dict]:
    summaries = summaries or {}
    decorated = []
    for step in raw_trace or []:
        node = step.get("node")
        meta = AGENT_META.get(node, {"label": (node or "Agent").title(), "icon": "bi-cpu", "description": ""})
        decorated.append(
            {
                "node": node,
                "label": meta["label"],
                "icon": meta["icon"],
                "description": meta["description"],
                "summary": summaries.get(node, ""),
                "status": step.get("status", "completed"),
                "duration_ms": step.get("duration_ms", 0),
            }
        )
    return decorated


def run_agent(state: dict) -> dict:
    return get_graph().invoke(state)
