"""A small, dependency-free StateGraph runtime with the LangGraph contract.

The public API mirrors `langgraph.graph.StateGraph`:
    add_node / add_edge / add_conditional_edges / set_entry_point / compile

This keeps the multi-agent workflow testable and deployable on a bare Python
install.  The same node functions can be registered on the official LangGraph
runtime (see docs/ARCHITECTURE.md) when `langgraph` is installed.
"""
from __future__ import annotations

import time
from typing import Any, Callable

END = "__end__"


class CompiledGraph:
    def __init__(self, nodes, edges, conditional, entry) -> None:
        self.nodes = nodes
        self.edges = edges
        self.conditional = conditional
        self.entry = entry

    def invoke(self, state: dict, max_steps: int = 40) -> dict:
        state = dict(state or {})
        state.setdefault("trace", [])
        state.setdefault("summaries", {})
        state.setdefault("errors", [])
        current = self.entry
        steps = 0

        while current and current != END:
            if steps >= max_steps:
                state["errors"].append("graph_step_limit")
                break
            steps += 1
            node = self.nodes.get(current)
            if node is None:
                state["errors"].append(f"unknown_node:{current}")
                break

            started = time.perf_counter()
            status = "completed"
            try:
                update = node(state)
                if isinstance(update, dict):
                    # Agents may return partial state (LangGraph semantics).
                    for key, value in update.items():
                        if key == "trace" and isinstance(value, list):
                            state["trace"].extend(value)
                        else:
                            state[key] = value
            except Exception as exc:  # noqa: BLE001 - the chat must degrade gracefully
                status = "failed"
                state["errors"].append(f"{current}:{type(exc).__name__}:{exc}"[:300])

            duration = int((time.perf_counter() - started) * 1000)
            state["trace"].append(
                {
                    "node": current,
                    "status": status,
                    "duration_ms": duration,
                }
            )

            if status == "failed":
                break

            if current in self.conditional:
                router, mapping = self.conditional[current]
                try:
                    key = router(state)
                except Exception:  # noqa: BLE001
                    key = "default"
                current = mapping.get(key, mapping.get("default", END))
            else:
                current = self.edges.get(current, END)

        state["_steps"] = steps
        return state


class StateGraph:
    def __init__(self, state_schema: type | None = None) -> None:
        self.state_schema = state_schema
        self._nodes: dict[str, Callable] = {}
        self._edges: dict[str, str] = {}
        self._conditional: dict[str, tuple[Callable, dict]] = {}
        self._entry: str | None = None

    def add_node(self, name: str, func: Callable) -> "StateGraph":
        self._nodes[name] = func
        return self

    def add_edge(self, start: str, end: str) -> "StateGraph":
        self._edges[start] = end
        return self

    def add_conditional_edges(
        self, node: str, router: Callable, mapping: dict[str, str] | None = None
    ) -> "StateGraph":
        self._conditional[node] = (router, mapping or {})
        return self

    def set_entry_point(self, name: str) -> "StateGraph":
        if name not in self._nodes:
            raise ValueError(f"Entry point '{name}' is not a registered node")
        self._entry = name
        return self

    def compile(self) -> CompiledGraph:
        if not self._entry:
            raise ValueError("Graph has no entry point")
        return CompiledGraph(self._nodes, self._edges, self._conditional, self._entry)
