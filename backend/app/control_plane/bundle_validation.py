"""Pure validation of policy bundles. No I/O, so it is unit-tested directly.

A bundle is rejected before promotion when it:
  * is structurally incomplete (missing budgets, empty roles or tenants);
  * references an unknown retriever or model;
  * references a retriever built with a different embedding model than the active one
    (model/index drift, see the Chapter 91 drift acceptance test).
"""

from __future__ import annotations

REQUIRED_ROLE_KEYS = {"classifications", "retrievers", "models", "max_input_tokens", "max_output_tokens", "max_cost"}
VALID_CLASSIFICATIONS = {"public", "internal", "faculty", "registrar"}
VALID_RISK = {"low", "high"}


def validate_bundle(content: dict, registry: dict) -> list[str]:
    errors: list[str] = []

    version = content.get("version")
    if not isinstance(version, str) or not version.strip():
        errors.append("version is required")

    tenants = content.get("tenants")
    if not isinstance(tenants, dict) or not tenants:
        errors.append("tenants must be a non-empty object")

    ttl = content.get("ttl_seconds", 300)
    if not isinstance(ttl, int) or not 1 <= ttl <= 3600:
        errors.append("ttl_seconds must be an integer between 1 and 3600")

    for classification, risk in (content.get("classification_risk") or {}).items():
        if classification not in VALID_CLASSIFICATIONS:
            errors.append(f"unknown classification '{classification}'")
        if risk not in VALID_RISK:
            errors.append(f"classification '{classification}' has invalid risk '{risk}'")

    roles = content.get("roles")
    if not isinstance(roles, dict) or not roles:
        errors.append("roles must be a non-empty object")
        return errors

    indexes = registry["indexes"]
    models = registry["models"]
    active_embedding = registry["embedding_model"]["id"]

    for role_name, cfg in roles.items():
        if not isinstance(cfg, dict):
            errors.append(f"role '{role_name}' must be an object")
            continue
        missing = REQUIRED_ROLE_KEYS - set(cfg)
        if missing:
            errors.append(f"role '{role_name}' is missing {sorted(missing)}")
            continue
        for classification in cfg["classifications"]:
            if classification not in VALID_CLASSIFICATIONS:
                errors.append(f"role '{role_name}': unknown classification '{classification}'")
        for index_name in cfg["retrievers"]:
            if index_name not in indexes:
                errors.append(f"role '{role_name}': unknown retriever '{index_name}'")
                continue
            built_with = indexes[index_name]["embedding_model"]
            if built_with != active_embedding:
                errors.append(
                    f"incompatible index '{index_name}': built with '{built_with}', "
                    f"active embedding model is '{active_embedding}'"
                )
        for model_id in cfg["models"]:
            if model_id not in models:
                errors.append(f"role '{role_name}': unknown model '{model_id}'")
        for budget in ("max_input_tokens", "max_output_tokens"):
            if not isinstance(cfg[budget], int) or cfg[budget] <= 0:
                errors.append(f"role '{role_name}': {budget} must be a positive integer")
        if not isinstance(cfg["max_cost"], (int, float)) or cfg["max_cost"] < 0:
            errors.append(f"role '{role_name}': max_cost must be zero or more")

    return errors
