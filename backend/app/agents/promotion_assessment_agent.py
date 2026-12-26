"""Agent 8 - Promotion assessment (control plane). Compares a candidate bundle with the active one
before canary or promotion, and states what changes for each role.

It flags changes that need a second review: new classifications granted to a role, new retrievers,
higher budgets, or any classification whose risk tier was lowered. Compatibility errors (model/index
drift, unknown capabilities) block promotion outright.
"""

from __future__ import annotations

from app.control_plane.bundle_validation import validate_bundle


def _grants(content: dict) -> dict[str, dict]:
    return {
        name: {
            "classifications": set(cfg.get("classifications", [])),
            "retrievers": set(cfg.get("retrievers", [])),
            "max_input_tokens": cfg.get("max_input_tokens", 0),
            "max_cost": float(cfg.get("max_cost", 0)),
        }
        for name, cfg in content.get("roles", {}).items()
        if isinstance(cfg, dict)
    }


def assess(candidate: dict, active: dict | None, registry: dict) -> dict:
    errors = validate_bundle(candidate, registry)
    changes: list[str] = []
    review_required = False

    if active is not None:
        before, after = _grants(active), _grants(candidate)
        for role, grant in after.items():
            prior = before.get(role, {"classifications": set(), "retrievers": set(), "max_input_tokens": 0, "max_cost": 0.0})
            new_classes = grant["classifications"] - prior["classifications"]
            new_retrievers = grant["retrievers"] - prior["retrievers"]
            if new_classes:
                review_required = True
                changes.append(f"{role}: now reads {sorted(new_classes)}")
            if new_retrievers:
                review_required = True
                changes.append(f"{role}: now reaches {sorted(new_retrievers)}")
            if grant["max_cost"] > prior["max_cost"] or grant["max_input_tokens"] > prior["max_input_tokens"]:
                changes.append(f"{role}: budget increased")
        for classification, risk in candidate.get("classification_risk", {}).items():
            if active.get("classification_risk", {}).get(classification) == "high" and risk == "low":
                review_required = True
                changes.append(f"{classification}: risk lowered from high to low")

    return {
        "compatible": not errors,
        "errors": errors,
        "changes": changes,
        "review_required": review_required,
        "may_promote": not errors,
    }
