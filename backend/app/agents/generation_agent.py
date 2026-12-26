"""Agent 5 — Generation. Applies the decision's token and cost budgets, then calls the answerer."""

from __future__ import annotations

from app.llm.budget import approx_tokens, estimate_cost, fit_context


async def run(state: dict, deps) -> dict:
    decision = state["decision"].decision
    model_id = deps.answerer.model_id

    if model_id not in decision.allowed_model_ids:
        return {"allowed": False, "reason_code": "MODEL_NOT_PERMITTED", "error": f"model {model_id} not permitted"}

    passages = fit_context(state.get("passages", []), decision.max_input_tokens)
    if not passages:
        return {
            "answer": "I could not find this in the sources you are permitted to access.",
            "citations": [],
            "model_id": model_id,
            "passages": [],
        }

    input_tokens = approx_tokens(state["question"]) + sum(approx_tokens(p["content"]) for p in passages)
    price = deps.registry["models"][model_id]
    estimate = estimate_cost(
        input_tokens,
        decision.max_output_tokens,
        price["price_per_1k_input_usd"],
        price["price_per_1k_output_usd"],
    )
    if estimate > decision.max_cost:
        return {
            "allowed": False,
            "reason_code": "BUDGET_EXCEEDED",
            "error": f"estimated cost {estimate} exceeds decision max_cost {decision.max_cost}",
        }

    try:
        answer = await deps.answerer.answer(state["question"], passages, decision.max_output_tokens)
    except Exception as exc:
        return {"allowed": False, "reason_code": "GENERATION_ERROR", "error": type(exc).__name__}

    citations = [
        {
            "doc_id": p["doc_id"],
            "title": p["title"],
            "index_name": p["index_name"],
            "classification": p["classification"],
            "chunk_index": p["chunk_index"],
            "score": round(p["score"], 4),
        }
        for p in passages
    ]
    return {"answer": answer, "citations": citations, "model_id": model_id, "passages": passages}
