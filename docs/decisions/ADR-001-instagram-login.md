# ADR-001: Instagram Login instead of Facebook Login
**Status:** accepted · 2026-12-06

**Context:** Creators need to connect Instagram professional accounts to receive comment webhooks and send private replies.
**Decision:** Use the "Instagram API with Instagram Login" (`graph.instagram.com`, `instagram_business_*` scopes).
**Alternatives:** Facebook Login + Instagram Graph API (requires a linked Facebook Page). Unofficial APIs (rejected: ToS violation, account bans).
**Consequences:** Simpler onboarding (no Facebook Page). Must not mix Facebook Login tokens or hosts. Some fields (`caption`, `media_product_type`) may be missing, and the UI tolerates that.
**Revisit when:** Instagram Login lacks a required feature, or Meta deprecates it.
