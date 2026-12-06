# Security

## Implemented
| Control | Where |
|---|---|
| Argon2id password hashing (+ rehash on login) | `core/security.py` |
| Opaque session tokens; only an HMAC-SHA256 (keyed with `SECRET_KEY`) is stored | `UserSession.token_hash` |
| HttpOnly, SameSite=Lax cookies; `Secure` enforced in production | `services/accounts.start_session`, `validate_production` |
| CSRF double-submit on all cookie-authenticated unsafe requests | `api/deps.get_current_user` |
| Server-side authorization + RBAC (owner/member, platform admin) | `deps.get_tenant`, `require_owner`, `require_admin` |
| Tenant isolation: workspace derived from membership; all queries scoped; 404 for foreign IDs | all routes; `tests/test_security.py::test_cross_tenant_access_is_denied` |
| OAuth state: random, hashed, bound to user and workspace, 10-minute TTL, single-use (committed before exchange) | `services/instagram.py` |
| Instagram tokens encrypted at rest (Fernet/MultiFernet, key rotation) and never returned or logged | `encrypt_secret`, `account_out`, log redaction test |
| Webhook signatures: HMAC-SHA256 over raw bytes, constant-time compare (Meta, Razorpay, Meta `signed_request`) | `integrations/*`, `routes/webhooks.py` |
| Input validation (Pydantic): length limits, http(s)-only links, keyword caps; links are never fetched | `routes/rules.py` |
| SQL injection: ORM / parameterized queries only | — |
| XSS: React escaping; no `dangerouslySetInnerHTML`; CSP and security headers | `next.config.ts`, API middleware |
| Restricted CORS (allowlist) + same-origin proxy | `main.py`, `next.config.ts` |
| Rate limits: register, login, forgot/reset, resend, webhooks, deletion status | `core/rate_limit.py` |
| Account enumeration resistance (login, forgot-password) | `routes/auth.py` |
| Password reset revokes all sessions | |
| Audit logs for security-relevant and admin actions | `services/audit.py` |
| Account deletion, workspace deletion, Meta data-deletion callback, retention purge | `services/accounts.py`, `workers/maintenance.py` |
| Privacy-conscious logs: JSON redaction of tokens, passwords, emails and comment text keys; request paths logged without query strings | `core/logging.py`, `main.py` |
| Production config guard: refuses dev secrets, SQLite, inline worker, insecure cookies | `config.validate_production` |
| Kill switches (global sending, registration) | admin |
| Non-root Docker images; no secrets in images | Dockerfiles |
| Dependency scanning in CI (`pip-audit`, `npm audit`) | `.github/workflows/ci.yml` |

## Gaps before public launch
- [ ] Admin MFA (TOTP) and IP allowlisting for `/admin`.
- [ ] Postgres row-level security or composite tenant FKs as a second isolation layer.
- [ ] Least-privilege DB roles (migration role vs app role).
- [ ] Secret manager for production (Render/Fly secrets or cloud KMS). Rotate `TOKEN_ENCRYPTION_KEYS` with MultiFernet.
- [ ] Sentry with PII scrubbing.
- [ ] External penetration test / security review.
- [ ] Email deliverability (SPF/DKIM/DMARC) for verification emails.
- [ ] Legal review of the privacy policy (DPDP Act 2023) and a records-of-processing document.

## Threat notes
- **Account takeover via OAuth:** state is bound to the initiating user. An IG account already active in another workspace cannot be connected. Moving requires a disconnect or proven re-consent.
- **Webhook forgery:** rejected without a valid signature. Unknown accounts are ignored.
- **Spam abuse by customers:** per-account hourly ceiling, one DM per commenter per post, only replies to commenters, kill switch and suspension.
