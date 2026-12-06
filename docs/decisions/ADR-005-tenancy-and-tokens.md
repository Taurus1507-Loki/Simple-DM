# ADR-005: Workspace-level authorization and encrypted tokens
**Status:** accepted · 2026-12-06

**Context:** Multi-tenant SaaS holding Instagram access tokens that can message on a creator's behalf.
**Decision:** Every customer-owned row carries `workspace_id`. The workspace is resolved from the authenticated membership, never from client-supplied IDs alone. Foreign IDs return 404. Tokens are Fernet-encrypted (MultiFernet for rotation), never serialized to clients, and redacted from logs. One Instagram account can belong to only one workspace.
**Alternatives:** Postgres RLS as the primary mechanism (more complex with pooling). A cloud KMS envelope (planned for production).
**Consequences:** Every new query must include tenant scoping. The IDOR test matrix guards against regressions.
**Revisit when:** before public launch, adding RLS/composite FKs as a second layer.
