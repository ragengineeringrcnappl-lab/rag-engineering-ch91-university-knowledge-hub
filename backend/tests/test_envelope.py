import pytest

from app.models import SignedDecision
from app.security.envelope import ALG, EnvelopeError, sign_decision, verify_envelope
from tests.helpers import KEY, NOW, decide


def _signed(**kwargs):
    return sign_decision(decide(**kwargs), KEY)


def test_valid_envelope_verifies_and_returns_decision():
    envelope = _signed()
    decision = verify_envelope(envelope, KEY, now=NOW + 1)
    assert decision.allow is True
    assert decision.reason_code == "ALLOW"


def test_flipping_allow_breaks_the_signature():
    envelope = _signed(classification="faculty", roles=("student",))
    assert envelope.decision.allow is False
    forged = envelope.model_copy(update={"decision": envelope.decision.model_copy(update={"allow": True})})
    with pytest.raises(EnvelopeError, match="signature mismatch"):
        verify_envelope(forged, KEY, now=NOW + 1)


def test_wrong_key_is_rejected():
    with pytest.raises(EnvelopeError, match="signature mismatch"):
        verify_envelope(_signed(), "a-different-signing-key-0123456789", now=NOW + 1)


def test_expired_envelope_is_rejected_at_expiry():
    envelope = _signed()
    with pytest.raises(EnvelopeError, match="expired"):
        verify_envelope(envelope, KEY, now=envelope.decision.expires_at)


def test_unsupported_algorithm_is_rejected():
    envelope = _signed()
    other: SignedDecision = envelope.model_copy(update={"alg": "none"})
    with pytest.raises(EnvelopeError, match="unsupported algorithm"):
        verify_envelope(other, KEY, now=NOW + 1)
    assert envelope.alg == ALG
