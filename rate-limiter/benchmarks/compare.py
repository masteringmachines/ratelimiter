"""Benchmark all three algorithms and print a comparison table.

Measures throughput (requests/sec) and memory growth using only stdlib.
No profiling framework needed — tracemalloc + time.perf_counter are enough
to show meaningful differences between algorithms.

Run:
    python benchmarks/compare.py
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import time
import tracemalloc
from typing import Callable

from rate_limiter.algorithms import (
    FixedWindowRateLimiter,
    SlidingWindowLogRateLimiter,
    TokenBucketRateLimiter,
)
from rate_limiter.backends import MemoryBackend

N_REQUESTS   = 5_000
N_KEYS       = 100          # distinct simulated users
LIMIT        = 50
WINDOW       = 60


def bench(name: str, make_limiter: Callable):
    backend = MemoryBackend()
    limiter = make_limiter(backend)

    tracemalloc.start()
    t0 = time.perf_counter()

    allowed = rejected = 0
    for i in range(N_REQUESTS):
        key = f"user:{i % N_KEYS}"
        result = limiter.is_allowed(key)
        if result.allowed:
            allowed += 1
        else:
            rejected += 1

    elapsed = time.perf_counter() - t0
    _, peak_kb = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rps = N_REQUESTS / elapsed
    return {
        "algorithm":  name,
        "rps":        int(rps),
        "peak_kb":    peak_kb // 1024,
        "allowed":    allowed,
        "rejected":   rejected,
    }


def main():
    results = [
        bench("Fixed Window",   lambda b: FixedWindowRateLimiter(b, LIMIT, WINDOW)),
        bench("Sliding Window", lambda b: SlidingWindowLogRateLimiter(b, LIMIT, WINDOW)),
        bench("Token Bucket",   lambda b: TokenBucketRateLimiter(b, LIMIT, refill_rate=LIMIT/WINDOW)),
    ]

    col = [16, 12, 12, 10, 10]
    header = ["Algorithm", "Req/sec", "Peak KB", "Allowed", "Rejected"]

    print(f"\n{'Benchmark':=<65}")
    print(f"  {N_REQUESTS} requests · {N_KEYS} distinct keys · limit {LIMIT}/{WINDOW}s\n")

    fmt = "".join(f"{{:<{c}}}" for c in col)
    print(fmt.format(*header))
    print("-" * sum(col))
    for r in results:
        print(fmt.format(
            r["algorithm"], r["rps"], r["peak_kb"], r["allowed"], r["rejected"]
        ))
    print()
    print("Notes:")
    print("  Sliding window peak KB grows with N_KEYS × requests_per_window")
    print("  Token bucket and fixed window are O(1) memory per key")


if __name__ == "__main__":
    main()
