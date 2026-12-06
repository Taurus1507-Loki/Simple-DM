# Architecture

## High-level design

A **modular monolith** (one FastAPI codebase) deployed as separate processes: API, dispatcher/worker, and optionally Celery workers. PostgreSQL is the source of truth. Redis is an optional transport.

```mermaid
flowchart LR
  B[Browser<br/>Next.js] -- "HTTPS, same-origin /api (cookie session)" --> W[Next.js server<br/>rewrite proxy]
  W --> A[FastAPI API]
  M[Meta / Instagram] -- "signed comment webhooks" --> A
  A -- "OAuth, Graph API" --> M
  A <--> P[(PostgreSQL<br/>inbox, outbox, rules, usage)]
  D[Dispatcher / worker] -- "claim outbox<br/>FOR UPDATE SKIP LOCKED" --> P
  D -. "optional: publish job id" .-> R[(Redis)] -.-> C[Celery workers]
  D -- "private reply / public reply" --> M
  C -- "private reply / public reply" --> M
  RZ[Razorpay] -- "signed billing webhooks" --> A
  A -- "subscriptions API" --> RZ
```

### Module map (`backend/app`)
| Module | Responsibility |
|---|---|
| `api/routes/*` | HTTP contracts, validation, auth and tenant resolution. No business rules |
| `services/matching.py` | Pure rule evaluation (no I/O) |
| `services/ingest.py` | Webhook body → `webhook_events` + `comment_events` + `outbox_jobs` in one transaction |
| `services/processor.py` | Event/delivery state machine, quota, dedupe, send ordering |
| `services/billing.py`, `payments.py` | Plans, entitlements, usage credits, billing webhook state machine |
| `integrations/meta`, `integrations/payments` | External adapters behind interfaces, with mocks |
| `workers/*` | Outbox claiming, job execution, maintenance, Celery transport |

## Comment → DM sequence

```mermaid
sequenceDiagram
  participant IG as Instagram
  participant API as FastAPI
  participant DB as PostgreSQL
  participant WK as Worker
  IG->>API: POST /webhooks/meta (X-Hub-Signature-256)
  API->>API: verify HMAC over raw body (constant time)
  API->>DB: BEGIN; insert webhook_event, comment_event (unique account+comment), outbox_job; COMMIT
  API-->>IG: 200 OK (only after commit; 503 if DB down → Meta retries)
  WK->>DB: claim due jobs (SKIP LOCKED, lease 120s)
  WK->>DB: Phase A tx: evaluate rule, insert recipient_claim, reserve credit, insert deliveries; COMMIT
  WK->>DB: CAS delivery pending→sending; COMMIT
  WK->>IG: POST /{ig_user_id}/messages {recipient:{comment_id}}
  alt accepted
    WK->>DB: delivery accepted, credit reserved→used
    WK->>IG: POST /{comment_id}/replies (only now)
  else 429/5xx
    WK->>DB: retry_wait + backoff (honor Retry-After)
  else timeout after send
    WK->>DB: unknown (never auto-resent), public reply skipped
  else 401/190
    WK->>DB: failed, account → reauth_required
  end
```

## State machines
- **Event:** `received → matched | skipped → complete | failed`
- **Delivery:** `pending → sending → accepted`; `sending → retry_wait → sending`; terminal `failed | unknown | skipped`
- **Job:** `pending → running (leased) → done | pending (retry) | dead`
- **Subscription:** `active | past_due (3-day grace) | canceled (access until period end) | expired`

## Key design decisions (summary; full ADRs in `docs/decisions/`)

| Decision | Problem | Why | Alternatives | Trade-off | At higher traffic |
|---|---|---|---|---|---|
| Modular monolith (ADR-002) | Solo developer, fast iteration | One deploy, shared transactions | Microservices | Must keep module boundaries disciplined | Scale API and workers independently, horizontally |
| Inbox + transactional outbox (ADR-003) | Never lose a webhook; never enqueue without a stored event | Event and job commit atomically | Enqueue to Redis directly | Small write amplification | Outbox polling is cheap; partition by `due_at` index, add Celery fan-out |
| At-least-once + unique constraints | Meta redelivers; workers crash | DB constraints are the final arbiter | Distributed locks | Duplicate attempts happen, sends don't | Constraints scale with indexes |
| Ambiguous send = `unknown` (ADR-004) | Timeout after send could duplicate a DM | Users hate duplicate DMs; Meta allows one private reply per comment anyway | Retry blindly | Some DMs need manual review | Same |
| Atomic conditional UPDATE for credits | Concurrent workers overspending quota | Single-row atomic op, no locks held across network | SELECT … FOR UPDATE | Hot row per workspace | Fine to thousands of sends/s per DB; shard usage rows later |
| Postgres-backed queue by default (ADR-008) | Need retries/delays without extra infra | Durable, transactional, free | Redis/Celery only | Polling latency ~1s | Enable Celery transport (`REDIS_URL`) for fan-out |
| Self-hosted auth (ADR-007) | Need signup, verify, reset, sessions | No paid IdP; full control | Auth0/Clerk/Supabase | We own security of auth code | Sessions table indexed by token hash |
| Workspace tenancy (ADR-005) | Cross-tenant leaks | `workspace_id` on every row + scoped queries + 404s | Postgres RLS | Discipline in every query | Add RLS as a second layer later |

## Rule semantics
See `services/matching.py`. Text is NFKC-normalised, casefolded and whitespace-collapsed. Tokens are runs of letters, combining marks and digits, so Telugu vowel signs stay inside words. Whole-word matching compares token sequences (`LINK` ≠ `BLINK`). Self-comments, missing text (keyword mode), comments older than 7 days and duplicate recipients are skipped with a recorded reason. Only future comments are processed (no backfill).

## Capacity estimates (hypothetical, **not measured**)

Assumptions: 100 matched comments/day per account, two outgoing calls each (DM + reply), traffic peaks at 10× average.

| Customers | Events/day | Avg events/s | Peak/s | Suggested infra (est.) |
|---|---|---|---|---|
| 10 | 1,000 | 0.01 | 0.1 | 1 small API + 1 worker, managed Postgres free/hobby tier |
| 100 | 10,000 | 0.12 | 1.2 | 1 API (2 workers) + 1 worker, Postgres 1 vCPU/1 GB |
| 1,000 | 100,000 | 1.2 | 12 | 2 API + 2–3 workers, Postgres 2 vCPU/4 GB + PgBouncer, Redis for Celery |
| 10,000 | 1,000,000 | 12 | 120 | 4+ API, Celery pool 8–16, Postgres 4–8 vCPU + read replica, partition `comment_events`/`deliveries` by month |

The Meta per-account limit, not our infrastructure, is usually the binding constraint. Our default ceiling is 300 sends/hour per account (configurable). These numbers must be replaced with load-test measurements before any capacity claim (see `docs/testing.md`).

## Observability
JSON logs with request IDs and redaction (tokens, emails, comment text keys), `/health` (liveness), `/ready` (DB + queue age), worker heartbeat file, admin metrics (queue age, failed deliveries, dead jobs). Sentry: DSN setting is present; the SDK is not yet installed.

## Graceful shutdown
The worker handles SIGTERM/SIGINT, finishes the current job, then exits. Leased jobs from a killed worker become claimable after the lease (120s). Deliveries interrupted mid-send become `unknown` rather than being resent.
