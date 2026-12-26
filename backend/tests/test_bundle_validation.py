import copy

from app.control_plane.bundle_validation import validate_bundle
from app.control_plane.capability_registry import build_registry
from tests.helpers import BUNDLE, REGISTRY


def test_valid_bundle_has_no_errors():
    assert validate_bundle(BUNDLE, REGISTRY) == []


def test_unknown_retriever_is_rejected():
    bundle = copy.deepcopy(BUNDLE)
    bundle["roles"]["student"]["retrievers"].append("ghost_index")
    errors = validate_bundle(bundle, REGISTRY)
    assert any("unknown retriever 'ghost_index'" in e for e in errors)


def test_model_index_drift_is_rejected_before_promotion():
    drifted = build_registry(
        "local-hash-1536",
        1536,
        index_overrides={"course_index": {"embedding_model": "text-embedding-3-small"}},
    )
    errors = validate_bundle(BUNDLE, drifted)
    assert any("incompatible index 'course_index'" in e for e in errors)


def test_missing_budget_is_rejected():
    bundle = copy.deepcopy(BUNDLE)
    del bundle["roles"]["faculty"]["max_cost"]
    assert any("missing" in e and "max_cost" in e for e in validate_bundle(bundle, REGISTRY))


def test_empty_roles_and_tenants_are_rejected():
    bundle = copy.deepcopy(BUNDLE)
    bundle["roles"] = {}
    bundle["tenants"] = {}
    errors = validate_bundle(bundle, REGISTRY)
    assert "roles must be a non-empty object" in errors
    assert "tenants must be a non-empty object" in errors


def test_invalid_risk_and_ttl_are_rejected():
    bundle = copy.deepcopy(BUNDLE)
    bundle["classification_risk"]["faculty"] = "extreme"
    bundle["ttl_seconds"] = 0
    errors = validate_bundle(bundle, REGISTRY)
    assert any("invalid risk 'extreme'" in e for e in errors)
    assert "ttl_seconds must be an integer between 1 and 3600" in errors


def test_missing_version_is_rejected():
    bundle = copy.deepcopy(BUNDLE)
    bundle["version"] = "  "
    assert "version is required" in validate_bundle(bundle, REGISTRY)
