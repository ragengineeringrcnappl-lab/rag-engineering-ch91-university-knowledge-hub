"""Policy decision engine. A pure function: same inputs always produce the same decision.

Decision rules (most restrictive wins):
  1. A revoked subject is denied.
  2. The tenant must exist and be enabled.
  3. At least one of the subject's roles must grant the requested classification.
  4. Retrievers = union of granting roles, intersected with the registry and any requested capabilities.
  5. Budgets = the minimum across the granting roles.
  6. Risk tier comes from the bundle. Unknown classifications are treated as high risk.
     High-risk decisions have a short TTL and cannot be served during an outage.
"""

from __future__ import annotations

import uuid

from app.models import DecisionRequest, PolicyDecision


def _deny(
    bundle: dict,
    subject_id: str,
    tenant_id: str,
    school_id: str,
    risk: str,
    ttl: int,
    now: float,
    reason: str,
) -> PolicyDecision:
    return PolicyDecision(
        decision_id=str(uuid.uuid4()),
        subject_id=subject_id,
        tenant_id=tenant_id,
        school_id=school_id,
        allow=False,
        policy_version=bundle["version"],
        risk_tier=risk,
        allowed_retrievers=[],
        allowed_classifications=[],
        allowed_model_ids=[],
        max_input_tokens=0,
        max_output_tokens=0,
        max_cost=0.0,
        issued_at=now,
        expires_at=now + ttl,
        obligations=[],
        reason_code=reason,
    )


def evaluate(
    bundle: dict,
    *,
    subject: dict,
    request: DecisionRequest,
    registry: dict,
    now: float,
    revoked: bool,
    high_risk_ttl_seconds: int,
) -> PolicyDecision:
    """subject = {"sub", "tenant_id", "school_id", "roles"} taken from the verified token."""
    classification = request.data_classification
    risk = bundle.get("classification_risk", {}).get(classification, "high")
    ttl = high_risk_ttl_seconds if risk == "high" else min(bundle.get("ttl_seconds", 300), high_risk_ttl_seconds * 5)
    subject_id, tenant_id, school_id = subject["sub"], subject["tenant_id"], subject["school_id"]

    def deny(reason: str) -> PolicyDecision:
        return _deny(bundle, subject_id, tenant_id, school_id, risk, ttl, now, reason)

    if revoked:
        return deny("SUBJECT_REVOKED")

    tenant = bundle.get("tenants", {}).get(tenant_id)
    if not tenant or not tenant.get("enabled", False):
        return deny("TENANT_DISABLED")

    roles = bundle.get("roles", {})
    matched = [roles[name] for name in subject["roles"] if name in roles]
    if not matched:
        return deny("UNKNOWN_ROLE")

    granting = [cfg for cfg in matched if classification in cfg.get("classifications", [])]
    if not granting:
        return deny("NOT_ENTITLED")

    retrievers: set[str] = set()
    models: set[str] = set()
    for cfg in granting:
        retrievers |= set(cfg.get("retrievers", []))
        models |= set(cfg.get("models", []))
    retrievers &= set(registry["indexes"])
    models &= set(registry["models"])
    if request.requested_capabilities:
        retrievers &= set(request.requested_capabilities)
    if not retrievers:
        return deny("NO_PERMITTED_SOURCE")
    if not models:
        return deny("NO_PERMITTED_MODEL")

    return PolicyDecision(
        decision_id=str(uuid.uuid4()),
        subject_id=subject_id,
        tenant_id=tenant_id,
        school_id=school_id,
        allow=True,
        policy_version=bundle["version"],
        risk_tier=risk,
        allowed_retrievers=sorted(retrievers),
        allowed_classifications=[classification],
        allowed_model_ids=sorted(models),
        max_input_tokens=min(cfg["max_input_tokens"] for cfg in granting),
        max_output_tokens=min(cfg["max_output_tokens"] for cfg in granting),
        max_cost=min(float(cfg["max_cost"]) for cfg in granting),
        issued_at=now,
        expires_at=now + ttl,
        obligations=["school_scope", "include_university_wide", "cite_sources"],
        reason_code="ALLOW",
    )
