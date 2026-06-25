"""Sliding Window Log rate limiter.

Stores a timestamp for every request made by a key within the last
*window_seconds*. Exact — no boundary burst problem. The cost is
O(requests_per_window) memory per key. For 1 M users at 100 req/min
that's ~100 M timestamps in memory, which is why this algorithm is
rarely used at scale despite its accuracy.

Use this when:
- Exact enforcement is non-negotiable (security-critical endpoints)
- The number of distinct keys is small and bounded

Do NOT use when:
- Memory is constrained
- You have millions of distinct users/IPs
"""
import math
import time
from typing import List

from .base import RateLimiter, RateLimitResult


class SlidingWindowLogRateLimiter(RateLimiter):
    def __init__(self, backend, limit: int, window_seconds: int):
        self.backend = backend
        self.limit = limit
        self.window = window_seconds

    def is_allowed(self, key: str) -> RateLimitResult:
        now = time.time()
        cutoff = now - self.window
        store_key = f"swl:{key}"

        # Remove expired timestamps, add current, count remaining
        timestamps: List[float] = self.backend.get_log(store_key)
        timestamps = [t for t in timestamps if t > cutoff]
        timestamps.append(now)
        self.backend.set_log(store_key, timestamps, ttl=self.window)

        count = len(timestamps)
        allowed = count <= self.limit
        remaining = max(0, self.limit - count)

        # Reset is when the oldest request in the window ages out
        oldest = timestamps[0] if timestamps else now
        reset_at = oldest + self.window

        return RateLimitResult(
            allowed=allowed,
            limit=self.limit,
            remaining=remaining,
            reset_at=reset_at,
            retry_after=0 if allowed else math.ceil(reset_at - now),
        )
