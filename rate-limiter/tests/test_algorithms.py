"""Algorithm tests — no backends or Flask needed beyond MemoryBackend."""
import time
from unittest.mock import patch

import pytest

from rate_limiter.algorithms import (
    FixedWindowRateLimiter,
    SlidingWindowLogRateLimiter,
    TokenBucketRateLimiter,
)
from rate_limiter.backends import MemoryBackend


@pytest.fixture
def backend():
    return MemoryBackend()


# ── Fixed Window ─────────────────────────────────────────────────────────────

class TestFixedWindow:
    def test_allows_requests_under_limit(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=3, window_seconds=60)
        for _ in range(3):
            assert lim.is_allowed("user1").allowed

    def test_rejects_over_limit(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=3, window_seconds=60)
        for _ in range(3):
            lim.is_allowed("user1")
        result = lim.is_allowed("user1")
        assert not result.allowed
        assert result.retry_after > 0

    def test_keys_are_independent(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=1, window_seconds=60)
        assert lim.is_allowed("a").allowed
        assert lim.is_allowed("b").allowed   # different key, own bucket

    def test_remaining_decrements(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=5, window_seconds=60)
        r1 = lim.is_allowed("u")
        r2 = lim.is_allowed("u")
        assert r1.remaining == 4
        assert r2.remaining == 3

    def test_headers_fields_present(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=5, window_seconds=60)
        r = lim.is_allowed("u")
        assert r.limit == 5
        assert r.reset_at > time.time()

    def test_window_reset_allows_again(self, backend):
        lim = FixedWindowRateLimiter(backend, limit=2, window_seconds=1)
        lim.is_allowed("u"); lim.is_allowed("u")
        assert not lim.is_allowed("u").allowed
        time.sleep(1.05)
        assert lim.is_allowed("u").allowed


# ── Sliding Window Log ────────────────────────────────────────────────────────

class TestSlidingWindow:
    def test_allows_under_limit(self, backend):
        lim = SlidingWindowLogRateLimiter(backend, limit=5, window_seconds=60)
        for _ in range(5):
            assert lim.is_allowed("u").allowed

    def test_rejects_over_limit(self, backend):
        lim = SlidingWindowLogRateLimiter(backend, limit=3, window_seconds=60)
        for _ in range(3):
            lim.is_allowed("u")
        assert not lim.is_allowed("u").allowed

    def test_no_boundary_burst(self, backend):
        """Sliding window must not allow 2x limit at window boundary."""
        lim = SlidingWindowLogRateLimiter(backend, limit=3, window_seconds=2)
        # Fill the limit
        for _ in range(3):
            lim.is_allowed("u")
        # Advance time by just over 1 second (still within the 2s window)
        with patch("rate_limiter.algorithms.sliding_window.time") as mock_time:
            mock_time.time.return_value = time.time() + 1.1
            # Only the timestamps that are > now - window remain
            # With window=2s and elapsed=1.1s, all 3 original requests
            # are still within the window → should still be rejected
            result = lim.is_allowed("u")
            # The log now has 4 entries (3 original + 1 new), all within window
            assert not result.allowed

    def test_old_requests_expire(self, backend):
        lim = SlidingWindowLogRateLimiter(backend, limit=2, window_seconds=1)
        lim.is_allowed("u"); lim.is_allowed("u")
        assert not lim.is_allowed("u").allowed
        time.sleep(1.05)
        assert lim.is_allowed("u").allowed


# ── Token Bucket ──────────────────────────────────────────────────────────────

class TestTokenBucket:
    def test_allows_burst_up_to_capacity(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=5, refill_rate=1)
        for _ in range(5):
            assert lim.is_allowed("u").allowed

    def test_rejects_when_empty(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=3, refill_rate=0.1)
        for _ in range(3):
            lim.is_allowed("u")
        assert not lim.is_allowed("u").allowed

    def test_refills_over_time(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=2, refill_rate=2)
        lim.is_allowed("u"); lim.is_allowed("u")
        assert not lim.is_allowed("u").allowed
        time.sleep(0.6)   # 0.6s × 2 tokens/s = 1.2 tokens refilled
        assert lim.is_allowed("u").allowed

    def test_keys_are_independent(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=1, refill_rate=0.1)
        assert lim.is_allowed("a").allowed
        assert lim.is_allowed("b").allowed

    def test_remaining_is_non_negative(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=2, refill_rate=0.1)
        for _ in range(5):
            r = lim.is_allowed("u")
        assert r.remaining >= 0

    def test_retry_after_positive_on_rejection(self, backend):
        lim = TokenBucketRateLimiter(backend, capacity=1, refill_rate=0.5)
        lim.is_allowed("u")
        r = lim.is_allowed("u")
        assert not r.allowed
        assert r.retry_after > 0
