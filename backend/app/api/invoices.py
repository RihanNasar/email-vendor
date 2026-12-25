from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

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
    raise NotImplementedError


@router.post("/invoices", response_model=s.InvoiceOut)
def create_invoice(body: s.InvoiceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Checked against the agreed rate straight away."""
    raise NotImplementedError


@router.get("/invoices/{invoice_id}", response_model=s.InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/invoices/{invoice_id}", response_model=s.InvoiceOut)
def update_invoice(
    invoice_id: int, body: s.InvoicePatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.post("/invoices/{invoice_id}/dispute", response_model=s.OutboxOut)
def dispute_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Marks it disputed and drafts a query to the vendor listing each difference. Returned as pending."""
    raise NotImplementedError
