"""Agent 2 — Policy. Obtains a signed decision from the cache or the control plane.

Order of resolution:
  1. cache hit within the fresh window (revocations apply within CACHE_FRESH_SECONDS);
  2. control plane decision (cached on success);
  3. only if the control plane is unreachable: a bounded cached decision for LOW-risk
     classifications, while it is within CACHE_MAX_STALENESS_SECONDS and its own expiry;
  4. otherwise fail closed.
"""

from __future__ import annotations

import time

from app.data_plane.control_plane_client import ControlPlaneUnavailable, DecisionRejected
from app.data_plane.decision_cache import BoundedDecisionCache


def _apply(envelope, *, source: str, degraded: bool = False, degraded_reason: str | None = None) -> dict:
    decision = envelope.decision
    return {
        "decision": envelope,
        "decision_source": source,
        "allowed": decision.allow,
        "reason_code": decision.reason_code,
        "degraded": degraded,
        "degraded_reason": degraded_reason,
    }


def _deny(reason: str, source: str | None = None) -> dict:
    return {"decision": None, "decision_source": source, "allowed": False, "reason_code": reason, "degraded": False}


def _fallback(state: dict, deps, key: str, now: float) -> dict:
    if not deps.flags["degraded_mode_enabled"]:
        return _deny("CONTROL_PLANE_UNAVAILABLE", "none")
    hit = deps.cache.get(key, now)
    if hit is None:
        return _deny("CONTROL_PLANE_UNAVAILABLE_NO_CACHE", "none")
    decision = hit.decision.decision
    if now >= decision.expires_at:
        return _deny("CACHED_DECISION_EXPIRED", "cache")
    if decision.risk_tier != "low":
        return _deny("HIGH_RISK_REQUIRES_CONTROL_PLANE", "cache")
    if not decision.allow:
        return _deny(decision.reason_code, "cache")
    return _apply(
        hit.decision,
        source="cache_fallback",
        degraded=True,
        degraded_reason=f"control plane unavailable; bounded cached decision aged {hit.age_seconds:.0f}s",
    )


async def run(state: dict, deps) -> dict:
    claims = state["claims"]
    now = time.time()
    key = BoundedDecisionCache.key(claims["sub"], claims["tenant_id"], state["classification"])

    if deps.flags["policy_cache_enabled"]:
        hit = deps.cache.get(key, now)
        if hit is not None and hit.age_seconds <= deps.settings.cache_fresh_seconds and now < hit.decision.decision.expires_at:
            return _apply(hit.decision, source="cache")

    try:
        envelope = await deps.control_plane.decide(
            user_token=state["token"],
            request_id=state["request_id"],
            classification=state["classification"],
        )
    except DecisionRejected:
        return _deny("CONTROL_PLANE_REJECTED", "none")
    except ControlPlaneUnavailable:
        return _fallback(state, deps, key, now)

    if deps.flags["policy_cache_enabled"]:
        deps.cache.put(key, envelope, now)
    return _apply(envelope, source="control_plane")
