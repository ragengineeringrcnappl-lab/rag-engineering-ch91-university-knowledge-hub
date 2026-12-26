"""Versioned capability registry: which retrievers (indexes), embedding models and
generation models exist, and which versions and dimensions they were built with.

Policy bundles may only reference capabilities listed here. Index build metadata
(`embedding_model`, `dimensions`, `version`) is what makes model/index drift detectable
before a bundle is promoted.
"""

from __future__ import annotations

from copy import deepcopy


def build_registry(
    embedding_model_id: str,
    dimensions: int,
    index_overrides: dict[str, dict] | None = None,
) -> dict:
    indexes = {
        "handbook_index": {
            "version": "2026.12.1",
            "owner": "Office of the Registrar",
            "embedding_model": embedding_model_id,
            "dimensions": dimensions,
        },
        "course_index": {
            "version": "2026.12.1",
            "owner": "School faculty offices",
            "embedding_model": embedding_model_id,
            "dimensions": dimensions,
        },
        "registrar_index": {
            "version": "2026.12.1",
            "owner": "Registrar case management",
            "embedding_model": embedding_model_id,
            "dimensions": dimensions,
        },
    }
    for name, override in (index_overrides or {}).items():
        indexes[name] = {**indexes[name], **override}

    models = {
        "gpt-4o-mini": {
            "provider": "azure-openai",
            "price_per_1k_input_usd": 0.00015,
            "price_per_1k_output_usd": 0.0006,
            "max_context_tokens": 128000,
        },
        "extractive-local": {
            "provider": "local",
            "price_per_1k_input_usd": 0.0,
            "price_per_1k_output_usd": 0.0,
            "max_context_tokens": 8000,
        },
    }
    return deepcopy(
        {
            "embedding_model": {"id": embedding_model_id, "dimensions": dimensions},
            "indexes": indexes,
            "models": models,
        }
    )
