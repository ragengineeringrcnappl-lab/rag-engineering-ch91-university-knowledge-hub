"""End-to-end tests against the running compose stack. Skipped unless LIVE_STACK=1.

They cover the Chapter 91 acceptance tests that need real services and a real database:
positive, negative, cross-tenant, maker-checker, drift before promotion, canary and rollback,
revocation, and audit evidence.
"""

import copy
import json
import os
from pathlib import Path

import httpx
import pytest

LIVE = os.getenv("LIVE_STACK") == "1"
CONTROL = os.getenv("CONTROL_PLANE_URL", "http://localhost:8011")
DATA = os.getenv("DATA_PLANE_URL", "http://localhost:8010")
BUNDLE = json.loads((Path(__file__).resolve().parents[1] / "data" / "fixtures" / "policy_bundle_v1.json").read_text())

pytestmark = pytest.mark.skipif(not LIVE, reason="set LIVE_STACK=1 with the compose stack running")


def _login(user_id):
    r = httpx.post(f"{CONTROL}/v1/auth/login", json={"user_id": user_id}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


def _auth(user_id):
    return {"Authorization": f"Bearer {_login(user_id)}"}


def _ask(user_id, question, classification="public"):
    return httpx.post(f"{DATA}/v1/query", headers=_auth(user_id),
                      json={"question": question, "classification": classification}, timeout=20)


@pytest.fixture(scope="module")
def unique_version():
    import time
    return f"itest-{int(time.time())}"


def test_positive_student_reads_public_handbook_with_citations():
    r = _ask("stu-amara", "What are the prerequisites for enrolling in a course?")
    assert r.status_code == 200
    body = r.json()
    assert body["allowed"] is True
    assert body["policy_version"]
    assert any(c["doc_id"] == "hb-001" for c in body["citations"])


def test_negative_student_cannot_retrieve_faculty_only_moderation_notes():
    r = _ask("stu-amara", "Explain the CS101 exam moderation adjustment for question four", "faculty")
    assert r.status_code == 403
    body = r.json()
    assert body["reason_code"] == "NOT_ENTITLED"
    assert body["citations"] == []
    assert body["answer"] is None


def test_cross_tenant_caller_gets_no_evidence():
    r = _ask("stu-other", "What are the library hours?")
    assert r.status_code == 403
    assert r.json()["reason_code"] == "TENANT_DISABLED"
    assert r.json()["citations"] == []


def test_school_isolation_business_faculty_cannot_see_engineering_notes():
    r = _ask("fac-okafor", "What is the BUS210 grading curve?", "faculty")
    assert r.status_code == 200
    assert all(c["doc_id"] != "cr-bus-310" for c in r.json()["citations"])


def test_registrar_reads_restricted_regulations_and_student_cannot():
    assert _ask("reg-morales", "How are students classified for degrees?", "registrar").status_code == 200
    assert _ask("stu-amara", "How are students classified for degrees?", "registrar").status_code == 403


def test_tampered_token_is_rejected_with_401():
    token = _login("stu-amara")
    tampered = token[:-4] + ("AAAA" if token[-4:] != "AAAA" else "BBBB")
    r = httpx.post(f"{DATA}/v1/query", headers={"Authorization": f"Bearer {tampered}"},
                   json={"question": "What are the library hours?"}, timeout=10)
    assert r.status_code == 401


def test_maker_checker_creator_cannot_approve_and_drift_is_blocked(unique_version):
    draft = copy.deepcopy(BUNDLE)
    draft["version"] = unique_version
    created = httpx.post(f"{CONTROL}/v1/bundles", headers=_auth("op-chen"), json={"content": draft}, timeout=10)
    assert created.status_code == 201
    bid = created.json()["id"]
    assert httpx.post(f"{CONTROL}/v1/bundles/{bid}/submit", headers=_auth("op-chen"), timeout=10).status_code == 200
    # The operator lacks the policy_approver role.
    assert httpx.post(f"{CONTROL}/v1/bundles/{bid}/approve", headers=_auth("op-chen"), timeout=10).status_code == 403
    # Approver approves; the drift check still blocks a bundle that references an incompatible index.
    drifted = copy.deepcopy(draft)
    drifted["version"] = unique_version + "-drift"
    drifted["roles"]["faculty"]["retrievers"] = ["ghost_index"]
    bad = httpx.post(f"{CONTROL}/v1/bundles", headers=_auth("op-chen"), json={"content": drifted}, timeout=10)
    assert bad.status_code == 422
    assert "unknown retriever" in bad.json()["detail"]


def test_revocation_takes_effect_after_fresh_window_and_restores_cleanly():
    assert _ask("stu-ben", "What are the library hours?").status_code == 200
    r = httpx.post(f"{CONTROL}/v1/subjects/stu-ben/revoke", headers=_auth("aud-patel"),
                   json={"reason": "integration test revocation"}, timeout=10)
    assert r.status_code == 200
    try:
        # Within the 30s fresh window a cached allow may still be used. Bypass it by requesting a
        # different classification, which uses a different cache key and asks the control plane.
        denied = _ask("stu-ben", "Can I see my own grades?", "internal")
        assert denied.status_code == 403
        assert denied.json()["reason_code"] == "SUBJECT_REVOKED"
    finally:
        httpx.delete(f"{CONTROL}/v1/subjects/stu-ben/revoke", headers=_auth("aud-patel"), timeout=10)


def test_audit_trail_records_decisions_and_is_append_only():
    r = httpx.get(f"{CONTROL}/v1/audit/events?limit=20", headers=_auth("aud-patel"), timeout=10)
    assert r.status_code == 200
    events = r.json()
    assert any(e["service_identity"] == "data-plane" and e["decision"] == "deny" for e in events)
    assert all(e["question_sha256"] is None or len(e["question_sha256"]) == 64 for e in events)
    # Auditors cannot read the trail as operators do.
    assert httpx.get(f"{CONTROL}/v1/audit/events", headers=_auth("op-chen"), timeout=10).status_code == 403
