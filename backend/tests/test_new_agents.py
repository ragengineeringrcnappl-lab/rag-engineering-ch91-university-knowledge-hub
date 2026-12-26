import copy
import time

from app.agents.citation_verifier_agent import verify_citations
from app.agents.evaluation_agent import score, summarise
from app.agents.promotion_assessment_agent import assess
from tests.helpers import BUNDLE, REGISTRY, decide


def _citation(doc_id, index="handbook_index", classification="public"):
    return {"doc_id": doc_id, "title": doc_id, "index_name": index, "classification": classification,
            "chunk_index": 0, "score": 0.5}


def test_citations_outside_the_decision_are_rejected():
    decision = decide(("student",), "public", now=time.time())
    kept, rejected = verify_citations(
        [_citation("hb-001"), _citation("cr-eng-101", index="course_index"), _citation("hb-x", classification="faculty")],
        decision,
    )
    assert [c["doc_id"] for c in kept] == ["hb-001"]
    assert len(rejected) == 2


def test_assessment_blocks_on_drift_and_flags_new_grants_for_review():
    candidate = copy.deepcopy(BUNDLE)
    candidate["version"] = "2026.12.2"
    candidate["roles"]["student"]["classifications"].append("faculty")
    result = assess(candidate, BUNDLE, REGISTRY)
    assert result["compatible"] is True
    assert result["review_required"] is True
    assert any("student: now reads" in c for c in result["changes"])


def test_assessment_of_an_identical_bundle_needs_no_review():
    result = assess({**BUNDLE, "version": "2026.12.9"}, BUNDLE, REGISTRY)
    assert result["may_promote"] is True
    assert result["review_required"] is False
    assert result["changes"] == []


def test_assessment_blocks_promotion_on_unknown_retriever():
    candidate = copy.deepcopy(BUNDLE)
    candidate["roles"]["faculty"]["retrievers"].append("ghost_index")
    result = assess(candidate, None, REGISTRY)
    assert result["may_promote"] is False
    assert any("ghost_index" in e for e in result["errors"])


def test_evaluation_scores_leaks_and_decisions():
    query = {"id": "EQ-x", "subject": "stu-amara", "expect_allowed": True, "expect_doc": "hb-001",
             "forbidden_docs": ["cr-eng-101"]}
    good = {"allowed": True, "citations": [{"doc_id": "hb-001"}]}
    leaky = {"allowed": True, "citations": [{"doc_id": "hb-001"}, {"doc_id": "cr-eng-101"}]}
    assert score(good, query)["passed"] is True
    leaked = score(leaky, query)
    assert leaked["leaked"] == ["cr-eng-101"]
    assert leaked["passed"] is False


def test_evaluation_summary_counts_unauthorized_evidence():
    query = {"id": "q", "subject": "s", "expect_allowed": False, "expect_doc": None, "forbidden_docs": ["rg-002"]}
    rows = [score({"allowed": False, "citations": []}, query), score({"allowed": True, "citations": [{"doc_id": "rg-002"}]}, query)]
    summary = summarise(rows)
    assert summary["unauthorized_evidence"] == 1
    assert summary["queries"] == 2
