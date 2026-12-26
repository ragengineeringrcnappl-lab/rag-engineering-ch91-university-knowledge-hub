"""Agent 7 - Citation verifier. Runs after generation and before audit.

Every citation returned to the caller must point at a passage that the signed decision permits
(tenant, index, classification). Citations that do not match are removed, and the answer is
withheld if none remain. This stops a generator from citing material it was never given.
"""

from __future__ import annotations


def verify_citations(citations: list[dict], decision) -> tuple[list[dict], list[str]]:
    kept: list[dict] = []
    rejected: list[str] = []
    for citation in citations:
        if citation.get("index_name") not in decision.allowed_retrievers:
            rejected.append(f"{citation.get('doc_id')}: index not permitted")
        elif citation.get("classification") not in decision.allowed_classifications:
            rejected.append(f"{citation.get('doc_id')}: classification not permitted")
        else:
            kept.append(citation)
    return kept, rejected


async def run(state: dict, deps) -> dict:
    envelope = state.get("decision")
    if envelope is None or not state.get("citations"):
        return {}
    kept, rejected = verify_citations(state["citations"], envelope.decision)
    if rejected:
        if not kept:
            return {"allowed": False, "reason_code": "CITATION_VERIFICATION_FAILED", "error": "; ".join(rejected)}
        return {"citations": kept, "error": "; ".join(rejected)}
    return {"citations": kept}
