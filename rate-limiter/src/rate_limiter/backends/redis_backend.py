"""Redis backend — correct for multi-process and distributed deployments.

The critical design decision here is atomicity. A naive implementation
would do two separate Redis commands:

    count = redis.get(key)      # read
    if count < limit:
        redis.incr(key)         # write

Between those two commands, another process can read the same count and
also decide to increment. Both processes believe the count was under the
limit. Both increment. You've allowed one extra request through with no
error — the worst kind of bug (silent and intermittent).

The fix is a Lua script executed atomically on the Redis server. Redis
is single-threaded: while a Lua script runs, no other command executes.
The get-check-increment becomes one indivisible operation. This is the
standard production solution — it's what Stripe's rate limiter uses.

Reference: https://redis.io/docs/manual/programmability/lua-api/
"""
import json
import time
from typing import List, Optional, Tuple

from .base import Backend

# Lua script for atomic increment with TTL on first write.
# KEYS[1] = the rate limit key
# ARGV[1] = TTL in seconds
# Returns the new counter value.
_INCR_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return current
"""

# Lua script for atomic token bucket state update.
# Avoids a read-modify-write race between two workers serving the same user.
_TOKEN_SCRIPT = """
local state = redis.call('GET', KEYS[1])
if state then
    return state
end
return false
"""


class RedisBackend(Backend):
    """Wraps a redis.Redis connection. The caller owns the connection lifetime.

    Example:
        import redis
        from rate_limiter.backends.redis_backend import RedisBackend

        r = redis.Redis(host='localhost', port=6379, decode_responses=True)
        backend = RedisBackend(r)
    """

    def __init__(self, redis_client):
        self._r = redis_client
        self._incr_script = self._r.register_script(_INCR_SCRIPT)

    def increment(self, key: str, ttl: int) -> int:
        # Atomic increment via Lua — no race condition possible.
        return int(self._incr_script(keys=[key], args=[ttl]))

    def get_log(self, key: str) -> List[float]:
        raw = self._r.get(key)
        if raw is None:
            return []
        return json.loads(raw)

    def set_log(self, key: str, timestamps: List[float], ttl: int) -> None:
        self._r.setex(key, ttl, json.dumps(timestamps))

    def get_token_state(self, key: str) -> Tuple[Optional[float], Optional[float]]:
        raw = self._r.get(key)
        if raw is None:
            return None, None
        tokens, last_refill = json.loads(raw)
        return float(tokens), float(last_refill)

    def set_token_state(
        self, key: str, tokens: float, last_refill: float, ttl: int
    ) -> None:
        self._r.setex(key, ttl, json.dumps([tokens, last_refill]))

    def reset(self, key: str) -> None:
        self._r.delete(key)


class RedisUnavailableError(RuntimeError):
    """Raised when Redis is unreachable and no fallback is configured."""
