"""LangGraph workflow for one query:

    identity -> policy -> enforcement -> retrieval -> generation -> citation verification -> audit

Any step that sets allowed=False short-circuits to audit, so every request, allowed or
denied, leaves an evidence row. Each node delegates to one agent module in app/agents/.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agents import (
    audit_agent,
    citation_verifier_agent,
    enforcement_agent,
    generation_agent,
    identity_agent,
    policy_agent,
    retrieval_agent,
)
from app.runtime import Deps


class QueryState(TypedDict, total=False):
    request_id: str
    token: str
    question: str
    classification: str
    top_k: int
    claims: dict[str, Any]
    decision: Any
    decision_source: str | None
    allowed: bool | None
    reason_code: str
    error: str
    degraded: bool
    degraded_reason: str | None
    passages: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    answer: str | None
    model_id: str | None
    index_versions: dict[str, str]
    audited: bool


def _continue_if_allowed(next_node: str):
    def route(state: QueryState) -> str:
        return next_node if state.get("allowed") else "audit"

    return route


def build_query_graph(deps: Deps):
    async def identity(state: QueryState) -> dict:
        return await identity_agent.run(state, deps)

    async def policy(state: QueryState) -> dict:
        return await policy_agent.run(state, deps)

    async def enforce(state: QueryState) -> dict:
        return await enforcement_agent.run(state, deps)

    async def retrieve(state: QueryState) -> dict:
        return await retrieval_agent.run(state, deps)

    async def generate(state: QueryState) -> dict:
        return await generation_agent.run(state, deps)

    async def verify(state: QueryState) -> dict:
        return await citation_verifier_agent.run(state, deps)

    async def audit(state: QueryState) -> dict:
        return await audit_agent.run(state, deps)

    graph = StateGraph(QueryState)
    graph.add_node("identity", identity)
    graph.add_node("policy", policy)
    graph.add_node("enforce", enforce)
    graph.add_node("retrieve", retrieve)
    graph.add_node("generate", generate)
    graph.add_node("verify", verify)
    graph.add_node("audit", audit)

    graph.set_entry_point("identity")
    graph.add_conditional_edges("identity", _continue_if_allowed("policy"))
    graph.add_conditional_edges("policy", _continue_if_allowed("enforce"))
    graph.add_conditional_edges("enforce", _continue_if_allowed("retrieve"))
    graph.add_conditional_edges("retrieve", _continue_if_allowed("generate"))
    graph.add_conditional_edges("generate", _continue_if_allowed("verify"))
    graph.add_edge("verify", "audit")
    graph.add_edge("audit", END)
    return graph.compile()
