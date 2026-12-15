# PaySplit — Demo Video Shot List (3–5 min)

Record with OBS / QuickTime / the browser's built-in recorder. Keep it one
continuous take where possible; cut only between sections. Narrate one line
per beat — the script lines below are suggestions, say them naturally.

**Setup before recording**

- Terminal 1: `cd backend && .venv/bin/uvicorn app.main:app --port 8000`
- Terminal 2: `cd frontend && npm run dev`
- Browser at `http://localhost:5173`, windowed ~1280×800, logged out
- Optional second browser profile for the admin session (so you can switch
  customer ↔ admin without logging out)

---

## 1. Hook + landing (0:00–0:20)

| Beat | Screen | Say |
|---|---|---|
| 1 | Landing page (dark hero) | "PaySplit routes an incoming salary into wallets and transfers automatically, every pay cycle — with a double-entry ledger behind every naira." |

## 2. Register → verify (0:20–0:50)

| Beat | Screen | Say |
|---|---|---|
| 2 | Sign up modal → fill → submit | "Real auth: register with email, password rules enforced." |
| 3 | Backend terminal shows the OTP fallback line → paste code | "Verification codes are emailed via ZeptoMail; in dev they fall back to the server log — the flow is the same." |
| 4 | Dashboard loads (gated until verified) | "Email verification is enforced by the backend, not just the UI." |

## 3. KYC (0:50–1:25)

| Beat | Screen | Say |
|---|---|---|
| 5 | KYC page: choose BVN or NIN | "Nigerian KYC: BVN or NIN plus selfie liveness, through the Dojah adapter." |
| 6 | Enter test BVN `22222222222`, upload/confirm selfie step | "Sandbox identifiers; the adapter is behind a provider port, so the core never imports Dojah." |
| 7 | Approval → virtual salary account appears | "On approval the salary collection account is provisioned through HePaid — account number, bank, copyable." |

## 4. Setup: wallet, beneficiary, rules (1:25–2:20)

| Beat | Screen | Say |
|---|---|---|
| 8 | Destinations → create wallet (e.g. Emergency, target ₦300k) | "Wallets are savings categories with optional targets — informational, not locked." |
| 9 | Add beneficiary → bank + account → name enquiry resolves | "Beneficiaries resolve account names via HePaid's resolve endpoint before saving." |
| 10 | Split Rules → create 20% Emergency + fixed ₦170k Mum, set priorities | "Fixed and percentage rules, priority 1 = highest, one rule per destination — enforced by the API." |

## 5. Money in: salary credit + automatic split (2:20–3:10)

| Beat | Screen | Say |
|---|---|---|
| 11 | Admin session → Manage Users → **Pay salary** → amount → Review → Confirm | "The admin test pay-in (FR-32): the platform operator delivers a salary into the user's account." |
| 12 | Bank Simulator instructions → (show the instructions + account number) | "Provider test mode: funds are sent to the virtual account; the webhook confirms the credit." |
| 13 | Back on customer dashboard → refresh | "The webhook triggers the split automatically — one execution per pay cycle, guaranteed by a unique DB constraint, not by hope." |
| 14 | Dashboard: salary received, allocated, remaining; recent split card | "Wallet allocation is immediate; beneficiary transfers reserve funds, then settle." |
| 15 | Transactions → receipt + CSV/PDF download click | "Receipts and CSV/PDF statements, straight from the ledger." |

## 6. The graded hard parts, quickly (3:10–3:50)

| Beat | Screen | Say |
|---|---|---|
| 16 | Rules → Run Now → pre-confirm review → result badges | "Run Now evaluates only unallocated funds — it can never double-allocate." |
| 17 | (Optional) A rule with more than the remaining balance → result shows *Skipped — Insufficient Funds* | "Fixed rules skip rather than partially fill; the remainder stays in the salary account." |
| 18 | Backend terminal: `pytest` output `27 passed` | "27 tests cover the ledger invariants, the split engine's rounding and idempotency, and the scheduler's no-duplicate guarantees." |

## 7. Admin + scheduler close (3:50–4:30)

| Beat | Screen | Say |
|---|---|---|
| 19 | `/admin` → Overview stat cards | "Admin dashboard: users, verification status, salary paid, recent activity." |
| 20 | Manage Users → user detail tabs (transactions / split / wallets / KYC checklist) | "Full inspection per user, with the KYC checklist and execution history." |
| 21 | One line, over any screen | "A background scheduler backstops missed salary webhooks, reconciles pending transfers against the provider, and sends upcoming-split reminders — every job an idempotent scan." |
| 22 | Landing page | "Deployed on Render + Vercel — link in the README. Thanks." |

**Timing check:** beats 1–15 ≈ 3:10, 16–18 ≈ 40 s, 19–22 ≈ 40 s → **~4:30 total**, inside the 3–5 min window. If you need to trim, cut beat 17 and shorten beat 6.

**Common recording pitfalls**

- Zoom the browser to 110 % so table text is legible in 1080p.
- Keep the backend terminal visible for beats 3, 18 (graders look for real tests running).
- Don't show `.env` values on screen.
