from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


@router.get("/quotes", response_model=s.Page[s.QuoteRow])
def list_quotes(
    stage: Optional[s.QuoteStage] = None,
    customer_id: Optional[int] = None,
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    raise NotImplementedError


@router.post("/quotes", response_model=s.QuoteOut)
def create_quote(body: s.QuoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/quotes/from-text", response_model=s.QuoteOut)
def create_quote_from_text(body: s.QuoteFromTextIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Paste a WhatsApp message or call notes; the fields are read out of it."""
    raise NotImplementedError


@router.get("/quotes/{quote_id}", response_model=s.QuoteOut)
def get_quote(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/quotes/{quote_id}", response_model=s.QuoteOut)
def update_quote(quote_id: int, body: s.QuotePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/quotes/{quote_id}/confirm", response_model=s.QuoteOut)
def confirm_fields(
    quote_id: int, body: s.ConfirmFieldsIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.post("/quotes/{quote_id}/ask-missing", response_model=s.OutboxOut)
def ask_missing(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft an email asking the customer for the missing fields. Returned as pending."""
    raise NotImplementedError


@router.get("/quotes/{quote_id}/partner-suggestions", response_model=list[s.PartnerSuggestion])
def suggest_partners(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Best match first."""
    raise NotImplementedError


@router.post("/quotes/{quote_id}/request-rates", response_model=s.QuoteOut)
def request_rates(
    quote_id: int, body: s.RequestRatesIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """One separate email per vendor, each with its own link. Partners already asked are skipped."""
    raise NotImplementedError


@router.post("/quotes/{quote_id}/rate-requests/{request_id}/remind", response_model=s.QuoteOut)
def remind_partner(quote_id: int, request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/quotes/{quote_id}/offers", response_model=s.QuoteOut)
def add_offer(quote_id: int, body: s.OfferIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/quotes/{quote_id}/offers/{offer_id}", response_model=s.QuoteOut)
def update_offer(
    quote_id: int, offer_id: int, body: s.OfferPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.delete("/quotes/{quote_id}/offers/{offer_id}", response_model=s.QuoteOut)
def delete_offer(quote_id: int, offer_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.put("/quotes/{quote_id}/price", response_model=s.QuoteOut)
def set_price(quote_id: int, body: s.PriceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/quotes/{quote_id}/send", response_model=s.QuoteOut)
def send_quote(quote_id: int, body: s.SendQuoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Emails the customer their price and link. 409 while the chosen offer still needs review."""
    raise NotImplementedError


@router.post("/quotes/{quote_id}/outcome", response_model=s.QuoteOut)
def set_outcome(
    quote_id: int, body: s.QuoteOutcomeIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Won creates the shipment."""
    raise NotImplementedError


@router.get("/quotes/{quote_id}/events", response_model=list[s.EventOut])
def quote_events(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/quotes/{quote_id}/notes", response_model=s.EventOut)
def add_quote_note(quote_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError
