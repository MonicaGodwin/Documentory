# PaySplit

> A fintech app that automatically routes a user's incoming salary into multiple destinations — savings wallets and transfers to other people — based on rules the user defines, executed automatically every pay cycle.

**Talent Nation · PaySplit Assessment · Full Stack Engineer**

---

## Status

Build in progress against a 1-week timebox.

| Area | Status |
|---|---|
| Reference docs (PRD, Scope, Figma notes, HePaid API) | ✅ `docs/` |
| Tool-choice writeup (required deliverable) | ✅ `docs/tool-choice.md` |
| Data model — 16 tables incl. double-entry ledger | ✅ tested |
| Auth (register / login / OTP email verification) | ✅ |
| KYC adapter (Dojah: BVN/NIN lookup + selfie liveness) | ✅ |
| HePaid adapter (virtual accounts, transfers, webhooks) | ✅ |
| Split engine (idempotent pay-cycle runs, skip/refund logic) | ✅ tested |
| Wallets / beneficiaries / rules / splits / transactions API | ✅ 30+ endpoints |
| Web UI (landing, auth, dashboard, rules builder, KYC, settings) | ✅ |
| Admin dashboard (overview, manage users, FR-32 pay-ins, user detail) | ✅ |
| Scheduler (pay-cycle backstop, transfer reconcile, reminders) | ✅ tested |
| Deployment (Render + Vercel) + demo video | ⏳ in progress |

## Architecture

```
paysplit/
├── backend/                 # FastAPI + SQLAlchemy (async) + PostgreSQL/SQLite
│   └── app/
│       ├── main.py          # app factory, CORS, router wiring, health
│       ├── config.py        # pydantic-settings (env only, never committed)
│       ├── db.py            # async engine/session
│       ├── core/            # security (JWT/bcrypt), money (integer kobo)
│       ├── models/          # users, wallets, beneficiaries, rules,
│       │                    #   double-entry ledger, executions, webhooks
│       ├── services/        # split engine, ledger postings, notifications, crypto
│       ├── adapters/        # PaymentProvider(HePaid), VerificationProvider(Dojah)
│       │                    #   — core never imports vendors (Scope Appendix B)
│       └── api/routes/      # auth, kyc, wallets, beneficiaries, rules,
│                            #   splits, transactions, dashboard, webhooks
├── frontend/                # React 19 + TypeScript + Tailwind 4 + TanStack Query
├── docs/                    # PRD digest, scope, design notes, HePaid guide,
│                            #   tool-choice writeup
└── .env.example             # all secrets live in .env (git-ignored)
```

**Design principles (graded areas):**

- **Double-entry ledger** — every movement posts balanced journal entries; balances are *derived*, never mutated; entries are immutable.
- **Integer kobo everywhere** — no floats; percentage allocations use floor math so allocations can never exceed funds.
- **Idempotency from the DB** — unique constraints on pay-cycle executions, transfer keys and webhook event ids make retries safe by construction.
- **Provider ports** — `PaymentProvider` / `VerificationProvider` interfaces with HePaid/Dojah adapters; split engine, ledger and scheduler are vendor-independent.

## Documentation

| Doc | What it is |
|---|---|
| [`docs/prd.md`](docs/prd.md) | PRD v1.2 condensed — all FRs, business rules, DoD checklist |
| [`docs/scope.md`](docs/scope.md) | Assessment scope, hard parts, evaluation dimensions |
| [`docs/design-notes.md`](docs/design-notes.md) | Figma screen-by-screen extraction (auth → KYC → dashboard → rules → admin) |
| [`docs/hepaid-integration.md`](docs/hepaid-integration.md) | HePaid sandbox API, webhooks, idempotency, status mapping |
| [`docs/tool-choice.md`](docs/tool-choice.md) | **Required writeup** — every tool chosen and why |

## Setup

### Prerequisites

- **Python 3.11+** and **Node 20+**
- Git clone:
```bash
git clone https://github.com/MonicaGodwin/PaySplit-.git
cd PaySplit-
```
- Free sandbox keys (optional for first run): HePaid test key, Dojah sandbox, ZeptoMail SMTP — see `.env.example`

### Terminal 1 — Backend (FastAPI)

```bash
cd backend
python3 -m venv .venv

# macOS / Linux
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# create your env file, then fill in keys (see table below)
cp ../.env.example ../.env

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API + Swagger docs → **http://localhost:8000/docs**
- Health check → http://localhost:8000/health
- Tests: `pytest` (from `backend/`)

### Terminal 2 — Frontend (Vite)

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 — proxies /api → :8000
```

Open **http://localhost:5173** — everything runs through this one URL.

### Environment variables (`.env` at repo root)

| Variable | Local dev value |
|---|---|
| `SECRET_KEY` | any long random string (JWT + identifier encryption) |
| `DATABASE_URL` | leave default — SQLite, no Postgres needed locally |
| `HEPAID_SECRET_KEY` | your `hp_test_sk_…` key (HePaid console) |
| `HEPAID_WEBHOOK_SECRET` | `whsec_…` (HePaid console → Webhooks) |
| `DOJAH_APP_ID` / `DOJAH_SECRET_KEY` | Dojah sandbox credentials |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | Brevo SMTP credentials (local dev) |
| `BREVO_API_KEY` | Brevo **API key** (Settings → SMTP & API → API keys) — required on Render free tier, which blocks SMTP ports; email then goes over Brevo's HTTPS API |

Without keys the app still runs: auth works (OTP email falls back to the server log), provider calls fail gracefully with clear error messages.

### VS Code tips

- Open a second terminal with `` Ctrl+` `` — backend and frontend run side by side
- Python extension: open `backend/` and it auto-selects `.venv`
- `.env` is git-ignored — never commit it

### Troubleshooting

| Symptom | Fix |
|---|---|
| Port already in use | `lsof -i :8000` (or `:5173`) and stop the process, or change ports |
| No OTP email in dev | Read the 6-digit code from the backend terminal log (fallback line) |
| Frontend can't reach API | Start uvicorn first; the Vite proxy expects `:8000` |
| `ModuleNotFoundError: app` | Run uvicorn from inside `backend/` with the venv activated |

## Testing

```bash
cd backend && .venv/bin/python -m pytest
```

27 tests covering: money helpers (floor rounding, bounds), ledger invariants (balanced journals, derived balances, positive-amount constraints), auth flow (register → OTP → verify → gates), split engine (percentage base, insufficient-funds skips, duplicate-run prevention, refund-on-failure, pending reservation), scheduler jobs (once-per-cycle backstop, idempotent transfer reconcile, de-duplicated reminders), and an end-to-end API journey.

Tests run against `backend/paysplit_test.db` (set in `tests/conftest.py`) — they can never wipe your dev database.

## Deployment (Render + Vercel)

Both tiers run on free plans. The backend needs a public HTTPS URL so HePaid
webhooks can reach it; the frontend is a static build.

### 1. Backend → Render

1. Push the repo to GitHub.
2. Render → **New → Blueprint** → select this repo → it reads [`render.yaml`](render.yaml)
   (creates `paysplit-api` web service + free Postgres).
3. In the service's **Environment**, fill the keys marked `sync: false`:
   `HEPAID_SECRET_KEY`, `HEPAID_WEBHOOK_SECRET`, `DOJAH_APP_ID`,
   `DOJAH_SECRET_KEY`, `SMTP_USERNAME`, `SMTP_PASSWORD`.
   `SECRET_KEY` is auto-generated; `DATABASE_URL` comes from the blueprint.
4. Deploy → note the URL, e.g. `https://paysplit-api.onrender.com`
   (health: `/health`, Swagger: `/docs`).
5. HePaid console → Webhooks → set URL to `https://<your-render-url>/webhooks/hepaid`
   with the signing secret from the brief.

`db.py` normalises Render's `postgres://…` URL to the `postgresql+asyncpg://`
driver automatically, and the app self-bootstraps on start (schema sync +
admin seed `admin@paysplit.dev` — change `Admin123!` after first login).

### 2. Frontend → Vercel

1. Vercel → **New Project** → import the repo → set:
   - **Framework:** Vite
   - **Build command:** `npm run build` (root of `frontend/`)
   - **Output directory:** `dist`
2. Edit [`frontend/vercel.json`](frontend/vercel.json) and replace
   `https://paysplit-api.onrender.com` with your Render URL — this rewrite
   proxies `/api/*` to the backend so the browser stays same-origin.
3. Deploy → open the Vercel URL: register, verify (OTP falls back to the
   backend log), and use the app end to end.

### 3. Smoke checklist after deploy

- `GET <render>/health` → `{"status":"ok"}`
- Frontend register → login → dashboard
- Admin: `/admin` → `admin@paysplit.dev` / `Admin123!`
- `POST <render>/webhooks/hepaid` returns 401/400 for a bad signature (endpoint live)

## Approach

See [`docs/tool-choice.md`](docs/tool-choice.md) for the full rationale.
