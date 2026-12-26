import asyncio
from types import SimpleNamespace

from app.agents import generation_agent
from app.llm.answerer import ExtractiveAnswerer
from app.llm.budget import approx_tokens, estimate_cost, fit_context, truncate_to_tokens
import time

from tests.helpers import BUNDLE, KEY, REGISTRY, decide, signed
from app.security.envelope import sign_decision


def _passage(text, doc_id="d", score=0.9):
    return {"doc_id": doc_id, "title": doc_id, "index_name": "handbook_index", "classification": "public",
            "chunk_index": 0, "content": text, "score": score}


def test_fit_context_keeps_whole_passages_within_budget():
    passages = [_passage("word " * 100, "a"), _passage("word " * 100, "b"), _passage("word " * 100, "c")]
    kept = fit_context(passages, max_input_tokens=approx_tokens("word " * 200))
    assert [p["doc_id"] for p in kept] == ["a", "b"]


def test_fit_context_truncates_a_single_oversized_passage():
    kept = fit_context([_passage("word " * 1000, "big")], max_input_tokens=50)
    assert len(kept) == 1
    assert approx_tokens(kept[0]["content"]) <= 50


def test_truncate_and_cost_helpers():
    assert len(truncate_to_tokens("a b c d e f g h i j", 4).split()) == 3
    assert estimate_cost(1000, 1000, 0.00015, 0.0006) == 0.00075
    assert estimate_cost(10, 10, 0, 0) == 0


def test_extractive_answer_cites_the_best_matching_sentence():
    passages = [
        _passage("Library hours are 08:00 to 22:00. Study rooms can be booked.", "hb-002"),
        _passage("Lab safety induction runs on Mondays.", "cr-eng-201"),
    ]
    answer = asyncio.run(ExtractiveAnswerer().answer("What are the library hours?", passages, 200))
    assert "08:00 to 22:00." in answer
    assert "[1]" in answer
    assert "[2]" not in answer


def test_extractive_answer_is_empty_without_passages():
    assert asyncio.run(ExtractiveAnswerer().answer("anything here", [], 100)) == ""


class _FakeAnswerer:
    def __init__(self, model_id):
        self.model_id = model_id
        self.calls = 0

    async def answer(self, question, passages, max_output_tokens):
        self.calls += 1
        return "answer"


def _gen_state(passages, classification="public", roles=("student",)):
    env = signed(roles, classification, now=time.time())
    return {"decision": env, "question": "What are the library hours?", "passages": passages}


def _gen_deps(answerer):
    return SimpleNamespace(answerer=answerer, registry=REGISTRY)


def test_generation_refuses_a_model_the_decision_does_not_permit():
    deps = _gen_deps(_FakeAnswerer("gpt-4o-mini-unlisted"))
    update = asyncio.run(generation_agent.run(_gen_state([_passage("x y z")]), deps))
    assert update["allowed"] is False
    assert update["reason_code"] == "MODEL_NOT_PERMITTED"


def test_generation_blocks_when_estimated_cost_exceeds_decision_budget():
    bundle = {**BUNDLE, "roles": {**BUNDLE["roles"], "student": {**BUNDLE["roles"]["student"], "max_cost": 0.0}}}
    env = sign_decision(decide(("student",), "public", now=time.time(), bundle=bundle), KEY)
    state = {"decision": env, "question": "What are the library hours?", "passages": [_passage("Library open 08:00.")]}
    update = asyncio.run(generation_agent.run(state, _gen_deps(_FakeAnswerer("gpt-4o-mini"))))
    assert update["allowed"] is False
    assert update["reason_code"] == "BUDGET_EXCEEDED"


def test_generation_without_passages_says_so_and_does_not_call_the_model():
    answerer = _FakeAnswerer("extractive-local")
    update = asyncio.run(generation_agent.run(_gen_state([]), _gen_deps(answerer)))
    assert "could not find" in update["answer"]
    assert update["citations"] == []
    assert answerer.calls == 0
