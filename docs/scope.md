# PaySplit · Assessment Project Scope (v0.1 Draft)

> Source: Talent Nation — Project Scope document (Google Doc, copied here as build reference).
> Original: https://docs.google.com/document/d/1q6TDxvXVgaL7TXoS0pa1--2LTcRIdUVRk9yKwuHOMUs

## 1. About this document

Scopes PaySplit, a shared assessment product used to evaluate engineers, designers, and PM/delivery roles. Simple to describe, deliberately hard to build well: difficulty is concentrated where senior judgment shows — **money correctness, security, integrations, and automation**.

## 2. The product

PaySplit automatically routes incoming salary into multiple destinations — savings, obligations, transfers to other people — based on user-defined rules, executed automatically every pay cycle.

Example: user earns 600,000 monthly → 10% tithe, 100,000 to mother, 50,000 to brother, save 200,000. Each pay cycle PaySplit splits and disburses automatically with a precise record of every movement.

Web app + mobile app, sharing one backend API.

## 3. Identity verification (KYC)

- KYC gates money movement: set up rules while unverified, cannot disburse until complete. Tiered limits expected.
- **Nigeria path:** NIN and/or BVN verification + liveness/selfie via a Nigerian provider sandbox (Dojah, Smile ID, Prembly).
- **International path:** global provider (Stripe Identity, Persona, Didit, Sumsub).
- One interface behind both: single verification model/status; region router selects the adapter. Split engine, ledger and scheduler stay provider-agnostic (Appendix B).

## 4. Functional scope (full surface)

- **Authentication.** Sign up / sign in (email+password or OTP), sessions, password reset; MFA bonus.
- **KYC.** Identity + liveness via real provider sandbox, gating disbursement.
- **Income source.** Simulate incoming salary via payments sandbox (pay-in).
- **Wallets & beneficiaries.** Savings wallet; beneficiaries (people/businesses) with payout details.
- **Split rules.** Fixed and/or percentage, order/priority; validate against income; remainders and rounding.
- **Automatic execution.** Monthly pay cycle + manual "run now"; disburse via sandbox transfers; move to savings.
- **Ledger & history.** Double-entry ledger; per-transaction status (pending/success/failed/retrying); statements and reconciliation.
- **Dashboard.** Balances, next scheduled split, recent activity, verification status.
- **History & search.** Paginated, filterable, per-transaction detail.
- **Notifications & email.** In-app + email on executions, failures, verification (§6).
- **Settings.** Profile, security, managing beneficiaries/wallets/rules.

## 5. The hard parts (what is really graded)

| Area | What correct looks like |
|---|---|
| Allocation engine | Fixed + percentage compose correctly; deterministic order; defined remainder/rounding rules; rejects over-allocation; handles insufficient funds gracefully. |
| Money representation | Integer minor units (kobo/cents); no floating point; explicit currency. |
| Double-entry ledger | Balanced entries (debits = credits); balances derived, not mutated; immutable, auditable. |
| Scheduling | Reliable pay-cycle scheduler + manual trigger; missed-run handling; no duplicate runs per cycle. |
| Idempotency & retries | Idempotent transfers; webhooks reconcile async status; no double-disbursement under retry/concurrency. |
| Reconciliation | System state vs provider record of truth; mismatches detected and surfaced. |
| Security | AuthN/AuthZ; PII protected; secrets never in client or repo; input validation; least privilege; audited sensitive actions. |

## 6. Cross-cutting requirements (graded)

- **Notifications.** In-app + email: verification approved/rejected, split executed (full/partial), transfer failed/retrying, insufficient funds, upcoming scheduled split, new-login/security alerts. Push/SMS optional.
- **Transactional email.** Welcome/verify, verification result, receipt per disbursement, failed-transfer alerts, monthly split summary. (Free: Resend, Brevo, SendGrid, Mailtrap, Mailgun, Postmark — we use ZeptoMail SMTP per brief.)
- **Receipts & statements.** Downloadable receipts; CSV/PDF statements.
- **Audit log.** Who did what when: rule changes, disbursements, verification, logins.
- **Observability.** Structured logging, error tracking (Sentry free tier), health checks.
- **All UI states.** Default, empty, loading, error, success; graceful provider/network failure handling.
- **Accessibility.** WCAG 2.2 AA (web + mobile).
- **Localization & currency.** Correct formatting, integer minor units, timezone-aware scheduling.
- **Rate limiting & abuse protection.** Auth and sensitive endpoints.
- **Data & privacy.** User data export; PII hygiene; no sensitive data in logs.
- **Tests & docs.** Meaningful automated tests; clear README/setup; OpenAPI-documented API.

## 7. Platforms & who builds what

One backend API, two frontends.

| Role | Surface |
|---|---|
| Frontend | Web UI against provided API |
| Backend | API + engine (auth, KYC, split engine, ledger, scheduler, transfers, webhooks) |
| Mobile | Mobile app against provided API |
| **Full Stack** | **Both web + backend, integrated end to end — the complete product** |
| UI/UX | Full web + mobile experience |

## 8. What we provide vs. candidates provide

- **Talent Nation provides:** canonical OpenAPI contract + hosted reference sandbox (for Frontend/Mobile/QA roles); design brief/brand assets.
- **Candidates provide:** their own API (Backend/Full Stack), free sandbox accounts for every third party, own hosting. No Talent Nation keys issued — resourcefulness is part of the test.
- The OpenAPI contract is the single source of truth for the API.

## 9. Constraints & rules

- Free tools only; no paid subscriptions.
- Real sandbox integrations (auth, KYC, payments, bank-linking) — **not mocked**; core engine fully built.
- No real money: all transfers in provider test mode.
- **Tool-choice writeup required** — architecture and reasoning are graded.
- Goals, not step-by-step instructions.

## 10. Timebox

**Full Stack Engineer: 1 week (5–7 days).**

## 11. Role coverage — Full Stack

**Deliverable:** the complete product: web + backend + all integrations, end to end.
**Assessed on:** breadth, integration, system design, trade-offs, correctness and security throughout.

## 12. Submission requirements

- Code repository with clear README (setup, architecture overview, how to run).
- Working deployment (live URL) on a free host.
- Short demo video (3–5 minutes).
- **Tool-choice writeup (required).**

## 13. Evaluation dimensions

- **Correctness** — right thing incl. hard money logic and edge cases.
- **Craft & clean code** — structure, readability, maintainability, consistency.
- **Security & robustness** — auth, PII, secrets, failures, retries, abuse.
- **Integration quality** — real sandboxes wired correctly, reconciliation, error handling.
- **Judgement & communication** — tool choices, trade-offs, documentation, writeup.

## Appendix A — Free verification & payment sandboxes

| Capability | Nigeria | International |
|---|---|---|
| KYC (identity + liveness) | Dojah, Smile ID, Prembly | Stripe Identity, Persona, Didit, Onfido, Sumsub, Veriff |
| Pay-in & transfers | Paystack, Flutterwave, Mono/Okra | Stripe, PayPal, Wise Platform, Square, Adyen |
| Hosting / database | Supabase, Neon, Render, Railway, Vercel, Netlify | same |

## Appendix B — Provider-agnostic architecture (graded)

Isolate every third party behind a small interface; core logic never imports a vendor SDK:

- **Verification port:** `VerificationProvider` — `startKyc()`, `getStatus()`, `handleWebhook()` (Nigeria adapter / international adapter behind it).
- **Payments port:** `PaymentProvider` — `payIn()`, `transfer()`, `handleWebhook()`.
- **Region router** selects the adapter from user country/account type.
- **Normalized model:** one internal verification/transfer record and one status set (`pending / in_review / approved / rejected`; `pending / success / failed / retrying`).
- **Vendor-independent core:** split engine, double-entry ledger, scheduler never import a specific provider SDK.
