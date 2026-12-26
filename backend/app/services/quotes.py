"""Quotes, from a request to won or lost: what is missing, who was asked, what they offered, our price."""

import statistics
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.db import to_naive_utc, utcnow
from app.domain import channels, outbox, refs, settings_store
from app.domain import schemas as s
from app.domain.events import SYSTEM, Actor, record
from app.domain.models import Customer, Event, Offer, OutboxItem, Partner, Quote, RateRequest, Thread, User
from app.services import checks, customers, links, partners
from app.services.links import CARGO_FIELDS, day, money

OPEN_STAGES = ("new", "sourcing", "quoted")

REQUIRED_FIELDS: dict[str, list[str]] = {
    "freight": ["origin", "destination", "mode", "commodity", "weight_kg", "ready_on"],
    "customs": ["destination_country", "commodity", "hs_code", "cargo_value"],  # a destination city will do too
    "supply": ["items", "destination"],
}
FIELD_LABELS: dict[str, str] = {
    "mode": "transport mode",
    "service": "service",
    "incoterm": "Incoterm",
    "origin": "origin",
    "origin_country": "origin country",
    "destination": "destination",
    "destination_country": "destination country",
    "pickup_address": "pickup address",
    "delivery_address": "delivery address",
    "commodity": "goods",
    "packages": "packages",
    "weight_kg": "weight",
    "volume_cbm": "volume",
    "dimensions": "dimensions",
    "equipment": "equipment",
    "cargo_value": "goods value",
    "cargo_currency": "currency of the goods value",
    "hs_code": "HS code",
    "ready_on": "ready date",
    "hazardous": "dangerous goods",
    "temperature": "temperature",
    "special_instructions": "special instructions",
    "items": "items",
}
_QUESTIONS = {
    "origin": "Where should we collect the goods (city and country)?",
    "destination": "Where should they be delivered (city and country)?",
    "destination_country": "Which country are the goods being cleared into?",
    "mode": "Should this go by sea, air, road or rail?",
    "commodity": "What are the goods?",
    "weight_kg": "What is the total weight in kg?",
    "ready_on": "When will the goods be ready for collection?",
    "hs_code": "What is the HS code, if you have it?",
    "cargo_value": "What is the value of the goods, and in which currency?",
    "items": "Which items do you need, and how many of each?",
}

ROW_LOAD = (
    selectinload(Quote.customer),
    selectinload(Quote.owner),
    selectinload(Quote.rate_requests),
    selectinload(Quote.offers),
)
FULL_LOAD = (
    selectinload(Quote.customer),
    selectinload(Quote.owner),
    selectinload(Quote.rate_requests).selectinload(RateRequest.partner),
    selectinload(Quote.offers).selectinload(Offer.partner),
    selectinload(Quote.selected_offer),
    selectinload(Quote.shipment),
)


# --- Small helpers -----------------------------------------------------------------------


def _count(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def _labels(fields: Iterable[str]) -> str:
    return ", ".join(FIELD_LABELS.get(f, f.replace("_", " ")) for f in fields)


def get(db: Session, quote_id: int) -> Quote:
    """Reads everything again, so call it with nothing left to flush."""
    quote = db.scalar(
        select(Quote).where(Quote.id == quote_id).options(*FULL_LOAD).execution_options(populate_existing=True)
    )
    if quote is None:
        raise HTTPException(404, "No such quote")
    return quote


def _lock(db: Session, quote: Quote) -> None:
    """Changes to price, offers and outcome happen one at a time per quote (SQLite does this by itself)."""
    db.flush()
    db.refresh(quote, with_for_update=True)


def _lock_open(db: Session, quote: Quote) -> None:
    _lock(db, quote)
    if quote.stage not in OPEN_STAGES:
        advice = "Make the change on the shipment instead." if quote.stage == "won" else "Start a new quote instead."
        raise HTTPException(409, f"{quote.ref} is already marked as {quote.stage}. {advice}")


def _withdraw(db: Session, reason: str, kinds: Iterable[str], **where: Any) -> int:
    """Stops mail that has not left yet, whoever wrote it. outbox.cancel_agent_drafts only covers agents."""
    query = update(OutboxItem).where(
        OutboxItem.kind.in_(tuple(kinds)), OutboxItem.status.in_(("pending", "scheduled", "failed"))
    )
    for column, value in where.items():
        query = query.where(getattr(OutboxItem, column) == value)
    return db.execute(
        query.values(status="dismissed", send_at=None, error=reason).execution_options(synchronize_session="fetch")
    ).rowcount


def _hold(db: Session, item: OutboxItem) -> OutboxItem:
    """Mail by "user" is scheduled at once; this one waits in Approvals for somebody to read it."""
    item.status, item.send_at, item.decided_by_id = "pending", None, None
    db.flush()
    return item


# --- Fields ------------------------------------------------------------------------------


def missing_fields(quote: Quote) -> list[str]:
    def known(field: str) -> bool:
        if field == "destination_country":
            return bool(quote.destination_country or quote.destination)
        if field == "items":
            return any((i.get("description") or "").strip() for i in quote.items or [])
        return bool(getattr(quote, field))  # a weight or value of 0 is as good as none

    return [f for f in REQUIRED_FIELDS[quote.kind] if not known(f)]


def _items(items: Iterable[Any]) -> list[dict]:
    result = []
    for item in items:
        try:
            item = item if isinstance(item, s.SupplyItem) else s.SupplyItem(**item)
        except (ValidationError, TypeError):
            continue
        if item.description.strip():
            result.append(checks.fit(Quote, item.model_dump()))
    return result


def _usable(fields: dict[str, Any]) -> dict[str, Any]:
    """Cargo values that are valid and say something. AI and rules can return anything."""
    result = {}
    for field, value in fields.items():
        if field not in CARGO_FIELDS or value in (None, ""):
            continue
        try:
            result[field] = getattr(s.Cargo(**{field: value}), field)
        except ValidationError:
            continue
    return checks.fit(Quote, result, truncate=True)


def _meta(raw: Any, actor: Actor) -> dict:
    """Without a note on where a value came from, a person's word counts as checked and anyone else's does not."""
    by_hand = actor.type == "user"
    try:
        meta = s.FieldMeta(**{"source": "user" if by_hand else "email", "verified": by_hand, **(raw or {})})
    except (ValidationError, TypeError):
        meta = s.FieldMeta(source="email")
    return meta.model_dump(exclude_none=True)


def create_quote(
    db: Session,
    *,
    fields: dict[str, Any],
    meta: Optional[dict[str, dict]] = None,
    kind: str = "freight",
    items: Iterable[Any] = (),
    contact_name: Optional[str] = None,
    contact_email: Optional[str] = None,
    customer: Optional[Customer] = None,
    thread: Optional[Thread] = None,
    due_at: Optional[datetime] = None,
    actor: Actor,
    owner: Optional[User] = None,
) -> Quote:
    contact_email = (contact_email or (customer.email if customer else None) or "").strip().lower() or None
    contact_name = contact_name or (customer.contact_name if customer else None)
    if customer is None and contact_email:
        customer = customers.resolve(db, email=contact_email, name=contact_name)
    values, meta, items = _usable(fields), meta or {}, _items(items)
    known = [*(f for f, v in values.items() if v is not False), *(["items"] if items else [])]
    contact = checks.fit(Quote, {"contact_name": contact_name, "contact_email": contact_email}, truncate=True)
    quote = Quote(
        ref=refs.next_ref(db, "Q"),
        kind=kind if kind in REQUIRED_FIELDS else "freight",
        stage="new",
        customer=customer,
        thread_id=thread.id if thread else None,
        owner=owner,
        items=items,
        field_meta={f: _meta(meta.get(f), actor) for f in known},
        due_at=to_naive_utc(due_at),
        sell_currency=settings_store.company(db).base_currency,
        **contact,
        **values,
    )
    db.add(quote)
    db.flush()
    if thread:
        if thread.quote_id is None:
            thread.quote_id = quote.id
        if thread.customer_id is None and customer:
            thread.customer_id = customer.id
        db.flush()
    route = links.lane(quote)
    record(db, "quote", quote.id, "created", f"Created {quote.ref}{f': {route}' if route else ''}", actor)
    return quote


def merge_fields(
    db: Session, quote: Quote, fields: dict[str, Any], meta: Optional[dict[str, dict]], actor: Actor
) -> list[str]:
    """Adds what a new message or document tells us. Returns the fields that changed.

    Fills gaps. Before the price is out, it also replaces a value nobody has checked with a reading that is at
    least as sure, because later messages often correct earlier ones. Values a person checked are never touched.
    """
    if quote.stage not in OPEN_STAGES:
        return []
    meta = meta or {}
    metas = dict(quote.field_meta or {})
    changed = []
    for field, value in _usable(fields).items():
        current, old = getattr(quote, field), metas.get(field)
        new = _meta(meta.get(field), actor)
        if old and old.get("verified"):
            continue
        empty = current is None or current == "" or (field == "hazardous" and not current)
        if current == value:
            continue
        if not empty:
            surer = old is not None and (new.get("confidence") or 0) >= (old.get("confidence") or 0)
            if not surer or quote.stage == "quoted":
                continue
        setattr(quote, field, value)
        metas[field] = new
        changed.append(field)
    if fields.get("items") and not quote.items:
        items = _items(fields["items"])
        if items:
            quote.items = items
            metas["items"] = _meta(meta.get("items"), actor)
            changed.append("items")
    if changed:
        quote.field_meta = metas
        db.flush()
        record(db, "quote", quote.id, "fields_read", f"Filled in {_labels(changed)}", actor, fields=changed)
    return changed


def edit(db: Session, quote: Quote, values: dict[str, Any], actor: Actor) -> None:
    """values: only what the person sent. Cargo they typed counts as checked."""
    always_allowed = {"owner_id", "customer_id", "contact_name", "contact_email"}
    if set(values) - always_allowed:
        _lock_open(db, quote)
    values = checks.fit(Quote, values)
    if "customer_id" in values:
        customer = checks.linked(db, Customer, values["customer_id"], "customer")
        if customer:
            values.setdefault("contact_name", quote.contact_name or customer.contact_name)
            values.setdefault("contact_email", quote.contact_email or customer.email)
    checks.linked(db, User, values.get("owner_id"), "team member")
    if values.get("contact_email"):
        values["contact_email"] = values["contact_email"].lower()
        if quote.customer_id is None and "customer_id" not in values:
            found = customers.resolve(db, email=values["contact_email"], name=values.get("contact_name"))
            values["customer_id"] = found.id if found else None
    if "due_at" in values:
        values["due_at"] = to_naive_utc(values["due_at"])
    if "items" in values:
        values["items"] = _items(values["items"] or [])
    if values.get("kind", "") is None:
        del values["kind"]
    if "hazardous" in values:
        values["hazardous"] = bool(values["hazardous"])

    metas = dict(quote.field_meta or {})
    changed = []
    for field, value in values.items():
        value = None if value == "" else value
        if field in CARGO_FIELDS or field == "items":
            if value is None or value == []:
                metas.pop(field, None)
            else:
                metas[field] = {"source": "user", "verified": True}
        if getattr(quote, field) != value:
            setattr(quote, field, value)
            changed.append(field)
    quote.field_meta = metas
    db.flush()
    if {"customer_id", "owner_id"} & set(changed):
        db.refresh(quote, ["customer", "owner"])
    if changed:
        names = {"owner_id": "owner", "customer_id": "customer", "due_at": "due date", "kind": "type of quote"}
        text = ", ".join(names.get(f) or _labels([f]) for f in changed)
        record(db, "quote", quote.id, "updated", f"Changed {text}", actor, fields=changed)
    if "terms" in changed:
        _pull_back_price(db, quote, actor)


def confirm(db: Session, quote: Quote, fields: list[str], actor: Actor) -> None:
    metas = dict(quote.field_meta or {})
    unknown = [f for f in fields if f not in FIELD_LABELS]
    if unknown:
        raise HTTPException(400, f"There is no field called {unknown[0]}")
    confirmed = []
    for field in fields or list(metas):
        if not getattr(quote, field, None) and field != "hazardous":
            continue
        if not metas.get(field, {}).get("verified"):
            metas[field] = {"source": "user", **metas.get(field, {}), "verified": True}
            confirmed.append(field)
    if confirmed:
        quote.field_meta = metas
        db.flush()
        record(db, "quote", quote.id, "confirmed", f"Checked {_labels(confirmed)}", actor, fields=confirmed)


def create_from_text(
    db: Session, text: str, *, contact_name: Optional[str], contact_email: Optional[str], user: User
) -> Quote:
    from app.ai import extract

    text = text.replace("\x00", "")
    found = extract.read_request(db, text)
    # Pasted by a person, but read by AI or rules: still to be checked.
    meta = {f: {"source": "email", **(found.meta.get(f) or {}), "verified": False} for f in (*found.fields, "items")}
    quote = create_quote(
        db,
        fields=found.fields,
        meta=meta,
        kind=found.kind,
        items=found.items,
        contact_name=contact_name,
        contact_email=contact_email,
        actor=Actor.user(user),
        owner=user,
    )
    record(db, "quote", quote.id, "note", f"Created from this text:\n\n{text}", Actor.user(user))
    return quote


# --- Asking the customer --------------------------------------------------------------------


def request_info_email(db: Session, quote: Quote) -> tuple[str, str]:
    return links.info_request_email(db, quote, [_QUESTIONS[f] for f in missing_fields(quote)])


def ask_missing(db: Session, quote: Quote, user: User) -> OutboxItem:
    """A draft to read first. Pressing the button twice gives one draft."""
    _lock_open(db, quote)
    if not missing_fields(quote):
        raise HTTPException(409, "Nothing is missing: this request has everything needed for a price")
    if not quote.contact_email:
        raise HTTPException(409, "Add the customer's email address first")
    waiting = db.scalar(
        select(OutboxItem)
        .where(OutboxItem.quote_id == quote.id, OutboxItem.kind == "missing_info", OutboxItem.status == "pending")
        .order_by(OutboxItem.id.desc())
        .limit(1)
    )
    subject, body = request_info_email(db, quote)
    if waiting:
        if waiting.original_body is None:  # nobody has edited it: bring it up to date
            waiting.subject, waiting.body, waiting.to_emails = subject, body, [quote.contact_email]
            db.flush()
        return waiting
    item = outbox.queue(
        db,
        author="user",
        kind="missing_info",
        title=f"Ask for missing details: {quote.ref}",
        to=[quote.contact_email],
        subject=subject,
        body=body,
        thread=quote.thread,
        quote=quote,
        user=user,
    )
    return _hold(db, item)


# --- Asking vendors -------------------------------------------------------------------------


def _never_left(db: Session, quote: Quote) -> set[int]:
    """Rate requests whose email somebody stopped. The partner never heard of us, so they may be asked again."""
    queued = [r.id for r in quote.rate_requests if r.status == "queued"]
    if not queued:
        return set()
    alive = select(OutboxItem.rate_request_id).where(
        OutboxItem.rate_request_id.in_(queued), OutboxItem.kind == "rate_request", OutboxItem.status != "dismissed"
    )
    return set(queued) - set(db.scalars(alive))


def asked_partners(db: Session, quote: Quote) -> set[int]:
    stopped = _never_left(db, quote)
    return {r.partner_id for r in quote.rate_requests if r.id not in stopped}


def request_rates(
    db: Session,
    quote: Quote,
    partner_ids: Iterable[int],
    *,
    respond_by: Optional[datetime] = None,
    note: Optional[str] = None,
    user: Optional[User],
    agent: str = "",
    reasons: Optional[dict[int, str]] = None,
) -> list[RateRequest]:
    """One separate email per vendor. Returns the new requests; partners already asked are skipped.

    From an agent (user=None) the emails wait in Approvals, and nobody counts as asked until one has left.
    """
    _lock_open(db, quote)
    if quote.kind == "freight" and not (
        (quote.origin or quote.origin_country) and (quote.destination or quote.destination_country)
    ):
        raise HTTPException(409, "Add where the goods go from and to first, so vendors can price it")
    if quote.kind == "supply" and "items" in missing_fields(quote):
        raise HTTPException(409, "Add the items you need first, so vendors can price them")
    note = checks.fit(RateRequest, {"note": note or None})["note"]
    respond_by = to_naive_utc(respond_by)
    if respond_by is None:
        respond_by = utcnow() + timedelta(hours=settings_store.company(db).rate_request_hours)
    elif respond_by <= utcnow():
        raise HTTPException(400, "The deadline for answers is in the past")

    asked = asked_partners(db, quote)
    wanted = [i for i in dict.fromkeys(partner_ids) if i not in asked]
    found = {p.id: p for p in db.scalars(select(Partner).where(Partner.id.in_(wanted)))}
    if len(found) < len(wanted):
        raise HTTPException(400, "One of those partners no longer exists. Refresh the page and try again.")
    if inactive := [found[i].company for i in wanted if not found[i].active]:
        raise HTTPException(400, f"{', '.join(inactive)}: deactivated. Activate them first to ask for a rate.")
    blocked = [(found[i].company, partners.blocked_reason(found[i])) for i in wanted]
    if blocked := [f"{company} ({reason.lower()})" for company, reason in blocked if reason]:
        raise HTTPException(400, f"Cannot ask {', '.join(blocked)}. Update the dates on their page first.")

    earlier = {r.partner_id: r for r in quote.rate_requests}
    created = []
    for partner_id in wanted:
        partner = found[partner_id]
        request = earlier.get(partner_id)
        if request is None:
            request = RateRequest(quote_id=quote.id, partner_id=partner_id)
            try:
                with db.begin_nested():
                    db.add(request)
            except IntegrityError:  # a colleague asked them at the same moment
                continue
        request.respond_by, request.note = respond_by, note
        db.flush()
        subject, body = links.rate_request_email(db, request)
        # No thread: this quote's conversation is with the customer, and replying "in" it would show the vendor
        # whose request it is.
        outbox.queue(
            db,
            author=agent or "user",
            kind="rate_request",
            title=f"Rate request {quote.ref} to {partner.company}",
            reason=(reasons or {}).get(partner_id),
            to=[channels.address_of(partner)],
            subject=subject,
            body=body,
            quote=quote,
            partner=partner,
            rate_request=request,
            user=user,
        )
        if user:
            record(db, "partner", partner.id, "rate_requested", f"Asked for a rate on {quote.ref}", Actor.user(user))
        created.append(request)
    if agent:
        db.flush()
        db.refresh(quote, ["rate_requests"])
    elif created:
        if quote.stage == "new":
            quote.stage = "sourcing"
        db.flush()
        db.refresh(quote, ["rate_requests"])
        names = ", ".join(r.partner.company for r in created)
        text = f"Asked {_count(len(created), 'vendor')} for a rate: {names}"
        record(db, "quote", quote.id, "rates_requested", text, Actor.user(user))
    return created


def reminder_email(db: Session, rate_request: RateRequest) -> tuple[str, str]:
    return links.reminder_email(db, rate_request)


def remind(db: Session, request: RateRequest, user: User) -> None:
    quote, partner = request.quote, request.partner
    _lock_open(db, quote)
    if request.status not in ("sent", "viewed"):
        why = {
            "queued": "Our first email to them has not gone out yet",
            "answered": f"{partner.company} already answered",
            "declined": f"{partner.company} already said no to this one",
        }.get(request.status, "This request is closed")
        raise HTTPException(409, why)
    outbox.cancel_agent_drafts(db, reason="You sent a reminder", rate_request_id=request.id, kind="rate_reminder")
    on_its_way = select(OutboxItem.id).where(
        OutboxItem.rate_request_id == request.id,
        OutboxItem.kind == "rate_reminder",
        OutboxItem.status.in_(("pending", "scheduled", "sending")),
    )
    if db.scalar(on_its_way.limit(1)):
        return
    subject, body = reminder_email(db, request)
    outbox.queue(
        db,
        author="user",
        kind="rate_reminder",
        title=f"Reminder {quote.ref} to {partner.company}",
        to=[channels.address_of(partner)],
        subject=subject,
        body=body,
        quote=quote,
        partner=partner,
        rate_request=request,
        user=user,
    )
    record(db, "quote", quote.id, "reminded", f"Reminded {partner.company}", Actor.user(user))


# --- Offers -----------------------------------------------------------------------------------


def _lines(lines: Iterable[Any]) -> tuple[list[dict], float]:
    cleaned = []
    for line in lines:
        label = line.label if isinstance(line, s.ChargeLine) else line["label"]
        amount = line.amount if isinstance(line, s.ChargeLine) else line["amount"]
        cleaned.append(
            {"label": links.one_line(label).replace("\x00", "")[:200] or "Charge", "amount": round(float(amount), 2)}
        )
    total = round(sum(line["amount"] for line in cleaned), 2)
    if not total > 0:  # also catches "not a number"
        raise HTTPException(400, "The total must be more than zero")
    return cleaned, total


def _clear_selection(db: Session, quote: Quote, why: str, actor: Actor) -> None:
    quote.selected_offer = None
    quote.cost_total = None
    db.flush()
    text = f"{why}, so no offer is chosen any more. Check the price before you go on."
    record(db, "quote", quote.id, "selection_cleared", text, actor)


def record_offer(
    db: Session,
    quote: Quote,
    partner: Partner,
    *,
    currency: str,
    lines: Iterable[Any],
    source: str,
    message=None,
    needs_review: bool = False,
    evidence: Optional[str] = None,
    transit_days: Optional[int] = None,
    free_days: Optional[int] = None,
    valid_until=None,
    carrier: Optional[str] = None,
    routing: Optional[str] = None,
    notes: Optional[str] = None,
    rate_ref: Optional[dict] = None,
    actor: Actor,
) -> Offer:
    """A partner has one offer per quote: a new one takes the place of the last. 409 once the quote is closed."""
    _lock_open(db, quote)
    lines, total = _lines(lines)
    details = checks.fit(
        Offer,
        {
            "carrier": carrier,
            "routing": routing,
            "notes": notes,
            "transit_days": transit_days,
            "free_days": free_days,
            "valid_until": valid_until,
        },
        truncate=source == "email",
    )
    request = db.scalar(
        select(RateRequest).where(RateRequest.quote_id == quote.id, RateRequest.partner_id == partner.id)
    )
    if source == "sheet":
        request = None  # looking up a contract is not an answer from them
    previous = db.scalars(
        select(Offer).where(Offer.quote_id == quote.id, Offer.partner_id == partner.id).order_by(Offer.id)
    ).all()
    last = previous[-1] if previous else None
    if last and (last.currency, last.total) == (currency, total) and not last.needs_review:
        repeats_what_we_know = needs_review  # "see my offer on your page": keep the one that needs no checking
        clicked_twice = last.lines == lines and all(getattr(last, k) == v for k, v in details.items())
        if repeats_what_we_know or clicked_twice:
            return last

    if any(o.id == quote.selected_offer_id for o in previous):
        _clear_selection(db, quote, f"{partner.company} changed the offer you had chosen", actor)
    for offer in previous:
        db.delete(offer)
    offer = Offer(
        quote_id=quote.id,
        partner=partner,
        rate_request_id=request.id if request else None,
        message_id=message.id if message else None,
        source=source,
        currency=currency,
        lines=lines,
        total=total,
        needs_review=needs_review,
        evidence=evidence,
        rate_ref=rate_ref,
        **details,
    )
    db.add(offer)
    if quote.stage == "new":
        quote.stage = "sourcing"
    if request:
        request.status, request.responded_at, request.decline_reason = "answered", utcnow(), None
        _withdraw(db, "They have answered", ["rate_reminder"], rate_request_id=request.id)
    db.flush()
    db.refresh(quote, ["offers", "rate_requests"])

    check = " Read from an email: check it before you use it." if needs_review else ""
    data = {"offer_id": offer.id, "partner_id": partner.id, "currency": currency, "total": total}
    if last:
        old = money(last.currency, last.total)
        data |= {"previous_currency": last.currency, "previous_total": last.total}
        text, verb = f"changed their offer from {old} to {money(currency, total)}", "offer_changed"
    else:
        text, verb = f"offered {money(currency, total)}", "offer_received"
    if source == "sheet":
        where = (
            f"{rate_ref['filename']}, tab {rate_ref['tab']}, row {rate_ref['row']}" if rate_ref else "their rate sheet"
        )
        text = f"Contract rate with {partner.company}: {money(currency, total)}, from {where}"
        record(db, "quote", quote.id, verb, text, actor, **data)
        return offer
    record(db, "quote", quote.id, verb, f"{partner.company} {text}.{check}".rstrip("."), actor, **data)
    record(db, "partner", partner.id, verb, f"{links.sentence(text)} on {quote.ref}", actor, **data)
    return offer


def edit_offer(db: Session, quote: Quote, offer: Offer, values: dict[str, Any], actor: Actor) -> None:
    """Saving counts as checking, even when nothing changed."""
    _lock_open(db, quote)
    before = (offer.currency, offer.total)
    values = checks.fit(Offer, values)
    lines = values.pop("lines", None)
    if lines is not None:
        if not lines:
            raise HTTPException(400, "An offer needs at least one charge")
        before_lines = offer.lines
        offer.lines, offer.total = _lines(lines)
        if offer.source == "sheet" and offer.lines != before_lines:
            offer.source, offer.rate_ref = "user", None  # changed by hand, so no longer what the sheet says
    if values.get("currency", "") is None:
        del values["currency"]
    for key, value in values.items():
        setattr(offer, key, value)
    was_unchecked, offer.needs_review = offer.needs_review, False
    db.flush()
    after = (offer.currency, offer.total)
    company = offer.partner.company
    if before != after:
        text = f"Changed the offer from {company} from {money(*before)} to {money(*after)}"
    else:
        text = f"{'Checked' if was_unchecked else 'Updated'} the offer from {company}"
    record(db, "quote", quote.id, "offer_edited", text, actor, offer_id=offer.id)


def delete_offer(db: Session, quote: Quote, offer: Offer, actor: Actor) -> None:
    _lock_open(db, quote)
    company, price = offer.partner.company, money(offer.currency, offer.total)
    if quote.selected_offer_id == offer.id:
        _clear_selection(db, quote, f"The offer from {company} was removed", actor)
    request = db.get(RateRequest, offer.rate_request_id) if offer.rate_request_id else None
    if request and request.status == "answered":  # back to waiting for them
        request.status = "viewed" if request.viewed_at else "sent" if request.sent_at else "queued"
        request.responded_at = None
    db.delete(offer)
    db.flush()
    db.refresh(quote, ["offers"])
    record(db, "quote", quote.id, "offer_removed", f"Removed the offer of {price} from {company}", actor)


def record_decline(db: Session, rate_request: RateRequest, reason: Optional[str], actor: Actor) -> None:
    quote, partner = rate_request.quote, rate_request.partner
    _lock_open(db, quote)
    db.refresh(rate_request)
    if rate_request.status == "declined":
        return
    reason = checks.fit(RateRequest, {"decline_reason": reason or None}, truncate=True)["decline_reason"]
    because = f": {reason}" if reason else ""
    offer = db.scalar(select(Offer).where(Offer.quote_id == quote.id, Offer.partner_id == partner.id))
    if offer and actor.type == "agent":
        # A price on file is worth more than how an email was read. A person decides.
        text = f"{partner.company} seems to take back their offer{because}. Check their email."
        record(db, "quote", quote.id, "decline_unclear", text, actor)
        return
    if offer:
        if quote.selected_offer_id == offer.id:
            _clear_selection(db, quote, f"{partner.company} took back the offer you had chosen", actor)
        db.delete(offer)
    rate_request.status, rate_request.responded_at = "declined", utcnow()
    rate_request.decline_reason = reason
    _withdraw(db, "They have answered", ["rate_reminder"], rate_request_id=rate_request.id)
    db.flush()
    db.refresh(quote, ["offers"])
    took_back = f"took back their offer of {money(offer.currency, offer.total)}" if offer else "declined"
    record(db, "quote", quote.id, "declined", f"{partner.company} {took_back}{because}", actor)
    record(db, "partner", partner.id, "declined", f"{links.sentence(took_back)} on {quote.ref}{because}", actor)


def mark_viewed(db: Session, request: RateRequest) -> None:
    if request.status not in ("queued", "sent"):
        return
    request.status, request.viewed_at = "viewed", utcnow()
    db.flush()
    company = request.partner.company
    record(
        db, "quote", request.quote_id, "request_viewed", f"{company} opened the request", Actor.partner(request.partner)
    )


# --- Our price -----------------------------------------------------------------------------------


def _pull_back_price(db: Session, quote: Quote, actor: Actor) -> None:
    """The customer's page shows the live price and lets them accept it, so a price that is being changed must
    not stay up, and an email with the old one must not leave."""
    stopped = _withdraw(db, "The price changed", ["quote", "quote_followup"], quote_id=quote.id)
    if quote.stage == "quoted":
        quote.stage, quote.sent_at, quote.viewed_at = "sourcing", None, None
        db.flush()
        text = "The customer's link is paused until you send the new price"
        record(db, "quote", quote.id, "price_withdrawn", text, actor)
    elif stopped:
        record(db, "quote", quote.id, "email_stopped", "Stopped the email with the old price", actor)


def set_price(db: Session, quote: Quote, body: s.PriceIn, actor: Actor) -> None:
    _lock_open(db, quote)
    offer = None
    if body.offer_id is not None:
        offer = db.get(Offer, body.offer_id)
        if offer is None or offer.quote_id != quote.id:
            raise HTTPException(400, "That offer is no longer there. Refresh the page and choose again.")
    company = settings_store.company(db)
    lines, total = _lines(body.lines)
    cost = None
    if offer:
        cost = settings_store.convert(company, offer.total, offer.currency, body.currency)
        if cost is None:
            raise HTTPException(
                400, f"There is no exchange rate between {offer.currency} and {body.currency}. Add one in Settings."
            )
    today = utcnow().date()
    valid_until = body.valid_until
    if "valid_until" not in body.model_fields_set:
        valid_until = today + timedelta(days=company.quote_valid_days)
    if valid_until and valid_until < today:
        raise HTTPException(400, "The price must be valid until today or later")
    values = {
        "selected_offer_id": offer.id if offer else None,
        "sell_currency": body.currency,
        "sell_lines": lines,
        "sell_total": total,
        "valid_until": valid_until,
        **({"terms": body.terms or None} if "terms" in body.model_fields_set else {}),
    }
    changed = any(getattr(quote, k) != v for k, v in values.items())
    quote.selected_offer = offer
    for key, value in values.items():
        setattr(quote, key, value)
    quote.cost_total = cost
    db.flush()
    text = f"Priced at {money(body.currency, total)}"
    if offer:
        text += f" on the offer from {offer.partner.company} ({money(offer.currency, offer.total)})"
    # The offer as it was is kept here, to notice when it changes afterwards.
    snapshot = {"offer_total": offer.total, "offer_currency": offer.currency} if offer else {}
    offer_id = offer.id if offer else None
    if changed or offer_changed_since_pricing(db, quote):
        record(db, "quote", quote.id, "priced", text, actor, offer_id=offer_id, total=total, **snapshot)
    if changed:
        _pull_back_price(db, quote, actor)


def _last_priced(db: Session, quote: Quote) -> Optional[Event]:
    return db.scalar(
        select(Event)
        .where(Event.entity_type == "quote", Event.entity_id == quote.id, Event.verb == "priced")
        .order_by(Event.id.desc())
        .limit(1)
    )


def offer_changed_since_pricing(db: Session, quote: Quote) -> bool:
    priced = _last_priced(db, quote)
    if priced is None or priced.data.get("offer_id") is None:
        return False
    offer = db.get(Offer, quote.selected_offer_id) if quote.selected_offer_id else None
    if offer is None:
        return True
    before = (priced.data["offer_id"], priced.data["offer_total"], priced.data["offer_currency"])
    return before != (offer.id, offer.total, offer.currency)


def send_quote(db: Session, quote: Quote, message: Optional[str], user: User) -> OutboxItem:
    _lock_open(db, quote)
    if quote.sell_total is None:
        raise HTTPException(409, "Build a price first")
    if not quote.contact_email:
        raise HTTPException(409, "Add the customer's email address first")
    if quote.valid_until and quote.valid_until < utcnow().date():
        raise HTTPException(409, f"This price was valid until {day(quote.valid_until)}. Choose a later date first.")
    if quote.selected_offer and quote.selected_offer.needs_review:
        company = quote.selected_offer.partner.company
        raise HTTPException(409, f"The offer from {company} was read from an email. Check it before you send a price.")
    if offer_changed_since_pricing(db, quote):
        raise HTTPException(409, "The vendor's offer changed after you built this price. Check it and save it again.")
    subject, body = links.quote_email(db, quote, message and message.replace("\x00", ""))
    # A second click replaces the first email instead of sending two.
    _withdraw(db, "Replaced by a newer email", ["quote", "quote_followup"], quote_id=quote.id)
    item = outbox.queue(
        db,
        author="user",
        kind="quote",
        title=f"Quote {quote.ref}: {money(quote.sell_currency, quote.sell_total)}",
        to=[quote.contact_email],
        subject=subject,
        body=body,
        thread=quote.thread,
        quote=quote,
        user=user,
    )
    text = (
        f"Sending the price of {money(quote.sell_currency, quote.sell_total)} to {channels.shown(quote.contact_email)}"
    )
    record(db, "quote", quote.id, "price_queued", text, Actor.user(user), outbox_id=item.id)
    return item


def followup_email(db: Session, quote: Quote) -> tuple[str, str]:
    return links.followup_email(db, quote)


def mark_sent(db: Session, item: OutboxItem, message_ref: Optional[str] = None) -> None:
    """Called once an email has really left."""
    now = utcnow()
    request = db.get(RateRequest, item.rate_request_id) if item.rate_request_id else None
    if item.kind == "rate_request" and request:
        if request.status == "queued":
            request.status = "sent"
        request.sent_at = request.sent_at or now
        request.message_ref = message_ref or request.message_ref
        if item.author != "user" and request.quote.stage == "new":
            request.quote.stage = "sourcing"
    elif item.kind == "rate_reminder" and request:
        request.reminder_count = (request.reminder_count or 0) + 1
        request.last_reminder_at = now
    elif item.kind == "quote" and item.quote_id:
        quote = db.get(Quote, item.quote_id)
        _lock(db, quote)
        user = db.get(User, item.decided_by_id) if item.decided_by_id else None
        actor = Actor.user(user) if user else SYSTEM
        priced = _last_priced(db, quote)
        if quote.stage not in OPEN_STAGES:
            return
        if priced and item.created_at < priced.created_at:
            # The price was changed in the seconds this was leaving. Going live now would show the unsent one.
            text = "An email with the older price had already left. Send the new price to replace it."
            record(db, "quote", quote.id, "price_withdrawn", text, actor)
            return
        quote.stage, quote.sent_at = "quoted", now
        record(db, "quote", quote.id, "price_sent", f"Sent the price to {', '.join(item.to_emails)}", actor)
    db.flush()


# --- Won or lost -----------------------------------------------------------------------------------


def _notify_partners(db: Session, quote: Quote, told: Sequence[RateRequest], chosen: Optional[Offer], actor: Actor):
    offers = {o.partner_id: o for o in quote.offers}
    everyone = {r.partner_id: r for r in told} | {i: None for i in offers if i not in {r.partner_id for r in told}}
    user = db.get(User, actor.user_id) if actor.user_id else None
    for partner_id, request in everyone.items():
        partner = db.get(Partner, partner_id)
        if not partner.active:
            continue
        won = chosen is not None and chosen.partner_id == partner_id
        subject, body = links.outcome_email(db, quote, partner, won=won, offer=offers.get(partner_id), chosen=chosen)
        item = outbox.queue(
            db,
            author="user",
            kind="outcome_notice",
            title=f"Tell {partner.company} about {quote.ref}: {'awarded' if won else 'not this time'}",
            reason=None if user else "The customer answered through their link",
            to=[channels.address_of(partner)],
            subject=subject,
            body=body,
            quote=quote,
            partner=partner,
            rate_request=request,
            user=user,
            dedupe_key=f"outcome:{quote.id}:{partner_id}",
        )
        if item and user is None:
            _hold(db, item)


def decide(
    db: Session, quote: Quote, outcome: str, reason: Optional[str], actor: Actor, notify_partners: bool = True
) -> None:
    """Saying the same thing twice is harmless. Won creates the shipment."""
    if outcome not in ("won", "lost"):
        raise ValueError(outcome)
    _lock(db, quote)
    if quote.stage == outcome:
        return
    if quote.stage not in OPEN_STAGES:
        raise HTTPException(409, f"{quote.ref} is already marked as {quote.stage}")
    if outcome == "won" and quote.sell_total is None and quote.selected_offer_id is None:
        raise HTTPException(409, "Build a price first, so the shipment knows what was agreed")
    reason = (reason or "").replace("\x00", "").strip() or None
    # Compare-and-set as well as the lock, because SQLite has no row locks.
    changed = db.execute(
        update(Quote)
        .where(Quote.id == quote.id, Quote.stage.in_(("quoted",) if actor.type == "customer" else OPEN_STAGES))
        .values(
            stage=outcome, decided_at=utcnow(), lost_reason=(reason or "")[:255] or None if outcome == "lost" else None
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    db.refresh(quote)
    if not changed:
        if quote.stage == outcome:
            return
        raise HTTPException(409, "This quote changed a moment ago. Refresh the page and try again.")

    unsent = ["rate_request", "rate_reminder", "quote", "quote_followup", "missing_info"]
    _withdraw(db, f"{quote.ref} was {outcome}", unsent, quote_id=quote.id)
    chosen = quote.selected_offer if outcome == "won" else None
    told = [r for r in quote.rate_requests if r.status in ("sent", "viewed", "answered")]
    for request in quote.rate_requests:
        if request.status == "declined":
            continue
        # Won without choosing an offer: we do not know yet who does the work, so nobody is told they lost.
        if request in told and (chosen or outcome == "lost"):
            request.outcome = "won" if chosen and request.partner_id == chosen.partner_id else "lost"
        request.status = "closed"
    db.flush()

    because = f": {reason}" if reason else ""
    if outcome == "won":
        from app.services import shipments

        shipment = shipments.create_from_quote(db, quote, actor)
        db.refresh(quote, ["shipment"])
        who = "The customer accepted" if actor.type == "customer" else "Marked as won"
        text = f"{who}{because}. Created shipment {shipment.ref}"
    else:
        text = f"{'The customer declined' if actor.type == 'customer' else 'Marked as lost'}{because}"
    record(db, "quote", quote.id, outcome, text, actor)
    if notify_partners and (chosen or outcome == "lost"):
        _notify_partners(db, quote, told, chosen, actor)


def customer_decision(db: Session, quote: Quote, decision: str, note: str) -> None:
    """The customer pressed a button on their page."""
    _lock(db, quote)
    status = links.quote_status(quote)
    wanted = {"accept": "accepted", "decline": "declined"}[decision]
    if status == wanted:
        return
    if status in ("accepted", "declined"):
        raise HTTPException(409, f"This quote was already {status}. Reply to our email if something changed.")
    if status == "expired" and decision == "accept":
        raise HTTPException(409, "This price has expired. Reply to our email and we will send you a new one.")
    actor = Actor.customer(quote.contact_name or (quote.customer.name if quote.customer else None))
    decide(db, quote, "won" if decision == "accept" else "lost", note, actor)


def mark_opened(db: Session, quote: Quote) -> None:
    if quote.viewed_at is None and quote.stage == "quoted":
        quote.viewed_at = utcnow()
        db.flush()
        name = quote.contact_name or (quote.customer.name if quote.customer else None)
        record(db, "quote", quote.id, "price_viewed", "The customer opened the quote", Actor.customer(name))


# --- Comparing offers ----------------------------------------------------------------------------------

# What a slower or less reliable vendor costs us, as a share of the price.
DAY_COSTS_PCT = 1.0
LATE_POINT_COSTS_PCT = 0.2


def _recommend(offers: list[tuple[Offer, float]], on_time: dict[int, Optional[float]]) -> tuple[Offer, str]:
    """Lowest price after adding 1% per day slower than the fastest and 0.2% per point less punctual than the best.

    An unknown transit time counts as the slowest, an unknown record as the average, so leaving something out
    never helps.
    """
    days = [o.transit_days for o, _ in offers if o.transit_days is not None]
    records = [on_time[o.partner_id] for o, _ in offers if on_time.get(o.partner_id) is not None]

    def adjusted(entry: tuple[Offer, float]) -> tuple[float, float, int]:
        offer, price = entry
        penalty = 0.0
        if days:
            penalty += (max(days) if offer.transit_days is None else offer.transit_days) - min(days)
        punctual = on_time.get(offer.partner_id)
        late = max(records) - (statistics.fmean(records) if punctual is None else punctual) if records else 0
        return price * (1 + (penalty * DAY_COSTS_PCT + late * LATE_POINT_COSTS_PCT) / 100), price, offer.id

    best, price = min(offers, key=adjusted)
    cheapest, lowest = min(offers, key=lambda e: (e[1], e[0].id))
    fastest = min((o for o, _ in offers if o.transit_days is not None), key=lambda o: o.transit_days, default=None)

    def compared(other: Offer) -> Optional[int]:
        """Days faster (+) or slower (-) than another offer."""
        if best.transit_days is None or other.transit_days is None:
            return None
        return other.transit_days - best.transit_days

    if price == lowest:
        gap = compared(fastest) if fastest else None
        if gap == 0 and len(set(days)) > 1:
            text = f"The cheapest, and also the fastest at {_count(best.transit_days, 'day')}"
        elif gap:
            text = f"The cheapest, and only {_count(-gap, 'day')} slower than the fastest"
        else:
            text = "The cheapest offer"
    else:
        above = (price / lowest - 1) * 100
        text = f"{above:.0f}% above the cheapest" if above >= 1 else "Less than 1% above the cheapest"
        gap = compared(cheapest)
        if gap and gap > 0:
            text += f", but {_count(gap, 'day')} faster"
    punctual = on_time.get(best.partner_id)
    if punctual is not None:
        text += f", with {punctual:g}% of deliveries on time"
    return best, f"{text}."


def offers_out(db: Session, quote: Quote) -> list[s.OfferOut]:
    company = settings_store.company(db)
    today = utcnow().date()
    offers = list(quote.offers)
    base = {o.id: settings_store.convert(company, o.total, o.currency, company.base_currency) for o in offers}
    cards = partners.scorecards(db, [o.partner_id for o in offers])
    on_time = {i: card.on_time_pct for i, card in cards.items()}
    tags: dict[int, list[str]] = {o.id: [] for o in offers}
    reasons: dict[int, str] = {}

    usable = [o for o in offers if not o.needs_review and not (o.valid_until and o.valid_until < today)]
    same_currency = len({o.currency for o in usable}) == 1  # comparable even without an exchange rate
    amounts = {o.id: o.total if same_currency else base[o.id] for o in usable}
    priced = [(o, amounts[o.id]) for o in usable if amounts[o.id] is not None]
    if len(priced) > 1:
        lowest = min(price for _, price in priced)
        if max(price for _, price in priced) > lowest:
            for offer, price in priced:
                if price == lowest:
                    tags[offer.id].append("cheapest")
    timed = [o for o in usable if o.transit_days is not None]
    if len({o.transit_days for o in timed}) > 1:
        fastest = min(o.transit_days for o in timed)
        for offer in timed:
            if offer.transit_days == fastest:
                tags[offer.id].append("fastest")
    if len(priced) > 1:
        best, reasons_text = _recommend(priced, on_time)
        tags[best.id].append("recommended")
        if left_out := len(usable) - len(priced):
            reasons_text += f" {_count(left_out, 'offer')} could not be compared: no exchange rate."
        reasons[best.id] = reasons_text
    for offer in offers:
        if offer.valid_until and offer.valid_until < today:
            tags[offer.id].append("expired")
        elif offer.valid_until and quote.ready_on and offer.valid_until < quote.ready_on:
            tags[offer.id].append("expires_before_ready")

    return [
        offer_out(
            o,
            total_base=base[o.id],
            selected=o.id == quote.selected_offer_id,
            tags=tags[o.id],
            tag_reason=reasons.get(o.id),
            on_time_pct=on_time[o.partner_id],
        )
        for o in offers
    ]


def offer_out(
    offer: Offer,
    *,
    total_base: Optional[float],
    selected: bool,
    tags: Sequence[str] = (),
    tag_reason: Optional[str] = None,
    on_time_pct: Optional[float] = None,
) -> s.OfferOut:
    direct = ("id", "source", "currency", "lines", "total", "carrier", "routing", "transit_days", "free_days")
    direct += ("rate_ref", "valid_until", "notes", "needs_review", "evidence", "message_id", "created_at")
    return s.OfferOut(
        **{f: getattr(offer, f) for f in direct},
        partner=s.PartnerBrief.model_validate(offer.partner),
        total_base=total_base,
        selected=selected,
        tags=list(tags),
        tag_reason=tag_reason,
        partner_on_time_pct=on_time_pct,
    )


def partner_offers(db: Session, partner: Partner) -> list[s.OfferOut]:
    company = settings_store.company(db)
    today = utcnow().date()
    on_time = partners.scorecards(db, [partner.id])[partner.id].on_time_pct
    offers = db.scalars(
        select(Offer)
        .where(Offer.partner_id == partner.id)
        .options(selectinload(Offer.partner), selectinload(Offer.quote))
        .order_by(Offer.created_at.desc(), Offer.id.desc())
        .limit(200)
    )
    return [
        offer_out(
            o,
            total_base=settings_store.convert(company, o.total, o.currency, company.base_currency),
            selected=o.quote.selected_offer_id == o.id,
            tags=["expired"] if o.valid_until and o.valid_until < today else [],
            on_time_pct=on_time,
        )
        for o in offers
    ]


def lane_stats(db: Session, quote: Quote) -> s.LaneStats:
    if not (quote.origin and quote.destination and quote.mode):
        return s.LaneStats(sample=0)
    company = settings_store.company(db)

    def same(column, value: str):
        return func.lower(func.trim(column)) == value.strip().lower()

    rows = db.execute(
        select(Offer.total, Offer.currency, Offer.created_at, Partner.company)
        .join(Quote, Offer.quote_id == Quote.id)
        .join(Partner, Offer.partner_id == Partner.id)
        .where(
            Quote.id != quote.id,
            Quote.kind == quote.kind,
            Quote.mode == quote.mode,
            same(Quote.origin, quote.origin),
            same(Quote.destination, quote.destination),
            Offer.needs_review.is_(False),
        )
        .order_by(Offer.created_at.desc(), Offer.id.desc())
        .limit(500)
    ).all()
    known = [
        (amount, name, at)
        for total, currency, at, name in rows
        if (amount := settings_store.convert(company, total, currency, company.base_currency)) is not None
    ]
    if not known:
        return s.LaneStats(sample=0)
    amounts = [amount for amount, _, _ in known]
    return s.LaneStats(
        sample=len(known),
        low=min(amounts),
        median=round(statistics.median(amounts), 2),
        high=max(amounts),
        last_total=known[0][0],
        last_partner=known[0][1],
        last_at=known[0][2],
    )


# --- API shapes --------------------------------------------------------------------------------------------


def search(
    db: Session, *, stage: Optional[str], customer_id: Optional[int], q: str, limit: int, offset: int
) -> s.Page[s.QuoteRow]:
    where = []
    if stage:
        where.append(Quote.stage == stage)
    if customer_id is not None:
        where.append(Quote.customer_id == customer_id)
    if q := q.replace("\x00", "").strip():
        columns = (Quote.ref, Quote.contact_name, Quote.contact_email, Quote.origin, Quote.destination)
        named = Quote.customer_id.in_(select(Customer.id).where(Customer.name.icontains(q, autoescape=True)))
        where.append(or_(named, *(c.icontains(q, autoescape=True) for c in (*columns, Quote.commodity))))
    rows = db.scalars(
        select(Quote)
        .where(*where)
        .options(*ROW_LOAD)
        .order_by(Quote.created_at.desc(), Quote.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(Quote.id)).where(*where)) or 0
    return s.Page[s.QuoteRow](items=to_rows(db, rows), total=total)


def goods(quote: Quote) -> Optional[str]:
    """What to call the goods in a list. A supply request often has items and no cargo description."""
    if quote.commodity or not quote.items:
        return quote.commodity
    more = len(quote.items) - 1
    return f"{quote.items[0].get('description')}{f' and {more} more' if more else ''}"


def to_brief(quote: Optional[Quote]) -> Optional[s.QuoteBrief]:
    if quote is None:
        return None
    brief = s.QuoteBrief.model_validate(quote)
    brief.commodity = goods(quote)
    return brief


def _drafts(db: Session, ids: Iterable[int]) -> dict[int, list[OutboxItem]]:
    """What waits in Approvals for these quotes."""
    result: dict[int, list[OutboxItem]] = {i: [] for i in ids}
    waiting = select(OutboxItem).where(
        OutboxItem.quote_id.in_(result), OutboxItem.status == "pending", OutboxItem.kind.in_(("rate_request", "quote"))
    )
    for item in db.scalars(waiting.order_by(OutboxItem.id)):
        result[item.quote_id].append(item)
    return result


def _row_values(quote: Quote, company: s.CompanySettings, drafts: Sequence[OutboxItem]) -> dict[str, Any]:
    direct = ("id", "ref", "kind", "stage", "origin", "destination", "commodity", "mode", "contact_name")
    direct += ("contact_email", "due_at", "created_at", "sent_at", "valid_until", "sell_currency", "sell_total")
    totals = [
        (settings_store.convert(company, o.total, o.currency, company.base_currency), o.needs_review)
        for o in quote.offers
    ]
    best = min((t for t in totals if t[0] is not None), default=(None, False))
    return {
        **{f: getattr(quote, f) for f in direct},
        "cost_total": quote.cost_total,
        "customer": s.CustomerBrief.model_validate(quote.customer) if quote.customer else None,
        "owner": s.UserBrief.model_validate(quote.owner) if quote.owner else None,
        "missing": missing_fields(quote),
        "asked_count": len(quote.rate_requests),
        "drafts": [s.QuoteDraft(id=d.id, kind=d.kind) for d in drafts],
        "offer_count": len(quote.offers),
        "best_offer": best[0],
        "best_offer_needs_review": best[1],
        "offers_to_check": sum(o.needs_review for o in quote.offers),
        "goods": goods(quote),
    }


def to_rows(db: Session, quotes: Sequence[Quote]) -> list[s.QuoteRow]:
    """Load the quotes with ROW_LOAD to avoid a query per row."""
    company = settings_store.company(db)
    drafts = _drafts(db, [q.id for q in quotes])
    return [s.QuoteRow(**_row_values(q, company, drafts[q.id])) for q in quotes]


def to_row(db: Session, quote: Quote) -> s.QuoteRow:
    return to_rows(db, [quote])[0]


def _request_out(request: RateRequest, waiting: set[int]) -> s.RateRequestOut:
    direct = ("id", "status", "respond_by", "sent_at", "viewed_at", "responded_at", "reminder_count", "decline_reason")
    return s.RateRequestOut(
        **{f: getattr(request, f) for f in direct},
        partner=s.PartnerBrief.model_validate(request.partner),
        portal_url=refs.rate_request_url(request),
        needs_approval=request.id in waiting,
    )


def to_out(db: Session, quote: Quote) -> s.QuoteOut:
    company = settings_store.company(db)
    drafts = _drafts(db, [quote.id])[quote.id]
    unsent = {d.rate_request_id for d in drafts if d.kind == "rate_request"}
    own_markup = quote.customer.default_markup_pct if quote.customer else None
    direct = ("items", "field_meta", "sell_lines", "terms", "viewed_at", "decided_at", "lost_reason", "thread_id")
    values = {f: getattr(quote, f) for f in (*CARGO_FIELDS, *direct, "selected_offer_id")}
    return s.QuoteOut(
        **(values | _row_values(quote, company, drafts)),
        shipment_id=quote.shipment.id if quote.shipment else None,
        customer_url=refs.customer_quote_url(quote),
        base_currency=company.base_currency,
        default_markup_pct=company.default_markup_pct if own_markup is None else own_markup,
        rate_requests=[_request_out(r, unsent) for r in quote.rate_requests],
        offers=offers_out(db, quote),
        lane=lane_stats(db, quote),
    )
