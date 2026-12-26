"""The LangGraph workflow must audit every request, allowed or denied, and must not reach
retrieval or generation for a denied request."""

import asyncio
import time
from types import SimpleNamespace

from app.llm.embeddings import HashingEmbeddings
from app.security.tokens import issue_token
from app.workflows.query_graph import build_query_graph
from app.control_plane.capability_registry import build_registry
from tests.helpers import KEY, signed

SECRET = "graph-test-identity-secret-0123456789"


class _Audit:
    def __init__(self):
        self.events = []

    def record(self, **kwargs):
        self.events.append(kwargs)


class _ControlPlane:
    def __init__(self, envelope):
        self.envelope = envelope
        self.calls = 0

    async def decide(self, **_kwargs):
        self.calls += 1
        return self.envelope


def _deps(control_plane, audit):
    settings = SimpleNamespace(
        identity_secret=SECRET,
        decision_signing_key=KEY,
        embedding_model_id="local-hash-1536",
        cache_fresh_seconds=30.0,
    )
    return SimpleNamespace(
        settings=settings,
        flags={"policy_cache_enabled": False, "degraded_mode_enabled": True},
        pool=None,  # retrieval will fail here, which exercises the RETRIEVAL_ERROR path
        cache=SimpleNamespace(get=lambda *a, **k: None, put=lambda *a, **k: None),
        control_plane=control_plane,
        embedder=HashingEmbeddings(1536),
        answerer=SimpleNamespace(model_id="extractive-local", answer=None),
        audit=audit,
        registry=build_registry("local-hash-1536", 1536),
    )


def _state(token, classification="public"):
    return {"request_id": "req-graph", "token": token, "question": "What are the library hours?",
            "classification": classification, "top_k": 4, "allowed": None, "reason_code": "",
            "passages": [], "citations": [], "index_versions": {}, "degraded": False}


def test_unauthenticated_request_is_audited_and_never_asks_the_control_plane():
    audit = _Audit()
    cp = _ControlPlane(envelope=None)
    graph = build_query_graph(_deps(cp, audit))
    result = asyncio.run(graph.ainvoke(_state("not-a-token")))
    assert result["reason_code"] == "UNAUTHENTICATED"
    assert cp.calls == 0
    assert audit.events[-1]["decision"] == "deny"


def test_denied_decision_short_circuits_before_retrieval_and_is_audited():
    audit = _Audit()
    denied = signed(("student",), "faculty", now=time.time())
    cp = _ControlPlane(denied)
    graph = build_query_graph(_deps(cp, audit))
    token = issue_token({"sub": "stu-amara", "tenant_id": "uni-main", "school_id": "engineering", "roles": ["student"]}, SECRET, 60)
    result = asyncio.run(graph.ainvoke(_state(token, "faculty")))
    assert result["allowed"] is False
    assert result["reason_code"] == "NOT_ENTITLED"
    assert "answer" not in result
    assert len(audit.events) == 1
    assert audit.events[0]["reason_code"] == "NOT_ENTITLED"


def test_allowed_decision_reaches_retrieval_and_failure_is_audited_as_deny():
    audit = _Audit()
    allowed = signed(("student",), "public", now=time.time())
    graph = build_query_graph(_deps(_ControlPlane(allowed), audit))
    token = issue_token({"sub": "stu-amara", "tenant_id": "uni-main", "school_id": "engineering", "roles": ["student"]}, SECRET, 60)
    result = asyncio.run(graph.ainvoke(_state(token)))
    assert result["reason_code"] == "RETRIEVAL_ERROR"
    assert result["allowed"] is False
    assert audit.events[-1]["decision"] == "deny"
    assert audit.events[-1]["decision_id"] == allowed.decision.decision_id
