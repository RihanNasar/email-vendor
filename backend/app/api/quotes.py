from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import events
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Customer, Offer, Partner, Quote, RateRequest, User
from app.services import checks, partners, quotes, rates

router = APIRouter()


def _saved(db: Session, quote: Quote) -> s.QuoteOut:
    db.commit()
    return quotes.to_out(db, quotes.get(db, quote.id))


def _part_of(db: Session, quote: Quote, model: type[Offer] | type[RateRequest], id_: int, name: str):
    row = db.get(model, id_)
    if row is None or row.quote_id != quote.id:
        raise HTTPException(404, f"That {name} is no longer there")
    return row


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
    return quotes.search(db, stage=stage, customer_id=customer_id, q=q, limit=limit, offset=offset)


@router.post("/quotes", response_model=s.QuoteOut)
def create_quote(body: s.QuoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    values = body.model_dump()
    extra = ("kind", "customer_id", "contact_name", "contact_email", "items", "due_at")
    options = {name: values.pop(name) for name in extra}
    quote = quotes.create_quote(
        db,
        fields=checks.fit(Quote, values),
        customer=checks.linked(db, Customer, options.pop("customer_id"), "customer"),
        **checks.fit(Quote, options),
        actor=Actor.user(user),
        owner=user,
    )
    return _saved(db, quote)


@router.post("/quotes/from-text", response_model=s.QuoteOut)
def create_quote_from_text(body: s.QuoteFromTextIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Paste a WhatsApp message or call notes; the fields are read out of it."""
    quote = quotes.create_from_text(
        db, body.text, contact_name=body.contact_name, contact_email=body.contact_email, user=user
    )
    return _saved(db, quote)


@router.get("/quotes/{quote_id}", response_model=s.QuoteOut)
def get_quote(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return quotes.to_out(db, quotes.get(db, quote_id))


@router.patch("/quotes/{quote_id}", response_model=s.QuoteOut)
def update_quote(quote_id: int, body: s.QuotePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    quotes.edit(db, quote, body.model_dump(exclude_unset=True), Actor.user(user))
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/confirm", response_model=s.QuoteOut)
def confirm_fields(
    quote_id: int, body: s.ConfirmFieldsIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    quote = quotes.get(db, quote_id)
    quotes.confirm(db, quote, body.fields, Actor.user(user))
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/ask-missing", response_model=s.OutboxOut)
def ask_missing(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft an email asking the customer for the missing fields. Returned as pending."""
    from app.services import threads

    item = quotes.ask_missing(db, quotes.get(db, quote_id), user)
    db.commit()
    return threads.outbox_out(db, item)


@router.get("/quotes/{quote_id}/partner-suggestions", response_model=list[s.PartnerSuggestion])
def suggest_partners(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Best match first."""
    quote = quotes.get(db, quote_id)
    return partners.suggest(db, quote, quotes.asked_partners(db, quote))


@router.post("/quotes/{quote_id}/request-rates", response_model=s.QuoteOut)
def request_rates(
    quote_id: int, body: s.RequestRatesIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """One separate email per vendor, each with its own link. Partners already asked are skipped."""
    quote = quotes.get(db, quote_id)
    quotes.request_rates(db, quote, body.partner_ids, respond_by=body.respond_by, note=body.note, user=user)
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/rate-requests/{request_id}/remind", response_model=s.QuoteOut)
def remind_partner(quote_id: int, request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    quotes.remind(db, _part_of(db, quote, RateRequest, request_id, "rate request"), user)
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/contract-rates", response_model=s.QuoteOut)
def look_up_contract_rates(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Adds an offer for every vendor whose rate sheet covers this job. 404 says why there is none."""
    quote = quotes.get(db, quote_id)
    if not rates.add_offers(db, quote, Actor.user(user)) and not any(o.source == "sheet" for o in quote.offers):
        lacks = [
            name for name, value in (("the origin", quote.origin), ("the destination", quote.destination)) if not value
        ]
        lacks += [] if quote.equipment or quote.weight_kg or quote.volume_cbm else ["the containers or the weight"]
        why = (
            f"Add {' and '.join(lacks)} first" if lacks else "No rate sheet in use covers this lane, equipment and date"
        )
        raise HTTPException(404, f"{why}.")
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/offers", response_model=s.QuoteOut)
def add_offer(quote_id: int, body: s.OfferIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    partner = checks.linked(db, Partner, body.partner_id, "partner")
    details = {name: getattr(body, name) for name in s.OfferIn.model_fields if name != "partner_id"}
    quotes.record_offer(db, quote, partner, **details, source="user", actor=Actor.user(user))
    return _saved(db, quote)


@router.patch("/quotes/{quote_id}/offers/{offer_id}", response_model=s.QuoteOut)
def update_offer(
    quote_id: int, offer_id: int, body: s.OfferPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    quote = quotes.get(db, quote_id)
    offer = _part_of(db, quote, Offer, offer_id, "offer")
    quotes.edit_offer(db, quote, offer, body.model_dump(exclude_unset=True), Actor.user(user))
    return _saved(db, quote)


@router.delete("/quotes/{quote_id}/offers/{offer_id}", response_model=s.QuoteOut)
def delete_offer(quote_id: int, offer_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    quotes.delete_offer(db, quote, _part_of(db, quote, Offer, offer_id, "offer"), Actor.user(user))
    return _saved(db, quote)


@router.put("/quotes/{quote_id}/price", response_model=s.QuoteOut)
def set_price(quote_id: int, body: s.PriceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    quotes.set_price(db, quote, body, Actor.user(user))
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/send", response_model=s.QuoteOut)
def send_quote(quote_id: int, body: s.SendQuoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Emails the customer their price and link. 409 while the chosen offer still needs review."""
    quote = quotes.get(db, quote_id)
    quotes.send_quote(db, quote, body.message, user)
    return _saved(db, quote)


@router.post("/quotes/{quote_id}/outcome", response_model=s.QuoteOut)
def set_outcome(
    quote_id: int, body: s.QuoteOutcomeIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Won creates the shipment."""
    quote = quotes.get(db, quote_id)
    quotes.decide(db, quote, body.outcome, body.reason, Actor.user(user), body.notify_partners)
    return _saved(db, quote)


@router.get("/quotes/{quote_id}/events", response_model=list[s.EventOut])
def quote_events(quote_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return events.history(db, "quote", quotes.get(db, quote_id).id)


@router.post("/quotes/{quote_id}/notes", response_model=s.EventOut)
def add_quote_note(quote_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    quote = quotes.get(db, quote_id)
    note = events.record(db, "quote", quote.id, "note", body.text.replace("\x00", ""), Actor.user(user))
    db.commit()
    return note
