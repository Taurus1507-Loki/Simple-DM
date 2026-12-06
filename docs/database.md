# Database

PostgreSQL in staging/production; SQLite for local dev/tests (same models and migrations). All PKs are UUIDs. All timestamps are `timestamptz` in UTC (`UTCDateTime`). JSON columns are `JSONB` on Postgres. Migrations live in `backend/alembic/versions` (initial: `0001_initial_schema.py`).

## ER diagram (core)

```mermaid
erDiagram
  users ||--o{ workspace_memberships : has
  workspaces ||--o{ workspace_memberships : has
  users ||--o{ user_sessions : has
  users ||--o{ auth_tokens : has
  workspaces ||--o{ instagram_accounts : owns
  instagram_accounts ||--o{ instagram_media : has
  instagram_media ||--o{ automation_rules : targets
  automation_rules ||--o{ automation_keywords : has
  automation_rules ||--o| dm_templates : has
  automation_rules ||--o{ comment_reply_templates : has
  webhook_events ||--o{ comment_events : produces
  instagram_accounts ||--o{ comment_events : receives
  comment_events ||--o{ deliveries : produces
  comment_events ||--o| recipient_claims : claims
  workspaces ||--|| subscriptions : has
  subscription_plans ||--o{ subscriptions : priced_by
  workspaces ||--o{ usage_records : meters
  workspaces ||--o{ payments : pays
  workspaces ||--o{ outbox_jobs : queues
  workspaces ||--o{ audit_logs : logs
```

## Tables

Tenant column = `workspace_id` (FK → `workspaces`, `ON DELETE CASCADE` unless noted).

| Table | Purpose | Key columns | Constraints / indexes | Tenant | Retention |
|---|---|---|---|---|---|
| `users` | Accounts | email (lowercased), password_hash (Argon2id), email_verified_at, is_platform_admin, status | UQ email | — | Until account deletion |
| `user_sessions` | Server-side sessions | token_hash (HMAC), expires_at, revoked_at | UQ token_hash; IX user_id | via user | Purged 1 day after expiry |
| `auth_tokens` | Verify/reset tokens | purpose, token_hash, expires_at, used_at | UQ token_hash | via user | Single use; short TTL |
| `workspaces` | Tenant | name, status, suspended_reason, onboarding_completed | — | self | Until deletion |
| `workspace_memberships` | User ↔ workspace role | role (owner/member) | UQ (workspace_id, user_id) | ✓ | — |
| `instagram_accounts` | Connected IG account | ig_user_id, username, encrypted_token, token_expires_at, status, is_mock, webhook_subscribed, duplicate_webhooks | **UQ ig_user_id** (one workspace per IG account); IX (workspace_id, status) | ✓ | Token deleted on disconnect |
| `oauth_states` | One-time OAuth state | state_hash, user_id, workspace_id, expires_at, used_at | UQ state_hash | ✓ | Purged after expiry |
| `instagram_media` | Post/Reel metadata | meta_media_id, caption, media_type, permalink, thumbnail_url, posted_at | UQ (ig_account_id, meta_media_id); IX workspace_id | ✓ | Refreshed on sync |
| `automation_rules` | Per-post automation | trigger_type, match_mode, status, dm_enabled, reply_enabled, dedupe_scope, revision | **Partial UQ media_id WHERE status='active'**; IX (workspace_id, status) | ✓ | Until deleted |
| `automation_keywords` | Trigger words | keyword, normalized | UQ (rule_id, normalized) | ✓ | With rule |
| `dm_templates` | DM text + link | message, link_url, link_label | UQ rule_id | ✓ | With rule |
| `comment_reply_templates` | Public reply variations | text, position | IX rule_id | ✓ | With rule |
| `webhook_events` | Durable inbox (raw verified body) | source, payload, received_at | IX received_at | — | **7 days** |
| `comment_events` | Normalized comment | comment_id, meta_media_id, commenter_id, username, text, state, skip_reason, rule_id, rule_revision | **UQ (ig_account_id, comment_id)**; IX (workspace_id, received_at), (workspace_id, state) | ✓ | text/username scrubbed after 90 days |
| `deliveries` | Outgoing action records | action, state, attempts, provider_message_id, error_code, next_attempt_at, quota_state | **UQ (event_id, action)**; IX (workspace_id, state), (ig_account_id, sent_at) | ✓ | With event |
| `recipient_claims` | One DM per commenter per post | meta_media_id, commenter_id, event_id | **UQ (ig_account_id, meta_media_id, commenter_id)** | ✓ | Kept beyond the 7-day reply window |
| `outbox_jobs` | Transactional outbox / job records | kind, payload, state, attempts, due_at, locked_until | IX (state, due_at) | ✓ (nullable) | done jobs purged after 14 days; dead kept for review |
| `subscription_plans` | Admin-editable catalogue | code, prices (paise), dm_limit, account_limit, active_rule_limit, history_days, razorpay plan ids | UQ code | — | — |
| `subscriptions` | Workspace plan state | plan_id, status, interval, provider_subscription_id, period start/end, cancel_at_period_end | UQ workspace_id; UQ provider_subscription_id | ✓ | — |
| `usage_records` | Credits per period | period_start/end, dm_limit, reserved, used, blocked | UQ (workspace_id, period_start) | ✓ | Kept for billing history |
| `payments` | Payment history / invoices | provider_payment_id, amount_paise, status, invoice_number | UQ provider_payment_id; UQ invoice_number | ✓ (`SET NULL` on delete: legal record) | Legal retention |
| `billing_events` | Billing webhook dedupe | event_id, event_type, payload | UQ event_id | — | Legal retention |
| `audit_logs` | Security/audit trail | action, actor_user_id, target, details | IX (workspace_id, created_at), created_at | ✓ (`SET NULL`) | 1 year (policy to confirm) |
| `support_tickets` | Support/bug/abuse reports | category, subject, message, status | IX status | ✓ | — |
| `platform_settings` | Kill switches | key, value | UQ key | — | — |
| `infra_expenses` | Admin cost tracking | month, category, amount_paise | IX month | — | — |
| `data_deletion_requests` | Deletion confirmations | confirmation_code, source, status | UQ confirmation_code | — | Kept as proof |

## Concurrency and integrity guarantees
- **Duplicate webhook:** `comment_events` UQ → savepoint rollback, counted in `duplicate_webhooks`.
- **Duplicate DM:** `recipient_claims` UQ (per-post) + `deliveries` UQ (per action) + CAS `pending→sending`.
- **Quota race:** `UPDATE usage_records SET reserved=reserved+1 WHERE id=? AND used+reserved<dm_limit` (affected rows = 1 means reserved). Tested with 5 threads × 10 attempts → exactly 10 reservations.
- **Activation race:** partial unique index on active rule per media.
- **Billing replay:** `billing_events.event_id` UQ.

## Composite tenant FKs
The blueprint suggests composite `(workspace_id, id)` foreign keys. Not implemented yet: isolation is enforced in every query and covered by IDOR tests. Planned hardening: composite FKs or Postgres RLS before public launch (tracked in `docs/security.md`).
