"""Our invoices to customers. Vendor bills are in api/invoices.py."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Customer, CustomerInvoice, Shipment, User
from app.services import checks, receivables, threads

router = APIRouter()


@router.get("/customer-invoices", response_model=s.Page[s.CustomerInvoiceRow])
def list_customer_invoices(
    view: Literal["draft", "open", "overdue", "paid", "void", "all"] = "all",
    customer_id: Optional[int] = None,
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    where = []
    if view == "overdue":
        where += [CustomerInvoice.status == "open", CustomerInvoice.due_on < utcnow().date()]
    elif view != "all":
        where.append(CustomerInvoice.status == view)
    if customer_id:
        where.append(CustomerInvoice.customer_id == customer_id)
    if q.strip():
        where.append(receivables.search_filter(q))
    total = db.scalar(select(func.count()).select_from(CustomerInvoice).where(*where)) or 0
    # What is late longest comes first where money is waited for, else the newest.
    order = [CustomerInvoice.due_on] if view in ("open", "overdue") else [CustomerInvoice.created_at.desc()]
    query = select(CustomerInvoice).where(*where).options(*receivables.LOAD).order_by(*order, CustomerInvoice.id.desc())
    return {"items": [receivables.to_row(x) for x in db.scalars(query.offset(offset).limit(limit))], "total": total}


@router.get("/customer-invoices/owed", response_model=s.Receivables)
def what_is_owed(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return receivables.owed(db)


@router.post("/customer-invoices", response_model=s.CustomerInvoiceOut)
def make_customer_invoice(body: s.CustomerInvoiceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A draft from the price that was agreed. Asked twice for one shipment, the same draft."""
    shipment = checks.linked(db, Shipment, body.shipment_id, "shipment")
    customer = checks.linked(db, Customer, body.customer_id, "customer")
    if shipment is None and customer is None:
        raise HTTPException(400, "Choose a shipment or a customer")
    row = receivables.prepare(db, shipment=shipment, customer=customer, actor=Actor.user(user))
    db.commit()
    return receivables.to_out(db, row)


@router.get("/customer-invoices/{bill_id}", response_model=s.CustomerInvoiceOut)
def get_customer_invoice(bill_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return receivables.to_out(db, receivables.get(db, bill_id))


@router.patch("/customer-invoices/{bill_id}", response_model=s.CustomerInvoiceOut)
def change_customer_invoice(
    bill_id: int, body: s.CustomerInvoicePatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    row = receivables.get(db, bill_id)
    receivables.change(db, row, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return receivables.to_out(db, row)


@router.delete("/customer-invoices/{bill_id}", response_model=s.Ok)
def drop_customer_invoice(bill_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Only a draft."""
    receivables.drop(db, receivables.get(db, bill_id), Actor.user(user))
    db.commit()
    return s.Ok()


@router.post("/customer-invoices/{bill_id}/send", response_model=s.OutboxOut)
def send_customer_invoice(
    bill_id: int, body: s.SendQuoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Gives it a number the first time. Leaves after the undo window."""
    item = receivables.send(db, receivables.get(db, bill_id), body.message, user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/customer-invoices/{bill_id}/remind", response_model=s.OutboxOut)
def remind_customer(bill_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Returned as pending."""
    item = receivables.remind(db, receivables.get(db, bill_id), user=user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/customer-invoices/{bill_id}/paid", response_model=s.CustomerInvoiceOut)
def customer_paid(bill_id: int, body: s.PaidIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = receivables.get(db, bill_id)
    receivables.mark_paid(db, row, body.paid_on, Actor.user(user))
    db.commit()
    return receivables.to_out(db, row)


@router.post("/customer-invoices/{bill_id}/unpaid", response_model=s.CustomerInvoiceOut)
def customer_did_not_pay(bill_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = receivables.get(db, bill_id)
    receivables.mark_unpaid(db, row, Actor.user(user))
    db.commit()
    return receivables.to_out(db, row)


@router.post("/customer-invoices/{bill_id}/cancel", response_model=s.CustomerInvoiceOut)
def cancel_customer_invoice(
    bill_id: int, body: s.CancelInvoiceIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """It keeps its number and stays in the list."""
    row = receivables.get(db, bill_id)
    receivables.cancel(db, row, body.reason, Actor.user(user))
    db.commit()
    return receivables.to_out(db, row)
