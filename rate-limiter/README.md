# Rate Limiter

A pluggable rate limiting library for Flask demonstrating three algorithms
and two backends with full tradeoff documentation.

```
GET /api/public  →  200 OK
X-RateLimit-Limit: 5
X-RateLimit-Remaining: 4
X-RateLimit-Reset: 1719235260

GET /api/public  (6th request)  →  429 Too Many Requests
Retry-After: 8
```

## Quickstart

```bash
pip install -e ".[dev]"
python demo/app.py          # web demo at http://localhost:5000
pytest -q                   # run all tests
python benchmarks/compare.py  # algorithm comparison table
```

## Algorithms

| Algorithm      | Memory/key | Burst         | When to use                        |
|----------------|------------|---------------|------------------------------------|
| Token Bucket   | O(1)       | Controlled    | Default — production use cases     |
| Fixed Window   | O(1)       | Boundary 2x   | Internal tools, simplicity matters |
| Sliding Window | O(requests)| None — exact  | Security-critical, small user base |

See [DESIGN.md](DESIGN.md) for full tradeoff analysis including the Redis
race condition and why Lua scripts are required for correctness.

## Usage

```python
from rate_limiter.algorithms import TokenBucketRateLimiter
from rate_limiter.backends import MemoryBackend   # or RedisBackend
from rate_limiter.middleware import rate_limit

limiter = TokenBucketRateLimiter(MemoryBackend(), capacity=10, refill_rate=1)

@app.route("/api/data")
@rate_limit(limiter)
def data():
    return {"ok": True}

# Custom key (rate limit by API key instead of IP)
@app.route("/api/premium")
@rate_limit(limiter, key_func=lambda: request.headers.get("X-API-Key"))
def premium():
    return {"ok": True}
```

## Switching to Redis

```python
import redis
from rate_limiter.backends import RedisBackend

r = redis.Redis(host="localhost", port=6379, decode_responses=True)
backend = RedisBackend(r)   # drop-in replacement for MemoryBackend
```

Start Redis locally: `docker compose up -d`

## Project layout

```
rate-limiter/
├── src/rate_limiter/
│   ├── algorithms/
│   │   ├── base.py            # RateLimiter ABC + RateLimitResult
│   │   ├── fixed_window.py
│   │   ├── sliding_window.py
│   │   └── token_bucket.py    # default
│   ├── backends/
│   │   ├── base.py            # Backend ABC
│   │   ├── memory.py          # threading.Lock dict
│   │   └── redis_backend.py   # atomic Lua script
│   ├── headers.py             # X-RateLimit-* + Retry-After
│   └── middleware.py          # @rate_limit decorator
├── demo/app.py                # runnable Flask demo
├── benchmarks/compare.py      # throughput + memory table
├── tests/                     # pytest suite
└── DESIGN.md                  # tradeoff analysis
```
