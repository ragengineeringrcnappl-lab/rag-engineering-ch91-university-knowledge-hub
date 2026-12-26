import pytest

from app.data_plane.enforcer import EnforcementError, enforce
from tests.helpers import KEY, NOW, decide, signed


def _enforce(envelope, *, sub="stu-amara", tenant="uni-main", classification="public", now=NOW + 1):
    return enforce(envelope, signing_key=KEY, subject_id=sub, tenant_id=tenant, classification=classification, now=now)


def test_valid_decision_is_enforced():
    env = signed(("student",), "public", now=NOW)
    assert _enforce(env).allow is True


def test_replayed_decision_for_another_student_is_rejected():
    env = signed(("student",), "public", now=NOW)
    with pytest.raises(EnforcementError) as info:
        _enforce(env, sub="stu-ben")
    assert info.value.reason_code == "REPLAYED_DECISION"


def test_cross_tenant_decision_is_rejected():
    env = signed(("student",), "public", now=NOW)
    with pytest.raises(EnforcementError) as info:
        _enforce(env, tenant="uni-partner")
    assert info.value.reason_code == "CROSS_TENANT_DECISION"


def test_classification_not_in_decision_is_rejected():
    env = signed(("student", "faculty"), "public", now=NOW)
    with pytest.raises(EnforcementError) as info:
        _enforce(env, classification="internal")
    assert info.value.reason_code == "CLASSIFICATION_NOT_PERMITTED"


def test_denied_decision_is_rejected_with_its_reason():
    env = signed(("student",), "faculty", now=NOW)
    with pytest.raises(EnforcementError) as info:
        _enforce(env, classification="faculty")
    assert info.value.reason_code == "NOT_ENTITLED"


def test_forged_decision_is_rejected_as_invalid_envelope():
    env = signed(("student",), "faculty", now=NOW)
    forged = env.model_copy(update={"decision": env.decision.model_copy(update={"allow": True, "allowed_classifications": ["faculty"], "allowed_retrievers": ["course_index"]})})
    with pytest.raises(EnforcementError) as info:
        _enforce(forged, classification="faculty")
    assert info.value.reason_code == "ENVELOPE_INVALID"


def test_expired_decision_is_rejected():
    env = signed(("student",), "public", now=NOW)
    with pytest.raises(EnforcementError) as info:
        _enforce(env, now=env.decision.expires_at + 1)
    assert info.value.reason_code == "DECISION_EXPIRED"


def test_helper_builds_expected_decision_shape():
    assert decide(("student",), "public").tenant_id == "uni-main"
