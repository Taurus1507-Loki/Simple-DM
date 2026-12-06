# Roadmap

Each version has a pass/fail gate (see the blueprint). Do not skip gates.

| Version | Outcome | Remaining to pass gate |
|---|---|---|
| 0.1 ✅ | Local project, fake Meta events, matcher | — |
| 0.2 | Real comment→DM on your own account | Meta app + tester account, HTTPS tunnel, live test, demo video for App Review |
| 0.3 ✅ (mock) | Persistent rules + dashboard | Repeat with a live account after 0.2 |
| 0.4 | Reliable async processing | Postgres multi-worker concurrency test; k6 load test at 10 and 50 events/s; simulate 429/500/DB outage/worker restart on Postgres; record p95 delay and queue age |
| 0.5 | Multi-tenant + secure OAuth | Google sign-in (optional), admin MFA, real OAuth reconnect/revoke test |
| 0.6 | Billing | Razorpay test-mode plans + webhook run; failed renewal, refund and duplicate payment tests; tax display |
| 0.9 | Staging, review, beta | Hosting + domain/TLS, managed Postgres + backups + restore drill, Sentry, staging env, Meta App Review + business verification, legal review, 5 beta users |
| 1.0 | Public paid launch | All gates, live payments, feature-flagged registration, monitoring + incident process |

## After 1.0
- v1.1: automation templates, better analytics, usage emails
- v1.2: team invitations and permissions (data model already supports members)
- v2: other triggers (story replies, DMs) only after demand and policy review
