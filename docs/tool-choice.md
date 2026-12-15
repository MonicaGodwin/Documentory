# PaySplit — Tool-Choice Writeup (required deliverable)

> The tools, sandboxes, platforms, languages and frameworks used, and why each was chosen.

## Summary table

| Layer | Choice | Why |
|---|---|---|
| Language | **Python 3.12** (backend), **TypeScript** (frontend) | Python for money logic: strict typing with Pydantic, mature testing, no float ambiguity when we enforce integer minor units. TS for the UI because the Figma is component-heavy and TS catches shape errors at compile time. |
| Backend framework | **FastAPI** | Async (webhooks, provider calls), Pydantic validation at the boundary (every amount validated as integer kobo), automatic **OpenAPI** spec (the assessment requires a documented API), mature ecosystem. |
| Validation | **Pydantic v2** | Built into FastAPI; schemas double as request/response contracts; money fields typed as `int` with explicit kobo semantics. |
| ORM / migrations | **SQLAlchemy 2.0 + Alembic** | Declarative typed models, transactional integrity for ledger writes, Alembic gives versioned schema history from commit one. |
| Database | **PostgreSQL** | The ledger needs real constraints: `CHECK (amount > 0)`, unique indexes for idempotency, `SELECT … FOR UPDATE` row locking to prevent concurrent double-allocation, numeric precision. SQLite can't be trusted for the graded money correctness. |
| Auth | **JWT (access+refresh) + passlib/bcrypt** | Stateless sessions suit a SPA; bcrypt for password hashing; short-lived access token + rotating refresh; email-verification codes and password resets as signed, single-use tokens. Rate-limited endpoints. |
| Payments | **HePaid** (given in brief, test mode) | One API for virtual accounts (salary collection), transfers (beneficiaries), name enquiry, and signed webhooks — with idempotency keys built in. Implemented behind our `PaymentProvider` port (Appendix B). |
| KYC | **Dojah** (Nigeria sandbox) | NV.1/NIN + BVN verification and liveness in one Nigerian provider the brief suggests; behind our `VerificationProvider` port with a region router so the core never imports it. |
| Email | **aiosmtplib → ZeptoMail SMTP** (credentials given) | Transactional email is a graded requirement (verify, receipts, failures, monthly summary). Plain SMTP from the brief keeps it free; wrapped in a `NotificationChannel` interface so it's swappable. |
| Scheduler | **APScheduler** (persistent SQLAlchemy job store) | Monthly pay-cycle + missed-run catch-up in one process — no Redis/Celery infra on free hosting. **Duplicate-run safety comes from the DB** (unique `(user_id, pay_cycle)` execution row), not from the scheduler. |
| Frontend | **React 18 + Vite + TypeScript** | Fast dev/build, matches Figma screens as component tree; Vite output deploys statically to Vercel. |
| UI | **Tailwind CSS + shadcn/ui** | Fidelity to the Figma (dark landing, white cards, blue primary) without building a design system from scratch; accessible primitives (dialogs, tabs, forms) for WCAG 2.2 AA. |
| Data fetching | **TanStack Query** | Loading/empty/error states on every screen (graded), caching, optimistic updates for rules/wallets. |
| Charts | **Recharts** | Cash-flow chart + allocation donut from the Figma; React-native API. |
| Testing | **pytest** (+ httpx ASGI client) | Unit tests for the allocation engine and ledger invariants are the highest-value tests in this assessment; API tests through FastAPI's ASGI interface without network. Frontend: Vitest for critical components. |
| Hosting — backend | **Render** (web service + free Postgres) | Free tier, **public HTTPS URL** (HePaid webhooks refuse localhost), managed Postgres with backups. Railway was rejected: free tier discontinued. |
| Hosting — frontend | **Vercel** | Free static hosting, preview deploys, custom domain support. |
| Error tracking | **structlog** (structured JSON logs) first; Sentry free tier if time allows | Graded "observability": structured logs with request/execution ids; Sentry optional polish. |
| Secrets | **.env + pydantic-settings**, committed `.env.example` only | Brief hints secrets must be secured, never in client or repo. Server holds HePaid secret key + Dojah + SMTP; browser only ever sees our API. |

## Sandboxes & accounts (all free)

| Purpose | Provider | Mode |
|---|---|---|
| Payments (virtual accounts, transfers, name enquiry, webhooks) | **HePaid test** (`hp_test_sk_…`) | Test — gateways' sandboxes, no real money |
| KYC — BVN/NIN + liveness | **Dojah** sandbox | Test |
| SMTP (transactional email) | **ZeptoMail** (supplied) | Test/sandbox sending |
| Local webhook testing | **tunnel** (e.g. cloudflared/ngrok free) or Render URL | Dev |

## Key architectural decisions

1. **Provider ports (Appendix B).** `PaymentProvider` and `VerificationProvider` protocols with HePaid/Dojah adapters; region router picks the KYC adapter; split engine, ledger and scheduler import neither.
2. **Double-entry ledger as the source of truth.** Balances are derived (`SUM(debits/credits)` per account), never mutated. Every movement = balanced journal entries under one unique reference.
3. **Integer kobo everywhere.** API, DB (`BIGINT`), engine and UI formatting. Percentages computed against the *original* salary, rounded with a documented rule that never over-allocates.
4. **Idempotency from the database.** Unique constraints on salary-payment execution, transfer idempotency keys, webhook event ids — retries are safe by construction, not by hope.
5. **APScheduler over Celery.** One free instance, persistent job store, and correctness enforced by DB uniqueness — simpler ops, same guarantees.
6. **Monorepo.** `backend/` + `frontend/` + `docs/` in one repository so the README, design notes, and writeups travel with the code.
