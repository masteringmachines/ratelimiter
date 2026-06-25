"""RFC-compliant rate limit response headers.

Every response — allowed or rejected — gets X-RateLimit-* headers.
Rejected responses additionally get Retry-After.

Header spec follows the IETF draft:
https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/

X-RateLimit-Limit:     maximum requests allowed in the window
X-RateLimit-Remaining: requests left before rejection
X-RateLimit-Reset:     unix timestamp when the window resets
Retry-After:           seconds to wait before retrying (429 only)
"""
import math
from typing import Dict

from .algorithms.base import RateLimitResult


def build_headers(result: RateLimitResult) -> Dict[str, str]:
    headers = {
        "X-RateLimit-Limit":     str(result.limit),
        "X-RateLimit-Remaining": str(result.remaining),
        "X-RateLimit-Reset":     str(math.ceil(result.reset_at)),
    }
    if not result.allowed:
        headers["Retry-After"] = str(result.retry_after)
    return headers
