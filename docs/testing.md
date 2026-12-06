# Testing

## Automated (backend: `pytest`, 74 tests, all passing on 2026-12-06)
| File | Covers |
|---|---|
| `test_matching.py` (34) | Normalization (NFKC, casefold, ß), tokenization (emoji, punctuation, **Telugu combining marks**), whole-word vs substring (`LINK` ≠ `BLINK`), exact, contains, multi-word, disabled/unknown media/self-comment/empty/no keywords, DM rendering |
| `test_pipeline.py` (18) | Signed webhook → DM → public reply ordering; unmatched; other post; self-comment; **5× redelivery = 1 DM**; one DM per commenter per post; **1,000-delivery replay → exactly 25 DMs**; paused rule; 429 → retry_wait → success; permanent failure (credit released, no "check DM"); ambiguous timeout → unknown (credit held, no resend); 401 → reauth_required; crash mid-send → unknown; quota exhausted; **concurrent reservations (5 threads) never overspend**; kill switch; 7-day window; DM-only and reply-only modes |
| `test_security.py` (16) | Signature unit tests; verification handshake; forged webhooks rejected; CSRF; generic login errors; unverified users blocked; reset revokes sessions + single-use; **cross-tenant IDOR matrix**; IG account cannot join two workspaces; OAuth state single-use + user-bound; tokens encrypted and absent from responses/logs; log redaction; account deletion; Meta data-deletion callback |
| `test_billing.py` (6) | DB-driven plans; month-end period math; plan limits (rules, accounts); one active rule per post; checkout activates **only** after a verified webhook, failure keeps free; Razorpay signature + dedupe + cancellation; admin price change pauses excess rules; admin suspension |

Tests use SQLite and the mock Meta/payment adapters. CI also applies migrations on real PostgreSQL 17.

## Frontend
`npm run lint`, `npx tsc --noEmit`, `npm run build`: all clean. **Playwright E2E is not written yet.** The flows below were verified manually in the browser (mock mode): register → verify email → connect demo account → wizard (post picker, keyword tester) → save & activate → simulator (DM + reply sent; repeat commenter skipped) → dashboard → mock upgrade → admin overview; mobile layout.

## Not yet done (required by gates)
- **Live Instagram test** (V0.2) on a tester account.
- **Postgres multi-worker concurrency** test (SKIP LOCKED path is not active on SQLite).
- **Load test** (k6/Locust): 10 and 50 events/s bursts; record webhook p95 ack, comment→API-acceptance p95, queue age. *No load numbers exist yet. The capacity table in architecture.md is an estimate.*
- Failure drills on Postgres: DB outage during ingest (expect 503 + Meta retry), worker kill mid-send, Redis loss with Celery.
- Razorpay test-mode run: subscription charged, failed renewal, refund, out-of-order events.
- Playwright E2E for the main flows + cross-tenant UI checks.
- Restore drill.
