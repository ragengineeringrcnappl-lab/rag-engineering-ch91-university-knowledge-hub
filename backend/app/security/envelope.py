"""Signed decision envelopes.

The control plane signs every PolicyDecision. The data plane verifies the signature,
the expiry and the subject/tenant binding before it trusts the decision.
HMAC is used here so the demo runs with one shared key. Production should move to an
asymmetric signature (for example Ed25519 with a key in Azure Key Vault) so data-plane
services can verify but never mint decisions. See ADR-001.
"""

from __future__ import annotations

import hashlib
import hmac
import json

from app.models import PolicyDecision, SignedDecision

ALG = "HMAC-SHA256"
KID = "pdp-hmac-2026-12"


class EnvelopeError(Exception):
    """The envelope failed verification. The message is safe to log, never includes the key."""


def canonical_bytes(decision: dict) -> bytes:
    return json.dumps(decision, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _mac(decision: PolicyDecision, key: str) -> str:
    return hmac.new(key.encode("utf-8"), canonical_bytes(decision.model_dump()), hashlib.sha256).hexdigest()


def sign_decision(decision: PolicyDecision, key: str) -> SignedDecision:
    return SignedDecision(decision=decision, alg=ALG, kid=KID, signature=_mac(decision, key))


def verify_envelope(envelope: SignedDecision, key: str, now: float) -> PolicyDecision:
    if envelope.alg != ALG:
        raise EnvelopeError("unsupported algorithm")
    if envelope.kid != KID:
        raise EnvelopeError("unknown key id")
    if not hmac.compare_digest(_mac(envelope.decision, key), envelope.signature):
        raise EnvelopeError("signature mismatch")
    if now >= envelope.decision.expires_at:
        raise EnvelopeError("decision expired")
    return envelope.decision
