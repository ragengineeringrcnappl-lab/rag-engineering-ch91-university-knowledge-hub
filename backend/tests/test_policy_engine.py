from tests.helpers import BUNDLE, NOW, decide


def test_student_public_is_allowed_with_handbook_only():
    d = decide(("student",), "public")
    assert d.allow is True
    assert d.reason_code == "ALLOW"
    assert d.allowed_retrievers == ["handbook_index"]
    assert d.allowed_classifications == ["public"]
    assert d.risk_tier == "low"
    assert "school_scope" in d.obligations


def test_student_cannot_retrieve_faculty_material():
    d = decide(("student",), "faculty")
    assert d.allow is False
    assert d.reason_code == "NOT_ENTITLED"
    assert d.allowed_retrievers == []


def test_registrar_material_is_high_risk_with_short_ttl():
    d = decide(("registrar",), "registrar")
    assert d.allow is True
    assert d.risk_tier == "high"
    assert d.expires_at == NOW + 60


def test_revoked_subject_is_denied_even_with_valid_role():
    d = decide(("student",), "public", revoked=True)
    assert d.allow is False
    assert d.reason_code == "SUBJECT_REVOKED"


def test_tenant_that_is_not_enabled_is_denied():
    d = decide(("student",), "public", tenant="uni-partner")
    assert d.allow is False
    assert d.reason_code == "TENANT_DISABLED"


def test_unknown_role_is_denied():
    d = decide(("visitor",), "public")
    assert d.allow is False
    assert d.reason_code == "UNKNOWN_ROLE"


def test_platform_operator_has_no_content_access():
    d = decide(("platform_operator",), "public")
    assert d.allow is False
    assert d.reason_code == "NOT_ENTITLED"


def test_requested_capability_outside_entitlement_is_denied():
    d = decide(("faculty",), "public", requested=["registrar_index"])
    assert d.allow is False
    assert d.reason_code == "NO_PERMITTED_SOURCE"


def test_multiple_roles_union_retrievers_and_take_the_tightest_budget():
    d = decide(("student", "faculty"), "public")
    assert d.allow is True
    assert d.allowed_retrievers == ["course_index", "handbook_index"]
    assert d.max_input_tokens == 1500
    assert d.max_cost == 0.01


def test_models_not_in_registry_are_removed():
    bundle = {**BUNDLE}
    bundle["roles"] = {**bundle["roles"], "student": {**bundle["roles"]["student"], "models": ["ghost-model"]}}
    d = decide(("student",), "public", bundle=bundle)
    assert d.allow is False
    assert d.reason_code == "NO_PERMITTED_MODEL"


def test_decision_is_deterministic_apart_from_ids_and_timestamps():
    first = decide(("registrar",), "registrar")
    second = decide(("registrar",), "registrar")
    assert first.allowed_retrievers == second.allowed_retrievers
    assert first.reason_code == second.reason_code
    assert first.decision_id != second.decision_id
