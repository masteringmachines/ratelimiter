**Rate Limiter**

A Python library that controls how many requests a client can make to a Flask API in a given time window. Built to demonstrate real systems design thinking — three different algorithms, two storage backends, and a full write-up explaining why each decision was made.

When a client hits the limit they get a 429 response with a Retry-After header telling them exactly how long to wait. Every response, allowed or rejected, includes X-RateLimit headers so clients can track their own usage.

Three algorithms are implemented and benchmarked against each other. Token Bucket is the default — it's what AWS, Stripe, and GitHub use in production because it allows short bursts while keeping memory cost constant per user regardless of traffic volume. Fixed Window is the simplest approach but has a known boundary burst flaw where a client can briefly get double the limit at window boundaries. Sliding Window is the most accurate but stores a timestamp for every request in memory, which makes it impractical at scale.

Two storage backends ship with it. The in-memory backend works out of the box with no dependencies and is correct for a single process. The Redis backend is for multi-worker or distributed deployments and uses a Lua script to make the counter increment atomic — without that, two workers can both read the same count, both decide the request is under the limit, and both let it through, which is a silent bug that's extremely hard to track down in production.

The project includes a runnable Flask demo, a benchmark script that prints a real throughput and memory comparison table across all three algorithms, a full pytest suite, and a DESIGN.md that explains every major decision and what was given up to make it.
