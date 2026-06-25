"""Abstract base class for all rate limiting algorithms.

Every algorithm answers one question: "should this request be allowed?"
It returns a Result that includes remaining capacity and reset time so
the middleware can set RFC-compliant response headers without knowing
which algorithm produced the answer.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int           # max requests per window
    remaining: int       # requests left before rejection
    reset_at: float      # unix timestamp when the window resets
    retry_after: int     # seconds to wait on rejection (0 if allowed)


class RateLimiter(ABC):
    """All algorithms implement this interface.
    The middleware and decorator never call anything else."""

    @abstractmethod
    def is_allowed(self, key: str) -> RateLimitResult:
        """Check and record a request for *key* (e.g. IP address or user id).

        Must be safe to call from multiple threads if the backend is
        thread-safe. Atomicity guarantees are the backend's responsibility.
        """
