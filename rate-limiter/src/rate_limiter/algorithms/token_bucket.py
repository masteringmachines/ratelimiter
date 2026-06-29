"""Token Bucket rate limiter — the production default.

A bucket holds up to *capacity* tokens. Tokens refill at *refill_rate*
per second continuously. Each request costs one token. If the bucket is
empty the request is rejected.

Tradeoffs vs the other algorithms:
- vs fixed window:    no boundary burst; allows controlled short bursts
                      up to *capacity* instead of hard resets
- vs sliding window:  O(1) memory per key regardless of traffic volume;
                      slightly less exact (floating-point token math)
                      but accurate enough for every production use case

This is what AWS API Gateway, Stripe, and GitHub use. The constant-memory
property is the key reason: 10 M users = 10 M (tokens, last_refill) pairs,
no matter how much traffic each sends.
"""
import math
import time

from .base import RateLimiter, RateLimitResult


class TokenBucketRateLimiter(RateLimiter):
    def __init__(
        self,
        backend,
        capacity: int,
        refill_rate: float,   # tokens per second
    ):
        self.backend = backend
        self.capacity = capacity
        self.refill_rate = refill_rate
        # window_seconds for header purposes: time to refill from empty
        self._full_refill_time = capacity / refill_rate

    def is_allowed(self, key: str) -> RateLimitResult:
        now = time.time()
        store_key = f"tb:{key}"

        tokens, last_refill = self.backend.get_token_state(store_key)

        if tokens is None:
            # First request for this key — start with a full bucket
            tokens = float(self.capacity)
            last_refill = now

        # Refill tokens based on elapsed time
        elapsed = now - last_refill
        tokens = min(self.capacity, tokens + elapsed * self.refill_rate)
        last_refill = now

        allowed = tokens >= 1.0
        if allowed:
            tokens -= 1.0

        self.backend.set_token_state(
            store_key, tokens, last_refill,
            ttl=int(math.ceil(self._full_refill_time)) + 1,
        )

      # FIX: clamp to 0 — float drift can produce values like -1e-10
remaining = max(0, int(math.floor(tokens)))
        # Time until bucket has at least 1 token again
        if allowed or tokens >= 1.0:
            retry_after = 0
            reset_at = now + (self.capacity - tokens) / self.refill_rate
        else:
            tokens_needed = 1.0 - tokens
            retry_after = math.ceil(tokens_needed / self.refill_rate)
            reset_at = now + retry_after

        return RateLimitResult(
            allowed=allowed,
            limit=self.capacity,
            remaining=remaining,
            reset_at=reset_at,
            retry_after=retry_after,
        )
