from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi import File as FormFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import File, Invoice, Partner, Shipment, User
from app.services import checks, edi_invoices, files, invoices

router = APIRouter()


@router.get("/invoices", response_model=s.Page[s.InvoiceRow])
def list_invoices(
    status: Optional[s.InvoiceStatus] = None,
    partner_id: Optional[int] = None,
    flagged: bool = False,
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """flagged: only those with findings."""
    where = []
    if status:
        where.append(Invoice.status == status)
    if partner_id:
        where.append(Invoice.partner_id == partner_id)
    if flagged:
        where.append(func.json_array_length(Invoice.findings) > 0)
    if q.strip():
        where.append(invoices.search_filter(q))
    total = db.scalar(select(func.count()).select_from(Invoice).where(*where)) or 0
    query = select(Invoice).where(*where).options(*invoices.LOAD).order_by(Invoice.created_at.desc(), Invoice.id.desc())
    return {"items": [invoices.to_row(i) for i in db.scalars(query.offset(offset).limit(limit))], "total": total}


@router.post("/invoices", response_model=s.InvoiceOut)
def create_invoice(body: s.InvoiceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Checked against the agreed rate straight away."""
    invoice = invoices.create(
        db,
        partner=checks.linked(db, Partner, body.partner_id, "vendor"),
        shipment=checks.linked(db, Shipment, body.shipment_id, "shipment"),
        file=checks.linked(db, File, body.file_id, "file"),
        number=body.number,
        currency=body.currency,
        lines=body.lines,
        issued_on=body.issued_on,
        due_on=body.due_on,
        note=body.note,
        source="user",
        actor=Actor.user(user),
    )
    db.commit()
    return invoices.to_out(db, invoice)


@router.post("/invoices/edi", response_model=s.EdiResult)
def upload_edi(
    partner_id: int = Form(),
    file: UploadFile = FormFile(),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """X12 210 and 310, and EDIFACT INVOIC. Every bill in the file is added and checked."""
    partner = checks.linked(db, Partner, partner_id, "vendor")
    row = files.store_upload(db, file, source="user", partner_id=partner.id)
    added, left_out = edi_invoices.add_all(db, partner, row, source="user", actor=Actor.user(user))
    if not added:
        db.rollback()
        raise HTTPException(400, " ".join(left_out))
    db.commit()
    return s.EdiResult(invoices=[invoices.to_row(i) for i in added], left_out=left_out)


@router.get("/invoices/{invoice_id}", response_model=s.InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return invoices.to_out(db, invoices.get(db, invoice_id))


@router.patch("/invoices/{invoice_id}", response_model=s.InvoiceOut)
def update_invoice(
    invoice_id: int, body: s.InvoicePatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    invoice = invoices.get(db, invoice_id)
    invoices.update(db, invoice, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return invoices.to_out(db, invoice)


@router.post("/invoices/{invoice_id}/dispute", response_model=s.OutboxOut)
def dispute_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Marks it disputed and drafts a query to the vendor listing each difference. Returned as pending."""
    from app.services import threads

    item = invoices.dispute(db, invoices.get(db, invoice_id), user)
    db.commit()
    return threads.outbox_out(db, item)
