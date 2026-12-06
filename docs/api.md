# API

Base: `/api/v1`. JSON. Auth = `cl_session` HttpOnly cookie. Unsafe methods require `X-CSRF-Token` equal to the `cl_csrf` cookie. Interactive docs at `http://localhost:8000/docs` (disabled in production). Errors: `{"detail": "..."}`. Validation errors: `{"detail": [{"msg": ...}]}`.

## Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | `{email, password(≥10), full_name}` → creates user, workspace, free subscription, sends verification. Rate limited |
| POST | `/auth/login` | Generic error on failure. Rate limited |
| POST | `/auth/logout` | |
| GET/PATCH | `/auth/me` | Profile + workspaces |
| POST | `/auth/verify-email` | `{token}` |
| POST | `/auth/resend-verification` | |
| POST | `/auth/forgot-password` | Always 200 |
| POST | `/auth/reset-password` | `{token, password}`; revokes all sessions |
| POST | `/auth/change-password` | |
| POST | `/auth/delete-account` | `{password, confirm:"DELETE"}` |

## Workspace / support
`GET/PATCH /workspace`, `POST /workspace/onboarding-complete`, `POST /workspace/delete {confirm_name}`, `GET/POST /support`.

## Instagram accounts
| Method | Path | Notes |
|---|---|---|
| GET | `/accounts` | Health (`healthy`, `token_expiring`, `reconnect_required`, …). Tokens never returned |
| POST | `/accounts/connect` | Owner + verified email. Returns `authorize_url`; 402 if plan limit |
| GET | `/accounts/oauth/callback` | Browser redirect target; validates state; 302 to `/app/accounts?connected=` or `?error=` |
| GET | `/accounts/{id}/media` | Posts with any existing rule |
| POST | `/accounts/{id}/sync-media` | |
| POST | `/accounts/{id}/disconnect` | Deletes token, pauses rules |
| DELETE | `/accounts/{id}` | Removes account + history |

## Automations
| Method | Path | Notes |
|---|---|---|
| GET | `/rules?status_filter=` | With stats |
| POST | `/rules` | `{media_id, name, trigger_type, match_mode, keywords[], dm_enabled, dm_message, link_url, link_label, reply_enabled, reply_variations[], dedupe_scope, activate}` |
| POST | `/rules/preview` | Render + test match; never sends |
| GET/PATCH/DELETE | `/rules/{id}` | PATCH bumps `revision` |
| POST | `/rules/{id}/activate` · `/pause` · `/duplicate` | 402 plan limit, 409 another active rule on the post |

## Dashboard
`GET /dashboard?days=30`, `GET /usage`, `GET /activity?cursor=&limit=&rule_id=&state=` (keyset pagination), `GET /activity/export` (CSV, Creator+).

## Billing
`GET /plans` (public), `GET /billing`, `POST /billing/checkout {plan_code, interval}`, `POST /billing/cancel`, `GET /billing/invoices/{payment_id}`, `POST /billing/mock/complete` (mock mode, non-production only).

## Admin (`is_platform_admin`; 404 for everyone else)
`GET /admin/overview`, `GET /admin/customers?q=`, `POST /admin/workspaces/{id}/suspend|unsuspend`, `POST /admin/users/{id}/suspend|unsuspend`, `GET /admin/instagram-accounts`, `GET/POST /admin/plans`, `PUT /admin/plans/{code}`, `GET /admin/jobs?state=dead`, `POST /admin/jobs/{id}/retry`, `GET /admin/failed-deliveries`, `GET /admin/tickets`, `PATCH /admin/tickets/{id}`, `PUT /admin/settings/{sending_enabled|registration_enabled}`, `GET/POST /admin/expenses`, `GET /admin/audit`.

## Webhooks (no `/api/v1` prefix; call the backend directly)
| Method | Path | Notes |
|---|---|---|
| GET | `/webhooks/meta` | `hub.mode/verify_token/challenge` handshake |
| POST | `/webhooks/meta` | `X-Hub-Signature-256` HMAC-SHA256 over raw body; 200 only after commit; 503 on storage failure |
| POST | `/webhooks/razorpay` | `X-Razorpay-Signature`; dedupe by `X-Razorpay-Event-Id` |
| POST | `/webhooks/meta/deauthorize` | `signed_request` |
| POST | `/webhooks/meta/data-deletion` | `signed_request` → `{url, confirmation_code}` |
| GET | `/api/v1/data-deletion/{code}` | Status |

## Dev (mock mode, non-production only)
`GET /dev/status`, `POST /dev/simulate-comment {media_id, text, commenter_username}` (demo accounts only).

## Ops
`GET /health` (liveness), `GET /ready` (DB + queue age).
