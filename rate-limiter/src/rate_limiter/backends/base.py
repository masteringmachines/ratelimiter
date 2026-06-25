"""Abstract backend interface.

Backends handle persistence and atomicity. Algorithms never touch storage
directly — this separation means you can swap in-memory for Redis (or
Memcached, DynamoDB, etc.) without changing a single line of algorithm code.

Thread/process safety is the backend's responsibility, not the algorithm's.
"""
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple


class Backend(ABC):

    @abstractmethod
    def increment(self, key: str, ttl: int) -> int:
        """Atomically increment *key* by 1, set TTL on first write.
        Returns the new value."""

    @abstractmethod
    def get_log(self, key: str) -> List[float]:
        """Return the stored timestamp log for *key*, or [] if absent."""

    @abstractmethod
    def set_log(self, key: str, timestamps: List[float], ttl: int) -> None:
        """Overwrite the timestamp log for *key*."""

    @abstractmethod
    def get_token_state(self, key: str) -> Tuple[Optional[float], Optional[float]]:
        """Return (tokens, last_refill_timestamp) or (None, None) if absent."""

    @abstractmethod
    def set_token_state(
        self, key: str, tokens: float, last_refill: float, ttl: int
    ) -> None:
        """Persist token bucket state for *key*."""

    @abstractmethod
    def reset(self, key: str) -> None:
        """Delete all state for *key*. Used in tests and admin tooling."""
