"""Pay-cycle scheduler (FR-18; scope: reliable scheduler + missed-run handling,
no duplicate runs per cycle).

Design notes
------------
- APScheduler ``AsyncIOScheduler`` with a persistent SQLite job store so the
  job *definitions* survive restarts (the store only holds cron/interval
  definitions, not business data — it stays portable across SQLite/Postgres).
- The hard no-duplicate guarantee never depends on the scheduler: automatic
  runs hit the unique index ``uq_automatic_run_per_cycle`` on
  ``(user_id, pay_cycle)`` and ``execute_split`` returns the existing
  execution instead of allocating twice. Scheduler and webhook can therefore
  both fire — the ledger can never double-allocate.
- Every job is an *idempotent scan* with a look-back window, so missed
  firings (downtime, misfire, clock skew) converge on the next run instead
  of being lost — that is the missed-run handling.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from sqlalchemy import select

from app.adapters.base import PaymentProvider
from app.config import settings
from app.db import SessionLocal
from app.models import (
    ExecutionTrigger,
    FinancialTransaction,
    KycStatus,
    Notification,
    SplitExecution,
    TxnStatus,
    TxnType,
    User,
    VirtualAccount,
    VirtualAccountStatus,
)
from app.services import ledger
from app.services.split_engine import current_pay_cycle, execute_split, utcnow
from app.services.transfers import settle_transfer

logger = structlog.get_logger("scheduler")

# A transfer left pending for this long is reconciled against the provider.
RECONCILE_AFTER = timedelta(minutes=10)

_scheduler: AsyncIOScheduler | None = None


# --------------------------------------------------------------------------
# Jobs (each one is an idempotent scan — safe to run any number of times)
# --------------------------------------------------------------------------

async def salary_cycle_scan(provider: PaymentProvider | None = None) -> dict:
    """Backstop for missed automatic runs (FR-18 missed-run handling).

    For every verified user with an active salary account, after their
    expected salary day: if the salary account still holds funds and *no*
    automatic execution exists for this pay cycle, run the split now.

    Duplicates are impossible twice over: the existence check skips cycles
    that already ran, and ``execute_split``'s unique (user_id, pay_cycle)
    index refuses a second automatic run even under a race.
    """
    now = utcnow()
    cycle = current_pay_cycle(now)
    ran: list[str] = []

    async with SessionLocal() as db:
        candidates = (
            await db.execute(
                select(User)
                .join(VirtualAccount, VirtualAccount.user_id == User.id)
                .where(
                    User.kyc_status == KycStatus.approved,
                    VirtualAccount.status == VirtualAccountStatus.active,
                )
            )
        ).scalars().all()

        for user in candidates:
            expected_day = user.expected_salary_day or 1
            if now.day < expected_day:
                continue  # salary not even expected yet this cycle

            existing = (
                await db.execute(
                    select(SplitExecution.id).where(
                        SplitExecution.user_id == user.id,
                        SplitExecution.pay_cycle == cycle,
                        SplitExecution.trigger == ExecutionTrigger.automatic,
                    )
                )
            ).first()
            if existing:
                continue  # already ran (webhook, admin pay-in, or an earlier scan)

            balance = await ledger.salary_balance(db, user.id)
            if balance <= 0:
                continue  # nothing unallocated to split

            own_provider = provider is None
            prov = provider or _default_provider()
            try:
                execution = await execute_split(
                    db,
                    user_id=user.id,
                    trigger=ExecutionTrigger.automatic,
                    base_amount_minor=balance,
                    provider=prov,
                    pay_cycle=cycle,
                )
                ran.append(execution.reference)
                logger.info(
                    "scheduler.split_backstop",
                    user_id=user.id, cycle=cycle, balance_minor=balance,
                    execution=execution.reference,
                )
            finally:
                if own_provider:
                    await _close_provider(prov)
        await db.commit()

    return {"cycle": cycle, "ran": ran}


async def reconcile_transfers(provider: PaymentProvider | None = None) -> dict:
    """Reconcile in-flight beneficiary transfers against the provider.

    Webhooks can be delayed or dropped (FR-18: reconcile provider timeouts
    before retries). Any transfer still pending after RECONCILE_AFTER is
    looked up on the provider and settled through the exact same code path
    as the webhook (``settle_transfer``), which is idempotent — a verdict
    that arrives both ways posts the ledger once.
    """
    cutoff = utcnow() - RECONCILE_AFTER
    checked = settled = 0

    async with SessionLocal() as db:
        pending = (
            await db.execute(
                select(FinancialTransaction).where(
                    FinancialTransaction.type == TxnType.beneficiary_transfer,
                    FinancialTransaction.status == TxnStatus.pending,
                    FinancialTransaction.provider_reference.is_not(None),
                    FinancialTransaction.created_at < cutoff,
                )
            )
        ).scalars().all()

        own_provider = provider is None
        prov = provider or _default_provider()
        try:
            for txn in pending:
                checked += 1
                try:
                    result = await prov.get_transfer(txn.provider_reference)
                except Exception as exc:  # provider unreachable — try next cycle
                    logger.warning(
                        "scheduler.reconcile_lookup_failed",
                        reference=txn.reference, error=str(exc),
                    )
                    continue
                status = (result.status or "").lower()
                if status in ("pending", "processing"):
                    continue  # still in flight at the provider
                before = txn.status
                await settle_transfer(
                    db,
                    provider_ref=txn.provider_reference,
                    status=status,
                    amount_minor=result.amount_minor,
                    failure_reason=result.failure_reason,
                    source="reconcile",
                )
                if txn.status != before:
                    settled += 1
            await db.commit()
        finally:
            if own_provider:
                await _close_provider(prov)

    if checked:
        logger.info("scheduler.reconcile_done", checked=checked, settled=settled)
    return {"checked": checked, "settled": settled}


async def upcoming_split_reminder() -> dict:
    """Notify users the day before their expected salary date (FR-24).

    Title embeds the pay cycle so a re-run the same day cannot double-send.
    Optional notification type — respects the user's email preference.
    """
    now = utcnow()
    cycle = current_pay_cycle(now)
    tomorrow_day = (now + timedelta(days=1)).day
    notified: list[str] = []

    async with SessionLocal() as db:
        users = (
            await db.execute(
                select(User)
                .join(VirtualAccount, VirtualAccount.user_id == User.id)
                .where(
                    User.kyc_status == KycStatus.approved,
                    VirtualAccount.status == VirtualAccountStatus.active,
                    User.expected_salary_day == tomorrow_day,
                )
            )
        ).scalars().all()

        from app.services.notifications import notify

        for user in users:
            title = f"Salary split scheduled — {cycle}"
            already = (
                await db.execute(
                    select(Notification.id).where(
                        Notification.user_id == user.id,
                        Notification.type == "split_upcoming",
                        Notification.title == title,
                    )
                )
            ).first()
            if already:
                continue
            await notify(
                db, user=user, type="split_upcoming", title=title,
                body=(
                    "Your salary is expected tomorrow. Active split rules will run "
                    "automatically as soon as the payment is confirmed."
                ),
                data={"pay_cycle": cycle},
                email_subject="PaySplit — your salary split is scheduled",
                email_text=(
                    f"Hi {user.first_name},\n\nYour salary is expected tomorrow "
                    f"({now.strftime('%B %d')}). Active split rules will run "
                    "automatically once the payment is confirmed.\n\n— PaySplit"
                ),
            )
            notified.append(user.email)
        await db.commit()

    if notified:
        logger.info("scheduler.reminders_sent", count=len(notified))
    return {"notified": notified}


# --------------------------------------------------------------------------
# Wiring
# --------------------------------------------------------------------------

def _default_provider() -> PaymentProvider:
    from app.adapters.hepaid import HePaidAdapter

    return HePaidAdapter()


async def _close_provider(provider: PaymentProvider) -> None:
    close = getattr(provider, "aclose", None)
    if close is not None:
        await close()


def start_scheduler() -> None:
    """Start the scheduler (no-op when disabled, e.g. in tests)."""
    global _scheduler
    if _scheduler is not None or not settings.scheduler_enabled:
        return

    jobstore = SQLAlchemyJobStore(url=f"sqlite:///{settings.scheduler_jobstore_path}")
    _scheduler = AsyncIOScheduler(
        jobstores={"default": jobstore},
        timezone="UTC",
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600},
    )
    _scheduler.add_job(
        salary_cycle_scan, "cron", hour=0, minute=10,
        id="salary-cycle-scan", replace_existing=True,
    )
    _scheduler.add_job(
        reconcile_transfers, "interval", minutes=10,
        id="reconcile-transfers", replace_existing=True,
    )
    _scheduler.add_job(
        upcoming_split_reminder, "cron", hour=8, minute=0,
        id="upcoming-split-reminder", replace_existing=True,
    )
    # Startup catch-up: the scans are idempotent, so firing them once after
    # boot covers any window missed while the process was down.
    _scheduler.add_job(
        salary_cycle_scan, "date",
        run_date=datetime.now(timezone.utc) + timedelta(seconds=5),
        id="startup-catchup-salary-scan", replace_existing=True,
    )
    _scheduler.start()
    logger.info("scheduler.started", jobstore=settings.scheduler_jobstore_path)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("scheduler.stopped")
