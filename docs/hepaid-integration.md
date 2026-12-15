# HePaid Integration Guide (test sandbox)

> Source: https://hepaid-docs.tobee.dev — condensed for the PaySplit build.
> Docs host: hepaid-docs.tobee.dev · Console: https://hepaid-console-dev-14573850302.europe-west1.run.app

## Endpoints

| Environment | Base URL |
|---|---|
| **Test** (we use this) | `https://hepaid-be-dev-14573850302.europe-west1.run.app/v1` |
| Hosted checkout | `https://hepaid-checkout-dev-14573850302.europe-west1.run.app/pay/{token}` |
| Production | `https://api.hepaid.com/v1` (not deployed) |

- **Auth:** `Authorization: Bearer hp_test_sk_…` (secret key — server only, never in client/repo)
- **Every write** (`POST`) requires an `Idempotency-Key` header; retrying with the same key returns the first result instead of creating twice.
- **Response envelope:** `{ success, data, error }` — on failure `success: false`, `error.code` is a stable string.
- **Amounts are integer minor units** (kobo for NGN): `500000` = ₦5,000.00. No decimals anywhere.
- Smoke test: `GET /v1/product` → returns productId, mode "Test", keyKind.

## Endpoints we use

### 1. Virtual account (salary collection account) — FR-07

```
POST /v1/virtual-accounts
Idempotency-Key: va_{user_id}
{
  "reference": "salary_{user_id}",
  "customer": { "email": "...", "name": "Paul Clarke", "externalId": "{user_id}" },
  "accountName": "PaySplit - Paul Clarke",
  "currency": "NGN",
  "identity": { "type": "Bvn", "number": "22222222222" },   // or type "Nin"
  "metadata": { "userId": "{user_id}" }
}
```
Response includes `accounts[]: { bankCode, bankName, accountNumber, accountName }` (e.g. Moniepoint MFB `50515`), `status: Active`, `gateway: monnify`.
- Nigerian gateways require **BVN or NIN** in `identity` (or `identities`) — matches our KYC step; send the verified identifier.
- Send **one of** `identity` or `identities`, not both.
- Credit webhook: **`virtual_account.credited`** → each inbound transfer becomes a transaction with `source: VirtualAccount`.
- List: `GET /v1/virtual-accounts`, get: `GET /v1/virtual-accounts/{id}`, deallocate: `DELETE`.
- **Test pay-in:** Monnify **Bank Simulator** — https://websim.sdk.monnify.com/?#/bankingapp — send money to the virtual account number to trigger a real `virtual_account.credited` flow. (This is what the admin "initiate salary pay-in" will drive / instruct.)

### 2. Verify a transaction (pay-in confirmation) — FR-18/FR-28

```
POST /v1/transactions/{reference}/verify          # Idempotency-Key required (fresh per call)
→ data.status: Pending | Succeeded | Failed ; data.amountPaid ; data.fee ; data.paidAt
```
Re-queries the gateway, applies result, posts ledger, queues `payment.succeeded` webhook. Use on callback return and before fulfilling.

### 3. Create transaction (hosted checkout pay-in)

```
POST /v1/transactions
{ "reference": "order_1042", "amount": 500000, "currency": "NGN",
  "customer": { "email": "...", "name": "..." },
  "callbackUrl": "https://…", "metadata": { … } }
→ data.checkoutUrl  (redirect; callbackUrl returns ?reference=…&status=… — treat as hint only)
```

### 4. Resolve bank account (name enquiry) — FR-12 "All Details ✓"

```
GET /v1/banks/resolve?currency=NGN&bankCode=058&accountNumber=0123456789
→ { bankCode, accountNumber, accountName: "CHUKWU EMEKA JOHN", bankName: "GTBank" }
```
Call before saving a beneficiary **and before every transfer**: send the returned name as `recipient.accountName` — a mismatched name fails at the bank.
Bank list: `GET /v1/banks` (see `list-banks`).

### 5. Create a transfer (beneficiary disbursement) — FR-18/FR-28

```
POST /v1/transfers
Idempotency-Key: {our_transfer_id}          ← same key on retry = no double pay
{
  "reference": "pay_{execution_id}_{rule_id}",
  "amount": 150000, "currency": "NGN",
  "recipient": { "bankCode": "058", "accountNumber": "0123456789",
                 "accountName": "CHUKWU EMEKA JOHN" },
  "narration": "PaySplit salary split – Mother's Allowance",
  "metadata": { "transferId": "…" }
}
→ status: Pending → Processing → Succeeded | Failed   (+ fee; failure refunds amount+fee)
   later: Reversed (bank returns money; amount back, fee kept)
```
- Webhooks: `transfer.succeeded`, `transfer.failed`, `transfer.reversed`.
- `sourceWallet` — HePaid wallet withdrawal (we do NOT use this; our wallets are internal ledger accounts).
- Get: `GET /v1/transfers/{id}` · List: `GET /v1/transfers` · Balances: `GET /v1/transfers/balances`.

## Webhooks — `POST {our}/api/v1/webhooks/hepaid`

**Headers:** `HePaid-Signature: t=<unix>,v1=<hex>` · `HePaid-Event-Id` · `HePaid-Event-Type`.
Body: `{ id, type, createdAt, mode, data }`.

**Signature verification (mandatory, Python):**
```python
import hmac, hashlib, time
def verify(raw: bytes, header: str, secret: str, tolerance=300) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    t, v1 = parts.get("t", ""), parts.get("v1", "")
    if not t.isdigit(): return False
    expected = hmac.new(secret.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(v1, expected) and abs(time.time() - int(t)) <= tolerance
```
Rules:
- Sign the **raw bytes** (do not re-serialize JSON).
- Answer **2xx within 10s**, do slow work after (enqueue).
- **Dedupe by event `id`** (store handled ids) — retries keep the same id.
- Up to 8 attempts over ~10 min; order not guaranteed — re-read state with GET when order matters.
- Endpoint must be **public HTTPS** (no localhost) — Render URL in prod; tunnel locally.
- Secret `whsec_…` shown once in console (Products → Webhooks); one secret per endpoint.
- Every active endpoint receives every event → answer 2xx for unused types.
- Test: console "Send test" → `ping` event.

## Events we handle

| Event | Action in PaySplit |
|---|---|
| `virtual_account.credited` | Record salary pay-in → credit salary account in ledger → trigger split execution for pay cycle (idempotent by transaction reference) |
| `payment.succeeded` / `payment.failed` | Confirm checkout pay-ins; verify + post ledger |
| `transfer.succeeded` | Mark transfer success; post ledger; notify user; receipt |
| `transfer.failed` | Mark failed; **release reserved funds** back to salary account balance; notify |
| `transfer.reversed` | Create reversing ledger entries (never overwrite); notify |
| `ping` | 200 OK, log |

## Status normalization (Appendix B)

| HePaid | Internal |
|---|---|
| transaction: Pending / Succeeded / Failed | pending / success / failed |
| transfer: Pending / Processing / Succeeded / Failed / Reversed | pending / pending / success / failed / reversed |
| virtual account: Active / … | provisioned / pending / failed |

## Key gotchas

1. Idempotency-Key on **every** POST — derive it from our own IDs (`transfer:{uuid}`), never random per retry.
2. Never trust the redirect/callback — always `verify` or wait for webhook.
3. Fee is separate (`data.fee`) — ledger must account for it (org balance), user amounts unaffected.
4. Same reference for one salary payment groups all its movements (matches Figma `PAY-YYYYMMDD-9901`).
5. Secret key lives only in server env; public `hp_test_pk_…` keys are browser-safe (reads only).
