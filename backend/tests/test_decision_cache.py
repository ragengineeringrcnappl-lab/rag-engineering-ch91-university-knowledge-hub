from app.data_plane.decision_cache import BoundedDecisionCache
from tests.helpers import NOW, signed


def test_hit_within_staleness_bound_reports_age():
    cache = BoundedDecisionCache(max_entries=10, max_staleness_seconds=120)
    key = BoundedDecisionCache.key("stu-amara", "uni-main", "public")
    cache.put(key, signed(now=NOW), now=NOW)
    hit = cache.get(key, now=NOW + 45)
    assert hit is not None
    assert hit.age_seconds == 45


def test_entry_older_than_staleness_bound_is_removed():
    cache = BoundedDecisionCache(max_entries=10, max_staleness_seconds=120)
    key = BoundedDecisionCache.key("stu-amara", "uni-main", "public")
    cache.put(key, signed(now=NOW), now=NOW)
    assert cache.get(key, now=NOW + 121) is None
    assert cache.get(key, now=NOW + 1) is None


def test_least_recently_used_entry_is_evicted_at_capacity():
    cache = BoundedDecisionCache(max_entries=2, max_staleness_seconds=120)
    keys = [BoundedDecisionCache.key(f"stu-{i}", "uni-main", "public") for i in range(3)]
    for key in keys:
        cache.put(key, signed(now=NOW), now=NOW)
    assert cache.get(keys[0], now=NOW) is None
    assert cache.get(keys[2], now=NOW) is not None
    assert cache.stats()["evictions"] == 1


def test_invalidate_subject_drops_every_classification_for_that_subject():
    cache = BoundedDecisionCache(max_entries=10, max_staleness_seconds=120)
    for classification in ("public", "internal"):
        cache.put(BoundedDecisionCache.key("stu-amara", "uni-main", classification), signed(now=NOW), now=NOW)
    cache.put(BoundedDecisionCache.key("stu-ben", "uni-main", "public"), signed(now=NOW, sub="stu-ben"), now=NOW)
    assert cache.invalidate_subject("stu-amara") == 2
    assert cache.stats()["entries"] == 1


def test_stats_count_hits_and_misses():
    cache = BoundedDecisionCache(max_entries=10, max_staleness_seconds=120)
    key = BoundedDecisionCache.key("stu-amara", "uni-main", "public")
    cache.get(key, now=NOW)
    cache.put(key, signed(now=NOW), now=NOW)
    cache.get(key, now=NOW)
    stats = cache.stats()
    assert (stats["hits"], stats["misses"]) == (1, 1)
