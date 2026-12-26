"""Agent 6 — Audit. Writes one evidence row for every request, allowed or denied.

If the audit write fails, the exception propagates and the request returns 500. An allowed
answer that cannot be recorded is not returned.
"""

from __future__ import annotations

import asyncio


async def run(state: dict, deps) -> dict:
    envelope = state.get("decision")
    decision = envelope.decision if envelope is not None else None
    claims = state.get("claims") or {}
    allowed = bool(state.get("allowed"))
    await asyncio.to_thread(
        deps.audit.record,
        request_id=state["request_id"],
        service_identity="data-plane",
        resource="knowledge_base",
        action="query",
        decision="allow" if allowed else "deny",
        subject_id=claims.get("sub"),
        tenant_id=claims.get("tenant_id"),
        decision_id=decision.decision_id if decision else None,
        policy_version=decision.policy_version if decision else None,
        reason_code=state.get("reason_code") or None,
        question=state.get("question"),
        detail={
            "classification": state.get("classification"),
            "decision_source": state.get("decision_source"),
            "degraded": state.get("degraded", False),
            "model_id": state.get("model_id"),
            "citations": len(state.get("citations", [])),
        },
    )
    return {"audited": True}
