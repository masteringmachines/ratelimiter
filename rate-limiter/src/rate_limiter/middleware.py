"""Flask middleware: @rate_limit decorator.

Usage:
    from rate_limiter.middleware import rate_limit
    from rate_limiter.algorithms import TokenBucketRateLimiter
    from rate_limiter.backends import MemoryBackend

    limiter = TokenBucketRateLimiter(MemoryBackend(), capacity=10, refill_rate=1)

    @app.route("/api/data")
    @rate_limit(limiter, key_func=lambda: request.remote_addr)
    def data():
        return {"ok": True}

The key_func determines what identifies a "client". Common choices:
- request.remote_addr       (IP-based, default)
- request.headers["X-API-Key"]  (API key-based)
- current_user.id           (user-based, after auth)

Keying by IP is the simplest default but has two known problems:
1. Users behind a shared NAT (corporate network, university) all share
   one bucket — one heavy user can throttle everyone else.
2. IP spoofing / IPv6 rotation can defeat the limit.
For production, key by authenticated user ID whenever possible.
"""
import functools
from typing import Callable, Optional

from flask import jsonify, request

from .algorithms.base import RateLimiter
from .headers import build_headers


def rate_limit(
    limiter: RateLimiter,
    key_func: Optional[Callable[[], str]] = None,
):
    """Decorator that applies *limiter* to a Flask route.

    Args:
        limiter:  Any RateLimiter implementation.
        key_func: Callable that returns the bucket key for the current
                  request. Defaults to the client IP address.
    """
    def decorator(f):
        @functools.wraps(f)
        def wrapper(*args, **kwargs):
            key = key_func() if key_func else (request.remote_addr or "unknown")
            result = limiter.is_allowed(key)
            headers = build_headers(result)

            if not result.allowed:
                resp = jsonify({
                    "error": "Rate limit exceeded.",
                    "retry_after": result.retry_after,
                })
                resp.status_code = 429
                resp.headers.update(headers)
                return resp

            response = f(*args, **kwargs)
            # Attach headers to the actual response
            if hasattr(response, "headers"):
                response.headers.update(headers)
            return response

        return wrapper
    return decorator
