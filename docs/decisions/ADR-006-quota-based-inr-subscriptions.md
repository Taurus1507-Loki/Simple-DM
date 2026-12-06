# ADR-006: Quota-based INR subscriptions driven by verified webhooks
**Status:** accepted · 2026-12-06

**Context:** Indian creators prefer low fixed INR prices. Recurring payments need provider mandates (cards/UPI Autopay).
**Decision:** Monthly (optional annual) plans with DM credit caps, account caps and active-automation caps, stored in `subscription_plans` and editable by admins. Razorpay Subscriptions. Entitlements change **only** from signature-verified, deduplicated webhooks. Periods only move forward. Credits use an atomic conditional UPDATE. Downgrades pause excess rules and never delete.
**Alternatives:** Usage-based overage billing (surprise bills); contact-based pricing like Manychat.
**Consequences:** No overage revenue. Predictable bills. A mock provider emits signed events through the same code path.
**Revisit when:** retention data justifies annual plans or overage add-ons.
