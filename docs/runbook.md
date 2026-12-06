# Operational runbook

Dashboards: Admin → Overview (queue age, failed deliveries, dead jobs, kill switches) and `/ready`.

| Symptom | Check | Action |
|---|---|---|
| **Queue age high** (`/ready` `queue_age_seconds` > 60) | Is the worker running (heartbeat file, logs)? DB latency? Many `retry_wait` 429s? | Restart or scale workers (stateless; SKIP LOCKED). If 429s dominate, lower `META_MAX_SENDS_PER_ACCOUNT_PER_HOUR` or identify the noisy account |
| **Meta 401/190** | Admin → Instagram: accounts in `reauth_required` | Automatic: account paused, user sees "Reconnect". Email the creator if many |
| **429 storm** | Logs `delivery error kind=rate_limited` | Backoff is automatic. Reduce the ceiling; never bypass |
| **Many `unknown` deliveries** | Admin → Failures | Usually timeouts. Do not resend in bulk (possible duplicates). Check Meta status. Release credits manually only when non-delivery is confirmed |
| **Dead-lettered jobs** | Admin → Failures → Dead jobs, `last_error` | Fix the cause, then Retry (allowed only if no delivery rows exist; otherwise review manually) |
| **Wrong link sent / tenant leak suspected** | — | **Admin → Kill switch: Outgoing Instagram sends OFF** immediately. Pause affected rules, preserve logs (redacted), investigate, notify affected users as required, post-mortem |
| **Webhooks not arriving** | Meta dashboard webhook status; `/webhooks/meta` 401s in logs (wrong app secret?) | Verify `META_APP_SECRET`, re-subscribe the account (reconnect), confirm the app is Live + Advanced Access |
| **Payment provider outage** | — | Paid entitlements continue until period end + 3-day grace. Never activate on redirect alone. Reprocess missed webhooks from the Razorpay dashboard (dedupe makes replays safe) |
| **DB outage** | `/ready` 503 | Webhooks return 503, so Meta retries for up to ~36h. Restore service, then the outbox drains automatically |
| **Abuse report** | Admin → Support (abuse) | Review the account's rules/activity. Suspend the workspace (Admin → Customers) with a reason. All actions are audited |

## Incident process
1. Declare: note the start time and impact. 2. Mitigate (kill switch / pause / scale). 3. Communicate (status note or email). 4. Resolve. 5. Post-mortem within 48h (timeline, root cause, actions) → `docs/incidents/`.

## Rollback
Redeploy the previous image tag. Migrations are expand-only. Never `alembic downgrade` in production without a restore-tested backup.

## Routine
Daily: queue age, failed deliveries, dead jobs, tickets. Weekly: token-expiry list, cost vs revenue (Admin → Expenses). Monthly: restore drill, dependency updates (`pip-audit`, `npm audit`).
