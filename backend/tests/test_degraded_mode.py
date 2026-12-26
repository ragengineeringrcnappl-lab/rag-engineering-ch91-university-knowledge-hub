"""Policy agent behaviour when the control plane is up, slow, down, or rejects the caller.

Chapter 91 acceptance tests: outage fails closed for privileged reads and falls back only for
low-risk reads within a bounded staleness window; revocation is enforced after the fresh window.
"""

import asyncio
import time
from types import SimpleNamespace

from app.agents import policy_agent
from app.data_plane.control_plane_client import ControlPlaneUnavailable, DecisionRejected
from app.data_plane.decision_cache import BoundedDecisionCache
from tests.helpers import decide, signed

KEY_SUB = "stu-amara"


class FakeControlPlane:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = 0

    async def decide(self, **_kwargs):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.response


def _deps(cp, cache=None, *, policy_cache=True, degraded=True):
    return SimpleNamespace(
        settings=SimpleNamespace(cache_fresh_seconds=30.0),
        flags={"policy_cache_enabled": policy_cache, "degraded_mode_enabled": degraded},
        cache=cache or BoundedDecisionCache(100, 120),
        control_plane=cp,
    )


def _state(classification="public", sub=KEY_SUB, tenant="uni-main"):
    return {
        "token": "t",
        "request_id": "req-1",
        "classification": classification,
        "claims": {"sub": sub, "tenant_id": tenant, "school_id": "engineering", "roles": ["student"]},
    }


def _run(state, deps):
    return asyncio.run(policy_agent.run(state, deps))


def test_control_plane_answer_is_used_and_cached():
    env = signed(("student",), "public", now=time.time())
    cp = FakeControlPlane(response=env)
    deps = _deps(cp)
    update = _run(_state(), deps)
    assert update["decision_source"] == "control_plane"
    assert update["allowed"] is True
    assert update["degraded"] is False
    assert deps.cache.get(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), time.time()) is not None


def test_fresh_cache_entry_skips_the_control_plane():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 5)
    cp = FakeControlPlane(error=AssertionError("must not be called"))
    update = _run(_state(), _deps(cp, cache))
    assert update["decision_source"] == "cache"
    assert cp.calls == 0


def test_outage_uses_bounded_cache_for_low_risk_reads_and_marks_degraded():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 60)
    update = _run(_state(), _deps(FakeControlPlane(error=ControlPlaneUnavailable("down")), cache))
    assert update["allowed"] is True
    assert update["decision_source"] == "cache_fallback"
    assert update["degraded"] is True
    assert "aged 60s" in update["degraded_reason"]


def test_outage_fails_closed_for_high_risk_reads():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    # Entry is older than the 30s fresh window, so the policy agent must consult the control plane.
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "registrar"), signed(("student", "registrar"), "registrar", now=now), now=now - 60)
    state = _state("registrar")
    update = _run(state, _deps(FakeControlPlane(error=ControlPlaneUnavailable("down")), cache))
    assert update["allowed"] is False
    assert update["reason_code"] == "HIGH_RISK_REQUIRES_CONTROL_PLANE"


def test_outage_with_entry_older_than_staleness_bound_is_denied():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 200)
    update = _run(_state(), _deps(FakeControlPlane(error=ControlPlaneUnavailable("down")), cache))
    assert update["allowed"] is False
    assert update["reason_code"] == "CONTROL_PLANE_UNAVAILABLE_NO_CACHE"


def test_outage_without_degraded_mode_fails_closed_even_with_cache():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 60)
    update = _run(_state(), _deps(FakeControlPlane(error=ControlPlaneUnavailable("down")), cache, degraded=False))
    assert update["allowed"] is False
    assert update["reason_code"] == "CONTROL_PLANE_UNAVAILABLE"


def test_rejected_credentials_are_denied_and_never_fall_back():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 60)
    update = _run(_state(), _deps(FakeControlPlane(error=DecisionRejected("401")), cache))
    assert update["allowed"] is False
    assert update["reason_code"] == "CONTROL_PLANE_REJECTED"


def test_revocation_is_enforced_once_the_fresh_window_has_passed():
    now = time.time()
    cache = BoundedDecisionCache(100, 120)
    cache.put(BoundedDecisionCache.key(KEY_SUB, "uni-main", "public"), signed(("student",), "public", now=now), now=now - 45)
    revoked = decide(("student",), "public", now=now, revoked=True)
    from app.security.envelope import sign_decision
    from tests.helpers import KEY

    cp = FakeControlPlane(response=sign_decision(revoked, KEY))
    update = _run(_state(), _deps(cp, cache))
    assert cp.calls == 1
    assert update["allowed"] is False
    assert update["reason_code"] == "SUBJECT_REVOKED"


def test_cache_disabled_always_asks_the_control_plane():
    env = signed(("student",), "public", now=time.time())
    cp = FakeControlPlane(response=env)
    _run(_state(), _deps(cp, policy_cache=False))
    _run(_state(), _deps(cp, policy_cache=False))
    assert cp.calls == 2
