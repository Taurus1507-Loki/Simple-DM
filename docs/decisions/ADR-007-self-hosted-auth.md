# ADR-007: Self-hosted authentication instead of a managed OIDC provider
**Status:** accepted · 2026-12-06 (deviates from the blueprint)

**Context:** The blueprint suggests a managed OIDC provider. The master prompt asks to avoid unnecessary paid services, and the product needs only email/password, verification, reset and sessions (Google sign-in later).
**Decision:** Implement auth in-app: Argon2id hashes, opaque server-side sessions (HMAC-stored), HttpOnly SameSite cookies, CSRF double-submit, hashed single-use email tokens, rate limits, generic errors, session revocation on reset.
**Alternatives:** Auth0/Clerk/Supabase Auth/Keycloak. They offload MFA, social login and breach detection, but add cost/lock-in or ops burden.
**Consequences:** We own auth security. Admin MFA and Google OAuth are still to build. Everything is covered by tests.
**Revisit when:** MFA/SSO requirements grow, or before scaling past ~1,000 customers if security review recommends it.
