import csv
import io
import re
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from difflib import SequenceMatcher
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.db import utcnow
from app.domain import channels, refs, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import (
    File,
    Invoice,
    Milestone,
    Offer,
    OutboxItem,
    Partner,
    Quote,
    RateRequest,
    Shipment,
    Thread,
)
from app.services import checks, links
from app.services.customers import company_domain, with_number

OPEN_REQUEST = ("queued", "sent", "viewed")
EXPIRING_DAYS = 30


def find_by_email(db: Session, address: str) -> Optional[Partner]:
    """Exact, else the only partner at that company's domain."""
    address = address.strip().lower()
    if number := channels.number_in(address):
        return with_number(db, Partner, number)
    if found := db.scalar(select(Partner).where(func.lower(Partner.email) == address)):
        return found
    domain = company_domain(address)
    if not domain:
        return None
    matches = db.scalars(select(Partner).where(Partner.email.iendswith(f"@{domain}", autoescape=True)).limit(2)).all()
    return matches[0] if len(matches) == 1 else None


# --- Licence and insurance ---------------------------------------------------------------


def compliance(partner: Partner) -> str:
    dates = [d for d in (partner.license_expires_on, partner.insurance_expires_on) if d]
    if not dates:
        return "unknown"
    today = utcnow().date()
    if min(dates) < today:
        return "expired"
    return "expiring" if min(dates) <= today + timedelta(days=EXPIRING_DAYS) else "ok"


def blocked_reason(partner: Partner) -> Optional[str]:
    """Why no work may go to this partner right now."""
    today = utcnow().date()
    expired = [
        f"{what} expired on {links.day(on)}"
        for what, on in (("insurance", partner.insurance_expires_on), ("licence", partner.license_expires_on))
        if on and on < today
    ]
    return links.sentence(" and ".join(expired)) or None


# --- Scorecards --------------------------------------------------------------------------


def _pct(part: int, whole: int) -> Optional[float]:
    return round(100 * part / whole, 1) if whole else None


def _price_ratios(db: Session, ids: Sequence[int]) -> dict[int, list[float]]:
    """offer / cheapest offer on the same quote. Leaves out readings nobody has checked and anything that
    cannot be converted."""
    company = settings_store.company(db)
    mine = aliased(Offer)
    by_quote: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for quote_id, partner_id, currency, total in db.execute(
        select(Offer.quote_id, Offer.partner_id, Offer.currency, Offer.total).where(
            Offer.quote_id.in_(select(mine.quote_id).where(mine.partner_id.in_(ids))),
            Offer.needs_review.is_(False),
        )
    ):
        amount = settings_store.convert(company, total, currency, company.base_currency)
        if amount:
            by_quote[quote_id].append((partner_id, amount))
    ratios: dict[int, list[float]] = defaultdict(list)
    for offers in by_quote.values():
        cheapest = min(amount for _, amount in offers)
        for partner_id, amount in offers:
            ratios[partner_id].append(amount / cheapest)
    return ratios


def _on_time(steps: dict[str, tuple], eta: Optional[date]) -> Optional[bool]:
    """Judged on delivery when it was planned, else on arrival. None: nothing was promised.

    Delivery is never held against the ETA: that is the arrival date, and customs comes in between."""
    for code, promised in (("delivered", None), ("arrived", eta)):
        planned_on, done_at = steps.get(code, (None, None))
        planned_on = planned_on or promised
        if planned_on and done_at:
            return done_at.date() <= planned_on
    return None


def _score(card: dict[str, Any], delivered: int) -> Optional[int]:
    if card["answered"] < 3 and delivered < 3:
        return None
    # Always the cheapest scores 100; half as expensive again scores 0.
    price = None if card["price_index"] is None else max(0.0, 100 - (card["price_index"] - 1) * 200)
    parts = [
        (35, card["on_time_pct"]),
        (25, card["response_rate_pct"]),
        (20, card["invoice_accuracy_pct"]),
        (20, price),
    ]
    known = [(weight, value) for weight, value in parts if value is not None]
    return round(sum(w * v for w, v in known) / sum(w for w, _ in known)) if known else None


def scorecards(db: Session, partner_ids: Iterable[int]) -> dict[int, s.Scorecard]:
    """The same handful of queries however many partners."""
    ids = list(dict.fromkeys(partner_ids))
    if not ids:
        return {}
    requests: dict[int, int] = defaultdict(int)
    answered: dict[int, int] = defaultdict(int)
    hours: dict[int, list[float]] = defaultdict(list)
    for partner_id, status, sent_at, responded_at in db.execute(
        select(RateRequest.partner_id, RateRequest.status, RateRequest.sent_at, RateRequest.responded_at).where(
            RateRequest.partner_id.in_(ids)
        )
    ):
        replied = responded_at is not None or status in ("answered", "declined")
        # A request that never left our outbox says nothing about the partner.
        if not replied and (status == "queued" or (status == "closed" and sent_at is None)):
            continue
        requests[partner_id] += 1
        answered[partner_id] += replied
        if sent_at and responded_at and responded_at >= sent_at:
            hours[partner_id].append((responded_at - sent_at).total_seconds() / 3600)

    offers = dict(
        db.execute(
            select(Offer.partner_id, func.count(Offer.id)).where(Offer.partner_id.in_(ids)).group_by(Offer.partner_id)
        ).all()
    )
    wins = dict(
        db.execute(
            select(Offer.partner_id, func.count(Quote.id))
            .join(Quote, Quote.selected_offer_id == Offer.id)
            .where(Offer.partner_id.in_(ids), Quote.stage == "won")
            .group_by(Offer.partner_id)
        ).all()
    )
    ratios = _price_ratios(db, ids)

    shipments = dict(
        db.execute(
            select(Shipment.partner_id, func.count(Shipment.id))
            .where(Shipment.partner_id.in_(ids), Shipment.status != "cancelled")
            .group_by(Shipment.partner_id)
        ).all()
    )
    delivered: dict[int, int] = defaultdict(int)
    punctual: dict[int, list[bool]] = defaultdict(list)
    done = select(Shipment.id).where(Shipment.partner_id.in_(ids), Shipment.status == "delivered")
    steps: dict[int, dict[str, tuple]] = defaultdict(dict)
    for shipment_id, code, planned_on, done_at in db.execute(
        select(Milestone.shipment_id, Milestone.code, Milestone.planned_on, Milestone.done_at).where(
            Milestone.shipment_id.in_(done), Milestone.code.in_(("arrived", "delivered"))
        )
    ):
        steps[shipment_id][code] = (planned_on, done_at)
    for shipment_id, partner_id, eta, legacy_id in db.execute(
        select(Shipment.id, Shipment.partner_id, Shipment.eta, Shipment.legacy_id).where(Shipment.id.in_(done))
    ):
        delivered[partner_id] += 1
        # v1 only knew when someone last touched a job, not when anything happened.
        verdict = _on_time(steps[shipment_id], eta) if legacy_id is None else None
        if verdict is not None:
            punctual[partner_id].append(verdict)

    invoices: dict[int, int] = defaultdict(int)
    checked: dict[int, list[bool]] = defaultdict(list)
    for partner_id, expected_total, findings in db.execute(
        select(Invoice.partner_id, Invoice.expected_total, Invoice.findings).where(Invoice.partner_id.in_(ids))
    ):
        invoices[partner_id] += 1
        if expected_total is not None or findings:
            checked[partner_id].append(not findings)

    result = {}
    for i in ids:
        card = {
            "requests": requests[i],
            "answered": answered[i],
            "response_rate_pct": _pct(answered[i], requests[i]),
            "median_response_hours": round(statistics.median(hours[i]), 1) if hours[i] else None,
            "offers": offers.get(i, 0),
            "wins": wins.get(i, 0),
            "win_rate_pct": _pct(wins.get(i, 0), offers.get(i, 0)),
            "price_index": round(statistics.fmean(ratios[i]), 3) if ratios.get(i) else None,
            "shipments": shipments.get(i, 0),
            "on_time_pct": _pct(sum(punctual[i]), len(punctual[i])),
            "invoices": invoices[i],
            "invoice_accuracy_pct": _pct(sum(checked[i]), len(checked[i])),
        }
        result[i] = s.Scorecard(**card, score=_score(card, delivered[i]))
    return result


# --- Reading and editing -----------------------------------------------------------------


def to_rows(db: Session, partners: Sequence[Partner]) -> list[s.PartnerRow]:
    ids = [p.id for p in partners]
    if not ids:
        return []
    cards = scorecards(db, ids)
    waiting = dict(
        db.execute(
            select(RateRequest.partner_id, func.count(RateRequest.id))
            .where(RateRequest.partner_id.in_(ids), RateRequest.status.in_(OPEN_REQUEST))
            .group_by(RateRequest.partner_id)
        ).all()
    )
    direct = ("id", "company", "contact_name", "kind", "email", "phone", "modes", "lanes", "preferred", "active")
    direct += ("rating", "license_expires_on", "insurance_expires_on")
    return [
        s.PartnerRow(
            **{f: getattr(p, f) for f in direct},
            compliance=compliance(p),
            scorecard=cards[p.id],
            open_requests=waiting.get(p.id, 0),
        )
        for p in partners
    ]


def to_out(db: Session, partner: Partner) -> s.PartnerOut:
    extra = (
        "address",
        "currency",
        "payment_terms_days",
        "license_number",
        "erp_code",
        "write_to",
        "notes",
        "created_at",
    )
    return s.PartnerOut(
        **dict(to_rows(db, [partner])[0]),
        **{f: getattr(partner, f) for f in extra},
        portal_url=refs.hub_url(partner),
    )


def _clean(db: Session, values: dict[str, Any], partner_id: Optional[int] = None) -> dict[str, Any]:
    values = checks.fit(Partner, values)
    # Sent as null, but these always need a value.
    values = {k: v for k, v in values.items() if v is not None or Partner.__table__.columns[k].nullable}
    if values.get("write_to") == "whatsapp" or "phone" in values:
        before = db.get(Partner, partner_id) if partner_id else None
        way = values.get("write_to") or (before.write_to if before else "email")
        phone = values["phone"] if "phone" in values else (before.phone if before else None)
        if way == "whatsapp" and not channels.digits(phone):
            raise HTTPException(400, "To write to them on WhatsApp, add their number with the country code, like +971")
        has_none = channels.number_in(before.email) if before else not values.get("email")
        if way == "whatsapp" and has_none and not values.get("email"):
            values["email"] = channels.whatsapp_address(channels.digits(phone))  # a trucker with only a phone
    if partner_id is None and not values.get("email"):
        raise HTTPException(400, "Enter an email address, or a WhatsApp number to write to")
    if "email" in values:
        values["email"] = values["email"].lower()
        other = db.scalar(select(Partner).where(func.lower(Partner.email) == values["email"]))
        if other and other.id != partner_id:
            hidden = "" if other.active else ", who is deactivated. You can activate them again"
            raise HTTPException(409, f"{values['email']} already belongs to {other.company}{hidden}")
    if "lanes" in values:
        values["lanes"] = [
            {"origin": x["origin"].strip(), "destination": x["destination"].strip()}
            for x in values["lanes"]
            if x["origin"].strip() or x["destination"].strip()
        ]
    if "modes" in values:
        values["modes"] = list(dict.fromkeys(values["modes"]))
    return values


def _save(db: Session, partner: Partner) -> None:
    try:
        with db.begin_nested():
            db.add(partner)
            db.flush()
    except IntegrityError:  # the same address, saved by someone else a moment ago
        raise HTTPException(409, "Another partner already uses that email address") from None


def create(db: Session, values: dict[str, Any], actor: Actor) -> Partner:
    partner = Partner(**_clean(db, values))
    _save(db, partner)
    record(db, "partner", partner.id, "created", f"Added {partner.company}", actor)
    return partner


def update(db: Session, partner: Partner, values: dict[str, Any], actor: Actor) -> Partner:
    values = _clean(db, values, partner.id)
    changed = [k for k, v in values.items() if getattr(partner, k) != v]
    with db.no_autoflush:
        for key in changed:
            setattr(partner, key, values[key])
    _save(db, partner)
    if changed == ["active"]:
        record(db, "partner", partner.id, "updated", "Activated" if partner.active else "Deactivated", actor)
    elif changed:
        names = ", ".join(k.replace("_", " ") for k in changed)
        record(db, "partner", partner.id, "updated", f"Changed {names}", actor, fields=changed)
    return partner


def delete(db: Session, partner: Partner, actor: Actor) -> bool:
    """True when it is gone. A partner with history is only deactivated, so the history keeps its name."""
    linked = (RateRequest, Offer, Shipment, Invoice, Thread, OutboxItem, File)
    if db.scalar(select(or_(*(exists().where(m.partner_id == partner.id) for m in linked)))):
        if partner.active:
            partner.active = False
            db.flush()
            record(db, "partner", partner.id, "updated", "Deactivated", actor)
        return False
    db.delete(partner)
    db.flush()
    record(db, "workspace", 0, "partner_deleted", f"Deleted {partner.company}, who had no history", actor)
    return True


# --- Who to ask --------------------------------------------------------------------------

KINDS_FOR = {
    "freight": {"carrier", "forwarder", "trucker"},
    "customs": {"customs_broker"},
    "supply": {"supplier", "dealer"},
}
_KIND_NAMES = {
    "carrier": "Carrier",
    "forwarder": "Freight forwarder",
    "trucker": "Trucking company",
    "customs_broker": "Customs broker",
    "supplier": "Supplier",
    "dealer": "Dealer",
}
_ALIASES = {
    "ksa": "saudi arabia",
    "uae": "united arab emirates",
    "uk": "united kingdom",
    "usa": "united states",
    "us": "united states",
    "prc": "china",
}


def _place_words(text: Optional[str]) -> str:
    words = re.sub(r"[^\w]+", " ", (text or "").lower()).split()
    return " ".join(_ALIASES.get(w, w) for w in words)


def _same_place(served: str, *wanted: Optional[str]) -> bool:
    """Whole words either way round ("Jeddah" and "Jeddah, Saudi Arabia"), or a small spelling difference."""
    served = _place_words(served)
    for place in map(_place_words, wanted):
        if not place or not served:
            continue
        if f" {served} " in f" {place} " or f" {place} " in f" {served} ":
            return True
        if min(len(served), len(place)) >= 5 and SequenceMatcher(None, served, place).ratio() >= 0.85:
            return True
    return False


def _lane_match(partner: Partner, quote: Quote) -> tuple[int, Optional[str]]:
    best: tuple[int, Optional[str]] = (0, None)
    for lane in partner.lanes or []:
        origin, destination = (lane.get("origin") or "").strip(), (lane.get("destination") or "").strip()
        from_ok = _same_place(origin, quote.origin, quote.origin_country)
        to_ok = _same_place(destination, quote.destination, quote.destination_country)
        if from_ok and to_ok:
            return 40, f"Runs {origin} to {destination}"
        if to_ok and not origin:
            best = max(best, (28, f"Delivers to {destination} from anywhere"))
        elif from_ok and not destination:
            best = max(best, (28, f"Ships from {origin} to anywhere"))
        elif to_ok:
            best = max(best, (12, f"Knows {destination}, usually from {origin}"))
        elif from_ok:
            best = max(best, (12, f"Knows {origin}, usually to {destination}"))
    return best


def _lane_wins(db: Session, quote: Quote) -> dict[int, int]:
    if not quote.origin or not quote.destination:
        return {}
    return dict(
        db.execute(
            select(Offer.partner_id, func.count(Quote.id))
            .join(Quote, Quote.selected_offer_id == Offer.id)
            .where(
                Quote.stage == "won",
                Quote.id != quote.id,
                func.lower(Quote.origin) == quote.origin.lower(),
                func.lower(Quote.destination) == quote.destination.lower(),
            )
            .group_by(Offer.partner_id)
        ).all()
    )


def suggest(db: Session, quote: Quote, already_asked: set[int]) -> list[s.PartnerSuggestion]:
    return [suggestion for _, suggestion in rank(db, quote, already_asked)]


def rank(db: Session, quote: Quote, already_asked: set[int]) -> list[tuple[float, s.PartnerSuggestion]]:
    """Best first, with the points: about 25 for the right kind of vendor, 20 for the mode and up to 40 for the lane."""
    wins = _lane_wins(db, quote)
    ranked: list[tuple[float, Partner, list[str]]] = []
    for partner in db.scalars(select(Partner).where(Partner.active.is_(True)).order_by(Partner.company, Partner.id)):
        points, reasons = 0.0, []
        lane_points, lane_reason = _lane_match(partner, quote)
        if lane_reason:
            points += lane_points
            reasons.append(lane_reason)
        if partner.kind in KINDS_FOR[quote.kind]:
            points += 25
            if quote.kind != "freight":
                reasons.append(_KIND_NAMES[partner.kind])
        elif partner.kind != "other":
            points -= 25
        if quote.mode and quote.mode in (partner.modes or []):
            points += 20
            reasons.append(f"Handles {quote.mode} freight")
        elif quote.mode and partner.modes:
            points -= 20
        if won := wins.get(partner.id):
            points += 10 + min(won, 5)
            reasons.append(f"Won {won} {'job' if won == 1 else 'jobs'} on this lane")
        if partner.preferred:
            points += 10
            reasons.append("Marked as preferred")
        ranked.append((points + (partner.rating or 0), partner, reasons))

    # Scorecards cost more, so only for those with a chance of being near the top.
    ranked.sort(key=lambda r: -r[0])
    ranked = ranked[:100]
    cards = scorecards(db, [p.id for _, p, _ in ranked])
    result = []
    for points, partner, reasons in ranked:
        card = cards[partner.id]
        if card.requests:
            points += 0.15 * (card.response_rate_pct or 0)
            text = f"Answered {card.answered} of {card.requests} {'request' if card.requests == 1 else 'requests'}"
            if card.median_response_hours is not None:
                hours = card.median_response_hours
                text += f", usually within {hours:g} {'hour' if hours == 1 else 'hours'}"
            reasons.append(text)
        if card.on_time_pct is not None:
            reasons.append(f"On time for {card.on_time_pct:g}% of deliveries")
        result.append(
            (
                points,
                s.PartnerSuggestion(
                    partner=s.PartnerBrief.model_validate(partner),
                    reasons=reasons,
                    already_asked=partner.id in already_asked,
                    blocked_reason=blocked_reason(partner),
                ),
            )
        )
    result.sort(key=lambda r: (r[1].blocked_reason is not None, -r[0]))
    return result


# --- CSV import --------------------------------------------------------------------------

MAX_IMPORT_ROWS = 5000
_HEADERS = {
    "company": "company companyname vendor vendorname supplier suppliername partner partnername business organisation "
    "organization dealer dealername",
    "contact_name": "contact contactname contactperson person fullname attention",
    "name": "name",
    "email": "email emailaddress mail emailid contactemail",
    "phone": "phone phonenumber telephone tel mobile mobilenumber contactnumber whatsapp",
    "kind": "kind type vendortype partnertype category suppliertype",
    "address": "address fulladdress streetaddress location",
    "notes": "notes note comments comment remarks",
    "rating": "rating stars score",
}
_COLUMN = {header: field for field, headers in _HEADERS.items() for header in headers.split()}
_KIND_WORDS = [  # first match wins, so "customs broker" comes before "freight"
    ("customs_broker", ("customs", "broker", "clearance", "clearing")),
    ("trucker", ("truck", "haul", "road", "transport")),
    ("warehouse", ("warehous", "storage")),
    ("forwarder", ("forward", "nvocc", "freight")),
    ("carrier", ("carrier", "shipping", "airline", "ocean", "line")),
    ("dealer", ("dealer", "distributor", "reseller")),
    ("supplier", ("supplier", "manufacturer", "factory", "wholesal")),
]
_EMAIL = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")


def _decode(data: bytes) -> str:
    if data[:2] == b"PK":
        raise HTTPException(400, "That looks like an Excel file. In Excel choose Save as, then CSV, and upload that.")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252", "latin-1"]
    for encoding in encodings:
        try:
            return data.decode(encoding).replace("\x00", "")
        except UnicodeDecodeError:
            continue
    raise HTTPException(400, "We could not read that file. Save it as CSV UTF-8 and try again.")


def _kind(text: str) -> Optional[str]:
    text = text.lower().replace("_", " ")
    return next((kind for kind, words in _KIND_WORDS if any(w in text for w in words)), None)


def _import_values(cells: dict[str, str]) -> dict[str, Any]:
    """Raises ValueError with what is wrong, in words for the person who made the file."""
    name = cells.pop("name", "")
    if name:
        cells.setdefault("contact_name" if cells.get("company") else "company", name)
    email = cells.get("email", "").lower()
    if not email:
        raise ValueError("no email address")
    if not _EMAIL.fullmatch(email) or len(email) > 255:
        raise ValueError(f'"{email[:60]}" is not an email address')
    values: dict[str, Any] = {**cells, "email": email}
    if "kind" in values:
        kind = _kind(values.pop("kind"))
        if kind:
            values["kind"] = kind
    if "rating" in values:
        try:
            rating = float(values["rating"].replace(",", "."))
        except ValueError:
            rating = 0
        if not 1 <= rating <= 5:
            raise ValueError(f'the rating "{values["rating"][:20]}" is not a number from 1 to 5')
        values["rating"] = round(rating)
    try:
        return checks.fit(Partner, values)
    except HTTPException as error:
        raise ValueError(error.detail[0].lower() + error.detail[1:]) from None


def import_csv(db: Session, data: bytes, actor: Actor) -> s.ImportResult:
    """Adds new partners and fills in existing ones. An empty cell never wipes what is on file."""
    text = _decode(data)
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t", key=first_line.count)
    try:
        table = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error:
        raise HTTPException(400, "We could not read that file. Save it as CSV UTF-8 and try again.") from None
    start = next((i for i, row in enumerate(table) if any(c.strip() for c in row)), None)
    if start is None:
        raise HTTPException(400, "That file is empty")
    columns: list[Optional[str]] = []
    for header in table[start]:
        field = _COLUMN.get(re.sub(r"[^a-z]", "", header.lower()))
        columns.append(field if field not in columns else None)  # the first of two similar columns wins
    if "email" not in columns:
        raise HTTPException(400, 'The first row needs column names, and one of them must be "Email"')
    rows = [(n, row) for n, row in enumerate(table[start + 1 :], start + 2) if any(c.strip() for c in row)]
    if len(rows) > MAX_IMPORT_ROWS:
        raise HTTPException(
            400, f"That file has {len(rows):,} rows. Split it into files of up to {MAX_IMPORT_ROWS:,} and try again."
        )

    errors: list[str] = []
    parsed: list[tuple[int, dict[str, Any]]] = []
    for n, row in rows:
        cells = {f: c.strip() for f, c in zip(columns, row, strict=False) if f and c.strip()}
        try:
            parsed.append((n, _import_values(cells)))
        except ValueError as error:
            errors.append(f"Row {n}: {error}")

    emails = list({values["email"] for _, values in parsed})
    known: dict[str, Partner] = {}
    for i in range(0, len(emails), 500):
        for partner in db.scalars(select(Partner).where(func.lower(Partner.email).in_(emails[i : i + 500]))):
            known[partner.email.lower()] = partner
    created: set[str] = set()
    updated: set[str] = set()
    for n, values in parsed:
        email = values["email"]
        if partner := known.get(email):
            changes = {k: v for k, v in values.items() if k != "email" and getattr(partner, k) != v}
            for key, value in changes.items():
                setattr(partner, key, value)
            if changes and email not in created:
                updated.add(email)
        elif not values.get("company"):
            errors.append(f"Row {n}: no company name")
        else:
            known[email] = Partner(**values)
            db.add(known[email])
            created.add(email)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Someone added one of these partners just now. Please upload the file again."
        ) from None
    for email in created:
        record(db, "partner", known[email].id, "created", f"Added {known[email].company} from a file", actor)
    for email in updated:
        record(db, "partner", known[email].id, "updated", "Updated from a file", actor)
    if created or updated:
        summary = f"Imported partners: {len(created)} added, {len(updated)} updated"
        record(db, "workspace", 0, "partners_imported", summary, actor)
    errors.sort(key=lambda e: int(re.match(r"Row (\d+)", e)[1]))
    return s.ImportResult(created=len(created), updated=len(updated), errors=errors)
