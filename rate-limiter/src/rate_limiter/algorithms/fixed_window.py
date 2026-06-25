"""Fixed Window rate limiter.

Divides time into fixed buckets of *window_seconds*. Each bucket gets
*limit* requests. Fast and memory-efficient but vulnerable to boundary
bursts: a client can exhaust one window at 11:59:55 and the next at
12:00:01, getting 2x *limit* requests in a 6-second span.

Use this when:
- Simplicity and low memory overhead matter most
- Occasional boundary bursts are acceptable (e.g. internal tooling)

Do NOT use when:
- Exact enforcement is critical (billing, security)
"""
import math
import time

from .base import RateLimiter, RateLimitResult


class FixedWindowRateLimiter(RateLimiter):
    def __init__(self, backend, limit: int, window_seconds: int):
        self.backend = backend
        self.limit = limit
        self.window = window_seconds

    def is_allowed(self, key: str) -> RateLimitResult:
        now = time.time()
        # Bucket key resets on clock boundaries, not per-user first-request
        bucket = math.floor(now / self.window)
        store_key = f"fw:{key}:{bucket}"
        reset_at = (bucket + 1) * self.window

        count = self.backend.increment(store_key, ttl=self.window)
        remaining = max(0, self.limit - count)
        allowed = count <= self.limit

        return RateLimitResult(
            allowed=allowed,
            limit=self.limit,
            remaining=remaining,
            reset_at=reset_at,
            retry_after=0 if allowed else math.ceil(reset_at - now),
        )
