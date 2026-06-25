"""Demo Flask API — two routes with different rate limits.

Run:
    pip install -e ".[dev]"
    python demo/app.py

Routes:
    GET /api/public   — 5 requests / 10 seconds (token bucket)
    GET /api/search   — 3 requests / 10 seconds (fixed window, tighter)
    GET /healthz      — unlimited

Try hitting /api/public rapidly to see 429 responses with headers:
    for i in $(seq 1 8); do curl -i http://localhost:5000/api/public; done
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from flask import Flask, jsonify, request

from rate_limiter.algorithms import FixedWindowRateLimiter, TokenBucketRateLimiter
from rate_limiter.backends import MemoryBackend
from rate_limiter.middleware import rate_limit

app = Flask(__name__)

# Shared backend — swap MemoryBackend() for RedisBackend(redis_client)
# to make rate limits consistent across multiple Flask workers.
backend = MemoryBackend()

# Token bucket: 5 capacity, refills 1 token every 2 seconds
public_limiter = TokenBucketRateLimiter(backend, capacity=5, refill_rate=0.5)

# Fixed window: 3 requests per 10-second window
search_limiter = FixedWindowRateLimiter(backend, limit=3, window_seconds=10)


@app.route("/healthz")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/public")
@rate_limit(public_limiter)
def public():
    return jsonify({
        "message": "Public data — 5 req/10s (token bucket)",
        "ip": request.remote_addr,
    })


@app.route("/api/search")
@rate_limit(search_limiter)
def search():
    q = request.args.get("q", "")
    return jsonify({
        "message": f"Search results for '{q}' — 3 req/10s (fixed window)",
        "results": [],
    })


if __name__ == "__main__":
    print("Rate limiter demo running at http://localhost:5000")
    print("Try: curl -i http://localhost:5000/api/public")
    app.run(debug=True, port=5000)
