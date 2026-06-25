"""Middleware + headers tests using Flask test client."""
import pytest

from flask import Flask, jsonify

from rate_limiter.algorithms import TokenBucketRateLimiter, FixedWindowRateLimiter
from rate_limiter.backends import MemoryBackend
from rate_limiter.middleware import rate_limit


@pytest.fixture
def tight_app():
    """Flask app with a limit of 2 requests per key."""
    app = Flask(__name__)
    backend = MemoryBackend()
    limiter = FixedWindowRateLimiter(backend, limit=2, window_seconds=60)

    @app.route("/test")
    @rate_limit(limiter)
    def view():
        return jsonify({"ok": True})

    app.config["TESTING"] = True
    return app


def test_allowed_returns_200(tight_app):
    with tight_app.test_client() as c:
        r = c.get("/test")
        assert r.status_code == 200


def test_headers_on_allowed_response(tight_app):
    with tight_app.test_client() as c:
        r = c.get("/test")
        assert "X-RateLimit-Limit"     in r.headers
        assert "X-RateLimit-Remaining" in r.headers
        assert "X-RateLimit-Reset"     in r.headers
        assert "Retry-After"           not in r.headers


def test_rejected_returns_429(tight_app):
    with tight_app.test_client() as c:
        c.get("/test"); c.get("/test")
        r = c.get("/test")
        assert r.status_code == 429


def test_retry_after_header_on_429(tight_app):
    with tight_app.test_client() as c:
        c.get("/test"); c.get("/test")
        r = c.get("/test")
        assert "Retry-After" in r.headers
        assert int(r.headers["Retry-After"]) > 0


def test_remaining_decrements(tight_app):
    with tight_app.test_client() as c:
        r1 = c.get("/test")
        r2 = c.get("/test")
        assert int(r1.headers["X-RateLimit-Remaining"]) == 1
        assert int(r2.headers["X-RateLimit-Remaining"]) == 0


def test_custom_key_func():
    app = Flask(__name__)
    backend = MemoryBackend()
    limiter = FixedWindowRateLimiter(backend, limit=1, window_seconds=60)

    @app.route("/keyed")
    @rate_limit(limiter, key_func=lambda: "fixed-key")
    def view():
        return jsonify({"ok": True})

    app.config["TESTING"] = True
    with app.test_client() as c:
        assert c.get("/keyed").status_code == 200
        assert c.get("/keyed").status_code == 429


def test_429_body_has_retry_after_field(tight_app):
    with tight_app.test_client() as c:
        c.get("/test"); c.get("/test")
        r = c.get("/test")
        data = r.get_json()
        assert "retry_after" in data
        assert data["retry_after"] > 0
