"""Bounded, time-limited cache of signed decisions in the data plane.

Two time limits apply:
  * fresh window  (CACHE_FRESH_SECONDS, default 30s): a cached decision is used without asking
    the control plane. Revocations therefore take effect within this window.
  * max staleness (CACHE_MAX_STALENESS_SECONDS, default 120s): the oldest entry that may still
    be used when the control plane is unreachable and the classification is low risk.
Entries are also dropped once their own `expires_at` passes (checked by the caller).
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass

from app.models import SignedDecision


@dataclass(frozen=True)
class CacheHit:
    decision: SignedDecision
    age_seconds: float


class BoundedDecisionCache:
    def __init__(self, max_entries: int, max_staleness_seconds: float):
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self.max_entries = max_entries
        self.max_staleness_seconds = max_staleness_seconds
        self._entries: OrderedDict[str, tuple[SignedDecision, float]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    @staticmethod
    def key(subject_id: str, tenant_id: str, classification: str) -> str:
        return f"{tenant_id}|{subject_id}|{classification}"

    def put(self, key: str, decision: SignedDecision, now: float) -> None:
        with self._lock:
            self._entries[key] = (decision, now)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
                self.evictions += 1

    def get(self, key: str, now: float) -> CacheHit | None:
        """Returns the entry if it is within max staleness. Expired entries are removed."""
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                self.misses += 1
                return None
            decision, stored_at = item
            age = now - stored_at
            if age > self.max_staleness_seconds:
                del self._entries[key]
                self.misses += 1
                return None
            self._entries.move_to_end(key)
            self.hits += 1
            return CacheHit(decision=decision, age_seconds=age)

    def invalidate_subject(self, subject_id: str) -> int:
        with self._lock:
            doomed = [key for key in self._entries if key.split("|")[1] == subject_id]
            for key in doomed:
                del self._entries[key]
            return len(doomed)

    def stats(self) -> dict:
        with self._lock:
            return {
                "entries": len(self._entries),
                "max_entries": self.max_entries,
                "max_staleness_seconds": self.max_staleness_seconds,
                "hits": self.hits,
                "misses": self.misses,
                "evictions": self.evictions,
            }
