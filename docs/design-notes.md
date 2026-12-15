# PaySplit — Figma Design Notes

Source: Figma file "PaySplit" (screens pasted into chat by user).
Stack: FastAPI + React/TS + Tailwind + shadcn/ui.

## Design language (observed)

- **Dark theme** landing page: near-black background, white text, blue accent (#2563EB-ish primary buttons, light blue highlights).
- **Modals**: white cards, rounded corners, centered over dimmed dark landing page, with logo mark (black circle with white swoosh/check), X close top-right.
- Primary CTA buttons: full-width, blue, rounded.
- Typography: bold sans headlines ("We automate salary partitions that ignite financial clarity."), small UI labels.
- Cards/panels: white with subtle borders on light screens; dark cards on landing hero.

## Screens

### 1. Landing Page (frame: "Landing Page")
- Header: logo left ("PaySplit"), nav (How it works, Blog, Contact), "Log in" ghost + "Get Started" blue button right.
- Hero: big headline left; dashboard mockup image right.
- Badge row: "App Store" and "Google Play" pill buttons.

### 2. Auth modal — Sign in (frame: "Modal")
- Title: "Welcome back!" / sub: "Thanks for coming back to PaySplit."
- Fields: "Enter your email", "Enter password" (with show/hide eye).
- "Remember for 30 days" checkbox left; "Forgot password?" link right.
- CTA: "Continue" (blue, full width).
- Footer: "Don't have an account? Sign up".

### 3. Auth modal — Sign up (frame: "Modal")
- Title: "Create an account" / sub: "Create an account to start automating your salary splits."
- Fields: First name | Last name (side by side), "Enter email", "Enter password" (eye toggle).
- CTA: "Continue".
- Footer: "Already have an account? Log in".

### 4. Auth modal — Email verification (frame: "Modal")
- Title: "Please check your email" / sub: "We sent a code to paul@talentnation.ai".
- 6-digit OTP boxes (sample: 1 8 4 2 6 8).
- "Didn't receive a code? Resend" link.
- CTA: "Continue".

### 5. Welcome / onboarding modal (frame: "Modal")
- Big blue circle check icon.
- Title: "Welcome to PaySplit, Paul"
- Sub: "Your journey to financial freedom starts today — let's set up your account."
- Checklist card:
  - ✅ "Profile & Identity Verification" — "Verify your identity" (done/step 1)
  - "Setup Checklist" — "Set up your first split" (step 2)
- Buttons: "Go to dashboard" (ghost) + "Continue setup" (blue).

### 6. KYC flow (frame: "KYC") — 5 states

**App shell (authenticated):** top nav — logo left; center nav: **Dashboard · Transactions · My Wallets · Split Rules**; right: search icon, notification bell, avatar + name ("Paul").

**Page: "Complete KYC"** — subtitle "Finish verifying to start" (unverified banner). Layout: left vertical stepper, right form panel. "Skip for now" link top-right (KYC gates disbursement, not setup).

- **Step 1 — Profile Basics**
  - "Provide basic information to start verification and to help us process your account."
  - Country dropdown: **Nigeria** (with flag)
  - Mobile Phone Number: `+234 • ••• ••• •••` formatted input
  - Note: "We'll use this number for verification and messages about your account."
  - CTA: **Continue**
- **Step 2 — Identity Verification** ("Select Verification Region")
  - "Choose the verification method that corresponds to your country."
  - Two provider radio cards: **Verify with BVN** (Bank Verification Number) / **Verify with NIN** (NIMC — National Identity Number)
  - Selected card reveals input: 11-digit BVN/NIN field + helper text ("The BVN confirms your identity. We'll use it for verification and to help us process your account.")
  - CTA: **Verify BVN** (or Verify NIN)
  - Sub-state: **OTP challenge** — "Verify BVN" with 6-digit code boxes (bank OTP sent to phone)
- **Step 3 — Biometric Liveness**
  - "Check and position your face within the frame."
  - Circular camera frame with live face preview; caption "Position face inside the frame"
  - CTA: **Take shot**
- **Completion modal**
  - Blue circle check: **"Identity Approved!"** / "You're verified! You now have full access to PaySplit features."
  - CTA: **Continue to Setup Checklist**

**Stepper labels:** Profile Basics → Identity Verification → Biometric Liveness.

### 7. Setup Checklist — "Configure your Salary Partitions" wizard (frame: "Setup checklist")

Modal over the dashboard. Subtitle: "Complete these steps to start using the app."
**4-step stepper: 1 Basic Details → 2 Salary Profile → 3 Add Split Rules → 4 Create Wallets**
(Note: screen order below shows wallet creation appearing before the split rule in some states — confirm exact step order.)

- **Step: Basic Details — "Salary Source Details"**
  - Institution (dropdown, e.g. employer/bank)
  - Expected Salary Amount (input, e.g. ₦4,875,000)
  - Expected Salary Day of Month (dropdown, e.g. "1st")
  - Buttons: **Skip** (ghost) · **Next**
- **Step: Salary Profile** — dimmed/submitting variant of the salary source form (validation/error state with red helper text on amount field)
- **Step: Create Your Wallet**
  - Wallet Name (e.g. "School Fees")
  - Wallet Category (dropdown: Emergency, …)
  - Select Target Amount (Optional) — ₦ input
  - Wallet Type (dropdown: Save, …)
  - "Is this Wallet Shared?" — green toggle Yes/No
  - Buttons: **Go Back** · **Next**
- **Step: Create Your First Split Rule**
  - Rule Name (e.g. "Tithe")
  - Split To (dropdown — wallet vs beneficiary; variant shows "Send to Beneficiary" card with bank-transfer icon)
  - Wallet or Beneficiary Name (Optional) — e.g. "Emergency Fund"
  - Recipient's Bank (Optional) — dropdown (beneficiary variant)
  - **Choose Amount Type**: two selectable cards — **"Use Percentage of Income"** | **"Use Exact Amount"**
  - Amount input (₦) — e.g. ₦100,000
  - Buttons: **Go Back** · **Save & Continue** → final: **"Complete Setup & Go to Dashboard"**

### 8. Dashboard (visible behind wizard)

- Greeting header: **"Good Afternoon, Paul"**, date "Nov 20, 2026", "New" badge, primary button top-right (likely "New Split" / "Add Rule")
- Stat cards row: **Next Salary** card (₦650,000), other summary cards (₦5,000,000 etc. — blurry), donut chart card **"Total … ₦0"** (allocation breakdown)
- Lower section: **"Recent Salary Splits"** table — columns: split name, period (e.g. "15 Oct '26 – 14 Nov '26", "01 Nov '26 – 31 Dec '26"), status badges (green = Completed), amount columns (₦50,000 / ₦100,000 / ₦500,000)
- Right rail: wallet cards (partially visible)

**⚠️ To confirm with user:** exact stepper order, the blurry field labels in "Salary Profile" state, and the stat-card labels.

### 9. Dashboard (frame: "dashboard") — full spec

**App shell header:** logo "PaySplit" · nav: **Dashboard · Transactions · Destination · Split Rules** · search · bell · avatar → dropdown.

**Dark hero band:**
- Greeting: **"Good Afternoon, Paul!"** + full date ("Saturday, December 20th, 2025")
- Floating **Notification card**: "Split ₦47,500 to Emergency wallet account…" + "View >"
- Buttons: **Export** (ghost, download icon) · **Create Wallet** (blue)

**Stat cards (4):**
| Card | Value | Sub |
|---|---|---|
| Salary Account Balance | ₦850,000 (eye toggle) | "****2343 · Paul Clarke" + **View Account Details** link |
| Split Allocation | ₦612,500 | "5 rules running" · green "+72% of Salary" |
| Total in Wallets | ₦1,610,000 | "4 Active wallets" · "+ Target wallets" |
| Expected Next Split Run | Nov 25, 2026 | Fund Status badge: **Unfunded** (red) |

**Salary Allocation & Split Cash Flow** — big number ₦850,000 + delta ("−18% from last month"); legend **Wallets / Beneficiaries**; date-range dropdown ("Dec 01 – Dec 09"); line/bar chart, x-axis Jun 25 → Feb 26; hover tooltip: "December 05, 2025: +₦325,500 / +₦150,000 / −₦450,000"

**Salary Partition** (right of chart) — "See rules >"; donut: center **"Salary Remaining ₦237,500"**; below: ₦477,500 **Wallets** › · ₦135,000 **Beneficiaries** ›

**Recent Activity & Splits** — search box; tabs: **All Transactions · Wallets · Beneficiaries**; table cols: Destination/Rule · Category · Date · Status · Amount. Rows e.g. "Dec Trip Fund Wallet | Savings | Nov 25, 2025 | **Success** | −₦60,000" and "+₦150,000". Footer: "Showing 5 of 7 activity entries" + **View Full Ledger >**

**Wallets panel** (right rail) — list cards: icon + name + category + balance: "Dec Trip Fund · Savings · ₦220,000", "Emergency Buffer · Emergency", "Wealth Rocket"

**Profile dropdown:** avatar + "Paul Clarke · Tier 2"; **Account Number 1029384756** (copy icon); Account Name: Paul Clarke; Bank: **Providus Bank / PaySplit** (dedicated account provider!); buttons **Log Out** · **View Profile**

**Sign-out modal:** "Sign out of PaySplit? — If you sign out, you'll need to sign in again to access your account." · Cancel / Sign out

**Empty state (new user):**
- Onboarding banner: **"Complete Onboarding — Verify your account to unlock splitting and get a dedicated account number"** + button "Complete Onboarding →"
- All stats ₦0.00 / "—" / Fund Status Unfunded
- Recent Activity: "No activity yet — Activity will be displayed here."
- Wallets: "No wallet yet — You have no wallet to display yet." + **Create Wallet**
- **Setup progress panel**: "Complete your account setup — 34%" progress ring; checklist: ① Signup Account ✓ Done · ② Complete KYC ("Verify using a government-issued ID") **Start** · ③ Setup Checklist ("Add salary source and set your first rule") **Start**

### 10. Transactions page (frame: "Transactions")

- Breadcrumb: Dashboard / Transactions. Top-right: **Export Statement CSV** (blue button).
- Card: **"Transaction & Splits History"** — search box + segmented filter **All · Wallet · Beneficiary**.
- Table columns: ☐ checkbox · **Reference** · **Destination** · **Category** · **Date** · **Status** · **Amount** · › chevron (row opens details).
- Reference format: `PAY-YYYYMMDD-9901` (same ref groups the split's movements).
- Rows: mixed destinations — "Dec Trip Fund Wallet (Savings)", "Transfer to Funke Adebayo (Food & Drinks)", "Transfer to Glory Adebayo (Family Support)", "Emergency Buffer Wallet (Emergency)", **"Transfer from Talent Nation (Salary)"** with **+₦50,000 green** (pay-in), outbound **−₦50,000 red**.
- Status: **Success** (green badge); other badges visible in blurred bg (likely Pending/Failed variants).
- Footer: "Showing 10 of 2,045 activity entries" + pagination (1 2 3 4 5 … 10).

**Transaction Details — right slide-over drawer (X close):**
- "Total Disbursed Amount" hero: **₦150,000** + green **Success** badge
- Rows: Recipient/Destination: **Emergency Buffer** · Destination Type: **Wallet** · Timestamp: **Oct 25, 2026 @ 09:00 AM** · Settlement Reference: **Ref: PAY-20261025-9901**
- Bottom: **Export** button (receipt download)

### 11. Destinations page (frame: "Destinations") — tabs: Wallets · Beneficiary

**Tab: Wallets** — "+ Create Wallet" button.
Wallet cards (grid of 3): icon + name + category badge + big balance, **target progress bar** ("Target: ₦300,000" + % and slider knob), "Created: Dec 13 2026" + **View wallet →**
 e.g. Dec Trip Fund · Savings · ₦220,000 · 30% | Emergency Buffer · Emergency · ₦220,000 | Wealth Pocket · Investment · ₦220,000 · 80%

Below: **All Wallet Activity** — search + filter **All · Money in · Money out**; table (Reference, Destination, Category, Date, Status, Amount) incl. "Split from Salary · Salary · Success · **+₦50,000**"; pagination "10 of 2,045".

**Create New Wallet modal:**
- Wallet Name * — "e.g. Children school fees"
- Select Category — dropdown (Emergency…)
- Budget Target Amount (₦) — "e.g. ₦1,500,000" (+ "No Targeted Amount" option/link)
- **Accent Color** — dropdown with color swatch (Green…)
- Buttons: **Save** (ghost — create without rule) · **Create Rule** (blue — create + jump to rule builder)

**Wallet detail** (breadcrumb back "‹ Dec Trip Fund"): top-right **Edit Wallet** (ghost) · **Move** (blue — wallet → salary account)
4 stat cards:
| Card | Example | Sub-label |
|---|---|---|
| Available Balance | ₦1,610,000 | "Available in wallet" |
| Total Allocated | ₦2,610,000 | "Cumulative salary split" |
| Total Moved back | ₦1,000,000 | "Transferred to main salary" |
| Goal Progress / Target | slider, Target ₦2,000,000 | 50% |

**Linked Rule card** — "Allocation Method & Value: **20%**" · Last Modified date · **Reconfigure Rule** button (reconfigure from destination detail, per PRD)
**Wallet Transaction History** — search + tabs **All · Allocated · Moved**; same table cols; pagination.

**Tab: Beneficiary** — "+ Add Beneficiary" button.
**All Beneficiary table:** Recipient/Entry · Bank Name · Account Number (masked `******4857`) · Category · (date col, e.g. "Nov 25th" — header blurry, likely next-pay/rule date) · Actions (view/edit + red delete). Rows: "Funke Adebayo · Zenith Bank PLC · Food & Drinks". Footer "5 of 7".

**Add Recipient/Beneficiary modal:**
- Bank Name * — dropdown ("e.g. Access Bank")
- Account Number (10 Digits) — "e.g. 1234567890"
- Select Category — dropdown (Emergency…)
- **"All Details ✓"** green badge (account-name resolution confirmed)
- Payment Narration / Reference Note (optional) — "e.g. payment for rent"
- Buttons: **Save** (ghost) · **Create Rule** (blue)

**Beneficiary detail** (‹ Funke Adebayo):
- Left: **Total Allocated** ₦2,610,000 "Cumulative salary split" · **Linked Rule** card (Allocation Method & Value **20%**, Last Modified, **Reconfigure Rule**) · Account card: Account Number **1029384756** (copy), Account Name Funke Adebayo, Bank Name Zenith Bank PLC, Category Food & Drinks, narration text.
- Right: **Transfer History** table — Reference · Destination · Category · Date · Status · Amount + **per-row download icon (receipt)**.

### 12. Split Rules page (frame: "Split Rules")

- Breadcrumb: Dashboard / Split Rules. Top-right: **+ Add New Rule** (blue).
- **Monthly Salary Baseline card** (light blue):
  - Left: label + **₦850,000**
  - Right: **Total Allocated ₦612,500** · **Spend Account Remainder ₦237,500** (green)
  - "Allocation Progress: **72% of Salary**" + stacked multi-color bar; "₦237,500 unallocated"
  - Legend: Emergency Buffer · Annual Rent Vault · Mrs. Folashade Adebayo · Wealth Index Pocket · Ikeja Electric Distribution (IKEDC) · Spend Balance
- **All Salary Rules card** — search + segmented **All · Active · Paused**
  - Columns: ☐ · **Rule Name** · **Destination** · **Method** · **Date Created** · **Allocated This Month** · **Action** (pause ▮▮ · edit ✎ · delete 🗑)
  - Rows: "Mother's Monthly Allowance → Mrs. Funke Adebayo (GTBank) · ₦50,000 · ₦50,000" | "Freelance Tax Allocation → Tax & Compliance Reserve (wallet) · 15% · ₦37,500" | "Emergency Fund → Emergency Fund (wallet) · 10% · ₦45,000"
  - Footer: "Showing 5 of 7"

**Create Split Rule modal** ("Configure automatic distribution of incoming funds according…"):
- **Rule Name *** — "e.g Payment for gbese"
- **Priority** — dropdown (e.g. 10) ← ordered execution
- **Destination Type *** — two radio cards: **Move to Wallet** ("Internal budget, savings acc…", selected) | **Send to Beneficiary** ("External bank payout")
- **Select Wallet** — dropdown showing "Rent & Housing (current bal: ₦0.00)" (beneficiary variant swaps in bank select)
- **Allocation Method & Value *** — segmented **Fix Amount (₦) | Percentage (%)** + amount input ("e.g ₦30,000")
- CTA: **Activate Split Rule**

### 13. Profile & Setting (frame: "Profile & Setting")

Breadcrumb: Dashboard / Profile & Setting.

**Left column:**
- **Profile card** — avatar, **Paul Clarke**, **Tier 2**; Account ID `US/9902100` (copy); Customer ID (copy); **Change profile photo** (outline btn)
- **Account Details card** — Account Number **1029384756** (copy) · Account Name: Paul Clarke · Bank Name: **Providus Bank / PaySplit**
- **Wallets mini-list** — Dec Trip Fund ₦220,000 (green) · Emergency Buffer ₦220,000 (red) · Wealth Pocket ₦220,000 (purple), each with ›
- **Here to help** — "Questions about your account? The support team is here." + **Contact support →**

**Right column:**
- **Personal details** — First name / Last name / Email address / Phone Number (with country-code dropdown)
- **Salary Income Source** — Employer ("Talent Nation") · Monthly Salary Amount (₦850,000 + currency dropdown NGN) · Expected Payday (day-of-month dropdown)
- **Notifications** — tabs: **Push Notifications · SMS Alerts · Email Notifications**; rows with on/off toggles (blue = on)
- **Security** — Password row: "Last updated Nov 24, 2025" + **Change password** (outline btn)

### 14. Analytics page (frame: "Analytics" — background, partially visible)

- Breadcrumb: Dashboard / Analytics.
- Stat cards: **Total Savings Value ₦700,000** · **This Month's Savings ₦252,500** · **100% …** · **50% …** (labels blurred — likely savings rate / allocation rate)
- Charts: **Salary Allocation & Split Cash Flow ₦850,000** (same chart as dashboard) · **Salary Partition** donut (₦237,500 remaining) + wallet/beneficiary split.

### 15. Admin dashboard (frames: "Admin Login", "Overview", "Manage Users" — pasted)

**Admin app shell:** PaySplit logo · nav: **Overview · Manage Users · Settings** · search · bell · avatar ("Marcus").

**Admin Login (separate white card on light-grey):** "Welcome back! / Please enter your details to log in to your account." · Email + Password (eye) · "Remember for 30 days" + "Forgot password" · CTA **Confirm** · footer: "PaySplit 2026 · Terms of Use · Privacy Policies" + locale pickers (English / United State).

**Overview page:** "Good Afternoon, Marcus!" + full date.
Stat cards (4):
| Card | Sample | Sub |
|---|---|---|
| Total Users | 8 | "Enrolled Employees" + **View all** link |
| Verified Users | 5 | "5% verification rate" |
| Pending Verification | 1 | "Pending compliance ID review" |
| Total Salary Paid | **₦55,612,500** | "disbursed to 7 employees" |

- **Recent Users** card (search): Employee (name + email) · Joined · Verification (Verified) · Status (Active) · Action (eye →) · "Showing 5 of 7" + **View all ›**
- **Recent Salary payment** card (search): Employee · Pay ID (`pay-out-8234`) · Status (**Completed**) · Amount (₦550,000) · Action (download) · "View Full Ledger ›"

**Manage Users page:** breadcrumb Dashboard / Manage Users · same 3 stat cards.
**All Employee** table: search + filter **All · Verified · Unverified**; columns: Employee · Country (Nigeria) · Date joined · KYC Verification (**Verified** badge + "BVN + Biometric (Selfie)") · Salary Account ("Providus Bank / PaySplit", ****2343) · Pay Date (25th) · **Action: "Pay salary" blue button + eye** · pagination. ← *pay-in entry point = this button (FR-32)*

**User detail** (Samuel Osie · Verified · email · Country · Joined):
Stat cards: **Active Wallet 3** (cumulative ₦2,760,000) · **Saved Beneficiaries 4** (across 3 categories) · **Active Split Rule 3** · **Expected Salary Date 25th of month**
Tabs: **Transactions · Split · Wallets · Beneficiary · Profile & Verification**
- **Transactions** — "Financial Activity": search + All|Wallet|Beneficiary; Reference · Destination · Category · Date · Status · Amount (same rows as customer app)
- **Split** — "All Split Rules": search + All|Active|Paused; Rule Name · Destination · Method · Date Created · Allocated This Month
- **Wallets** — same wallet cards (targets/sliders) + "All Wallet Activity" (All|Money in|Money out)
- **Beneficiary** — "All Beneficiary": Recipient/Entry · Bank Name · Account Number (masked) · Category · **Next pay (Nov 25th)** · Action icons (view / delete) · filter All|Active|Paused
- **Profile & Verification** — **Account Details**: Account Number 1029384756 (copy) · Account Name · Bank Name "Providus Bank / PaySplit"; **Other Details** (salary amount, phone(s), masked account); **KYC Verification Checklist**: **Biometric Selfie** — Submitted 2026-02-14 — "by Automated Liveness AI" — **Approved** (green) · **BVN** — Submitted 2026-02-14 — **Approved** (green)

**Not in Figma (build from PRD):** Settings page (admin name/phone/password — FR-33), pay-in confirmation modal + split breakdown + run history (FR-32). "Pay salary" button opens the pay-in flow we design per FR-32: review account + active rules → amount → confirm → breakdown.

## Screens pending (user to paste)
- [ ] Dashboard
- [ ] Split-rule builder
- [ ] Wallets / beneficiaries
- [ ] History & transaction detail
- [ ] Receipts / statements
- [ ] Settings
- [ ] KYC flow
- [ ] Admin (if in designs)
