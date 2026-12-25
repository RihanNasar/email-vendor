from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.domain import schemas as s

router = APIRouter()


@router.get("/public/rate/{token}", response_model=s.PublicRateRequest)
def public_rate_request(token: str, db: Session = Depends(get_db)):
    """Marks it viewed."""
    raise NotImplementedError


@router.post("/public/rate/{token}/offer", response_model=s.PublicRateRequest)
def public_submit_offer(token: str, body: s.PublicOffer, db: Session = Depends(get_db)):
    """Sending again replaces the earlier offer until the request closes."""
    raise NotImplementedError


@router.post("/public/rate/{token}/decline", response_model=s.PublicRateRequest)
def public_decline(token: str, body: s.PublicDeclineIn, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.get("/public/hub/{token}", response_model=s.PublicHub)
def public_hub(token: str, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.post("/public/hub/{token}/milestone", response_model=s.PublicHub)
def public_milestone(token: str, body: s.PublicMilestoneIn, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.post("/public/hub/{token}/files", response_model=s.PublicHub)
def public_hub_file(
    token: str,
    shipment_id: int = Form(),
    doc_type: s.DocType = Form("proof_of_delivery"),
    file: UploadFile = File(),
    db: Session = Depends(get_db),
):
    raise NotImplementedError


@router.post("/public/hub/{token}/invoices", response_model=s.PublicHub)
def public_hub_invoice(token: str, body: s.PublicInvoiceIn, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.get("/public/quote/{token}", response_model=s.PublicQuote)
def public_quote(token: str, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.post("/public/quote/{token}/decision", response_model=s.PublicQuote)
def public_quote_decision(token: str, body: s.PublicDecisionIn, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.get("/public/track/{token}", response_model=s.PublicTracking)
def public_tracking(token: str, db: Session = Depends(get_db)):
    raise NotImplementedError


@router.post("/public/track/{token}/files", response_model=s.PublicTracking)
def public_tracking_file(
    token: str, doc_type: s.DocType = Form(), file: UploadFile = File(), db: Session = Depends(get_db)
):
    """A customer sends a document that is still needed."""
    raise NotImplementedError
