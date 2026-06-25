# Rate Limiter — Design Document

## Problem

A rate limiter answers one question on every incoming request: **should this
be allowed through, or rejected?** It protects services from three failure
modes: accidental overload (a buggy client in a tight loop), deliberate abuse
(DoS), and cost overruns (an API billed per request).

The secondary requirement is that the decision must come with enough
information for the client to recover gracefully — specifically, how long to
wait before retrying. This is why `Retry-After` and `X-RateLimit-*` headers
are not optional extras; they're part of the contract.

---

## Algorithm Comparison

| Algorithm       | Memory / key    | Burst handling            | Accuracy         | Implementation |
|-----------------|-----------------|---------------------------|------------------|----------------|
| Fixed Window    | O(1)            | Boundary burst (2x limit) | Approximate      | Trivial        |
| Sliding Window  | O(requests)     | None — exact              | Exact            | Moderate       |
| Token Bucket    | O(1)            | Controlled burst          | Near-exact       | Moderate       |

### Fixed Window

Divides wall-clock time into buckets (e.g. every 60 seconds). Each bucket
gets *limit* requests. Fast and trivially implemented, but has one serious
flaw: a client can exhaust the limit at the very end of one window and the
very start of the next, effectively doubling throughput at the boundary. For
a limit of 100 req/min, a client can send 200 requests in a 2-second span
without triggering rejection. This is acceptable for internal tooling where
occasional spikes don't matter; it is not acceptable for billing or security.

### Sliding Window Log

Stores a timestamp for every request in the last *N* seconds. No boundary
burst — the window moves with time rather than resetting on a clock
boundary. Accurate, but memory cost is O(requests_per_window) per key. At
100 req/min per user with 1 M users, that's up to 100 M timestamps in
memory. This makes it impractical at scale despite its accuracy. Use it when
you have a small, bounded number of distinct clients and need exact enforcement.

### Token Bucket ← **chosen default**

A bucket holds up to *capacity* tokens. Tokens refill continuously at
*refill_rate* per second. Each request costs one token; if the bucket is
empty, the request is rejected. Memory is O(1) per key: just (tokens,
last_refill_time), regardless of traffic volume.

This is what AWS API Gateway, Stripe, and GitHub use in production. The
reasons:

1. **Constant memory** — 10 M users costs the same per-user memory as 100.
2. **Controlled bursts** — a client that hasn't sent anything in a while
   accumulates tokens and can burst up to *capacity*, which is the natural
   behavior most legitimate clients exhibit.
3. **Smooth throttling** — rather than a hard reset every N seconds, the
   token model produces a rate that averages to *refill_rate* over any
   sufficiently long interval.

The tradeoff vs sliding window is slightly reduced accuracy from
floating-point token math, which is irrelevant in practice.

---

## Backend Comparison

### In-Memory

A plain dict protected by a `threading.Lock`. Correct for a single OS
process with multiple threads. Fails silently in multi-process deployments.

**The failure mode:** gunicorn with 4 workers = 4 independent dicts. A client
making requests that round-robin across workers can hit the limit 4 times
over. No error is raised; the counting is simply wrong.

Use in-memory for: local development, single-process apps, tests.

### Redis

All state lives in one Redis instance visible to every worker. The critical
implementation detail is **atomicity**.

A naive two-command approach has a race condition:

```
# Worker 1                    # Worker 2
count = GET key   # → 9       count = GET key   # → 9
# both see 9, both decide "ok, under limit"
INCR key          # → 10      INCR key          # → 10 (should be 11)
```

Both workers allow the request. One gets through it shouldn't.

The fix is a **Lua script** executed atomically on the Redis server. Redis
is single-threaded: while a Lua script runs, no other command executes. The
get-check-increment is one indivisible operation, eliminating the race. This
is the standard production approach — no lock required, no round-trip
overhead beyond the single script execution.

```lua
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return current
```

Use Redis for: any deployment with more than one process or machine.

---

## Header Design

Every response includes `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and
`X-RateLimit-Reset`. Rejected responses add `Retry-After`. This follows the
IETF draft spec for rate limit headers and matches the behavior of GitHub,
Stripe, and most production APIs.

The `Reset` timestamp is a unix epoch value (not a delta) so clients can
display a human-readable countdown without any arithmetic ambiguity.

---

## Key Selection

The default key is the client IP address (`request.remote_addr`). This has
two known problems in production:

1. **Shared NAT** — users behind a corporate or university network share one
   IP. One heavy user can throttle everyone else on that network.
2. **IPv6 rotation** — a malicious client can rotate through the /64 prefix
   it controls to defeat IP-based limits.

The middleware accepts a `key_func` argument for this reason. Preferred keys
in production, in order: authenticated user ID, API key, IP address.

---

## What I Would Build Next

- **Sliding window counter** — a hybrid of fixed window and sliding window
  log that achieves near-exact accuracy with O(1) memory by keeping two
  adjacent fixed-window buckets and interpolating. Used by Cloudflare.
- **User-tier limits** — different limits for free vs paid vs enterprise
  keys, resolved from a config map before the limiter is called.
- **Distributed rate limiting** — for multi-region deployments where a single
  Redis instance is a bottleneck, use Redis Cluster or a gossip protocol
  (like how Envoy's global rate limiting works).
- **Prometheus metrics** — export `rate_limit_allowed_total` and
  `rate_limit_rejected_total` counters per endpoint so the rate limiter's
  behavior is observable in production.
