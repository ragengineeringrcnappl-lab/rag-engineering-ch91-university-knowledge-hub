"""Agent 3 — Enforcement. Checks the signed decision against this request before any retrieval happens."""

from __future__ import annotations

import time

from app.data_plane.enforcer import EnforcementError, enforce


async def run(state: dict, deps) -> dict:
    envelope = state.get("decision")
    if envelope is None:
        return {"allowed": False, "reason_code": state.get("reason_code") or "NO_DECISION"}
    claims = state["claims"]
    try:
        enforce(
            envelope,
            signing_key=deps.settings.decision_signing_key,
            subject_id=claims["sub"],
            tenant_id=claims["tenant_id"],
            classification=state["classification"],
            now=time.time(),
        )
    except EnforcementError as exc:
        return {"allowed": False, "reason_code": exc.reason_code, "error": str(exc)}
    return {"allowed": True, "reason_code": "ALLOW"}
