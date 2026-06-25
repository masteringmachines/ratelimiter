"""In-memory backend — single process only.

Uses a plain dict protected by a threading.Lock. Correct for a single
process with multiple threads. Breaks silently in multi-process deployments
(e.g. gunicorn with 4 workers) because each worker has its own dict.

That failure mode is the entire reason the Redis backend exists. If you
run two workers and set limit=10, each worker independently counts to 10,
so a client that round-robins between workers can make 20 requests. No
error is raised — the counting is just wrong.

Use this for:
- Local development
- Single-process deployments
- Tests (no Redis required)
"""
import threading
import time
from typing import Dict, List, Optional, Tuple

from .base import Backend


class MemoryBackend(Backend):

    def __init__(self):
        self._store: Dict[str, object] = {}
        self._expiry: Dict[str, float] = {}
        self._lock = threading.Lock()

    def _is_expired(self, key: str) -> bool:
        exp = self._expiry.get(key)
        return exp is not None and time.time() > exp

    def _set_ttl(self, key: str, ttl: int) -> None:
        self._expiry[key] = time.time() + ttl

    def increment(self, key: str, ttl: int) -> int:
        with self._lock:
            if self._is_expired(key):
                self._store.pop(key, None)
            if key not in self._store:
                self._store[key] = 0
                self._set_ttl(key, ttl)
            self._store[key] += 1
            return self._store[key]

    def get_log(self, key: str) -> List[float]:
        with self._lock:
            if self._is_expired(key):
                self._store.pop(key, None)
            return list(self._store.get(key, []))

    def set_log(self, key: str, timestamps: List[float], ttl: int) -> None:
        with self._lock:
            self._store[key] = list(timestamps)
            self._set_ttl(key, ttl)

    def get_token_state(self, key: str) -> Tuple[Optional[float], Optional[float]]:
        with self._lock:
            if self._is_expired(key):
                self._store.pop(key, None)
            val = self._store.get(key)
            if val is None:
                return None, None
            return val  # (tokens, last_refill)

    def set_token_state(
        self, key: str, tokens: float, last_refill: float, ttl: int
    ) -> None:
        with self._lock:
            self._store[key] = (tokens, last_refill)
            self._set_ttl(key, ttl)

    def reset(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)
            self._expiry.pop(key, None)
