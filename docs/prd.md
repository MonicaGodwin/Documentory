# PaySplit — Product Requirements Document (v1.2) — Build Reference

> Source: Talent Nation PRD (Google Doc), condensed to an engineering reference.
> Original: https://docs.google.com/document/d/1UsvaidInrOr8-MqEGXFQdBpvZoyL9EnBXORd4yPBlQM
> Every FR below is "Must have" unless noted. Acceptance criteria abridged; original wording governs.

## 1. Executive summary

PaySplit distributes confirmed salary payments into purpose-based Wallets and external Beneficiaries using user-configured rules. Each eligible user gets a dedicated salary collection account. When salary is confirmed and available, active rules execute in priority order; unallocated remainder stays in the salary account. Launch in Nigeria with KYC and financial controls enforced before restricted transactions.

## 2. Problem / opportunity

Manual salary distribution is effortful and inconsistent. PaySplit combines salary allocation, destination management and payment automation: dedicated virtual account → confirmed salary → rule engine → wallets/beneficiaries → clear traceable records.

## 3. Product goals (metrics)

Signup, email verification, KYC completion, virtual account provisioning, wallet/beneficiary/rule activation, split execution rate, **duplicate execution rate = 0**, reconciliation rate, transfer failure rate, receipt availability, retention, support contact rate.

## 4. Scope

**In v1:** registration + email verification; dashboard after verification; country/phone setup; Nigeria BVN-or-NIN + liveness; international fields configured; restricted actions gated until approved; dedicated virtual salary account; expected salary date; wallets (categories, optional target); beneficiaries; fixed/percentage rules, one rule per destination, priority/edit/pause/delete; reconfigure rule from destination detail; monthly automatic split + Run Now; insufficient-funds/remainder handling; wallet→salary movement where supported; dashboard/summaries; history/detail; receipts; CSV + PDF statements; settings/notification prefs; admin auth/profile; admin visibility into users/verification/salary txns/wallets/beneficiaries/rules/executions; admin-initiated test pay-ins; financial controls, reconciliation, error handling, auditability; transactional email.

**Excluded v1:** linking external personal bank accounts as funding; other incoming payment types; manual external wallet funding; direct external wallet withdrawals; sender-specific/min-salary conditions; weekly/fortnightly schedules; auto-moving remainder; investments/lending; unapproved rails/cross-border.

## 5. End-to-end user journey

1. Register (first/last/email/password/confirm) → 2. Verify email (link or code) → 3. Dashboard / continue onboarding → 4. Profile: country + phone → 5. Identity (BVN or NIN for NG) → 6. Liveness → 7. Financial functionality unlocked → 8. Salary account provisioned → 9. Expected salary date (day 1–31) → 10. Destinations: wallets (optional target) + beneficiaries; save or save-and-create-rule → 11. Split rules: fixed/percentage + priority; one rule per destination → 12. Employer pays into collection account → 13. Confirmed funds → automatic execution by priority → 14. Review allocations, balances, targets; move money back where supported → 15. Transactions, receipts, statements → 16. Profile/security/notifications.

## 6. Functional requirements (FR index with key criteria)

### Registration / onboarding
- **FR-01 Register + verify email.** Required: first, last, email, password, confirm. Validate email; enforce + display password rules; match confirm; safe duplicate handling. Verification link/code: valid & unexpired only; resend rate-limited. No profile setup before verification.
- **FR-02 Dashboard after verification.** Resume onboarding without restarting; dashboard flags incomplete steps; config features allowed pre-KYC; restricted financial actions blocked with clear explanation.
- **FR-03 Profile: country + phone.** Required; format-validated per country.
- **FR-04 Regional identity + liveness.** Nigeria: choose BVN *or* NIN (not both) → submit to provider → provider OTP/step if required → liveness stage (camera permission, retries; pending ≠ approved). KYC status Approved only after all mandatory checks.
- **FR-05 Verification status display.** Statuses: Not started, In progress, Pending review, Action required, Approved, Rejected, Re-verification required. Reflect authoritative provider result; status changes drive eligibility; identity data masked.

### Eligibility / restrictions
- **FR-06 Enforce verification server-side.** Pre-KYC allowed: dashboard, profile/settings, verification status, product guidance, create/edit wallets, beneficiaries, **draft rules**. Pre-KYC blocked (backend-enforced, no API bypass): activate/execute rules, receive via virtual account, external transfers, wallet→salary moves. KYC approval does not bypass balance/limits/payment-auth controls.

### Salary account
- **FR-07 Dedicated virtual account.** Provisioned via approved partner after eligibility+verification; show account name/number/bank; copyable; tied to correct user; funds not available until provider+ledger confirmation; duplicate payment notifications must not create duplicate transactions/executions; correct pending/failure states.
- **FR-08 Expected salary date.** Day 1–31, editable; dashboard shows next expected salary + split date; nonexistent day → last day of month; **expected ≠ received: date arriving alone never triggers a split**; show "salary awaited" if not arrived.

### Wallets / beneficiaries
- **FR-09 Wallets.** Form: name*, category*, target optional, description optional. Categories: Savings, Emergency, Rent, Bills, Education, Travel, Investment, Other. Starts at 0 balance. Two exits: **Save** or **Save + Create Split Rule** (preselected destination). **One rule per destination** — existing rule → reconfigure instead. Edit target. Non-zero balance or pending txns → no silent delete.
- **FR-10 Wallet detail.** Name, category, target+progress (balance/target; informational only, never locks funds), available balance, total allocated, total moved back, pending amounts, linked rule, recent activity + full history.
- **FR-11 Wallet → salary account (Should have, provider-dependent).** Amount input; confirmation shows source/dest/amount/fees; validate balance/pending/eligibility; **internal movement**, not external transfer; idempotent (no double move); unsupported → capability hidden.
- **FR-12 Beneficiaries.** Form: name*, category*, bank*, account number*, account name via lookup (display for confirm), narration optional. Categories: Family, Personal, Rent, Utilities, Education, Bills, Other. Validate via provider lookup; invalid → actionable error. Save or Save+Create Rule. One rule per creation does not initiate transfer; mask account details; critical changes revalidated; **removal never deletes history**.
- **FR-13 Beneficiary detail.** Category, bank, masked account, account name, narration, date added, linked rule; edit/remove; create/reconfigure rule from here; recent transfers + full history with receipts. No internal wallet balance shown.

### Split rules & execution
- **FR-14 Create rule.** Fields: name*, destination type (wallet|beneficiary), destination*, method (fixed|percentage), value*, priority*. Exactly one destination, one method. Prevent second rule for same destination. Preselect when started from destination detail. Review before activation; draft never executes.
- **FR-15 Allocation & priority.** Percentage base = **original confirmed salary, before any rules run** (does not shrink as rules execute). Priority 1 = highest; ascending execution; ties → earlier-created first. User can change priority; list shows order. Priority never overrides KYC/limits/funds. Total allocations ≤ available funds.
- **FR-16 Review & activate.** Show name, destination, category, method, value, priority; explicit activation confirm; validation blocks; KYC/authorization incomplete → block execution with explanation.
- **FR-17 View & manage rules.** List: name, destination, method+value, priority, status; filters All/Active/Paused/Draft; open rule → config + execution history; edit/pause/resume/delete where permitted; delete keeps history; reconfigure from destination detail; blocked rules not shown as fully operational.
- **FR-18 Execute automatic + manual.** *Automatic:* confirmed available salary triggers per pay cycle; active rules only; priority order; **no duplicate execution per salary payment/pay cycle**; check funds/eligibility/limits/permissions; record each rule execution + txn; pending/failed ≠ successful allocation; reconcile provider timeouts before retries. *Run Now:* evaluates active rules vs **eligible unallocated** funds; never allocates same funds twice; pre-confirm review; validated; recorded separately; result shows successful/pending/failed/skipped.
- **FR-19 Insufficient funds & remainder.** Priority order; check against funds remaining after successful allocations; fixed rule runs only if **full** amount available, else **skipped** (record "Skipped — Insufficient Funds" with requested + available), continue with later rules; percentage still computed from original salary but must pass available-funds check; split status: **Successful** (all succeed) / **Partially Completed** (some succeed, some skipped/failed) / **Failed** (none succeed) / **Pending** (awaiting confirmation); remainder stays in salary account, never auto-moved; consistent rounding that never over-allocates.
- **FR-20 Split history.** Per execution: date, salary amount, total to wallets, total to beneficiaries, remaining, status. Detail: each rule, destination, requested vs actual, priority, status, skip reason; pending/failed latest status; related txns/receipts; history survives rule/destination edits.

### Dashboard / transactions
- **FR-21 Dashboard.** Salary account details+balance, salary received over labelled period, total allocated, total wallet balance, salary remaining, next expected salary/split date, recent splits, wallets+balances, recent txns+statuses, verification/setup prompts. Copyable account details; expected labelled as expected; internal allocations ≠ new income; consistent with ledger; pending/failed not shown as successful increases; Run Now when eligible unallocated funds exist.
- **FR-22 Transaction history.** Includes salary received, wallet allocations, beneficiary transfers, wallet→salary moves, fees, refunds/reversals, failed/pending/retrying. Per txn: reference, description, type, category/destination, source, destination, date/time, amount, status. Filter by type/status/destination/date range; search descriptions/references; detail view; receipts for supported completed txns; **CSV + PDF statements**. Failed/reversed remain visible. Duplicate provider events → no duplicate records.
- **FR-23 Detail & receipts.** Reference, type, amount, status, date/time, source, destination, wallet/beneficiary, related rule/execution, provider reference, fees. Failed shows reason; uncertain response ≠ definitive failure. Receipt: reference, amount, date, source, destination, status; reflects authoritative record. Statement totals must reconcile.

### Settings / notifications
- **FR-24 Notification preferences.** Channels: email, push, SMS (as available). Transactional emails: welcome+verify, verification result, salary received, receipt per successful disbursement, failed-transfer alert, monthly split summary. Mandatory vs optional distinguished; no duplicate notifications; PII hygiene; prefs never change financial execution.
- **FR-25 Profile/salary account/settings.** View/update profile, verification status + next steps, copy salary account details, set/edit expected salary date; sensitive changes re-authenticate; account closure preserves financial records.

### Security / ledger / reliability
- **FR-26 Access controls.** Users access only own resources (backend checks on wallets/beneficiaries/rules/accounts/txns); mask sensitive identity/payment details; secrets never in client or ordinary logs; sensitive ops audited; unauthorized attempts rejected.
- **FR-27 Double-entry ledger.** Every movement in ledger; unique reference per transaction; salary receipts / internal allocations / wallet-to-salary / external transfers distinguishable; entries balance; pending/success/failed/reversed represented accurately; **reversals/refunds create new entries, never overwrite history**; balances derived from ledger; history/dashboard/executions consistent; retention per policy.
- **FR-28 Duplicate execution + failures.** Unique reference per salary payment; no duplicate automatic execution; no double processing per pay cycle; **unique idempotency reference per external transfer**; retry must not double-pay; reconcile uncertain outcomes before retry; failed transfers must not leave wrong permanent deductions; record retry attempts/outcomes; delays don't create misleading statuses; full traceability salary → rule → execution → transfer.

### Admin
- **FR-29 Admin auth.** Separate dashboard; admin credentials; forgot/reset password; sessions + access control; admin actions logged; customers cannot reach admin.
- **FR-30 Platform users.** Totals: registered, verified, unverified, total salary paid (confirmed receipts). Searchable user list with verification status. **Only verified users with provisioned salary account selectable for pay-in**; ineligible → clear reason. User detail: profile, verification, salary account, salary txns, wallets, beneficiaries, rules, execution history.
- **FR-31 Inspect configuration.** All salary txns platform-wide with filters; open txn detail + provider reference; per-user wallets/beneficiaries (masked), linked rules (method/value/priority/status), rule execution result (success/pending/failed/skipped + reason); history survives edits/deletes.
- **FR-32 Admin pay-in.** Select eligible user only; review account + active rules first; enter amount; initiate through provider exercising the **real provider event flow**; confirmed pay-in runs same split logic as customer flow; dashboard shows submitted/confirmed amounts, per-rule requested/allocated/destination/status/skip reason, remaining, overall status; each run recorded (user, amount, admin, timestamp, provider ref, result); no implied success before confirmation; test activity isolated to configured provider environment.
- **FR-33 Admin profile.** First/last/phone edit; change/reset password; re-auth for sensitive changes; audit log.

## 7. Core business rules (§9 of PRD)

- Salary collection account = primary funding source; expected date never triggers execution.
- Salary received / allocated / remaining displayed **separately**.
- One destination = one rule; priority ascending (1 highest); ties → earlier-created.
- Percentage base = original confirmed salary (pre-execution).
- Available funds check per rule against remaining; over-allocation impossible.
- Full-amount-or-skip (no partial fills) for fixed rules; record requested + available.
- Successful / Partially Completed / Failed / Pending statuses as defined.
- Remainder stays in salary account.
- Consistent rounding, never exceeds available funds.
- Pending/uncertain transfers reconciled before retry or reuse of funds.
- No duplicate execution per payment or pay cycle.
- Wallets internal; beneficiaries external; wallet target informational; wallet→salary is internal movement; removing destinations never deletes history or redirects rules.
- Run Now uses only unallocated eligible funds; manual ≠ double split.
- Email verification ≠ KYC; KYC Approved only after identity + liveness pass; backend enforces.

## 8. UX requirements (§10)

Dashboard must distinguish expected vs confirmed and not double-count internal allocations. Split rule (instruction) vs split execution (processing) are distinct records. Forms: wallet (name, category, optional target, description → save | save+rule), beneficiary (name, category, bank, account, optional narration, lookup → save | save+rule), rule (name, destination, fixed|percentage, priority, review confirm; preselect from destination; existing rule → reconfigure). Required empty states: no wallets, no beneficiaries, no rules, no salary yet, provisioning pending, salary expected-not-received, no transactions, KYC action required, provider unavailable, split pending/partial/failed, transfer pending/failed, no admin runs. Messages explain what happened + next permitted action.

## 9. Non-functional (§11)

Security/privacy (transit+at-rest, least privilege, masking, biometric retention policy, audit, no client-side secrets, admin isolation); financial reliability (idempotent events, delayed/duplicated/out-of-order provider events, no status regressions after finalisation, reconcile before retry, ledger-consistent, never allocate same funds twice); performance & accessibility (responsive, loading feedback, accessible forms, tables → mobile lists, consistent date/amount formatting, clear status identification); regional adaptability (countries, currencies, KYC fields/providers, rails, limits, fees, virtual accounts, channels, disclosures).

## 10. Dependencies (§12)

NG identity provider, liveness, virtual account provider, salary identification/confirmation, payout provider, wallet-return capability (if offered), operating model, regulatory review, double-entry ledger + reconciliation, email service, receipt/statement generation, admin RBAC.

## 11. Risks (§13, abridged)

Provisioning unavailable; delayed/duplicated salary events (→ unique refs, idempotency, reconciliation); late salary (→ label expected vs confirmed); conflicting rules (→ one rule/destination + priority + skip rules); percentage ambiguity (→ original salary base); insufficient salary (→ skip + record); transfer fails/delays (→ reconcile before retry); wallet-return unsupported (→ confirm before promising); KYC failure (→ accurate statuses, safe retries); eligibility only in UI (→ backend enforcement); ledger mismatch (→ double-entry + reconciliation); target mistaken for locked funds (→ label informational); unauthorized admin (→ restrict access).

## 12. Open decisions before production (§14)

Salary account provider; exact salary-confirmed state; how salary is identified among credits; wallet-to-salary provider support/fees; equal-priority tie-break confirmation; NG KYC code-delivery process; international markets; limits/fees/auth per rail; statement formats.

## 13. Definition of Done (§15) — condensed checklist

- [ ] Register with first/last/email/password/confirm; password rules enforced
- [ ] Email verification reliable; dashboard reachable after it; resume onboarding
- [ ] Country + phone collected; NG BVN-or-NIN + liveness; international fields configured
- [ ] Restricted financial actions backend-blocked pre-verification
- [ ] Eligible users get virtual salary account; details accurate, copyable
- [ ] Expected salary date settable/editable; never triggers split by itself
- [ ] Wallets + beneficiaries categorised; optional target with correct progress
- [ ] Save-only or save-and-create-rule flows; **one rule per destination**
- [ ] Create/view/reconfigure rule from destination detail
- [ ] Fixed + percentage rules with priorities; percentage base = original salary
- [ ] Automatic + Run Now with **no duplicate allocation**
- [ ] Insufficient funds, skips, remainder handled as documented; remainder stays in salary account
- [ ] Wallet→salary movements recorded accurately (if supported)
- [ ] Dashboard consistent: salary, allocation, balances
- [ ] Full transaction history, statuses, traceable references; details + receipts downloadable
- [ ] CSV + PDF statements; totals reconcile
- [ ] Destination detail pages correct (info, linked rule, activity)
- [ ] Transactional emails for agreed events
- [ ] Admin: sign-in, password reset, profile; users + verification + salary totals; inspect txns/destinations/rules/outscomes; pay-in only for eligible users; runs traceable + accurately represented
- [ ] Double-entry ledger accurate/auditable; duplicates, timeouts, failures, reversals safe
- [ ] Security, access control, privacy, reconciliation complete
- [ ] All Must-have FRs pass functional/integration/e2e tests
