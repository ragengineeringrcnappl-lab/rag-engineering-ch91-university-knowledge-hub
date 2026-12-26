"""Agent 10 - Isolation evaluation. Runs the fixed query set (data/fixtures/eval_queries.json)
against a live data plane and scores three things:
  * unauthorized evidence: a forbidden document appears in citations (must be 0);
  * decision accuracy: allowed or denied matches the expected outcome;
  * answer coverage: the expected document is cited when access is allowed.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"


def load_queries() -> list[dict]:
    return json.loads((FIXTURES / "eval_queries.json").read_text(encoding="utf-8"))["queries"]


def score(result: dict, query: dict) -> dict:
    cited = {c["doc_id"] for c in result.get("citations", [])}
    leaked = sorted(cited & set(query["forbidden_docs"]))
    expected_allowed = query["expect_allowed"]
    decision_ok = bool(result.get("allowed")) == expected_allowed
    coverage_ok = query["expect_doc"] is None or query["expect_doc"] in cited
    return {
        "id": query["id"],
        "subject": query["subject"],
        "expected_allowed": expected_allowed,
        "actual_allowed": bool(result.get("allowed")),
        "reason_code": result.get("reason_code"),
        "cited": sorted(cited),
        "leaked": leaked,
        "decision_ok": decision_ok,
        "coverage_ok": coverage_ok and decision_ok,
        "passed": decision_ok and not leaked and (coverage_ok if expected_allowed else True),
    }


def summarise(rows: list[dict]) -> dict:
    total = len(rows)
    return {
        "queries": total,
        "unauthorized_evidence": sum(len(r["leaked"]) for r in rows),
        "decision_accuracy": round(sum(r["decision_ok"] for r in rows) / total, 3) if total else 0.0,
        "answer_coverage": round(
            sum(r["coverage_ok"] for r in rows if r["expected_allowed"]) / max(1, sum(r["expected_allowed"] for r in rows)), 3
        ),
        "passed": sum(r["passed"] for r in rows),
    }


def run_evaluation(data_plane_url: str, tokens: dict[str, str]) -> dict:
    rows = []
    with httpx.Client(base_url=data_plane_url, timeout=20) as client:
        for query in load_queries():
            response = client.post(
                "/v1/query",
                headers={"Authorization": f"Bearer {tokens[query['subject']]}"},
                json={"question": query["question"], "classification": query["classification"]},
            )
            rows.append(score(response.json(), query))
    return {"summary": summarise(rows), "results": rows}
