# CLAUDE.md: persistent project instructions

Read `PROJECT_STATUS.md`, `ROADMAP.md` and the relevant `docs/*.md` before changing anything. Do not rely on conversation memory.

## Product
CommentLink: Instagram comment-to-DM automation SaaS for Indian creators. Spec: `Instagram_AutoDM_SaaS_Blueprint.docx` + `promt.md`.

## Hard rules
- Official Meta APIs only (Instagram API with Instagram Login, `graph.instagram.com`). Never: unofficial APIs, browser automation, password collection, cookie scraping, unsolicited DMs, limit bypasses.
- Never claim an integration works without real evidence. Mock results are labelled "demo"/"simulated" and are never presented as live Instagram tests.
- Never log or return Instagram tokens, passwords, raw cookies or OAuth codes. Tokens are Fernet-encrypted at rest (`core/security.py`).
- Never commit secrets. Only `.env.example` holds placeholders. `backend/.env` is dev-only and git-ignored.
- Ask before destructive operations, deployments, purchases or irreversible changes.
- Prices and limits live in the `subscription_plans` table (admin-editable). Never hardcode prices elsewhere (`DEFAULT_PLANS` is only the initial seed).

## Architecture conventions
- Modular monolith (`backend/app`). Layers: `api/routes` (HTTP only) → `services` (business logic) → `models` (ORM). Integrations behind interfaces (`MetaClient`, `PaymentProvider`) with live and fake adapters.
- `services/matching.py` is pure (no I/O). Keep networking out of it.
- **Tenant isolation:** every customer-owned table has `workspace_id`. Every query in a route filters by `tenant.id` from `get_tenant()` (derived from membership, never from client input). Return 404 (not 403) for other tenants' IDs.
- **Webhooks:** verify the signature over raw bytes, store durably (inbox + outbox in one transaction), return 200 only after commit.
- **Processing:** at-least-once. Idempotency via unique constraints: `comment_events(ig_account_id, comment_id)`, `deliveries(event_id, action)`, `recipient_claims(account, media, commenter)`, `billing_events(event_id)`. Commit before any network call. Never auto-resend a delivery left in `sending` (it becomes `unknown`).
- Credits: atomic conditional UPDATE on `usage_records` (`billing.reserve_credit`). Release only on a known non-send.
- Public "check your DM" reply only after the private reply is `accepted`.
- Schema changes: Alembic migration (autogenerate, then review). Keep migrations backward compatible.
- Frontend: the browser calls same-origin `/api/*` (Next rewrite → FastAPI). Session = HttpOnly cookie `cl_session`; CSRF = double-submit (`cl_csrf` cookie echoed as `X-CSRF-Token`, done in `lib/api.ts`).
- Next.js 16 with Cache Components: client components that read URL data (`usePathname`, `useSearchParams`, `useParams`) must sit under `<Suspense>`. Read `frontend/node_modules/next/dist/docs/` before using unfamiliar Next APIs.

## Coding standards
- Python: typed, ruff-clean (`ruff check app tests`), pytest for business logic. Use `utcnow()` and `UTCDateTime`. No naive datetimes.
- TS: strict, `npm run lint` + `npx tsc --noEmit` clean. No `setState` synchronously inside effects (React lint rule).
- Files must be UTF-8 **without BOM**. Don't round-trip files through PowerShell `Get-Content`/`Set-Content` (it corrupts encoding).
- No silent TODOs in finished features. Mark incomplete work in `PROJECT_STATUS.md`.

## Commands
- Backend tests: `cd backend; .venv\Scripts\python.exe -m pytest`
- Migrations: `.venv\Scripts\python.exe -m alembic revision --autogenerate -m "msg"` then `alembic upgrade head`
- Frontend: `cd frontend; npm run dev | npm run build | npm run lint`
- Dev servers are defined in `.claude/launch.json` (`api`, `web`).

## After each milestone
Update `PROJECT_STATUS.md`, `CHANGELOG.md`, the relevant `docs/`, and add an ADR in `docs/decisions/` for significant decisions.
