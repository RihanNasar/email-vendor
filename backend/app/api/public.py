from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.domain import schemas as s
from app.domain.events import Actor
from app.services import links, portal, quotes, receivables

router = APIRouter()


@router.get("/public/rate/{token}", response_model=s.PublicRateRequest)
def public_rate_request(token: str, db: Session = Depends(get_db)):
    """Marks it viewed."""
    request = links.find_rate_request(db, token)
    quotes.mark_viewed(db, request)
    db.commit()
    return links.public_rate_request(db, request)


@router.post("/public/rate/{token}/offer", response_model=s.PublicRateRequest)
def public_submit_offer(token: str, body: s.PublicOffer, db: Session = Depends(get_db)):
    """Sending again replaces the earlier offer until the request closes."""
    request = links.find_rate_request(db, token)
    links.check_open_for_offers(request)
    links.refuse_bank_details(body.notes, body.carrier, body.routing, *(line.label for line in body.lines))
    details = {name: getattr(body, name) for name in s.PublicOffer.model_fields}
    partner = request.partner
    quotes.record_offer(db, request.quote, partner, **details, source="portal", actor=Actor.partner(partner))
    db.commit()
    db.refresh(request)
    return links.public_rate_request(db, request)


@router.post("/public/rate/{token}/decline", response_model=s.PublicRateRequest)
def public_decline(token: str, body: s.PublicDeclineIn, db: Session = Depends(get_db)):
    request = links.find_rate_request(db, token)
    links.check_open_for_offers(request)
    links.refuse_bank_details(body.reason)
    quotes.record_decline(db, request, body.reason, Actor.partner(request.partner))
    db.commit()
    return links.public_rate_request(db, request)


@router.get("/public/hub/{token}", response_model=s.PublicHub)
def public_hub(token: str, db: Session = Depends(get_db)):
    return portal.hub(db, portal.find_partner(db, token))


@router.post("/public/hub/{token}/milestone", response_model=s.PublicHub)
def public_milestone(token: str, body: s.PublicMilestoneIn, db: Session = Depends(get_db)):
    partner = portal.find_partner(db, token)
    portal.partner_milestone(db, partner, body)
    db.commit()
    return portal.hub(db, partner)


@router.post("/public/hub/{token}/problem", response_model=s.PublicHub)
def public_problem(token: str, body: s.PublicProblemIn, db: Session = Depends(get_db)):
    partner = portal.find_partner(db, token)
    portal.partner_problem(db, partner, body)
    db.commit()
    return portal.hub(db, partner)


@router.post("/public/hub/{token}/files", response_model=s.PublicHub)
def public_hub_file(
    token: str,
    shipment_id: int = Form(),
    doc_type: s.DocType = Form("proof_of_delivery"),
    file: UploadFile = File(),
    db: Session = Depends(get_db),
):
    partner = portal.find_partner(db, token)
    portal.partner_file(db, partner, shipment_id, doc_type, file)
    db.commit()
    return portal.hub(db, partner)


@router.post("/public/hub/{token}/invoices", response_model=s.PublicHub)
def public_hub_invoice(token: str, body: s.PublicInvoiceIn, db: Session = Depends(get_db)):
    partner = portal.find_partner(db, token)
    portal.partner_invoice(db, partner, body)
    db.commit()
    return portal.hub(db, partner)


@router.get("/public/quote/{token}", response_model=s.PublicQuote)
def public_quote(token: str, db: Session = Depends(get_db)):
    quote = links.find_quote(db, token)
    quotes.mark_opened(db, quote)
    db.commit()
    return links.public_quote(db, quote)


@router.post("/public/quote/{token}/decision", response_model=s.PublicQuote)
def public_quote_decision(token: str, body: s.PublicDecisionIn, db: Session = Depends(get_db)):
    quote = links.find_quote(db, token)
    quotes.customer_decision(db, quote, body.decision, body.note)
    db.commit()
    return links.public_quote(db, quote)


@router.get("/public/invoice/{token}", response_model=s.PublicInvoice)
def public_invoice(token: str, db: Session = Depends(get_db)):
    """Remembers when they first looked."""
    row = receivables.find_public(db, token)
    row.viewed_at = row.viewed_at or utcnow()
    db.commit()
    return receivables.public(db, row)


@router.get("/public/track/{token}", response_model=s.PublicTracking)
def public_tracking(token: str, db: Session = Depends(get_db)):
    return portal.tracking(db, portal.find_shipment(db, token))


@router.post("/public/track/{token}/files", response_model=s.PublicTracking)
def public_tracking_file(
    token: str, doc_type: s.DocType = Form(), file: UploadFile = File(), db: Session = Depends(get_db)
):
    """A customer sends a document that is still needed."""
    shipment = portal.find_shipment(db, token)
    portal.customer_file(db, shipment, doc_type, file)
    db.commit()
    return portal.tracking(db, shipment)
