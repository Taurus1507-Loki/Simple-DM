# Deployment

Nothing is deployed yet. Deployment needs your approval because it creates paid resources.

## Target topology (initial)

```mermaid
flowchart TB
  U[Users] -->|HTTPS| WEB[Next.js web service]
  META[Meta webhooks] -->|HTTPS| API
  RZP[Razorpay webhooks] -->|HTTPS| API
  WEB -->|/api rewrite, private network| API[FastAPI API x2]
  API --> PG[(Managed PostgreSQL<br/>daily backups + PITR)]
  WK[Worker / dispatcher] --> PG
  WK -->|Graph API| META
  REL[Release job: alembic upgrade head] --> PG
  API -. optional .-> RD[(Managed Redis)]
  WK -. optional .-> RD
```

## Suggested providers (estimates; confirm current prices before buying)
| Component | Option | Planning allowance |
|---|---|---|
| API + worker | Render (always-on web service + background worker) or Fly.io | ~₹1,400/mo |
| Postgres | Neon (has a free tier; paid for PITR) or Render Postgres | ₹0–900/mo |
| Redis | Not needed initially (Postgres queue); Upstash/Render Key Value later | ₹0 |
| Web | Same host as API, or Vercel hobby (check commercial-use terms) | ₹0–700/mo |
| Email | Resend / Amazon SES | ~₹0–200/mo |
| Errors | Sentry free tier | ₹0 |

## Environment and secrets
Separate **dev / staging / prod** Meta apps, databases and secrets. Required production variables: `ENVIRONMENT=production`, `DATABASE_URL` (Postgres, `sslmode=require`), `SECRET_KEY`, `TOKEN_ENCRYPTION_KEYS`, `COOKIE_SECURE=true`, `PUBLIC_APP_URL`, `PUBLIC_API_URL`, `CORS_ORIGINS`, `META_*`, `PAYMENTS_MODE=razorpay` + `RAZORPAY_*`, `EMAIL_MODE=smtp` + SMTP vars, `SENTRY_DSN`. The app refuses to start in production with dev defaults (`validate_production`).

## Release procedure
1. CI green (lint, tests, Postgres migration check, dependency scan, image build).
2. Deploy to staging; run the release job `alembic upgrade head` **once** (not per replica).
3. Smoke test: `/ready`, login, connect a tester account, simulate in staging, one real comment.
4. Manual approval → production: migration job, then roll API, worker and web.
5. Rollback = redeploy the previous image. Migrations must be backward compatible (expand → migrate → contract). Never run a destructive downgrade in production.

## Processes
- `api`: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers`
- `worker`: `python -m app.workers.run` (without Redis it executes jobs; with `REDIS_URL` it dispatches to Celery)
- `celery` (optional): `celery -A app.workers.celery_app worker --concurrency=4`
- `web`: `next start` with `BACKEND_URL` pointing at the API's private URL

## Backups and DR
Managed daily backups + PITR. Monthly restore drill into a fresh database, verified with `alembic current` and row counts. Targets (to validate): RPO ≤ 24h (≤ 5 min with PITR), RTO ≤ 4h. Webhook events lost during an outage are re-delivered by Meta for up to ~36h if we return non-200.

## HTTPS / domain
Custom domain with managed TLS on the host. HSTS is sent by the API in production. The Meta OAuth redirect and webhook URLs must use the production domain.
