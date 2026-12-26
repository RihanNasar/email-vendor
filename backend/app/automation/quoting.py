"""The two agents that carry a quote forward: one asks vendors for rates, the other turns their answers into a price.

Both only write drafts. The registry never lets rate requests or prices leave without a person.
"""

from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.automation import config as agent_config
from app.core.db import utcnow
from app.domain import outbox, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import Event, Offer, OutboxItem, Quote
from app.services import links, partners, quotes, rates
from app.services.money import sell_lines

NEW_FOR = timedelta(days=5)  # switching an agent on must not wake up old quotes
SETTLE = timedelta(minutes=2)  # somebody may still be typing
FITS = 45  # the right kind of vendor for the mode, or one that knows the lane; see partners.rank

BUYER, PRICER = Actor.agent("rate_buyer"), Actor.agent("price_builder")


def _did(db: Session, quote: Quote, verb: str, actor: Actor) -> bool:
    return (
        db.scalar(
            select(Event.id)
            .where(
                Event.entity_type == "quote",
                Event.entity_id == quote.id,
                Event.verb == verb,
                Event.actor_type == "agent",
                Event.actor_name == actor.name,
            )
            .limit(1)
        )
        is not None
    )


def _suspicious(quote: Quote) -> bool:
    return bool(quote.thread and quote.thread.warnings)


def rate_finder(db: Session) -> None:
    """Our own contracts first: they answer in seconds, and nobody has to be asked."""
    now = utcnow()
    fresh = db.scalars(
        select(Quote)
        .where(
            Quote.stage == "new",
            Quote.created_at > now - NEW_FOR,
            Quote.updated_at < now - SETTLE,
            ~Quote.offers.any(),
            ~Quote.rate_requests.any(),
            Quote.sell_total.is_(None),
        )
        .options(selectinload(Quote.thread))
    )
    for quote in fresh.all():
        if quotes.missing_fields(quote) or _suspicious(quote):
            continue
        try:
            with db.begin_nested():
                rates.add_offers(db, quote, Actor.agent("rate_finder"))
        except HTTPException as exc:
            record(db, "quote", quote.id, "note", f"Contract rate not used: {exc.detail}", Actor.agent("rate_finder"))


def rate_buyer(db: Session) -> None:
    """Once per quote. If somebody throws the drafts away, that was their answer."""
    now = utcnow()
    ready = db.scalars(
        select(Quote)
        .where(
            Quote.stage == "new",
            Quote.created_at > now - NEW_FOR,
            Quote.updated_at < now - SETTLE,
            ~Quote.rate_requests.any(),
            ~Quote.offers.any(),
            Quote.sell_total.is_(None),
        )
        .options(selectinload(Quote.thread))
    )
    limit = int(agent_config.options(db, "rate_buyer")["max_vendors"])
    for quote in ready.all():
        if quotes.missing_fields(quote) or _suspicious(quote) or _did(db, quote, "vendors_picked", BUYER):
            continue
        fitting = [
            (points, x) for points, x in partners.rank(db, quote, set()) if points >= FITS and not x.blocked_reason
        ][:limit]
        if not fitting:
            text = "No vendor on file clearly fits this one. Choose them yourself, or add the lanes your vendors run."
            record(db, "quote", quote.id, "vendors_picked", text, BUYER)
            continue
        why = {x.partner.id: "; ".join(x.reasons[:3]) or "Handles this kind of work" for _, x in fitting}
        unchecked = sum(not (meta or {}).get("verified") for meta in (quote.field_meta or {}).values())
        note = f" {unchecked} details were read from their email and not checked yet." if unchecked else ""
        try:
            with db.begin_nested():
                asked = quotes.request_rates(
                    db,
                    quote,
                    list(why),
                    user=None,
                    agent="rate_buyer",
                    reasons={i: f"{r}.{note}" for i, r in why.items()},
                )
        except HTTPException as exc:
            record(db, "quote", quote.id, "vendors_picked", f"Could not ask vendors: {exc.detail}", BUYER)
            continue
        names = ", ".join(r.partner.company for r in asked)
        record(db, "quote", quote.id, "vendors_picked", f"Picked {names}. The emails wait on Today.", BUYER)


def _best(db: Session, quote: Quote) -> Optional[tuple[Offer, str]]:
    offers = [o for o in quotes.offers_out(db, quote) if "expired" not in o.tags and o.total_base]
    if not offers:
        return None
    best = next((o for o in offers if "recommended" in o.tags), offers[0])
    why = best.tag_reason or "The only offer so far."
    return next(o for o in quote.offers if o.id == best.id), why


def _all_in(db: Session, quote: Quote, enough: int) -> bool:
    """Everyone answered, the deadline passed, or there is enough to choose from."""
    asked = quotes.asked_partners(db, quote)
    waiting = [r for r in quote.rate_requests if r.status in partners.OPEN_REQUEST and r.partner_id in asked]
    if not waiting or len(quote.offers) >= enough:
        return True
    return all(r.respond_by and r.respond_by < utcnow() for r in waiting)


def price_builder(db: Session) -> None:
    enough = int(agent_config.options(db, "price_builder")["enough_offers"])
    company = settings_store.company(db)
    today = utcnow().date()
    open_quotes = db.scalars(
        select(Quote)
        .where(
            Quote.stage.in_(("new", "sourcing")), Quote.offers.any(), Quote.updated_at > utcnow() - timedelta(days=30)
        )
        .options(*quotes.FULL_LOAD, selectinload(Quote.thread))
    )
    for quote in open_quotes.all():
        # An offer read from an email is checked by a person first: it could be the best one, or misread.
        if not quote.contact_email or _suspicious(quote) or any(o.needs_review for o in quote.offers):
            continue
        waiting = db.scalar(
            select(OutboxItem)
            .where(OutboxItem.quote_id == quote.id, OutboxItem.kind == "quote", OutboxItem.status == "pending")
            .limit(1)
        )
        ours = waiting is not None and waiting.author == "price_builder" and waiting.original_body is None
        if quote.sell_total is not None and not ours:
            continue  # somebody is on it, or decided against our draft
        if not _all_in(db, quote, enough) or not (found := _best(db, quote)):
            continue
        offer, why = found
        if ours and quote.selected_offer_id == offer.id and not quotes.offer_changed_since_pricing(db, quote):
            continue
        cost = settings_store.convert(company, offer.total, offer.currency, company.base_currency)
        own = quote.customer.default_markup_pct if quote.customer else None
        markup = company.default_markup_pct if own is None else own
        lines = sell_lines(offer.lines, cost, markup)
        until = today + timedelta(days=company.quote_valid_days)
        if offer.valid_until:
            until = min(until, offer.valid_until)
        body = s.PriceIn(offer_id=offer.id, currency=company.base_currency, lines=lines, valid_until=until)
        try:
            with db.begin_nested():
                quotes.set_price(db, quote, body, PRICER)
                _draft(db, quote, offer, why, markup, cost)
        except HTTPException as exc:
            if not _did(db, quote, "price_failed", PRICER):
                record(db, "quote", quote.id, "price_failed", f"Could not build a price: {exc.detail}", PRICER)


def _draft(db: Session, quote: Quote, offer: Offer, why: str, markup: float, cost: float) -> None:
    subject, text = links.quote_email(db, quote, None)
    price = links.money(quote.sell_currency, quote.sell_total)
    keep = links.money(quote.sell_currency, quote.sell_total - cost)
    count = len(quote.offers)
    chosen = f"{offer.partner.company}, from {count} offers" if count > 1 else offer.partner.company
    drafted = db.scalar(
        select(func.count(OutboxItem.id)).where(OutboxItem.quote_id == quote.id, OutboxItem.kind == "quote")
    )
    check = f" Check before sending: {offer.notes}" if offer.source == "sheet" and offer.notes else ""
    outbox.queue(
        db,
        author="price_builder",
        kind="quote",
        title=f"Quote {quote.ref}: {price}",
        reason=f"Based on {chosen}. {why} With your usual {markup:g}% on top you keep {keep}.{check}",
        to=[quote.contact_email],
        subject=subject,
        body=text,
        thread=quote.thread,
        quote=quote,
        dedupe_key=f"price:{quote.id}:{drafted}",
    )
