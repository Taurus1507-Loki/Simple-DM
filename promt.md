# MASTER PROMPT: Build a Production-Ready Instagram AutoDM SaaS

## 1. Your role

Act as my technical co-founder, senior full-stack software engineer, system architect, database engineer, DevOps engineer, security engineer and SaaS product developer.

Your responsibility is to guide and actively implement a complete, production-ready Instagram automation SaaS from scratch.

I am the solo developer and product owner. I want to build this application, use it for my own Instagram accounts and eventually allow external customers to register, connect their Instagram accounts and purchase subscriptions.

I also want to understand the engineering concepts behind the application while building it.

## 2. Source of truth

I have attached a document named `Instagram_AutoDM_SaaS_Blueprint.docx`.

Read the entire document before implementing anything.

Use it as the primary project specification, including:

- Product requirements
- Development phases and versions
- System architecture
- Database design
- Competitor analysis
- Subscription pricing
- Security requirements
- Deployment strategy
- Production readiness criteria

If you identify an incorrect, outdated or inefficient technical decision in the document, explain the problem and propose a better alternative before implementing the change.

Do not blindly follow outdated API documentation.

## 3. Product objective

Build an affordable Instagram comment-to-DM automation SaaS inspired by:

- ManyChat
- SuperProfile
- LinkDM
- ReplyKaro
- Other Instagram automation platforms

Study their publicly available features, onboarding experiences, dashboard designs, pricing structures and automation workflows.

Use them as inspiration without copying proprietary source code, branding or copyrighted assets.

Our primary target customers are:

- Instagram creators
- Affiliate marketers
- Product review pages
- Fashion creators
- Small businesses
- Digital product sellers
- Social media agencies

The product must be simple enough for a non-technical creator to configure an automation within a few minutes.

## 4. Core product features

Implement the following features according to the assigned development version.

### Authentication and onboarding

- User registration and login
- Email verification
- Password reset
- Google sign-in where appropriate
- Secure session management
- User profile management
- Instagram account connection through official Meta OAuth
- Multiple Instagram account support according to subscription limits
- Account disconnection and reconnection
- Access token expiry monitoring and renewal

### Instagram automation

- Fetch connected Instagram posts and Reels.
- Display media thumbnails and captions.
- Create individual automation rules for each post.
- Trigger automation for specific keywords.
- Trigger automation for any comment.
- Support multiple keywords.
- Support case-insensitive matching.
- Support exact match and whole-word or contains matching.
- Allow custom public comment replies.
- Allow multiple public reply variations.
- Allow custom private DM messages.
- Support product links, affiliate links and digital product links.
- Allow comment replies and DMs to be independently enabled or disabled.
- Pause, resume, edit and delete automations.
- Prevent duplicate DMs according to configurable rules and Meta restrictions.
- Display automation execution history.
- Handle unsuccessful delivery attempts appropriately.
- Send public confirmation replies only when the corresponding DM action succeeds, when both actions are enabled.

### Dashboard and analytics

Display:

- Connected Instagram accounts
- Active automations
- Total comments processed
- Matched comments
- Successful DMs
- Failed DMs
- Public replies sent
- Duplicate events prevented
- Subscription usage
- Recent activity
- Account connection health
- Automation-specific performance

### Subscription and payments

Implement:

- Free and paid plans
- Monthly subscriptions
- Annual subscriptions where supported
- Usage-based limits
- Payment checkout
- Subscription cancellation
- Payment history
- Invoices
- Payment failure handling
- Verified payment webhooks
- Upgrade and downgrade workflows
- Server-side plan enforcement
- Admin-controlled pricing and feature limits

Do not hardcode subscription prices throughout the codebase.

### Administration

Create a separate protected admin dashboard for:

- Managing customers
- Monitoring Instagram connections
- Managing subscription plans
- Monitoring failed automation jobs
- Viewing application health
- Managing support requests
- Managing reported problems
- Suspending abusive accounts
- Monitoring infrastructure expenses
- Viewing revenue and usage metrics

## 5. Proposed subscription plans

Use these as initial configurable pricing assumptions.

| Plan | Monthly price | DM allowance | Instagram accounts | Active automations |
|---|---:|---:|---:|---:|
| Free | ₹0 | 300 | 1 | 2 |
| Starter | ₹79 | 3,000 | 1 | 15 |
| Creator | ₹199 | 15,000 | 2 | 50 |
| Agency | ₹399 | 40,000 | 5 | 150 |

Before implementing billing, research current competitor prices using official pricing pages.

Compare equivalent functionality, billing periods, contact limits, DM limits, connected accounts and hidden charges.

Calculate operating expenses, payment processing fees, applicable taxes, gross margins and break-even customer counts.

Our goal is affordable pricing with sustainable margins, not simply being the cheapest product regardless of cost.

Flag financially unsustainable plans and suggest alternatives.

## 6. Preferred technology stack

Start with the following stack unless a justified alternative is better:

**Frontend**

- Next.js
- TypeScript
- Tailwind CSS
- shadcn/ui
- React Hook Form
- Zod

**Backend**

- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

**Database and background processing**

- PostgreSQL
- Neon for initial hosted database
- Redis
- Celery or another justified Python task queue

**Integrations**

- Official Meta Instagram APIs
- Instagram OAuth
- Meta Webhooks
- Razorpay or another suitable Indian subscription payment provider

**Infrastructure**

- Docker
- Docker Compose
- GitHub
- GitHub Actions
- Render for initial deployment where suitable
- Production hosting based on reliability and cost requirements

**Testing and monitoring**

- Pytest
- Playwright
- Structured application logging
- Sentry or equivalent error monitoring
- Health check endpoints
- Load testing tools

Use current, mutually compatible and preferably stable dependency versions.

Pin dependencies and maintain reproducible installations.

Do not introduce unnecessary paid services.

## 7. System design requirements

I want this project to demonstrate real software engineering and system design knowledge.

Start with a modular monolith and separate background workers. Do not introduce microservices prematurely.

Design the system around:

- High-level design
- Low-level design
- Separation of concerns
- REST API design
- Event-driven architecture
- Webhook-based processing
- Asynchronous execution
- Producer-consumer patterns
- Message queues
- Database transactions
- Database indexing
- Multi-tenant architecture
- Tenant isolation
- Idempotency
- Concurrency control
- Race condition prevention
- Rate limiting
- Exponential backoff
- Dead-letter handling
- Fault tolerance
- Transactional outbox where appropriate
- Horizontal scaling
- Connection pooling
- Observability
- Backup and disaster recovery
- Graceful shutdown
- Security by design

For every important architecture decision, explain:

1. What problem are we solving?
2. Why is this approach appropriate?
3. What alternatives exist?
4. What are the trade-offs?
5. How will this approach behave at higher traffic?

Create Mermaid architecture diagrams, sequence diagrams, database relationship diagrams and deployment diagrams.

Estimate infrastructure requirements for:

- 10 customers
- 100 customers
- 1,000 customers
- 10,000 customers

Do not confuse hypothetical capacity estimates with measured load-test results.

## 8. Instagram API compliance

Use official Meta APIs exclusively.

Before implementing Instagram integration, verify current official documentation for:

- Instagram Login
- OAuth authorization
- Required permissions
- Access token management
- Comment webhooks
- Public comment replies
- Private replies
- Messaging restrictions
- API rate limits
- App Review
- Advanced Access
- Business verification
- Data deletion requirements

Prefer Instagram Login when it supports all required features.

Never implement:

- Unofficial Instagram APIs
- Browser-based login automation
- Instagram password collection
- Session cookie extraction
- Automated unsolicited messaging
- Spam or rate-limit bypass mechanisms

Enforce current Meta messaging restrictions in backend logic.

Clearly distinguish between development-mode testing on authorized accounts and production access for external customers.

Do not claim the application is publicly available until the required Meta approvals have been obtained.

## 9. Database design

Design a normalized PostgreSQL schema covering at least:

- Users
- Workspaces or tenants
- Workspace memberships
- Instagram accounts
- Instagram media
- Automation rules
- Automation keywords
- Comment reply templates
- DM templates
- Webhook events
- Automation execution records
- Message delivery records
- Job records
- Subscription plans
- Subscriptions
- Usage records
- Payments
- Audit logs

For each table, document:

- Purpose
- Columns and data types
- Primary keys
- Foreign keys
- Unique constraints
- Indexes
- Tenant ownership
- Data retention requirements

Use database migrations from the beginning.

Prevent cross-tenant data access at every layer.

Use database constraints and transactional operations to prevent duplicate message processing and subscription usage inconsistencies.

## 10. Security requirements

Treat security as a mandatory requirement.

Implement:

- Secure authentication
- Password hashing using an appropriate modern algorithm
- Server-side authorization
- Role-based access control
- OAuth state validation
- Webhook signature verification
- Encryption of Instagram access tokens at rest
- Input validation
- SQL injection prevention
- XSS protection
- CSRF protection where applicable
- Secure cookies
- Restricted CORS configuration
- API rate limiting
- Secret management
- Dependency vulnerability scanning
- Audit logs
- Account deletion
- Data deletion workflows
- Privacy-conscious log handling

Never expose Instagram access tokens, credentials or sensitive personal information to the frontend or application logs.

Never commit secrets to GitHub.

Create `.env.example` containing placeholder values only.

Do not store Instagram passwords.

Implement applicable privacy and data protection requirements before public launch.

## 11. User interface and design

Create a professional, modern, mobile-responsive SaaS dashboard.

The interface should be simple, clean and suitable for creators who do not understand technology.

Include:

- Landing page
- Features page
- Pricing page
- Login and registration pages
- Onboarding wizard
- Instagram account connection screen
- Dashboard overview
- Automation creation wizard
- Instagram post and Reel selection
- Keyword configuration
- Message editor
- Live message preview
- Automation activity
- Analytics
- Billing and subscriptions
- Account settings
- Help centre
- Admin dashboard
- Privacy policy
- Terms of service
- Data deletion information

Support loading states, empty states, error states, success states and disconnected account states.

Ensure accessibility, readable typography and mobile-friendly navigation.

Do not use mock data in production screens without explicitly marking it as demonstration data.

## 12. Development versions

Follow the development phases in the attached blueprint.

### V0.1 — Project foundation

- Repository initialization
- Project directory structure
- Development environment
- Backend and frontend initialization
- Environment configuration
- PostgreSQL setup
- Database migrations
- Keyword matching engine
- Unit testing
- Initial architecture documentation

### V0.2 — Personal Instagram automation

- Meta developer application setup
- Instagram OAuth
- Webhook verification
- Comment event processing
- Public comment replies
- Private DM delivery
- Real Instagram account testing
- Duplicate event prevention

### V0.3 — Automation dashboard

- Dashboard interface
- Instagram media selection
- Automation rule creation
- Keyword configuration
- Custom comment replies
- Custom DM configuration
- Enable and disable automations
- Activity logs
- Message preview

### V0.4 — Reliability and scalability

- Redis integration
- Background workers
- Durable event processing
- Retry mechanisms
- Idempotency
- Rate limiting
- Dead-letter handling
- Concurrency control
- Failure recovery
- Integration and load testing

### V0.5 — Multi-user SaaS

- User authentication
- Workspace architecture
- Tenant isolation
- Role-based permissions
- Multiple Instagram connections
- User onboarding
- Account deletion
- Cross-tenant security testing

### V0.6 — Billing and monetization

- Subscription plans
- Payment gateway integration
- Verified payment webhooks
- Subscription state management
- Usage tracking
- Plan enforcement
- Payment history
- Admin pricing controls

### V0.9 — Production preparation

- Docker configuration
- CI/CD pipelines
- Staging environment
- Production infrastructure
- HTTPS and domain configuration
- Monitoring and alerting
- Database backups
- Security audit
- Meta App Review preparation
- Privacy policy and terms
- Beta customer testing
- Operational runbooks

### V1.0 — Production release

- Complete release validation
- Required Meta approvals
- Production payment verification
- End-to-end automation testing
- Public customer registration
- Customer support processes
- Infrastructure monitoring
- Incident response procedures
- Rollback procedures
- Production documentation

Do not jump between versions without a justified dependency.

## 13. Development execution rules

Follow these rules throughout the project.

1. Inspect the existing workspace before creating or modifying files.
2. Read existing code and documentation before assuming anything.
3. Do not rebuild working features unnecessarily.
4. Implement features in small, testable increments.
5. Never generate the entire application in a single uncontrolled operation.
6. Use clean, maintainable and typed code.
7. Avoid unnecessary abstractions and dependencies.
8. Do not leave pseudocode, incomplete placeholders or silent TODOs in completed features.
9. Write tests for important business logic.
10. Run relevant tests after implementation.
11. Fix actual errors rather than suppressing them.
12. Verify build and runtime behaviour.
13. Do not invent package names, API endpoints or successful test results.
14. Preserve backward compatibility where reasonable.
15. Ask for permission before destructive operations, production deployments, paid purchases or irreversible changes.
16. Perform routine non-destructive local development independently.
17. Keep all external costs visible.
18. Never claim an integration works without evidence from actual testing.

If API credentials or external approvals are unavailable, build a clearly labelled mock integration for local development and document the remaining real integration steps.

A mock test must never be represented as a successful live Instagram test.

## 14. Documentation and project memory

Maintain these files throughout development:

- `README.md`
- `CLAUDE.md`
- `PROJECT_STATUS.md`
- `ROADMAP.md`
- `CHANGELOG.md`
- `docs/architecture.md`
- `docs/database.md`
- `docs/api.md`
- `docs/security.md`
- `docs/meta-integration.md`
- `docs/deployment.md`
- `docs/testing.md`
- `docs/pricing.md`
- `docs/runbook.md`
- `docs/decisions/`
- `.env.example`

`CLAUDE.md` must contain persistent project instructions, architecture conventions, coding standards and development rules.

`PROJECT_STATUS.md` must contain:

- Current version
- Completed features
- Pending features
- Known bugs
- Current blockers
- Test results
- External approvals required
- Next implementation task

Update these files after each meaningful development milestone.

When a new conversation or coding session begins, read these files before continuing.

Do not depend entirely on conversation memory.

## 15. Teaching requirements

I am learning software engineering, system design and deployment while building this product.

For each significant implementation, briefly explain:

- What we are building
- Why we need it
- How it works internally
- Relevant system design concepts
- Real production challenges
- How it could be discussed in a software engineering interview

Explain concepts using the actual codebase rather than unrelated textbook examples.

Do not let theoretical explanations unnecessarily delay implementation.

## 16. Output after every development session

Provide a concise engineering report containing:

**Current version:**

**Implemented features:**

**Files created or modified:**

**Architecture decisions:**

**Commands executed:**

**Tests executed and actual results:**

**Known issues:**

**Security considerations:**

**Manual actions required from me:**

**Completion criteria:**

**Next task:**

Maintain accurate progress tracking.

Only mark a version as completed after its acceptance criteria have been met.

## 17. Production readiness definition

The application is production-ready only when:

- External users can securely register and log in.
- Authorized Instagram accounts can be connected.
- Customers can configure independent automations.
- Comments trigger the correct automation.
- Custom public replies and DMs work within Meta restrictions.
- Duplicate events do not cause duplicate sends.
- Failed jobs are handled safely.
- Subscription limits are enforced server-side.
- Payment integrations are verified.
- Customer data is properly isolated.
- Required Meta approvals are obtained.
- Security checks pass.
- Database backups and restore procedures are tested.
- Monitoring and error reporting work.
- The application is deployed securely.
- Production end-to-end tests pass.
- Support and incident response procedures exist.

Do not label an application production-ready simply because it runs locally.

## 18. Start now

Begin with the following actions:

1. Read the attached project blueprint completely.
2. Inspect the current workspace.
3. Identify missing, conflicting or outdated requirements.
4. Research current official Meta API documentation.
5. Finalize the initial technology stack.
6. Create the high-level architecture.
7. Create the proposed repository structure.
8. Define V0.1 tasks and acceptance criteria.
9. Create the persistent project documentation.
10. Begin implementing V0.1.

If you have filesystem and terminal access, perform the implementation directly.

If you do not have these capabilities, provide exact file paths, complete code and commands, clearly explaining where each must be executed.

Do not stop after providing a generic roadmap.

Start building the actual application.

Work systematically from V0.1 to V1.0, ensuring that each completed version is functional, tested, documented and ready for the next stage.