# ADR-003: Durable inbox + transactional outbox, at-least-once processing
**Status:** accepted · 2026-12-06

**Context:** Meta webhooks can be retried, reordered or duplicated. Workers can crash. Losing a comment or double-sending a DM are both bad.
**Decision:** The webhook handler verifies the signature, then stores the raw body, normalized `comment_events` and `outbox_jobs` in one transaction, and returns 200 only after commit. Workers lease jobs (SKIP LOCKED + `locked_until`). Idempotency comes from unique constraints (comment, delivery per action, recipient claim).
**Alternatives:** Enqueue straight to Redis from the handler (event lost if the enqueue succeeds but the DB fails, or vice versa). Exactly-once via distributed transactions (impractical).
**Consequences:** Duplicate *attempts* are expected and harmless. Extra writes per event.
**Revisit when:** sustained > ~500 events/s (consider partitioning or a log-based broker).
