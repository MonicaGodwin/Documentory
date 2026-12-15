"""Split engine — executes active rules against available salary funds.

Correctness rules implemented (PRD §9.2 / FR-14..FR-20):
- Deterministic order: priority ASC (1 = highest), then created_at ASC on ties.
- Percentage base = the original confirmed salary amount for this run (never shrinks).
- Each rule checked against funds remaining after previous successful allocations.
- Fixed rule runs only if the FULL amount is available — else skipped with reason.
- Remainder stays in the salary account (never auto-moved).
- One automatic run per (user, pay_cycle) — enforced by DB unique index, not trust.
- Beneficiary payouts reserve funds via clearing account; failures refund immediately.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import PaymentProvider, ProviderError
from app.core.money import percent_of
from app.models import (
    Beneficiary,
    DestinationType,
    EntryDirection,
    ExecutionStatus,
    ExecutionTrigger,
    FinancialTransaction,
    LedgerAccountKind,
    RuleExecution,
    RuleExecutionStatus,
    RuleMethod,
    RuleStatus,
    SplitExecution,
    SplitRule,
    TxnStatus,
    TxnType,
    User,
    Wallet,
)
from app.services import ledger
from app.services.email import send_email, Email
from app.services.notifications import notify

logger = structlog.get_logger("split_engine")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def current_pay_cycle(now: datetime | None = None) -> str:
    return (now or utcnow()).strftime("%Y-%m")


async def make_reference(session: AsyncSession, prefix: str = "PAY") -> str:
    """Unique human-style reference: PAY-YYYYMMDD-9901."""
    for _ in range(20):
        stamp = utcnow().strftime("%Y%m%d")
        ref = f"{prefix}-{stamp}-{secrets.randbelow(10000):04d}"
        exists = (
            await session.execute(
                select(FinancialTransaction.id).where(FinancialTransaction.reference == ref)
            )
        ).first()
        if not exists:
            return ref
    raise RuntimeError("could not allocate unique reference")


async def execute_split(
    session: AsyncSession,
    *,
    user_id: str,
    trigger: ExecutionTrigger,
    base_amount_minor: int,
    provider: PaymentProvider | None = None,
    pay_cycle: str | None = None,
    salary_txn_id: str | None = None,
) -> SplitExecution:
    """Run all active rules for a user against `base_amount_minor`.

    For automatic runs the (user_id, pay_cycle) pair is unique — a second
    attempt returns the existing execution instead of allocating twice.
    Caller must have committed the salary pay-in before calling.
    """
    pay_cycle = pay_cycle or current_pay_cycle()

    # Serialize concurrent runs for this user (row lock on Postgres; no-op SQLite)
    user = (
        await session.execute(
            select(User).where(User.id == user_id).with_for_update()
        )
    ).scalar_one()

    execution = SplitExecution(
        user_id=user_id,
        trigger=trigger,
        pay_cycle=pay_cycle,
        reference=await make_reference(session),
        status=ExecutionStatus.running,
        salary_amount_minor=base_amount_minor,
        salary_txn_id=salary_txn_id,
        started_at=utcnow(),
    )
    try:
        async with session.begin_nested():
            session.add(execution)
            await session.flush()
    except IntegrityError:
        # Automatic run already exists for this pay cycle — never double-run.
        existing = (
            await session.execute(
                select(SplitExecution).where(
                    SplitExecution.user_id == user_id,
                    SplitExecution.pay_cycle == pay_cycle,
                    SplitExecution.trigger == ExecutionTrigger.automatic,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            raise
        logger.warning("split.duplicate_run_blocked", user_id=user_id, pay_cycle=pay_cycle)
        return existing

    salary_acct = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.salary, name="Salary account", user_id=user_id
    )
    clearing_acct = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.clearing, name="Clearing"
    )
    external_out = await ledger.get_or_create_account(
        session, kind=LedgerAccountKind.external_out, name="External payouts"
    )

    # Eligible funds: never more than what's actually in the salary account
    # (pending/prior allocations already reduced it), and not more than this run's base.
    account_balance = await ledger.balance_of(session, salary_acct.id)
    available = max(0, min(base_amount_minor, account_balance))
    base = base_amount_minor  # percentage base = original confirmed amount

    rules = (
        await session.execute(
            select(SplitRule).where(
                SplitRule.user_id == user_id,
                SplitRule.status == RuleStatus.active,
            ).order_by(SplitRule.priority.asc(), SplitRule.created_at.asc())
        )
    ).scalars().all()

    wallets_total = 0
    beneficiaries_total = 0
    any_pending = False
    any_failure = False
    any_success = False
    email_lines: list[str] = []

    for rule in rules:
        requested = (
            rule.amount_minor if rule.method == RuleMethod.fixed
            else percent_of(base, rule.percent_bps)
        )
        snapshot = {
            "name": rule.name,
            "destination_type": rule.destination_type.value,
            "destination_id": rule.destination_id,
            "method": rule.method.value,
            "amount_minor": rule.amount_minor,
            "percent_bps": rule.percent_bps,
            "priority": rule.priority,
        }

        if requested <= 0:
            rexec = RuleExecution(
                execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                priority=rule.priority, requested_minor=requested,
                allocated_minor=0, available_minor=available,
                status=RuleExecutionStatus.skipped_insufficient_funds,
                reason="Allocation rounds to zero for this salary",
            )
            session.add(rexec)
            any_failure = True
            email_lines.append(f"• {rule.name}: skipped (zero allocation)")
            continue

        if requested > available:
            # FR-19: full amount or skip — never partial
            session.add(
                RuleExecution(
                    execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                    priority=rule.priority, requested_minor=requested,
                    allocated_minor=0, available_minor=available,
                    status=RuleExecutionStatus.skipped_insufficient_funds,
                    reason=(
                        f"Skipped — Insufficient Funds (requested "
                        f"{requested} kobo, available {available} kobo)"
                    ),
                )
            )
            any_failure = True
            email_lines.append(
                f"• {rule.name}: skipped — insufficient funds "
                f"(needed ₦{requested // 100:,}, had ₦{available // 100:,})"
            )
            continue

        if rule.destination_type == DestinationType.wallet:
            wallet = (
                await session.execute(select(Wallet).where(Wallet.id == rule.destination_id))
            ).scalar_one_or_none()
            if wallet is None:
                session.add(
                    RuleExecution(
                        execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                        priority=rule.priority, requested_minor=requested,
                        allocated_minor=0, available_minor=available,
                        status=RuleExecutionStatus.failed,
                        reason="Destination wallet no longer exists",
                    )
                )
                any_failure = True
                continue

            wallet_acct = await ledger.get_or_create_account(
                session, kind=LedgerAccountKind.wallet, name=wallet.name,
                user_id=user_id, wallet_id=wallet.id,
            )
            txn = await ledger.post_transaction(
                session,
                reference=await make_reference(session),
                user_id=user_id,
                txn_type=TxnType.wallet_allocation,
                amount_minor=requested,
                entries=[
                    (wallet_acct.id, EntryDirection.debit, requested),
                    (salary_acct.id, EntryDirection.credit, requested),
                ],
                status=TxnStatus.success,
                description=f"Allocation to {wallet.name}",
                category=wallet.category.value,
                split_execution_id=execution.id,
                rule_id=rule.id,
                wallet_id=wallet.id,
            )
            session.add(
                RuleExecution(
                    execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                    priority=rule.priority, requested_minor=requested,
                    allocated_minor=requested, available_minor=available,
                    status=RuleExecutionStatus.success, txn_id=txn.id,
                )
            )
            available -= requested
            wallets_total += requested
            any_success = True
            email_lines.append(f"• {rule.name}: ₦{requested // 100:,} → {wallet.name} ✓")
        else:
            beneficiary = (
                await session.execute(
                    select(Beneficiary).where(Beneficiary.id == rule.destination_id)
                )
            ).scalar_one_or_none()
            if beneficiary is None:
                session.add(
                    RuleExecution(
                        execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                        priority=rule.priority, requested_minor=requested,
                        allocated_minor=0, available_minor=available,
                        status=RuleExecutionStatus.failed,
                        reason="Destination beneficiary no longer exists",
                    )
                )
                any_failure = True
                continue

            idem_key = f"transfer:{execution.id}:{rule.id}"
            txn = await ledger.post_transaction(
                session,
                reference=await make_reference(session),
                user_id=user_id,
                txn_type=TxnType.beneficiary_transfer,
                amount_minor=requested,
                # Reserve funds: money leaves salary into clearing while in flight
                entries=[
                    (clearing_acct.id, EntryDirection.debit, requested),
                    (salary_acct.id, EntryDirection.credit, requested),
                ],
                status=TxnStatus.pending,
                description=f"Transfer to {beneficiary.name}",
                category=beneficiary.category.value,
                split_execution_id=execution.id,
                rule_id=rule.id,
                beneficiary_id=beneficiary.id,
                idempotency_key=idem_key,
            )

            transfer_status = "pending"
            failure: str | None = None
            provider_ref: str | None = None
            if provider is not None:
                try:
                    result = await provider.create_transfer(
                        reference=txn.reference,
                        amount_minor=requested,
                        bank_code=beneficiary.bank_code,
                        account_number=beneficiary.account_number,
                        account_name=beneficiary.account_name or beneficiary.name,
                        narration=f"PaySplit – {rule.name}",
                        idempotency_key=idem_key,
                        metadata={"txnId": txn.id, "ruleId": rule.id},
                    )
                    provider_ref = result.provider_reference
                    transfer_status = result.status.lower()
                except ProviderError as exc:
                    if exc.retryable:
                        # Unknown outcome — keep pending; idempotency key makes
                        # reconciliation retry safe (FR-28).
                        transfer_status = "pending"
                        failure = "Provider timeout — pending reconciliation"
                    else:
                        transfer_status = "failed"
                        failure = str(exc)

            if transfer_status in ("succeeded",):
                txn.status = TxnStatus.success
                await ledger.append_entries(
                    session, txn,
                    [(external_out.id, EntryDirection.debit, requested),
                     (clearing_acct.id, EntryDirection.credit, requested)],
                )
                rule_status = RuleExecutionStatus.success
                beneficiaries_total += requested
                available -= requested
                any_success = True
                email_lines.append(
                    f"• {rule.name}: ₦{requested // 100:,} → {beneficiary.name} ✓"
                )
            elif transfer_status in ("pending", "processing"):
                txn.status = TxnStatus.pending
                rule_status = RuleExecutionStatus.pending
                available -= requested  # funds committed (reserved), not re-allocatable
                any_pending = True
                email_lines.append(
                    f"• {rule.name}: ₦{requested // 100:,} → {beneficiary.name} pending"
                )
            else:  # failed / rejected — refund immediately
                txn.status = TxnStatus.failed
                txn.failure_reason = failure or "Transfer failed"
                await ledger.append_entries(
                    session, txn,
                    [(salary_acct.id, EntryDirection.debit, requested),
                     (clearing_acct.id, EntryDirection.credit, requested)],
                )
                rule_status = RuleExecutionStatus.failed
                available += 0  # was never deducted from `available` yet — see below
                any_failure = True
                email_lines.append(
                    f"• {rule.name}: ₦{requested // 100:,} → {beneficiary.name} FAILED"
                    + (f" ({failure})" if failure else "")
                )

            # `available` adjustments happen per branch above (deduct on success/pending;
            # failed transfers refund into clearing→salary and never deduct `available`).
            session.add(
                RuleExecution(
                    execution_id=execution.id, rule_id=rule.id, rule_snapshot=snapshot,
                    priority=rule.priority, requested_minor=requested,
                    allocated_minor=requested if rule_status == RuleExecutionStatus.success else 0,
                    available_minor=available,
                    status=rule_status, reason=failure, txn_id=txn.id,
                )
            )
            if provider_ref:
                txn.provider = "hepaid"
                txn.provider_reference = provider_ref

    # --- overall status (FR-19) ---
    # successful: all allocations succeeded · pending: awaiting provider confirmation
    # partially_completed: some succeeded while others skipped/failed/pending
    # failed: nothing succeeded and nothing pending
    if not rules:
        status_final = ExecutionStatus.failed
    elif any_success and not (any_failure or any_pending):
        status_final = ExecutionStatus.successful
    elif any_success:
        status_final = ExecutionStatus.partially_completed
    elif any_pending:
        status_final = ExecutionStatus.pending
    else:
        status_final = ExecutionStatus.failed

    execution.status = status_final
    execution.allocated_wallets_minor = wallets_total
    execution.transferred_beneficiaries_minor = beneficiaries_total
    execution.remaining_minor = available
    execution.completed_at = utcnow()
    await session.flush()

    # --- notify (in-app + email) ---
    await notify(
        session,
        user=user,
        type="split_completed" if status_final != ExecutionStatus.failed else "split_failed",
        title=f"Split {status_final.value.replace('_', ' ')}",
        body=(
            f"₦{wallets_total // 100:,} to wallets, "
            f"₦{beneficiaries_total // 100:,} to beneficiaries, "
            f"₦{available // 100:,} remaining."
        ),
        data={"executionId": execution.id, "reference": execution.reference},
    )
    send_email(
        Email(
            to=user.email,
            subject=f"PaySplit salary split — {status_final.value.replace('_', ' ')}",
            text=(
                f"Hi {user.first_name},\n\nYour salary split "
                f"({execution.reference}) is {status_final.value}.\n\n"
                + ("\n".join(email_lines) if email_lines else "No allocations were made.")
                + f"\n\nRemaining in salary account: ₦{available // 100:,}\n\n— PaySplit"
            ),
        )
    )

    logger.info(
        "split.executed",
        user_id=user_id, trigger=trigger.value, status=status_final.value,
        wallets_minor=wallets_total, beneficiaries_minor=beneficiaries_total,
        remaining_minor=available,
    )
    return execution
