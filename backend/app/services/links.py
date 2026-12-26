"""Everything a vendor or a customer gets to see about a quote: the emails and the pages behind their links.

Kept in one place because the privacy rules live here. Vendors never see who the customer is, who else was
asked, or our prices. Customers never see cost, margin or vendors.
"""

import re
from collections.abc import Iterable
from datetime import date, datetime
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import utcnow
from app.domain import refs, settings_store
from app.domain import schemas as s
from app.domain.models import Event, Offer, Partner, Quote, RateRequest, Workspace

NOT_FOUND = "This link does not work. Check that you copied all of it, or ask us for a new one."

CARGO_FIELDS = tuple(s.Cargo.model_fields)


# --- Wording ---------------------------------------------------------------------------


def money(currency: str, amount: float) -> str:
    return f"{currency} {amount:,.0f}" if amount == int(amount) else f"{currency} {amount:,.2f}"


def day(value: date | datetime) -> str:
    return f"{value.day} {value:%b %Y}"


def moment(value: datetime) -> str:
    return f"{day(value)}, {value:%H:%M} UTC"


def number(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def sentence(text: str) -> str:
    """First letter up, the rest untouched. str.capitalize() would turn "USD" and "Dec" into "usd" and "dec"."""
    return text[:1].upper() + text[1:]


def one_line(text: Any) -> str:
    return " ".join(str(text).split())


def lane(source: Any) -> str:
    """ "Shanghai to Jeddah", or whichever half is known."""
    origin = source.origin or source.origin_country
    destination = source.destination or source.destination_country
    if origin and destination:
        return one_line(f"{origin} to {destination}")
    if destination:
        return one_line(f"to {destination}")
    return one_line(f"from {origin}") if origin else ""


def _greeting(name: Optional[str]) -> str:
    return f"Hello {one_line(name)}," if name and name.strip() else "Hello,"


def _sign_off(db: Session) -> str:
    company = settings_store.company(db)
    lines = [company.signature_name, company.signature_title, company.company_name, company.phone]
    return "\n".join(["Best regards,", *(line for line in lines if line)])


def _letter(db: Session, greeting: str, *paragraphs: Optional[str]) -> str:
    return "\n\n".join([greeting, *(p for p in paragraphs if p), _sign_off(db)])


# --- Hiding the customer from vendors ----------------------------------------------------

_EMAIL = re.compile(r"[^\s<>\"'(),;:]+@[^\s<>\"'(),;:]+\.[^\s<>\"'(),;:]*[^\s<>\"'(),;:.]")
_PHONE = re.compile(r"(?:\+|\b00)\d[\d\s().-]{6,}\d")
_LEGAL_SUFFIX = re.compile(
    r"[\s,.]+(?:l\.?l\.?c|ltd|limited|inc|incorporated|corp|corporation|company|co|plc|gmbh|sarl|s\.?a|b\.?v|pvt|pte|"
    r"est|establishment|w\.?l\.?l|fze|fzco|fzc|fz-llc|fzllc|dmcc|private limited)\.?$",
    re.IGNORECASE,
)
_CONTACT_US = "(contact through us)"


def _without_suffix(name: str) -> str:
    while (shorter := _LEGAL_SUFFIX.sub("", name)) != name:
        name = shorter
    return name.strip(" ,.")


def _word(text: str) -> str:
    words = r"\s+".join(re.escape(w) for w in text.split())
    return rf"(?<!\w){words}(?!\w)"


class _Redactor:
    """Takes the customer's identity out of free text. Built from what we know about them, so it catches the
    obvious cases; the person sending the request can still read the text before it goes."""

    def __init__(self, quote: Quote):
        customer = quote.customer
        names = [n.strip() for n in (customer.name if customer else None, quote.contact_name) if n and n.strip()]
        if customer and customer.contact_name:
            names.append(customer.contact_name.strip())
        full = {n for n in names if len(n) > 2}
        short = {_without_suffix(n) for n in full} - full
        # "Shanghai Co" shortened to "Shanghai" would wipe out the port, so places only lose the full name
        # or a shortened name of several words.
        self.place_names = self._compile(full | {n for n in short if " " in n})
        self.names = self._compile(full | {n for n in short if len(n) > 2})
        # A contact is often called by one name: "call Omar on arrival". Case-sensitive, and only where people
        # write sentences, so a contact named Rose Steel does not empty "steel coils".
        contacts = [quote.contact_name, customer.contact_name if customer else None]
        parts = {p for c in contacts if c for p in re.findall(r"\w+", c) if len(p) > 2 and p[0].isupper()}
        self.parts = re.compile("|".join(_word(p) for p in parts)) if parts else None

        from app.services.customers import company_domain

        domains = {customer.domain if customer else None}
        domains |= {company_domain(e) for e in (quote.contact_email, customer.email if customer else None) if e}
        domains = {re.escape(d) for d in domains if d}
        self.domains = re.compile(rf"(?:https?://)?(?:[\w-]+\.)*(?:{'|'.join(domains)})\S*", re.I) if domains else None
        phone = re.sub(r"\D", "", (customer.phone if customer else None) or "")
        self.phone = re.compile(r"\+?" + r"[\s().-]*".join(phone)) if len(phone) >= 6 else None

    @staticmethod
    def _compile(names: Iterable[str]) -> Optional[re.Pattern]:
        ordered = sorted(names, key=len, reverse=True)  # longest first, so "Acme Ltd" wins over "Acme"
        return re.compile("|".join(_word(n) for n in ordered), re.IGNORECASE) if ordered else None

    def __call__(self, text: Optional[str], *, place: bool = False, prose: bool = False) -> Optional[str]:
        if not text:
            return text
        text = _EMAIL.sub(_CONTACT_US, text)
        if self.domains:
            text = self.domains.sub(_CONTACT_US, text)
        if self.phone:
            text = self.phone.sub(_CONTACT_US, text)
        text = _PHONE.sub(_CONTACT_US, text)
        names = self.place_names if place else self.names
        if names:
            text = names.sub("our customer", text)
        if prose and self.parts:
            text = self.parts.sub("our customer", text)
        return text


_PLACES = {"origin", "origin_country", "destination", "destination_country"}


def vendor_cargo(quote: Quote) -> s.Cargo:
    """The request as a vendor may see it."""
    redact = _Redactor(quote)
    values = {f: getattr(quote, f) for f in CARGO_FIELDS}
    # Street addresses name the customer's premises, so they are shared on booking.
    values["pickup_address"] = values["delivery_address"] = None
    if quote.kind != "customs":  # only a broker needs it to work out duty
        values["cargo_value"] = values["cargo_currency"] = None
    for field, value in values.items():
        if isinstance(value, str) and field not in ("mode", "cargo_currency"):
            values[field] = redact(value, place=field in _PLACES, prose=field == "special_instructions")
    return s.Cargo(**values)


def vendor_items(quote: Quote) -> list[s.SupplyItem]:
    redact = _Redactor(quote)
    items = [s.SupplyItem(**i) for i in quote.items or []]
    for item in items:
        item.description = redact(item.description)
        item.sku = redact(item.sku)
    return items


def vendor_note(quote: Quote, note: Optional[str]) -> Optional[str]:
    return _Redactor(quote)(note, prose=True)


# --- Emails to vendors -----------------------------------------------------------------


def _cargo_summary(cargo: s.Cargo, items: list[s.SupplyItem]) -> str:
    def place(city: Optional[str], country: Optional[str]) -> Optional[str]:
        if city and country and country.lower() not in city.lower():
            return f"{city}, {country}"
        return city or country

    rows = [
        ("From", place(cargo.origin, cargo.origin_country)),
        ("To", place(cargo.destination, cargo.destination_country)),
        ("Mode", " ".join(p for p in (cargo.mode, cargo.service) if p)),
        ("Incoterm", cargo.incoterm),
        ("Goods", cargo.commodity),
        ("Equipment", cargo.equipment),
        ("Packages", cargo.packages),
        ("Weight", f"{number(cargo.weight_kg)} kg" if cargo.weight_kg else None),
        ("Volume", f"{number(cargo.volume_cbm)} cbm" if cargo.volume_cbm else None),
        ("Dimensions", cargo.dimensions),
        ("HS code", cargo.hs_code),
        (
            "Goods value",
            money(cargo.cargo_currency, cargo.cargo_value) if cargo.cargo_value and cargo.cargo_currency else None,
        ),
        ("Ready on", day(cargo.ready_on) if cargo.ready_on else None),
        ("Temperature", cargo.temperature),
        ("Dangerous goods", "Yes" if cargo.hazardous else None),
        ("Instructions", cargo.special_instructions),
    ]
    text = "\n".join(f"{label}: {one_line(value)}" for label, value in rows if value)
    if items:
        lines = "\n".join(
            f"- {number(i.quantity)} {i.unit} {one_line(i.description)}{f' ({i.sku})' if i.sku else ''}" for i in items
        )
        text = f"Items:\n{lines}\n\n{text}".strip()
    return text


def _request_topic(quote: Quote) -> str:
    cargo = vendor_cargo(quote)
    if quote.kind == "supply":
        items = vendor_items(quote)
        first = one_line(items[0].description)[:80] if items else "goods"
        what = f"{first} and {len(items) - 1} more" if len(items) > 1 else first
        return f"{what}, {lane(cargo)}" if lane(cargo) else what
    what = "customs clearance" if quote.kind == "customs" else cargo.equipment or cargo.mode
    return ", ".join(p for p in (lane(cargo), one_line(what) if what else None) if p) or "your best rate"


def rate_request_email(db: Session, r: RateRequest) -> tuple[str, str]:
    quote = r.quote
    ask = {"customs": "your charges for this clearance", "supply": "your best price and lead time for these items"}
    return (
        f"[{quote.ref}] Rate request: {_request_topic(quote)}",
        _letter(
            db,
            _greeting(r.partner.contact_name),
            f"Could you send us {ask.get(quote.kind, 'your best rate for this shipment')}?",
            _cargo_summary(vendor_cargo(quote), vendor_items(quote)),
            vendor_note(quote, r.note),
            f"Please answer by {moment(r.respond_by)}." if r.respond_by else None,
            f"Enter your price here, no login needed:\n{refs.rate_request_url(r)}\nor just reply to this email.",
            None if quote.kind == "supply" else "We share the full pickup and delivery addresses on booking.",
        ),
    )


def reminder_email(db: Session, r: RateRequest) -> tuple[str, str]:
    late = r.respond_by is not None and r.respond_by < utcnow()
    if r.respond_by is None:
        deadline = None
    elif late:
        deadline = (
            f"We had hoped to hear from you by {moment(r.respond_by)}. A price is still useful if you can send one."
        )
    else:
        deadline = f"We need prices by {moment(r.respond_by)}."
    return (
        f"Re: [{r.quote.ref}] Rate request: {_request_topic(r.quote)}",
        _letter(
            db,
            _greeting(r.partner.contact_name),
            f"A quick reminder about our rate request {r.quote.ref}: {_request_topic(r.quote)}.",
            deadline,
            f"Enter your price here, no login needed:\n{refs.rate_request_url(r)}\nor just reply to this email.",
            "If this one is not for you, tell us with one click on the same page and we will stop asking.",
        ),
    )


def _price_feedback(db: Session, offer: Offer, chosen: Offer) -> Optional[str]:
    """Useful to the vendor without giving away who won or at what price."""
    company = settings_store.company(db)
    ours = settings_store.convert(company, chosen.total, chosen.currency, offer.currency)
    if not ours:
        return None
    pct = (offer.total / ours - 1) * 100
    slower = (
        offer.transit_days - chosen.transit_days
        if offer.transit_days is not None and chosen.transit_days is not None
        else 0
    )
    if pct >= 1:
        # Coarser when far off: precise enough to act on, too rough to work our number back from.
        rough = round(pct) if pct < 20 else round(pct / 5) * 5
        text = f"For your information, your price was about {rough}% above the rate we chose"
    elif pct > -1:
        text = "Your price was very close to the rate we chose"
    else:
        text = "Your price was competitive; other things decided it this time"
    if slower > 0:
        text += f", and your transit time was {slower} {'day' if slower == 1 else 'days'} longer"
    return text + "."


def outcome_email(
    db: Session, quote: Quote, partner: Partner, *, won: bool, offer: Optional[Offer], chosen: Optional[Offer]
) -> tuple[str, str]:
    topic = _request_topic(quote)
    if won:
        price = f" at {money(offer.currency, offer.total)}" if offer else ""
        return (
            f"[{quote.ref}] We would like to go ahead with you",
            _letter(
                db,
                _greeting(partner.contact_name),
                f"Good news: we would like to go ahead with your offer{price} for {quote.ref}, {topic}.",
                "We will send the booking details next. Please do not start work until you have them.",
            ),
        )
    if chosen is None:
        news = f"{quote.ref}, {topic}, did not go ahead, so we no longer need a price for it."
    elif offer is None:
        news = f"We have now placed {quote.ref}, {topic}, so there is no need to send a price any more."
    else:
        news = f"We went with another offer for {quote.ref}, {topic}."
    return (
        f"[{quote.ref}] Not this time",
        _letter(
            db,
            _greeting(partner.contact_name),
            f"Thank you for {'your offer' if offer else 'looking at our request'}. {news}",
            _price_feedback(db, offer, chosen) if offer and chosen else None,
            "We hope to work with you on the next one.",
        ),
    )


# --- Emails to customers ---------------------------------------------------------------


def _customer_name(quote: Quote) -> Optional[str]:
    return quote.contact_name or (quote.customer.contact_name if quote.customer else None)


def _subject_topic(quote: Quote) -> str:
    if quote.kind == "supply":
        return "your order"
    return lane(quote) or ("your customs clearance" if quote.kind == "customs" else "your shipment")


def info_request_email(db: Session, quote: Quote, questions: list[str]) -> tuple[str, str]:
    listed = "\n".join(f"- {q}" for q in questions)
    return (
        f"[{quote.ref}] A few details for your quote: {_subject_topic(quote)}",
        _letter(
            db,
            _greeting(_customer_name(quote)),
            "Thank you for your request. To give you an accurate price we still need:",
            listed,
            "A short reply to this email is all it takes.",
        ),
    )


def quote_email(db: Session, quote: Quote, message: Optional[str]) -> tuple[str, str]:
    url = refs.customer_quote_url(quote)
    subject = f"[{quote.ref}] Your quote: {_subject_topic(quote)}"
    if message and message.strip():
        text = message.strip()
        return subject, text if url in text else f"{text}\n\nSee the full quote and accept it here:\n{url}"
    lines = "\n".join(f"{one_line(i['label'])}: {money(quote.sell_currency, i['amount'])}" for i in quote.sell_lines)
    total = f"Total: {money(quote.sell_currency, quote.sell_total)}"
    return subject, _letter(
        db,
        _greeting(_customer_name(quote)),
        f"Here is our price for {_subject_topic(quote)}.",
        f"{lines}\n{total}" if len(quote.sell_lines) > 1 else total,
        f"The price is valid until {day(quote.valid_until)}." if quote.valid_until else None,
        f"See the full quote and accept it here, no login needed:\n{url}",
        "If anything is unclear, just reply to this email.",
    )


def followup_email(db: Session, quote: Quote) -> tuple[str, str]:
    until = f" It is valid until {day(quote.valid_until)}." if quote.valid_until else ""
    return (
        f"Re: [{quote.ref}] Your quote: {_subject_topic(quote)}",
        _letter(
            db,
            _greeting(_customer_name(quote)),
            f"I wanted to check whether our price for {_subject_topic(quote)} works for you.{until}",
            f"You can see it and accept it here:\n{refs.customer_quote_url(quote)}",
            "If something needs to change, tell us and we will look at it again.",
        ),
    )


# --- Pages -----------------------------------------------------------------------------


def public_company(db: Session) -> s.PublicCompany:
    company = settings_store.company(db)
    return s.PublicCompany(
        name=company.company_name, phone=company.phone, email=settings_store.mailbox(db).email_address
    )


def open_link(db: Session, query: Select) -> Any:
    """The one row a secret link points to. The session then works for whoever owns it."""
    with tenancy.everywhere(db):
        row = db.scalar(query)
    workspace = db.get(Workspace, row.workspace_id) if row else None
    if workspace is None or not workspace.active:
        return None
    tenancy.use(db, workspace.id)
    return row


def find_rate_request(db: Session, token: str) -> RateRequest:
    row = open_link(db, select(RateRequest).where(RateRequest.token == token))
    if row is None:
        raise HTTPException(404, NOT_FOUND)
    return row


def find_quote(db: Session, token: str) -> Quote:
    """Only a price that was sent has a page."""
    quote = open_link(db, select(Quote).where(Quote.public_token == token))
    if quote is None or quote.sell_total is None:
        raise HTTPException(404, NOT_FOUND)
    if quote.sent_at is None:
        sent_before = select(Event.id).where(
            Event.entity_type == "quote", Event.entity_id == quote.id, Event.verb == "price_withdrawn"
        )
        if db.scalar(sent_before.limit(1)):
            raise HTTPException(409, "We are updating this price. You will get an email with the new one shortly.")
        raise HTTPException(404, NOT_FOUND)
    return quote


def check_open_for_offers(r: RateRequest) -> None:
    quote = r.quote
    if r.status == "closed" or quote.stage in ("won", "lost") or quote_status(quote) == "expired":
        raise HTTPException(
            409, "This request has closed, so we cannot take new prices for it. Thank you for your time."
        )
    if not r.partner.active:
        raise HTTPException(409, "We cannot take prices through this link right now. Please reply to our email.")


def quote_status(quote: Quote) -> str:
    if quote.stage in ("won", "lost"):
        return "accepted" if quote.stage == "won" else "declined"
    return "expired" if quote.valid_until and quote.valid_until < utcnow().date() else "open"


def public_quote(db: Session, quote: Quote) -> s.PublicQuote:
    offer = quote.selected_offer
    return s.PublicQuote(
        company=public_company(db),
        ref=quote.ref,
        status=quote_status(quote),
        customer_name=_customer_name(quote) or (quote.customer.name if quote.customer else None),
        kind=quote.kind,
        cargo=s.Cargo(**{f: getattr(quote, f) for f in CARGO_FIELDS}),
        items=quote.items or [],
        currency=quote.sell_currency,
        lines=quote.sell_lines,
        total=quote.sell_total,
        transit_days=offer.transit_days if offer else None,
        valid_until=quote.valid_until,
        terms=quote.terms,
        tracking_url=refs.tracking_url(quote.shipment) if quote.stage == "won" and quote.shipment else None,
    )


def public_rate_request(db: Session, r: RateRequest) -> s.PublicRateRequest:
    quote, partner = r.quote, r.partner
    offer = db.scalar(
        select(Offer)
        .where(Offer.quote_id == quote.id, Offer.partner_id == partner.id)
        .order_by(Offer.id.desc())
        .limit(1)
    )
    fields = ("currency", "carrier", "routing", "transit_days", "free_days", "valid_until")
    return s.PublicRateRequest(
        company=public_company(db),
        ref=quote.ref,
        kind=quote.kind,
        status=r.status,
        partner_company=partner.company,
        currency=offer.currency if offer else partner.currency,
        respond_by=r.respond_by,
        cargo=vendor_cargo(quote),
        items=vendor_items(quote),
        note=vendor_note(quote, r.note),
        # Notes on an offer typed in by our own team are for our own team.
        my_offer=s.PublicOffer.model_construct(
            **{f: getattr(offer, f) for f in fields},
            lines=[s.ChargeLine(**line) for line in offer.lines],
            notes=offer.notes if offer.source != "user" else None,
        )
        if offer
        else None,
        outcome=r.outcome,
        hub_url=refs.hub_url(partner),
    )


_BANK_WORDS = re.compile(
    r"\biban\b|\bswift\s*(?:code|/|:)|\bbic\s*(?:code|:)|\baccount\s*(?:no\b|number|#)|\ba/c\s*(?:no\b|number|:)"
    r"|\bbank\s+(?:account|details|transfer to)|\bsort\s+code\b",
    re.IGNORECASE,
)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")


def _is_iban(text: str) -> bool:
    text = text.replace(" ", "")
    return int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 == 1


def refuse_bank_details(*texts: Optional[str]) -> None:
    """Changed bank details are how invoice fraud works, and a link can be forwarded to anyone."""
    for text in filter(None, texts):
        if _BANK_WORDS.search(text) or any(_is_iban(m) for m in _IBAN.findall(text)):
            raise HTTPException(
                400,
                "For everyone's safety we never take bank details through this page. Please leave them out; "
                "your contact here will confirm payment details with you by phone.",
            )
