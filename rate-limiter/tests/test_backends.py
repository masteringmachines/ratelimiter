"""Backend tests — memory backend only (no Redis required in CI)."""
import time
import threading

from rate_limiter.backends import MemoryBackend


class TestMemoryBackend:
    def test_increment_returns_sequential(self):
        b = MemoryBackend()
        assert b.increment("k", ttl=60) == 1
        assert b.increment("k", ttl=60) == 2
        assert b.increment("k", ttl=60) == 3

    def test_increment_ttl_expires(self):
        b = MemoryBackend()
        b.increment("k", ttl=1)
        time.sleep(1.05)
        assert b.increment("k", ttl=60) == 1   # resets after expiry

    def test_log_roundtrip(self):
        b = MemoryBackend()
        ts = [1.0, 2.0, 3.0]
        b.set_log("k", ts, ttl=60)
        assert b.get_log("k") == ts

    def test_log_missing_returns_empty(self):
        b = MemoryBackend()
        assert b.get_log("nonexistent") == []

    def test_token_state_roundtrip(self):
        b = MemoryBackend()
        b.set_token_state("k", tokens=4.5, last_refill=1000.0, ttl=60)
        tokens, refill = b.get_token_state("k")
        assert abs(tokens - 4.5) < 1e-9
        assert abs(refill - 1000.0) < 1e-9

    def test_token_state_missing_returns_none(self):
        b = MemoryBackend()
        assert b.get_token_state("missing") == (None, None)

    def test_reset_clears_key(self):
        b = MemoryBackend()
        b.increment("k", ttl=60)
        b.reset("k")
        assert b.increment("k", ttl=60) == 1

    def test_thread_safety_increment(self):
        """Concurrent increments must not lose updates."""
        b = MemoryBackend()
        results = []

        def task():
            for _ in range(100):
                results.append(b.increment("shared", ttl=60))

        threads = [threading.Thread(target=task) for _ in range(10)]
        for t in threads: t.start()
        for t in threads: t.join()

        # 10 threads × 100 increments = 1000 total; final value must be 1000
        assert b.increment("shared", ttl=60) == 1001
