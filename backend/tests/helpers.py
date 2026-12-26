"""Shared fixtures for unit tests. No database or network access is needed."""

from __future__ import annotations

import json
import time
from pathlib import Path

from app.control_plane.capability_registry import build_registry
from app.control_plane.policy_engine import evaluate
from app.models import DecisionRequest
from app.security.envelope import sign_decision

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "data" / "fixtures" / "policy_bundle_v1.json").read_text(encoding="utf-8"))
REGISTRY = build_registry("local-hash-1536", 1536)
KEY = "unit-test-signing-key-0123456789abcdef"
NOW = 1_900_000_000.0


def subject(roles, *, sub="stu-amara", tenant="uni-main", school="engineering") -> dict:
    return {"sub": sub, "tenant_id": tenant, "school_id": school, "roles": list(roles)}


def request(classification="public", requested=None) -> DecisionRequest:
    return DecisionRequest(
        request_id="req-1",
        data_classification=classification,
        requested_capabilities=list(requested or []),
    )


def decide(roles=("student",), classification="public", *, now=NOW, revoked=False, bundle=None,
           requested=None, tenant="uni-main", sub="stu-amara", school="engineering"):
    return evaluate(
        bundle or BUNDLE,
        subject=subject(list(roles), sub=sub, tenant=tenant, school=school),
        request=request(classification, requested),
        registry=REGISTRY,
        now=now,
        revoked=revoked,
        high_risk_ttl_seconds=60,
    )


def signed(roles=("student",), classification="public", *, now=None, sub="stu-amara", tenant="uni-main"):
    issued = time.time() if now is None else now
    return sign_decision(
        decide(roles, classification, now=issued, sub=sub, tenant=tenant),
        KEY,
    )
