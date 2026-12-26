"""Data-plane enforcement. The data plane does not trust a decision because it arrived;
it checks the decision against this request before any retrieval or cache access.

Checks, in order:
  1. integrity and expiry of the signed envelope (forged, tampered or expired -> reject);
  2. subject binding (a decision issued to another student is a replay -> reject);
  3. tenant binding (cross-tenant use -> reject);
  4. the decision allows the request and the requested classification.
"""

from __future__ import annotations

from app.models import PolicyDecision, SignedDecision
from app.security.envelope import EnvelopeError, verify_envelope


class EnforcementError(Exception):
    def __init__(self, reason_code: str, message: str):
        super().__init__(message)
        self.reason_code = reason_code


def enforce(
    envelope: SignedDecision,
    *,
    signing_key: str,
    subject_id: str,
    tenant_id: str,
    classification: str,
    now: float,
) -> PolicyDecision:
    try:
        decision = verify_envelope(envelope, signing_key, now)
    except EnvelopeError as exc:
        reason = "DECISION_EXPIRED" if "expired" in str(exc) else "ENVELOPE_INVALID"
        raise EnforcementError(reason, str(exc)) from exc

    if decision.subject_id != subject_id:
        raise EnforcementError("REPLAYED_DECISION", "decision was issued to a different subject")
    if decision.tenant_id != tenant_id:
        raise EnforcementError("CROSS_TENANT_DECISION", "decision belongs to a different tenant")
    if not decision.allow:
        raise EnforcementError(decision.reason_code, f"decision denied: {decision.reason_code}")
    if classification not in decision.allowed_classifications:
        raise EnforcementError("CLASSIFICATION_NOT_PERMITTED", "classification not permitted by decision")
    if not decision.allowed_retrievers:
        raise EnforcementError("NO_PERMITTED_SOURCE", "decision lists no retrievers")
    return decision
