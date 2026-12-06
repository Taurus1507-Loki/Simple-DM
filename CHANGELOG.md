# Changelog

## 0.6.0-mock — 2026-12-06
First implementation session: versions 0.1–0.6 built and tested against mock adapters.

### Added
- FastAPI backend: config with production safety checks, JSON logging with redaction, Argon2id auth, server-side sessions, CSRF, rate limiting, Fernet token encryption.
- 25-table PostgreSQL-compatible schema with Alembic migration `0001`.
- Pure Unicode-aware matching engine (exact / whole-word / contains / any).
- Meta adapter (live + mock): OAuth, long-lived tokens + refresh, media, webhook subscribe, private reply, comment reply, error classification.
- Webhook ingestion (signature-verified, transactional inbox + outbox), worker with SKIP LOCKED leases, retries, dead-letter, kill switch, per-account ceiling.
- Billing: plan catalogue, Razorpay subscription adapter (live + mock), signed webhook state machine, credits with atomic reservation, downgrade enforcement.
- Admin API and UI; support tickets; expenses; audit log.
- Meta deauthorize / data-deletion callbacks; retention purge.
- Next.js 16 frontend: marketing, pricing, help, legal, auth, onboarding, dashboard, accounts, automation wizard with live preview + tester, activity, billing (+ mock checkout), settings, admin.
- Docker images, Compose stack (Postgres, Redis, Celery), GitHub Actions CI.
- Documentation set and ADRs 001–008.
