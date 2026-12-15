# PaySplit

> A fintech app that automatically routes a user's incoming salary into multiple destinations — savings wallets and transfers to other people — based on rules the user defines, executed automatically every pay cycle.

**Talent Nation · PaySplit Assessment · Full Stack Engineer**

---

## Status

Scaffold complete — reference docs pulled, data model implemented and tested, dev environments running. Build in progress against a 1-week timebox.

| Area | Status |
|---|---|
| Reference docs (PRD, Scope, Figma notes, HePaid API) | ✅ `docs/` |
| Tool-choice writeup (required deliverable) | ✅ `docs/tool-choice.md` |
| Backend skeleton (FastAPI, config, health, OpenAPI) | ✅ |
| Data model — 16 tables incl. double-entry ledger | ✅ tested |
| Money helpers (integer kobo, floor rounding) | ✅ tested |
| Auth (register / login / OTP verification) | ⏳ next |
| KYC adapter (Dojah: BVN/NIN + liveness) | ⏳ |
| HePaid adapter (virtual account, transfers, webhooks) | ⏳ |
| Split engine + scheduler (idempotent pay-cycle runs) | ⏳ |
| Wallets / beneficiaries / rules API | ⏳ |
| Web UI (Figma: landing, auth, dashboard, rules…) | ⏳ shell ready |
| Admin (users, pay-in testing) | ⏳ |
| Deployment (Render + Vercel) + demo video | ⏳ |

## Architecture

```
paysplit/
├── backend/                 # FastAPI + SQLAlchemy/Alembic + PostgreSQL
│   └── app/
│       ├── main.py          # app factory, CORS, health
│       ├── config.py        # pydantic-settings (env only, never committed)
│       ├── db.py            # async engine/session
│       ├── core/            # security (JWT/bcrypt), money (integer kobo)
│       ├── models/          # users, wallets, beneficiaries, rules,
│       │                    #   double-entry ledger, executions, webhooks
│       ├── services/        # split engine, ledger postings, scheduler   (in progress)
│       ├── adapters/        # PaymentProvider(HePaid), VerificationProvider(Dojah),
│       │                    #   EmailChannel(SMTP) — core never imports vendors
│       └── api/routes/      # auth, kyc, wallets, beneficiaries, rules,
│                            #   splits, transactions, webhooks, admin
├── frontend/                # React 19 + TypeScript + Tailwind 4 + TanStack Query
├── docs/                    # PRD digest, scope, design notes, HePaid guide,
│                            #   tool-choice writeup
└── .env.example             # all secrets live in .env (git-ignored)
```

**Design principles (graded areas):**

- **Double-entry ledger** — every movement posts balanced journal entries; balances are *derived*, never mutated; entries are immutable.
- **Integer kobo everywhere** — no floats; percentage allocations use floor math so allocations can never exceed funds.
- **Idempotency from the DB** — unique constraints on pay-cycle executions, transfer keys and webhook event ids make retries safe by construction.
- **Provider ports** — `PaymentProvider` / `VerificationProvider` interfaces with HePaid/Dojah adapters; split engine, ledger and scheduler are vendor-independent (Scope Appendix B).

## Documentation

| Doc | What it is |
|---|---|
| [`docs/prd.md`](docs/prd.md) | PRD v1.2 condensed — all FRs, business rules, DoD checklist |
| [`docs/scope.md`](docs/scope.md) | Assessment scope, hard parts, evaluation dimensions |
| [`docs/design-notes.md`](docs/design-notes.md) | Figma screen-by-screen extraction (auth → KYC → dashboard → rules) |
| [`docs/hepaid-integration.md`](docs/hepaid-integration.md) | HePaid sandbox API, webhooks, idempotency, status mapping |
| [`docs/tool-choice.md`](docs/tool-choice.md) | **Required writeup** — every tool chosen and why |

## Setup

### Prerequisites

- Python 3.11+, Node 20+
- Free sandbox keys: HePaid test key, Dojah sandbox, SMTP (see `.env.example`)

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # fill in real keys — never commit .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API docs: http://localhost:8000/docs (OpenAPI auto-generated)
- Health: `GET /health`
- Tests: `pytest` (money + ledger invariants)

### Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 — proxies /api → :8000
```

## Testing

```bash
cd backend && .venv/bin/python -m pytest
```

Covered so far: money helpers (floor rounding, bounds), ledger invariants (balanced journals, derived balances, positive-amount constraints).

## Approach

See [`docs/tool-choice.md`](docs/tool-choice.md) for the full rationale.
