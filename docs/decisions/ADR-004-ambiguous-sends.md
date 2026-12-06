# ADR-004: Conservative handling of ambiguous sends
**Status:** accepted · 2026-12-06

**Context:** A timeout after a POST to Meta means the DM may or may not have been sent. Meta offers no lookup to reconcile.
**Decision:** Mark the delivery `unknown`. Never retry it automatically. Keep its credit reserved. Skip the public "check your DM" reply. Retry only explicit transient failures (connect errors, 429, 5xx) with jittered exponential backoff and `Retry-After`. A delivery found in `sending` after a crash becomes `unknown`.
**Alternatives:** Retry on timeout (risk of duplicate DMs and Meta errors).
**Consequences:** A small fraction of DMs may be missed rather than duplicated. They are visible in Activity and Admin.
**Revisit when:** Meta exposes idempotency keys or a message lookup.
