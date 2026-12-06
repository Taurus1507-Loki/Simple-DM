# Project status

**Current version:** 0.6.0-mock (6 Dec 2026). Versions 0.1–0.6 are implemented and tested **against mock Meta and mock payment adapters**. No version that needs external evidence (a real Instagram test, verified Razorpay, deployment) is marked complete.

## Version gates

| Version | Code | Gate status |
|---|---|---|
| 0.1 Foundation | ✅ | ✅ Passed: health endpoint, migrations, pure matcher with tests, fake Meta client |
| 0.2 Meta integration | ✅ live adapter written | ⛔ **Not passed**: needs a Meta app, a tester account, an HTTPS tunnel and a real comment-to-DM test |
| 0.3 Dashboard & storage | ✅ | ✅ Passed in mock mode: create/edit/pause rules, persistence, per-rule links (browser-verified) |
| 0.4 Reliability | ✅ | 🟡 Partial: outbox, leases, retries, backoff, dead-letter, idempotency and duplicate replay are tested. Not yet: Postgres concurrency test with several workers, load test (p95), DB-outage drill |
| 0.5 Multi-tenant | ✅ | 🟡 Partial: auth, workspaces, RBAC, IDOR and OAuth-state tests pass. Not yet: Google sign-in, admin MFA, real OAuth reconnect test |
| 0.6 Billing | ✅ | 🟡 Partial: plans, checkout, signed webhooks, dedupe, enforcement and downgrade work in mock. Not yet: Razorpay test-mode run, KYC, tax treatment |
| 0.9 Production prep | 🟡 Docker, Compose, CI, legal drafts, runbook | ⛔ Not started: hosting, domain/TLS, backups, Sentry, staging, App Review |
| 1.0 Launch | — | ⛔ |

## Completed features
- Auth: register, login, logout, email verification, password reset (revokes sessions), profile, change password, account deletion. Argon2id hashing, server-side sessions, CSRF.
- Workspaces with owner/member roles; platform admin; tenant-scoped queries everywhere.
- Instagram connection via OAuth (state bound to user, single-use, 10-minute TTL), encrypted long-lived tokens, webhook subscription, media sync, disconnect/remove, reconnect, health status, token refresh job.
- One Instagram account per workspace globally.
- Automations: per-post rules, keyword/any triggers, exact/whole-word/contains, Unicode/Telugu-aware matching, DM with link, public-reply variations, independent toggles, dedupe scope, pause/resume/edit/duplicate/delete, one active rule per post, live preview, comment tester.
- Pipeline: signed webhook → inbox + outbox (one transaction) → worker (SKIP LOCKED leases) → evaluate → recipient claim → atomic credit reservation → DM → public reply only after the DM is accepted. Retries with jittered exponential backoff + Retry-After, ambiguous sends marked `unknown` (never resent), dead-letter, per-account hourly ceiling, global kill switch, 7-day reply window.
- Dashboard (totals, chart, usage, health), activity log with keyset pagination + CSV export (Creator+), per-automation stats.
- Billing: DB-driven plans, monthly/yearly checkout, signed webhook state machine, dedupe, payment history, invoices, cancellation at period end, past_due grace, downgrade pauses excess rules, quota notifications in the UI.
- Admin: overview (MRR, expenses, margin, queue age), customers + suspend, Instagram accounts, plan editor, dead jobs + retry, failed deliveries, support tickets, expenses, audit log, kill switches.
- Meta deauthorize + data-deletion callbacks with a status page; retention purge job.
- Marketing site, pricing, features, help centre, privacy/terms drafts, data deletion page. Mobile-responsive.

## Pending features
- Google sign-in (needs a Google OAuth client). Admin MFA. Team member invitations (data model ready).
- 80%/100% usage **emails** (UI warnings exist; email sending is not wired).
- Sentry SDK initialisation (DSN setting exists, SDK not installed).
- Playwright E2E suite (the flows were verified manually in the browser this session).
- Load testing (k6/Locust) with measured results.
- Reconciliation for `unknown` deliveries (Meta offers no lookup; they stay manual).

## Known bugs / limitations
- SQLite dev mode runs a single worker; `FOR UPDATE SKIP LOCKED` is only active on Postgres.
- Upgrading resets the usage period (a new billing period starts at activation), which is by design but worth showing in the UI copy.
- In-memory rate limiter is per process unless `REDIS_URL` is set.
- The Celery transport and Redis limiter are written but **not run locally** (no Redis on this machine).

## Current blockers (need you)
1. Meta developer app (Instagram API with Instagram Login), an Instagram Professional test account, and an HTTPS tunnel/domain for webhooks.
2. Razorpay account + test keys; later KYC for live mode.
3. Hosting choice/budget approval (see docs/deployment.md) and a domain.
4. Git is not installed on this machine, so the repo could not be initialised or tagged.

## Test results (actual, 6 Dec 2026)
- Backend: `pytest`: **74 passed** (matching 34, pipeline 18, security 16, billing 6). `ruff`: clean. Alembic: upgrade on SQLite OK, `alembic check` no drift, Postgres SQL renders (not executed against a live Postgres).
- Frontend: `eslint` clean, `tsc` clean, `next build` OK (27 routes).
- Manual browser run (mock mode): register → verify → connect demo account → create automation → tester → simulate comment (DM + reply sent) → repeat commenter skipped as duplicate → dashboard → mock upgrade to Creator → admin overview. No console errors.
- **No live Instagram or Razorpay test has been performed.**

## External approvals required
Meta App Review (`instagram_business_basic`, `instagram_business_manage_comments`, `instagram_business_manage_messages`), Advanced Access for `comments` webhooks, Meta business verification, Razorpay KYC + subscriptions enablement, legal review of privacy/terms, GST/tax advice.

## Next implementation task
V0.2 gate: create the Meta app, set `META_MODE=live`, expose the API over HTTPS, connect your own Professional account, and run the real comment → private reply → public reply test. Then add Playwright E2E and a Postgres-backed multi-worker concurrency test (V0.4 gate).
