# ADR-002: Modular monolith before microservices
**Status:** accepted · 2026-12-06

**Context:** Solo developer; low initial traffic; strong need for transactional consistency between events, quotas and deliveries.
**Decision:** One FastAPI codebase with clear modules (`api`, `services`, `integrations`, `workers`), deployed as separate API and worker processes.
**Alternatives:** Microservices (ingest, sender, billing) with Kafka.
**Consequences:** One deploy pipeline, shared DB transactions, easy local dev. Boundaries enforced by convention and code review.
**Revisit when:** a module needs independent scaling or release cadence that processes alone can't provide, backed by measurements.
