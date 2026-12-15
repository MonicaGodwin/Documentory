"""Transaction history, detail, receipts, CSV/PDF statements (FR-22/FR-23)."""

from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_verified
from app.db import get_db
from app.models import (
    Beneficiary,
    DestinationType,
    FinancialTransaction,
    TxnStatus,
    TxnType,
    User,
    Wallet,
)
from app.services.crypto import mask_account

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _row_out(t: FinancialTransaction, dest_name: str | None, dest_type: str | None) -> dict:
    return {
        "reference": t.reference,
        "type": t.type.value,
        "status": t.status.value,
        "amount_minor": t.amount_minor,
        "currency": t.currency,
        "description": t.description,
        "category": t.category,
        "destination_name": dest_name,
        "destination_type": dest_type,
        "failure_reason": t.failure_reason,
        "created_at": t.created_at,
    }


async def _dest_name(db: AsyncSession, t: FinancialTransaction) -> tuple[str | None, str | None]:
    if t.wallet_id:
        w = (await db.execute(select(Wallet).where(Wallet.id == t.wallet_id))).scalar_one_or_none()
        return (w.name if w else None), DestinationType.wallet.value
    if t.beneficiary_id:
        b = (
            await db.execute(select(Beneficiary).where(Beneficiary.id == t.beneficiary_id))
        ).scalar_one_or_none()
        return (b.name if b else None), DestinationType.beneficiary.value
    if t.type == TxnType.salary_received:
        return "Salary account", "salary"
    return None, None


@router.get("")
async def list_transactions(
    q: str | None = Query(None, max_length=100),
    txn_type: str | None = Query(None, alias="type"),
    status_filter: str | None = Query(None, alias="status"),
    destination_type: str | None = Query(None, alias="destination"),
    wallet_id: str | None = None,
    beneficiary_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    base = select(FinancialTransaction).where(FinancialTransaction.user_id == user.id)
    if q:
        like = f"%{q}%"
        base = base.where(
            or_(
                FinancialTransaction.reference.ilike(like),
                FinancialTransaction.description.ilike(like),
                FinancialTransaction.category.ilike(like),
            )
        )
    if txn_type:
        base = base.where(FinancialTransaction.type == TxnType(txn_type))
    if status_filter:
        base = base.where(FinancialTransaction.status == status_filter)
    if wallet_id:
        base = base.where(FinancialTransaction.wallet_id == wallet_id)
    if beneficiary_id:
        base = base.where(FinancialTransaction.beneficiary_id == beneficiary_id)
    if destination_type == DestinationType.wallet.value:
        base = base.where(FinancialTransaction.wallet_id.is_not(None))
    elif destination_type == DestinationType.beneficiary.value:
        base = base.where(FinancialTransaction.beneficiary_id.is_not(None))

    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar()
    rows = (
        await db.execute(
            base.order_by(FinancialTransaction.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    items = []
    for t in rows:
        name, dtype = await _dest_name(db, t)
        items.append(_row_out(t, name, dtype))
    return {"transactions": items, "total": total, "page": page, "page_size": page_size}


@router.get("/{reference}")
async def transaction_detail(
    reference: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    t = (
        await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.reference == reference,
                FinancialTransaction.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    name, dtype = await _dest_name(db, t)
    out = _row_out(t, name, dtype)
    out.update(
        {
            "provider": t.provider,
            "provider_reference": t.provider_reference,
            "split_execution_id": t.split_execution_id,
            "rule_id": t.rule_id,
        }
    )
    return out


@router.get("/{reference}/receipt", summary="PDF receipt (FR-23)")
async def receipt(
    reference: str,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    t = (
        await db.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.reference == reference,
                FinancialTransaction.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if t.status != TxnStatus.success:
        raise HTTPException(
            status_code=409, detail="Receipts are available for successful transactions"
        )

    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(210 * mm, 297 * mm))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(20 * mm, 260 * mm, "PaySplit — Transaction Receipt")
    c.setFont("Helvetica", 11)
    lines = [
        f"Reference:      {t.reference}",
        f"Status:         {t.status.value.upper()}",
        f"Type:           {t.type.value.replace('_', ' ')}",
        f"Amount:         NGN {t.amount_minor / 100:,.2f}",
        f"Date:           {t.created_at}",
        f"Description:    {t.description or '—'}",
        f"Category:       {t.category or '—'}",
        f"Paid by:        {user.first_name} {user.last_name}",
    ]
    if t.provider_reference:
        lines.append(f"Provider ref:   {t.provider} / {t.provider_reference}")
    y = 240 * mm
    for line in lines:
        c.drawString(20 * mm, y, line)
        y -= 8 * mm
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(20 * mm, 30 * mm, "PaySplit salary automation — this receipt reflects our ledger record.")
    c.save()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{reference}.pdf"'},
    )


@router.get("/export/statement", summary="CSV/PDF statement for a period (FR-23)")
async def statement(
    fmt: str = Query("csv", pattern="^(csv|pdf)$"),
    date_from: str | None = None,
    date_to: str | None = None,
    user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    q = select(FinancialTransaction).where(FinancialTransaction.user_id == user.id)
    if date_from:
        q = q.where(FinancialTransaction.created_at >= date_from)
    if date_to:
        q = q.where(FinancialTransaction.created_at <= f"{date_to} 23:59:59")
    rows = (
        await db.execute(q.order_by(FinancialTransaction.created_at.desc()))
    ).scalars().all()

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["Reference", "Type", "Status", "Amount (kobo)", "Currency",
             "Description", "Category", "Date"]
        )
        for t in rows:
            writer.writerow(
                [t.reference, t.type.value, t.status.value, t.amount_minor,
                 t.currency, t.description or "", t.category or "", t.created_at]
            )
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="paysplit-statement.csv"'},
        )

    # PDF statement
    from reportlab.lib.units import mm
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("PaySplit Account Statement", styles["Title"]),
        Paragraph(
            f"{user.first_name} {user.last_name} · {date_from or 'all time'} → {date_to or 'today'}",
            styles["Normal"],
        ),
        Spacer(1, 8 * mm),
    ]
    data = [["Reference", "Type", "Status", "Amount (₦)", "Date"]]
    for t in rows:
        data.append(
            [t.reference, t.type.value, t.status.value,
             f"{t.amount_minor / 100:,.2f}", str(t.created_at)[:16]]
        )
    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.white, colors.HexColor("#F3F4F6")]),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    out.seek(0)
    return StreamingResponse(
        out,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="paysplit-statement.pdf"'},
    )
