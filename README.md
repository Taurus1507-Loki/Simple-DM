# CommentLink — Instagram comment-to-DM automation

Creators connect a professional Instagram account, pick a post or Reel, choose trigger keywords (or "any comment"), and CommentLink sends their product/affiliate link as a **private reply**, plus an optional public reply. It uses official Meta APIs only.

> **Status:** v0.6 feature-complete in **mock mode** (no real Instagram or payments). It is **not** production-ready or publicly available: Meta App Review, a real-account test, Razorpay KYC and deployment are still pending. See [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Stack

| Layer | Choice |
|---|---|
| Web | Next.js 16 (App Router, Cache Components), TypeScript, Tailwind 4, React Hook Form + Zod |
| API | Python 3.13/3.14, FastAPI, Pydantic v2, SQLAlchemy 2.1, Alembic |
| Data | PostgreSQL (prod) / SQLite (local dev + tests) |
| Jobs | Transactional outbox in Postgres + worker process; optional Redis + Celery transport |
| Integrations | Instagram API with Instagram Login (Graph API v27.0), Razorpay Subscriptions |
| Ops | Docker, Docker Compose, GitHub Actions, structured JSON logs, `/health` + `/ready` |

## Repository layout

```
backend/            FastAPI modular monolith + workers
  app/api/          HTTP routes (auth, accounts, rules, dashboard, billing, admin, webhooks, dev)
  app/core/         config, db, security, logging, rate limiting
  app/models/       SQLAlchemy models (multi-tenant: every customer row has workspace_id)
  app/services/     business logic (matching engine, processor, billing, ingest...)
  app/integrations/ Meta + payment adapters (live + clearly-labelled mocks)
  app/workers/      outbox claiming, job execution, maintenance, Celery app
  alembic/          migrations
  tests/            pytest suite (74 tests)
frontend/           Next.js app (marketing, auth, dashboard, admin)
docs/               architecture, database, API, security, Meta, deployment, testing, pricing, runbook, ADRs
compose.yaml        Postgres + Redis + API + dispatcher + Celery worker + web
```

## Local development (Windows / PowerShell)

Prerequisites: Python 3.12+, Node 20+. Docker is optional.

```powershell
cd backend; python -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
cd backend; .venv\Scripts\python.exe -m alembic upgrade head; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

```powershell
cd frontend; npm install; npm run dev
```

Open http://localhost:3000. `backend/.env` runs in **mock mode** with an inline worker, so a single API process is enough.

- Register with `admin@example.com` (the `BOOTSTRAP_ADMIN_EMAIL` in `backend/.env`) to get the admin dashboard.
- Emails are printed to the API console. In dev, the UI also shows a "Dev: open verification link" shortcut.
- **Connect account** creates a clearly labelled *demo* Instagram account with sample posts.
- Every automation page has a **Comment simulator** (dev only). It sends a signed, Instagram-shaped webhook through the real pipeline.
- **Billing → Choose plan** opens a mock checkout that emits a signed Razorpay-style webhook.

> **Windows note:** if Smart App Control / Application Control blocks SQLAlchemy's compiled extensions (`DLL load failed ... _collections_cy`), reinstall it as pure Python:
> `$env:DISABLE_SQLALCHEMY_CEXT="1"; .venv\Scripts\python.exe -m pip install --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy==2.1.10`

### Tests

```powershell
cd backend; .venv\Scripts\python.exe -m pytest; .venv\Scripts\python.exe -m ruff check app tests
```

```powershell
cd frontend; npm run lint; npx tsc --noEmit; npm run build
```

### Full stack with Docker (Postgres + Redis + Celery)

```powershell
docker compose up --build
```

## Documentation

[Architecture](docs/architecture.md) · [Database](docs/database.md) · [API](docs/api.md) · [Security](docs/security.md) · [Meta integration](docs/meta-integration.md) · [Deployment](docs/deployment.md) · [Testing](docs/testing.md) · [Pricing](docs/pricing.md) · [Runbook](docs/runbook.md) · [Decisions](docs/decisions/) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)
