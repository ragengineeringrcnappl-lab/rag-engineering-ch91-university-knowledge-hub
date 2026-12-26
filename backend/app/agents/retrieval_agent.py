"""Agent 4 — Retrieval. Embeds the question and searches only the indexes and classifications the decision allows."""

from __future__ import annotations

import asyncio

from app.data_plane.retrieval import search_chunks


async def run(state: dict, deps) -> dict:
    decision = state["decision"].decision
    try:
        vector = await asyncio.to_thread(deps.embedder.embed_query, state["question"])
        rows = await asyncio.to_thread(
            search_chunks,
            deps.pool,
            tenant_id=decision.tenant_id,
            school_id=decision.school_id,
            indexes=decision.allowed_retrievers,
            classifications=decision.allowed_classifications,
            embedding=vector,
            embedding_model=deps.settings.embedding_model_id,
            top_k=state["top_k"],
        )
    except Exception as exc:  # the retrieval failure is recorded in the audit trail
        return {"allowed": False, "reason_code": "RETRIEVAL_ERROR", "error": type(exc).__name__, "passages": []}
    versions = {name: deps.registry["indexes"][name]["version"] for name in decision.allowed_retrievers}
    return {"passages": rows, "index_versions": versions}
