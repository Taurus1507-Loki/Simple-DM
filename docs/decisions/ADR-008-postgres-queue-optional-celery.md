# ADR-008: Postgres-backed job queue by default, Celery/Redis optional
**Status:** accepted · 2026-12-06

**Context:** The blueprint introduces Redis + Celery in v0.4 while keeping Postgres as the source of truth. At launch volumes (< 1 event/s) an extra broker adds cost and failure modes.
**Decision:** The outbox table *is* the queue. `python -m app.workers.run` claims due rows with `FOR UPDATE SKIP LOCKED` and leases, then executes them. When `REDIS_URL` is set, the same process becomes a dispatcher that publishes job IDs to Celery (`acks_late`, prefetch 1). Postgres leases still guard execution, so losing Redis loses nothing.
**Alternatives:** Celery only (needs Redis from day one); RQ/Dramatiq; SQS.
**Consequences:** ~1s polling latency; one less service to run. The Celery path is implemented but **not yet run locally** (no Redis on the dev machine). It is exercised in `compose.yaml`.
**Revisit when:** queue age p95 exceeds targets under load tests, or we need many specialised queues.
