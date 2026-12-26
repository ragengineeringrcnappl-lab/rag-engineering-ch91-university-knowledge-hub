import math

import pytest

from app.feature_flags import DEFAULT_FLAGS, load_flags
from app.ingestion.chunking import CHUNK_SIZE, chunk_text
from app.llm.embeddings import HashingEmbeddings


def _cos(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_hashing_embeddings_have_expected_shape_and_unit_norm():
    vector = HashingEmbeddings(1536).embed_query("course prerequisites and enrolment")
    assert len(vector) == 1536
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-9)


def test_hashing_embeddings_are_deterministic():
    model = HashingEmbeddings(256)
    assert model.embed_query("library hours") == model.embed_query("library hours")


def test_related_text_is_closer_than_unrelated_text():
    model = HashingEmbeddings(1536)
    query = model.embed_query("What are the library opening hours?")
    related = model.embed_documents(["The main library is open from 08:00 to 22:00 on weekdays."])[0]
    unrelated = model.embed_documents(["Lab safety induction is required before students access labs."])[0]
    assert _cos(query, related) > _cos(query, unrelated)


def test_chunks_respect_size_limit_and_keep_all_content():
    text = " ".join(f"sentence{i} carries some detail about policy." for i in range(200))
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(0 < len(c) <= CHUNK_SIZE + 60 for c in chunks)
    assert "sentence0 " in chunks[0]
    assert "sentence199" in chunks[-1]


def test_short_text_is_one_chunk():
    assert chunk_text("A short policy sentence.") == ["A short policy sentence."]


def test_feature_flags_default_and_env_override():
    assert load_flags({}) == DEFAULT_FLAGS
    flags = load_flags({"FF_AZURE_CHAT_ENABLED": "true", "FF_POLICY_CACHE_ENABLED": "off"})
    assert flags["azure_chat_enabled"] is True
    assert flags["policy_cache_enabled"] is False
    assert flags["azure_embeddings_enabled"] is False


def test_production_refuses_development_secrets(monkeypatch):
    from app.config import load_settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEMO_IDENTITY_ENABLED", "false")
    with pytest.raises(RuntimeError, match="IDENTITY_SECRET"):
        load_settings()


def test_production_refuses_demo_identities(monkeypatch):
    from app.config import load_settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("IDENTITY_SECRET", "x" * 40)
    monkeypatch.setenv("DECISION_SIGNING_KEY", "y" * 40)
    monkeypatch.setenv("SERVICE_SECRET", "z" * 40)
    monkeypatch.setenv("DEMO_IDENTITY_ENABLED", "true")
    with pytest.raises(RuntimeError, match="DEMO_IDENTITY_ENABLED"):
        load_settings()
