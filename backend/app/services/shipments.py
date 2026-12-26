"""Shipments: the plan (milestones, documents), where things stand, and what to do next."""

import re
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.db import to_naive_utc, utcnow
from app.domain import refs, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import (
    Customer,
    DocumentSlot,
    File,
    Milestone,
    OutboxItem,
    Partner,
    Quote,
    Shipment,
    Thread,
    User,
)
from app.services import checks, cutoffs, files

CARGO_FIELDS = tuple(s.Cargo.model_fields)
CLOSED = ("delivered", "cancelled")

# How close things may get before they need attention.
FREE_TIME_WARN_DAYS = 3
DOCS_DUE_DAYS = 5

DOC_LABELS = {
    "commercial_invoice": "commercial invoice",
    "packing_list": "packing list",
    "bill_of_lading": "bill of lading",
    "air_waybill": "air waybill",
    "certificate_of_origin": "certificate of origin",
    "customs_declaration": "customs declaration",
    "proof_of_delivery": "proof of delivery",
    "vendor_invoice": "vendor invoice",
    "other": "document",
}

STATUS_LABELS = {
    "planned": "Planned",
    "booked": "Booked",
    "in_transit": "In transit",
    "arrived": "Arrived",
    "customs": "In customs",
    "delivered": "Delivered",
    "cancelled": "Cancelled",
}

# What the status says once this is the furthest step done. "customs" means "in customs now", which only a
# person can tell us, so clearing customs takes a shipment back to "arrived".
STATUS_AFTER = {
    "booked": "booked",
    "picked_up": "booked",
    "departed": "in_transit",
    "arrived": "arrived",
    "customs_cleared": "arrived",
    "out_for_delivery": "arrived",
    "delivered": "delivered",
}
RANK = {"planned": 0, "booked": 1, "in_transit": 2, "arrived": 3, "customs": 4, "delivered": 5}
# The step that has to be done for a status chosen by hand.
STEP_FOR_STATUS = {
    "booked": "booked",
    "in_transit": "departed",
    "arrived": "arrived",
    "customs": "arrived",
    "delivered": "delivered",
}

FREIGHT_STEPS = [
    ("booked", "Booked"),
    ("picked_up", "Picked up"),
    ("departed", "Departed"),
    ("arrived", "Arrived"),
    ("customs_cleared", "Customs cleared"),
    ("out_for_delivery", "Out for delivery"),
    ("delivered", "Delivered"),
]
CUSTOMS_STEPS = [
    ("booked", "Job opened"),
    ("arrived", "Goods arrived"),
    ("customs_cleared", "Customs cleared"),
    ("delivered", "Released"),
]
SUPPLY_STEPS = [("booked", "Order confirmed"), ("departed", "Dispatched"), ("delivered", "Delivered")]

STEP_ACTIONS = {
    "booked": "Confirm booking",
    "picked_up": "Confirm pickup",
    "departed": "Confirm departure",
    "arrived": "Confirm arrival",
    "customs_cleared": "Confirm customs clearance",
    "out_for_delivery": "Confirm it is out for delivery",
    "delivered": "Confirm delivery",
}

LOAD = (
    joinedload(Shipment.customer),
    joinedload(Shipment.partner),
    joinedload(Shipment.owner),
    selectinload(Shipment.quote),
    selectinload(Shipment.milestones),
    selectinload(Shipment.documents).joinedload(DocumentSlot.file),
)


# --- Small helpers ----------------------------------------------------------------------


def day(value: date | datetime) -> str:
    """ "4 Jan", with the year when it is not this one."""
    text = f"{value.day} {value:%b}"
    return text if value.year == utcnow().year else f"{text} {value.year}"


def contains(column, text: str) -> ColumnElement[bool]:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def route(shipment: Shipment | Quote) -> str:
    return " to ".join(p for p in (shipment.origin, shipment.destination) if p)


def get(db: Session, shipment_id: int) -> Shipment:
    row = db.scalar(select(Shipment).where(Shipment.id == shipment_id).options(*LOAD))
    if row is None:
        raise HTTPException(404, "No such shipment")
    return row


# --- Container numbers --------------------------------------------------------------------

_CONTAINER = re.compile(r"(?<![A-Z0-9])([A-Z]{3}[UJZ])[\s-]?(\d{6})[\s-]?(\d)(?![A-Z0-9])")
_LETTER_VALUES: dict[str, int] = {}
_value = 10
for _letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    if _value % 11 == 0:
        _value += 1
    _LETTER_VALUES[_letter] = _value
    _value += 1


def container_check(number: Optional[str]) -> Optional[bool]:
    """ISO 6346 check digit. None when the text is not shaped like a container number."""
    code = re.sub(r"[\s-]", "", (number or "").upper())
    if not re.fullmatch(r"[A-Z]{4}\d{7}", code):
        return None
    total = sum((_LETTER_VALUES[c] if c.isalpha() else int(c)) * 2**i for i, c in enumerate(code[:10]))
    return total % 11 % 10 == int(code[10])


def normalise_containers(text: Optional[str]) -> Optional[str]:
    """ "msku 123456-7 / TCLU1234567" becomes "MSKU1234567, TCLU1234567"."""
    if not text or not text.strip():
        return None
    numbers = ["".join(m.groups()) for m in _CONTAINER.finditer(text.upper())]
    rest = _CONTAINER.sub("", text.upper())
    numbers += [n for n in (re.sub(r"[\s-]", "", part) for part in re.split(r"[,;/&\n]", rest)) if n]
    return ", ".join(dict.fromkeys(numbers))


def _containers(text: Any) -> set[str]:
    text = ", ".join(map(str, text)) if isinstance(text, list | tuple) else str(text or "")
    return set((normalise_containers(text) or "").split(", ")) - {""}


# --- The plan: milestones and document checklist --------------------------------------------

_COUNTRIES = {
    "uae": "united arab emirates",
    "ae": "united arab emirates",
    "ksa": "saudi arabia",
    "sa": "saudi arabia",
    "kingdom of saudi arabia": "saudi arabia",
    "us": "united states",
    "usa": "united states",
    "united states of america": "united states",
    "uk": "united kingdom",
    "gb": "united kingdom",
    "great britain": "united kingdom",
    "cn": "china",
    "in": "india",
}


def _country(name: Optional[str]) -> str:
    key = re.sub(r"[^a-z ]", "", (name or "").lower()).strip()
    return _COUNTRIES.get(key, key)


def crosses_border(shipment: Shipment) -> bool:
    """Unknown counts as yes: a customs step too many is easier to spot than one too few."""
    a, b = _country(shipment.origin_country), _country(shipment.destination_country)
    return not (a and a == b)


def _kind(shipment: Shipment) -> str:
    return shipment.quote.kind if shipment.quote else "freight"


def _steps(shipment: Shipment) -> list[tuple[str, str]]:
    kind = _kind(shipment)
    if kind == "customs":
        return CUSTOMS_STEPS
    steps = SUPPLY_STEPS if kind == "supply" else FREIGHT_STEPS
    return [x for x in steps if x[0] != "customs_cleared" or crosses_border(shipment)]


def _planned_dates(shipment: Shipment) -> dict[str, Optional[date]]:
    etd, eta = shipment.etd, shipment.eta
    slow = shipment.mode in (None, "sea", "rail")
    # Customs and the last mile take a few days at a sea port, about one at an airport or a border.
    after = (2, 3, 4) if slow else (1, 1, 1)
    if not crosses_border(shipment):
        after = (0, 1, 1) if slow else (0, 0, 0)

    def plus(base: Optional[date], days: int) -> Optional[date]:
        return base + timedelta(days=days) if base else None

    if _kind(shipment) == "supply":
        after = (0, 0, 0)
    return {
        "booked": plus(etd, -3),
        "picked_up": plus(etd, -1 if slow else 0) or shipment.ready_on,
        "departed": etd,
        "arrived": eta,
        "customs_cleared": plus(eta, after[0]),
        "out_for_delivery": plus(eta, after[1]),
        "delivered": plus(eta, after[2]),
    }


def _checklist(shipment: Shipment) -> dict[str, bool]:
    """doc_type -> required."""
    kind = _kind(shipment)
    if kind == "supply":
        return {"commercial_invoice": True, "packing_list": False, "proof_of_delivery": True}
    docs = {"commercial_invoice": True, "packing_list": True}
    if shipment.mode == "air":
        docs["air_waybill"] = True
    elif shipment.mode in (None, "sea"):
        docs["bill_of_lading"] = True
    if kind == "customs" or crosses_border(shipment):
        docs |= {"certificate_of_origin": False, "customs_declaration": True}
    return docs | {"proof_of_delivery": True}


def _apply_plan(shipment: Shipment) -> None:
    """Match steps and documents to the current mode and countries. Never drops anything done or received."""
    steps = _steps(shipment)
    planned = _planned_dates(shipment)
    codes = [code for code, _ in steps]
    existing = {m.code: m for m in shipment.milestones}
    for code, m in existing.items():
        if code not in codes and m.done_at is None and not m.note:
            shipment.milestones.remove(m)
    for code, label in steps:
        if code not in existing:
            shipment.milestones.append(Milestone(code=code, label=label, planned_on=planned[code], position=0))
    order = {code: i for i, (code, _) in enumerate(FREIGHT_STEPS)}
    shipment.milestones.sort(key=lambda m: order.get(m.code, 99))
    for position, m in enumerate(shipment.milestones):
        m.position = position

    wanted = _checklist(shipment)
    slots = {d.doc_type: d for d in shipment.documents}
    for doc_type, slot in slots.items():
        if doc_type not in wanted and slot.file_id is None and slot.file is None:
            shipment.documents.remove(slot)
    for doc_type, required in wanted.items():
        if doc_type not in slots:
            shipment.documents.append(DocumentSlot(doc_type=doc_type, required=required, status="missing", issues=[]))


# --- Creating -----------------------------------------------------------------------------


def create(
    db: Session,
    *,
    fields: dict[str, Any],
    customer: Optional[Customer] = None,
    partner: Optional[Partner] = None,
    owner: Optional[User] = None,
    quote: Optional[Quote] = None,
    thread: Optional[Thread] = None,
    contact_name: Optional[str] = None,
    contact_email: Optional[str] = None,
    actor: Actor,
) -> Shipment:
    """fields: any Shipment columns. Adds the default steps and document checklist."""
    values = {k: (v or None) if isinstance(v, str) else v for k, v in fields.items()}
    values["container_no"] = normalise_containers(values.get("container_no"))
    values = checks.fit(Shipment, values)
    shipment = Shipment(
        ref=refs.next_ref(db, "S"),
        status="planned",
        customer=customer,
        partner=partner,
        owner=owner,
        quote=quote,
        thread_id=thread.id if thread else None,
        contact_name=contact_name or (customer.contact_name if customer else None),
        contact_email=contact_email or (customer.email if customer else None),
        **values,
    )
    _check_dates(shipment)
    _apply_plan(shipment)
    db.add(shipment)
    db.flush()
    source = f" from quote {quote.ref}" if quote else ""
    record(db, "shipment", shipment.id, "created", f"Created {shipment.ref}{source}", actor)
    return shipment


def create_from_quote(db: Session, quote: Quote, actor: Actor) -> Shipment:
    """Once per quote: asking again returns the shipment that is already there."""
    db.flush()
    # Two people pressing "Won" at the same moment must not create two shipments.
    db.execute(select(Quote.id).where(Quote.id == quote.id).with_for_update())
    existing = db.scalar(select(Shipment).where(Shipment.quote_id == quote.id).order_by(Shipment.id).limit(1))
    if existing:
        return existing

    offer = quote.selected_offer
    fields = {name: getattr(quote, name) for name in CARGO_FIELDS}
    if offer:
        # The vendor's own currency, so their invoice can be compared to the cent.
        rates = settings_store.company(db)
        fields |= {
            "currency": offer.currency,
            "cost_lines": [dict(line) for line in offer.lines or []],
            "cost_total": offer.total,
            "sell_total": settings_store.convert(rates, quote.sell_total, quote.sell_currency, offer.currency),
            "free_days": offer.free_days,
            "carrier": offer.carrier,
        }
    else:
        fields |= {"currency": quote.sell_currency, "cost_total": quote.cost_total, "sell_total": quote.sell_total}
    thread = db.get(Thread, quote.thread_id) if quote.thread_id else None
    shipment = create(
        db,
        fields=fields,
        customer=quote.customer,
        partner=offer.partner if offer else None,
        owner=quote.owner,
        quote=quote,
        thread=thread,
        contact_name=quote.contact_name,
        contact_email=quote.contact_email,
        actor=actor,
    )
    if thread and thread.shipment_id is None:
        thread.shipment_id = shipment.id
    # Papers the customer already sent with the request should not be asked for again.
    sent_before = select(File).where(File.quote_id == quote.id, File.shipment_id.is_(None), File.partner_id.is_(None))
    for file in db.scalars(sent_before.order_by(File.id)).all():
        if file.doc_type in {d.doc_type for d in shipment.documents}:
            attach_file(db, shipment, file, actor=actor)
        else:
            file.shipment_id = shipment.id
    db.flush()
    return shipment


# --- Milestones and status --------------------------------------------------------------------


def _furthest(shipment: Shipment) -> Optional[Milestone]:
    done = [m for m in shipment.milestones if m.done_at]
    return max(done, key=lambda m: m.position) if done else None


def _status_from_steps(shipment: Shipment) -> str:
    last = _furthest(shipment)
    return STATUS_AFTER.get(last.code, "planned") if last else "planned"


def _milestone(shipment: Shipment, code: str) -> Optional[Milestone]:
    return next((m for m in shipment.milestones if m.code == code), None)


def next_milestone(shipment: Shipment) -> Optional[Milestone]:
    last = _furthest(shipment)
    return next((m for m in shipment.milestones if m.position > (last.position if last else -1)), None)


def _follow_done(shipment: Shipment, m: Milestone, before: Optional[datetime]) -> None:
    """Free time and the delivery date follow the steps, unless someone set them by hand."""

    def move(field: str) -> None:
        value = getattr(shipment, field)
        if value is None or (before and value == before.date()):
            setattr(shipment, field, m.done_at.date() if m.done_at else None)

    if m.code == "arrived":
        move("free_time_from")
    elif m.code in ("out_for_delivery", "delivered"):
        other = _milestone(shipment, "delivered" if m.code == "out_for_delivery" else "out_for_delivery")
        move("free_time_stopped_on")
        if shipment.free_time_stopped_on is None and other and other.done_at:
            shipment.free_time_stopped_on = other.done_at.date()
    if m.code == "delivered":
        shipment.delivered_at = m.done_at


def _complete(shipment: Shipment, m: Milestone, done_at: datetime, by: str) -> None:
    before, m.done_at, m.updated_by = m.done_at, done_at, by[:255]
    _follow_done(shipment, m, before)


def _reopen(shipment: Shipment, m: Milestone, by: str) -> None:
    before, m.done_at, m.updated_by = m.done_at, None, by[:255]
    _follow_done(shipment, m, before)


def _done_time(value: Optional[datetime]) -> datetime:
    value = to_naive_utc(value) or utcnow()
    # A day of slack: "today" in Sydney is still tomorrow in UTC terms.
    if value > utcnow() + timedelta(days=1):
        raise HTTPException(400, "That date is in the future. Mark the step done once it has happened.")
    return value


def complete_milestone(
    db: Session,
    shipment: Shipment,
    code: str,
    *,
    done_at: Optional[datetime] = None,
    note: Optional[str] = None,
    actor: Actor,
) -> Milestone:
    """Earlier steps stay as they are; the status follows the furthest step done."""
    m = _milestone(shipment, code)
    if m is None:
        raise HTTPException(404, "This shipment has no such step")
    if shipment.status == "cancelled":
        raise HTTPException(409, "This shipment was cancelled")
    if note:
        m.note = note[:500]
    if m.done_at and done_at is None:
        db.flush()
        return m
    when = _done_time(done_at)
    if m.done_at == when:
        db.flush()
        return m
    redated = m.done_at is not None
    _complete(shipment, m, when, actor.name)

    reached = _status_from_steps(shipment)
    last = _furthest(shipment)
    # Filling in an old step must not undo a status someone set by hand, such as "in customs".
    left_customs = shipment.status == "customs" and STATUS_AFTER[last.code] == "arrived" and last.code != "arrived"
    if left_customs or RANK[reached] > RANK[shipment.status]:
        shipment.status = reached
    shipment.updated_at = utcnow()
    text = f"{m.label}: date changed to {day(when)}" if redated else f"{m.label} on {day(when)}"
    record(db, "shipment", shipment.id, "milestone", text + (f". {note}" if note else ""), actor, code=code)
    return m


def update_milestone(db: Session, shipment: Shipment, m: Milestone, changes: dict[str, Any], actor: Actor) -> None:
    if "note" in changes:
        m.note = (changes["note"] or None) and changes["note"][:500]
    if "planned_on" in changes and changes["planned_on"] != m.planned_on:
        m.planned_on = changes["planned_on"]
        text = f"{m.label}: planned for {day(m.planned_on)}" if m.planned_on else f"{m.label}: planned date removed"
        record(db, "shipment", shipment.id, "milestone", text, actor, code=m.code)
    if changes.get("done_at"):
        complete_milestone(db, shipment, m.code, done_at=changes["done_at"], actor=actor)
    elif "done_at" in changes and m.done_at:
        if shipment.status == "cancelled":
            raise HTTPException(409, "This shipment was cancelled")
        _reopen(shipment, m, actor.name)
        shipment.status = _status_from_steps(shipment)
        record(db, "shipment", shipment.id, "milestone", f"{m.label}: marked as not done yet", actor, code=m.code)
    shipment.updated_at = utcnow()
    db.flush()


def _set_status(db: Session, shipment: Shipment, status: str, actor: Actor) -> None:
    """A status chosen by hand moves the steps with it, so the two never disagree."""
    if status == shipment.status:
        return
    before, shipment.status = shipment.status, status
    if status != "cancelled":
        for m in shipment.milestones:
            too_far = RANK[STATUS_AFTER.get(m.code, "planned")] > RANK[status]
            if status == "customs" and m.code in ("customs_cleared", "out_for_delivery"):
                too_far = True
            if m.done_at and too_far:
                _reopen(shipment, m, actor.name)
        step = _milestone(shipment, STEP_FOR_STATUS.get(status, ""))
        if step and step.done_at is None and RANK[_status_from_steps(shipment)] < RANK[status]:
            _complete(shipment, step, utcnow(), actor.name)
        if status == "delivered" and shipment.delivered_at is None:
            shipment.delivered_at = utcnow()
        elif status != "delivered":
            shipment.delivered_at = None
    text = f"Status changed from {STATUS_LABELS[before].lower()} to {STATUS_LABELS[status].lower()}"
    record(db, "shipment", shipment.id, "status", text, actor)


# --- Editing ------------------------------------------------------------------------------------

EDIT_LABELS = {
    "contact_name": "Contact",
    "contact_email": "Contact email",
    "shipper": "Shipper",
    "consignee": "Consignee",
    "carrier": "Carrier",
    "vessel": "Vessel",
    "container_no": "Container",
    "bl_no": "B/L number",
    "booking_no": "Booking number",
    "customer_ref": "Customer reference",
    "external_ref": "Number in your system",
    "free_days": "Free days",
    "free_time_from": "Free time start",
    "free_time_stopped_on": "Free time end",
    "demurrage_per_day": "Demurrage per day",
    "mode": "Mode",
    "service": "Service",
    "incoterm": "Incoterm",
    "origin": "Origin",
    "origin_country": "Origin country",
    "destination": "Destination",
    "destination_country": "Destination country",
    "pickup_address": "Pickup address",
    "delivery_address": "Delivery address",
    "commodity": "Goods",
    "packages": "Packages",
    "weight_kg": "Weight",
    "volume_cbm": "Volume",
    "equipment": "Equipment",
    "hs_code": "HS code",
    "cargo_value": "Cargo value",
    "cargo_currency": "Cargo currency",
    "special_instructions": "Instructions",
}
_UNITS = {"weight_kg": " kg", "volume_cbm": " cbm"}


def _shown(field: str, value: Any) -> str:
    if isinstance(value, date):
        return day(value)
    if isinstance(value, float):
        return f"{value:,.10g}{_UNITS.get(field, '')}"
    text = str(value)
    return text if len(text) <= 60 else f"{text[:57]}..."


def _change_text(label: str, field: str, old: Any, new: Any) -> str:
    if new is None:
        return f"{label} removed"
    if old is None:
        return f"{label} set to {_shown(field, new)}"
    verb = "moved" if isinstance(new, date) else "changed"
    return f"{label} {verb} from {_shown(field, old)} to {_shown(field, new)}"


def _check_dates(shipment: Shipment) -> None:
    # One day of slack: flying east over the date line, a plane lands the day before it left.
    if shipment.etd and shipment.eta and shipment.eta < shipment.etd - timedelta(days=1):
        raise HTTPException(400, "The arrival date is before the departure date")
    start, stop = shipment.free_time_from, shipment.free_time_stopped_on
    if start and stop and stop < start:
        raise HTTPException(400, "Free time cannot end before it starts")


def update(db: Session, shipment: Shipment, changes: dict[str, Any], actor: Actor) -> None:
    """changes: only what was sent. None clears."""
    changes = {k: (v or None) if isinstance(v, str) else v for k, v in changes.items()}
    status = changes.pop("status", None)
    said: list[str] = []
    vendor_before = shipment.partner

    for key, model, what in (
        ("customer", Customer, "customer"),
        ("partner", Partner, "vendor"),
        ("owner", User, "person"),
    ):
        if f"{key}_id" in changes:
            row = checks.linked(db, model, changes.pop(f"{key}_id"), what)
            if row is not getattr(shipment, key):
                setattr(shipment, key, row)
                name = getattr(row, "company", None) or getattr(row, "name", None)
                label = {"customer": "Customer", "partner": "Vendor", "owner": "Owner"}[key]
                said.append(f"{label} set to {name}" if row else f"{label} removed")

    if "container_no" in changes:
        changes["container_no"] = normalise_containers(changes["container_no"])
    changes = checks.fit(Shipment, changes)
    kind = changes.pop("exception_kind", None)
    if "exception" in changes:
        text = changes.pop("exception")
        shipment.exception_kind = kind if text else None
        if text != shipment.exception:
            if text is None:
                record(db, "shipment", shipment.id, "resolved", f"Problem solved: {shipment.exception}", actor)
                shipment.exception_at = None
            else:
                record(db, "shipment", shipment.id, "exception", f"Problem: {text}", actor)
                shipment.exception_at = shipment.exception_at or utcnow()
            shipment.exception = text

    derived = _planned_dates(shipment)
    for field, label in (("etd", "ETD"), ("eta", "ETA")):
        if field in changes:
            old, new = getattr(shipment, field), changes.pop(field)
            if old != new:
                setattr(shipment, field, new)
                # An event of its own, so a slipping arrival is never buried in a list of small edits.
                data = {"from": old.isoformat() if old else None, "to": new.isoformat() if new else None}
                record(
                    db, "shipment", shipment.id, f"{field}_changed", _change_text(label, field, old, new), actor, **data
                )

    for field, new in changes.items():
        old = getattr(shipment, field)
        if old != new:
            setattr(shipment, field, new)
            said.append(_change_text(EDIT_LABELS.get(field, field), field, old, new))
    _check_dates(shipment)

    _apply_plan(shipment)
    planned = _planned_dates(shipment)
    for m in shipment.milestones:
        # Dates someone typed in stay; the ones worked out from ETD and ETA move along.
        old, new = derived.get(m.code), planned.get(m.code)
        if m.done_at is None and old != new and m.planned_on in (None, old):
            m.planned_on = new
    for slot in shipment.documents:
        if slot.file and slot.status in ("received", "rejected"):
            wrong_type = [i for i in slot.issues or [] if i["field"] == "Document type"]
            slot.issues = wrong_type + compare(shipment, slot.file)

    if said:
        record(db, "shipment", shipment.id, "updated", ". ".join(said), actor)
    if status:
        _set_status(db, shipment, status, actor)
    shipment.updated_at = utcnow()
    db.flush()
    if shipment.partner is not vendor_before:
        from app.services import invoices

        # The agreed rate is with another vendor now.
        for bill in invoices.for_shipment(db, shipment.id):
            if bill.status == "received":
                invoices.audit(db, bill)


# --- Free time ------------------------------------------------------------------------------------


def free_time(shipment: Shipment, today: Optional[date] = None) -> Optional[s.FreeTime]:
    """The first day counts: 7 free days from the 1st end on the 7th, and the 8th is charged."""
    if shipment.free_days is None or shipment.free_time_from is None:
        return None
    today = today or utcnow().date()
    last = shipment.free_time_from + timedelta(days=shipment.free_days - 1)
    stopped = shipment.free_time_stopped_on is not None and shipment.free_time_stopped_on <= today
    left = (last - (shipment.free_time_stopped_on if stopped else today)).days
    rate = shipment.demurrage_per_day
    return s.FreeTime(
        last_free_day=last,
        days_left=left,
        stopped=stopped,
        exposure=None if rate is None else round(max(0, -left) * rate, 2),
        currency=shipment.currency,
    )


def free_time_ending(shipment: Shipment, today: Optional[date] = None) -> Optional[s.FreeTime]:
    """Only while the clock is running and close to, or past, the last free day."""
    clock = free_time(shipment, today)
    if clock and not clock.stopped and clock.days_left <= FREE_TIME_WARN_DAYS and shipment.status not in CLOSED:
        return clock
    return None


# --- Documents --------------------------------------------------------------------------------------


def _due_documents(shipment: Shipment) -> list[DocumentSlot]:
    """Required, and possible to have by now: there is no proof of a delivery that has not started."""
    delivering = shipment.status == "delivered" or any(
        m.done_at for m in shipment.milestones if m.code in ("out_for_delivery", "delivered")
    )
    return [d for d in shipment.documents if d.required and (delivering or d.doc_type != "proof_of_delivery")]


def missing_documents(shipment: Shipment) -> list[str]:
    if shipment.status == "cancelled":
        return []
    return [d.doc_type for d in _due_documents(shipment) if d.status in ("missing", "rejected")]


def _customer_types(shipment: Shipment) -> set[str]:
    """What a customer can send. Transport documents come from the carrier we booked, unless we only clear."""
    types = {"commercial_invoice", "packing_list", "certificate_of_origin"}
    return types | {"bill_of_lading", "air_waybill"} if _kind(shipment) == "customs" else types


def documents_from_customer(shipment: Shipment) -> list[str]:
    """The missing documents that are the customer's to send."""
    return [d for d in missing_documents(shipment) if d in _customer_types(shipment)]


def customer_may_send(shipment: Shipment, doc_type: str) -> bool:
    """Still needed, or sent but not checked yet."""
    if shipment.status == "cancelled" or doc_type not in _customer_types(shipment):
        return False
    slot = next((d for d in shipment.documents if d.doc_type == doc_type), None)
    return slot is not None and (slot.status == "received" or doc_type in documents_from_customer(shipment))


def _first(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if isinstance(value, dict):
            value = value.get("value")
        if value not in (None, "", []):
            return value
    return None


def _kilos(value: Any) -> Optional[float]:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    match = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([a-z]*)", str(value or "").lower())
    if not match:
        return None
    number, unit = float(match[1].replace(",", "")), match[2]
    if unit in ("t", "mt", "ton", "tons", "tonne", "tonnes"):
        return number * 1000
    if unit in ("lb", "lbs", "pounds"):
        return number * 0.45359237
    return number


_PACKAGE_UNITS = {
    "pallet": ("pallet", "pallets", "plt", "plts", "skid", "skids"),
    "carton": ("carton", "cartons", "ctn", "ctns", "box", "boxes", "case", "cases"),
    "drum": ("drum", "drums"),
    "bag": ("bag", "bags", "sack", "sacks"),
    "crate": ("crate", "crates"),
    "roll": ("roll", "rolls"),
}
_UNIT_NAMES = {alias: unit for unit, aliases in _PACKAGE_UNITS.items() for alias in aliases}


def _packages(value: Any) -> list[tuple[int, Optional[str]]]:
    found = re.findall(r"(?<![\d.])(\d[\d,]*)(?![\d.])\s*(?:x\s*)?([a-z]*)", str(value or "").lower())
    return [(int(n.replace(",", "")), _UNIT_NAMES.get(unit)) for n, unit in found]


def _packages_differ(expected: Any, found: Any) -> bool:
    """Only like with like: 20 pallets and 800 cartons can be the same cargo."""
    ours, theirs = _packages(expected), _packages(found)
    comparable = [(a, b) for a, ua in ours for b, ub in theirs if ua == ub or ua is None or ub is None]
    return bool(comparable) and all(a != b for a, b in comparable)


_LEGAL_WORDS = {"llc", "ltd", "limited", "co", "company", "inc", "corp", "corporation", "gmbh", "est", "fze", "fzco"} | {
    "fzc", "pvt", "private", "plc", "sa", "bv", "wll", "spc", "the", "and"
}  # fmt: skip


def _company_words(name: str) -> list[str]:
    name = re.sub(r"\b([a-z])\.(?=[a-z]\b)", r"\1", name.lower())  # "l.l.c" -> "llc"
    return [w for w in re.findall(r"\w+", name) if w not in _LEGAL_WORDS]


def _same_company(a: str, b: str) -> bool:
    x, y = _company_words(a), _company_words(b)
    if not x or not y:
        return True
    # A document often carries the address after the name.
    if set(x) <= set(y) or set(y) <= set(x):
        return True
    return SequenceMatcher(None, " ".join(x), " ".join(y)).ratio() >= 0.85


def compare(shipment: Shipment, file: File) -> list[dict[str, str]]:
    """Where a document disagrees with the shipment. Silent about anything either side does not state."""
    data = file.extracted or {}
    issues = []

    def differs(field: str, expected: Any, found: Any) -> None:
        issues.append({"field": field, "expected": str(expected), "found": str(found)})

    weight = _kilos(_first(data, "weight_kg", "gross_weight_kg", "gross_weight", "total_weight_kg", "weight"))
    if weight and shipment.weight_kg and abs(weight - shipment.weight_kg) > shipment.weight_kg * 0.01 + 1e-6:
        differs("Weight", f"{shipment.weight_kg:,.10g} kg", f"{round(weight, 2):,.10g} kg")

    ours = _containers(shipment.container_no)
    theirs = _containers(_first(data, "container_no", "container_nos", "containers", "container_number"))
    if ours and theirs - ours:
        differs("Container number", ", ".join(sorted(ours)), ", ".join(sorted(theirs)))

    bl_no = _first(data, "bl_no", "bl_number", "awb_no", "awb_number", "bill_of_lading_no")
    if bl_no and shipment.bl_no and _code(str(bl_no)) != _code(shipment.bl_no):
        differs("B/L number", shipment.bl_no, bl_no)

    packages = _first(data, "packages", "package_count", "total_packages", "number_of_packages")
    if packages and shipment.packages and _packages_differ(shipment.packages, packages):
        differs("Packages", shipment.packages, packages)

    consignee = _first(data, "consignee", "consignee_name")
    if consignee and shipment.consignee and not _same_company(shipment.consignee, str(consignee)):
        differs("Consignee", shipment.consignee, consignee)
    return issues


def attach_file(
    db: Session, shipment: Shipment, file: File, *, doc_type: Optional[str] = None, actor: Actor
) -> Optional[DocumentSlot]:
    """File a document on the checklist and compare it with the shipment. None: it is not a checklist document.

    A replaced file stays linked to the shipment, so nothing is lost.
    """
    recognised, sure = file.doc_type, (file.doc_confidence or 0) >= 0.8
    doc_type = doc_type or recognised
    file.doc_type = doc_type
    file.shipment_id = shipment.id
    if doc_type in (None, "other", "vendor_invoice"):
        label = "Vendor invoice" if doc_type == "vendor_invoice" else "File"
        record(db, "shipment", shipment.id, "file", f"{label} added: {file.filename}", actor, file_id=file.id)
        return None

    slot = next((d for d in shipment.documents if d.doc_type == doc_type), None)
    if slot is None:
        slot = DocumentSlot(doc_type=doc_type, required=False, status="missing", issues=[])
        shipment.documents.append(slot)
    issues = compare(shipment, file)
    if recognised not in (None, "other", doc_type) and sure:
        found = DOC_LABELS[recognised].capitalize()
        issues.insert(0, {"field": "Document type", "expected": DOC_LABELS[doc_type].capitalize(), "found": found})
    if slot.file_id == file.id:
        slot.issues = issues
        db.flush()
        return slot

    replaced = slot.file_id is not None
    slot.file, slot.file_id, slot.status, slot.issues = file, file.id, "received", issues
    shipment.updated_at = utcnow()
    text = f"{DOC_LABELS[doc_type].capitalize()} {'replaced' if replaced else 'received'}: {file.filename}"
    if issues:
        text += f". {_plural(len(issues), 'difference')} to check: {_and([i['field'].lower() for i in issues])}"
    record(db, "shipment", shipment.id, "document", text, actor, file_id=file.id, doc_type=doc_type)
    return slot


def update_slot(db: Session, shipment: Shipment, slot: DocumentSlot, changes: dict[str, Any], actor: Actor) -> None:
    label = DOC_LABELS.get(slot.doc_type, slot.doc_type).capitalize()
    if changes.get("required") is not None and changes["required"] != slot.required:
        slot.required = changes["required"]
        text = f"{label}: {'now required' if slot.required else 'no longer required'}"
        record(db, "shipment", shipment.id, "document", text, actor)
    if "file_id" in changes:
        if changes["file_id"] is None:
            if slot.file_id:
                slot.file, slot.file_id, slot.status, slot.issues = None, None, "missing", []
                record(db, "shipment", shipment.id, "document", f"{label}: file removed", actor)
        elif changes["file_id"] != slot.file_id:
            file = checks.linked(db, File, changes["file_id"], "file")
            if file.shipment_id not in (None, shipment.id):
                raise HTTPException(409, "That file belongs to another shipment")
            attach_file(db, shipment, file, doc_type=slot.doc_type, actor=actor)
    status = changes.get("status")
    if status and status != slot.status:
        if status == "missing":
            slot.file, slot.file_id, slot.issues = None, None, []
        elif slot.file_id is None:
            raise HTTPException(409, f"Add the {label.lower()} first")
        slot.status = status
        record(db, "shipment", shipment.id, "document", f"{label}: {status}", actor)
    shipment.updated_at = utcnow()
    db.flush()


# --- What to do next ----------------------------------------------------------------------------------


def _when(target: date, today: date) -> str:
    gap = (target - today).days
    if gap in (0, 1):
        return ("today", "tomorrow")[gap]
    return f"{target:%A}" if 1 < gap < 7 else f"on {day(target)}"


def docs_near_arrival(shipment: Shipment, today: Optional[date] = None) -> list[str]:
    """Missing documents, once arrival is close enough for that to hurt."""
    today = today or utcnow().date()
    near = shipment.eta is not None and shipment.eta <= today + timedelta(days=DOCS_DUE_DAYS)
    arrived = shipment.status in ("arrived", "customs")
    return missing_documents(shipment) if shipment.status not in CLOSED and (near or arrived) else []


def next_step(shipment: Shipment, today: Optional[date] = None) -> tuple[str, Optional[date]]:
    """The one thing to do now, and by when."""
    today = today or utcnow().date()
    missing = missing_documents(shipment)
    if shipment.status == "cancelled":
        return "Nothing to do: cancelled", None
    if shipment.exception:
        text = shipment.exception if len(shipment.exception) <= 80 else f"{shipment.exception[:77]}..."
        return f"Solve: {text}", shipment.exception_at.date() if shipment.exception_at else None
    if shipment.status == "delivered":
        return (_get_documents(missing) if missing else "All done"), None

    step = next_milestone(shipment)
    cut = next(iter(cutoffs.pending(shipment)), None)
    if cut and (
        cut[1] <= today + timedelta(days=cutoffs.WARN_DAYS) or cut[1] <= (step and step.planned_on or date.max)
    ):
        return cutoffs.action(shipment, cut[0]), cut[1]

    clock = free_time_ending(shipment, today)
    if clock:
        what = "Move the box" if shipment.mode in (None, "sea", "rail") else "Collect the goods"
        if clock.days_left < 0:
            return f"{what}: {_plural(-clock.days_left, 'day')} past free time", clock.last_free_day
        return f"{what}: free time ends {_when(clock.last_free_day, today)}", clock.last_free_day

    docs_on = shipment.eta - timedelta(days=DOCS_DUE_DAYS) if shipment.eta else None
    if missing and step:
        docs_first = docs_on <= (step.planned_on or today) if docs_on else shipment.status in ("arrived", "customs")
        if docs_first:
            return _get_documents(missing), docs_on
    if step:
        return STEP_ACTIONS.get(step.code, step.label), step.planned_on
    return (_get_documents(missing), docs_on) if missing else ("Mark it delivered", None)


def _get_documents(missing: list[str]) -> str:
    first = f"Get {DOC_LABELS[missing[0]]}"
    return first if len(missing) == 1 else f"{first} and {_plural(len(missing) - 1, 'more document')}"


def attention(shipment: Shipment, today: Optional[date] = None) -> Optional[str]:
    """The most pressing reason to look at a shipment: exception|cutoff|free_time|eta_passed|overdue|documents."""
    today = today or utcnow().date()
    if shipment.status in CLOSED:
        return None
    if shipment.exception:
        return "exception"
    if cutoffs.pressing(shipment, today):
        return "cutoff"
    if free_time_ending(shipment, today):
        return "free_time"
    if shipment.eta and shipment.eta < today and RANK[shipment.status] < RANK["arrived"]:
        return "eta_passed"
    step = next_milestone(shipment)
    if step and step.planned_on and step.planned_on < today:
        return "overdue"
    return "documents" if docs_near_arrival(shipment, today) else None


# --- Lists and lookup -----------------------------------------------------------------------------------


def active(db: Session, *where: ColumnElement[bool]) -> list[Shipment]:
    """Open shipments, soonest next step first."""
    query = select(Shipment).where(Shipment.status.not_in(CLOSED), *where).options(*LOAD)
    today = utcnow().date()
    return sorted(db.scalars(query), key=lambda x: (next_step(x, today)[1] or date.max, -x.id))


def listing(
    db: Session,
    *,
    view: str = "active",
    status: Optional[str] = None,
    customer_id: Optional[int] = None,
    partner_id: Optional[int] = None,
    q: str = "",
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Shipment], int]:
    where: list[ColumnElement[bool]] = []
    if status:
        where.append(Shipment.status == status)
    if customer_id:
        where.append(Shipment.customer_id == customer_id)
    if partner_id:
        where.append(Shipment.partner_id == partner_id)
    if q.strip():
        where.append(search_filter(q))

    # The next step is worked out, not stored, so open shipments are sorted here. There are never many of them;
    # closed ones pile up and are paged by the database.
    opened = active(db, *where) if view != "delivered" else []
    if view == "attention":
        today = utcnow().date()
        opened = [x for x in opened if attention(x, today)]
    if view in ("active", "attention"):
        return opened[offset : offset + limit], len(opened)
    closed_filter = [Shipment.status == "delivered" if view == "delivered" else Shipment.status.in_(CLOSED), *where]
    closed_total = db.scalar(select(func.count()).select_from(Shipment).where(*closed_filter)) or 0
    page = opened[offset : offset + limit]
    if len(page) < limit:
        newest = (case((Shipment.delivered_at.is_(None), 1), else_=0), Shipment.delivered_at.desc(), Shipment.id.desc())
        query = select(Shipment).where(*closed_filter).options(*LOAD).order_by(*newest)
        page += db.scalars(query.offset(max(0, offset - len(opened))).limit(limit - len(page)))
    return page, len(opened) + closed_total


def search_filter(q: str) -> ColumnElement[bool]:
    q = q.strip()
    columns = (
        Shipment.ref,
        Shipment.container_no,
        Shipment.bl_no,
        Shipment.booking_no,
        Shipment.customer_ref,
        Shipment.external_ref,
        Shipment.origin,
        Shipment.destination,
        Shipment.commodity,
        Shipment.contact_name,
        Shipment.contact_email,
    )
    parts = [contains(c, q) for c in columns]
    if container_check(q) is not None:
        parts.append(contains(Shipment.container_no, re.sub(r"[\s-]", "", q)))
    parts.append(Shipment.customer_id.in_(select(Customer.id).where(contains(Customer.name, q))))
    parts.append(Shipment.partner_id.in_(select(Partner.id).where(contains(Partner.company, q))))
    return or_(*parts)


def _code(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def code_column(column):
    """_code(), in SQL."""
    column = func.upper(column)
    for char in " -/._#":
        column = func.replace(column, char, "")
    return column


def find_by_reference(db: Session, text: Optional[str]) -> Optional[Shipment]:
    """The one shipment a text is about, by our reference, container, B/L, booking or customer reference.

    Whole codes only, and None when it points at more than one shipment: filing something on the wrong
    job is worse than leaving it for a person.
    """
    text = (text or "")[:50_000].upper()
    db.flush()
    our_refs = {f"S-{n}" for n in re.findall(r"(?<![A-Z0-9-])S-(\d{3,10})(?![\d-])", text)}
    containers = {"".join(m.groups()) for m in _CONTAINER.finditer(text)}

    # A reference holds a digit and is long enough not to be a quantity or a year. Neighbouring words are
    # also tried together, because "MAEU 123456789" is often written with a space.
    written = re.findall(r"[A-Z0-9][A-Z0-9\-/.]*", text)[:5000]
    words = [_code(part) for w in written for part in ([w, *w.split("/")] if "/" in w else [w])]
    pairs = [a + b for a, b in zip(words, words[1:], strict=False)]
    codes = {
        w for w in [*words, *pairs] if any(c.isdigit() for c in w) and (6 if w.isdigit() else 5) <= len(w) <= 60
    } - containers

    hits: set[int] = set()
    if our_refs:
        hits.update(db.scalars(select(Shipment.id).where(Shipment.ref.in_(our_refs))))
    if containers:
        match = or_(*(Shipment.container_no.contains(c) for c in sorted(containers)[:50]))
        found = db.execute(select(Shipment.id, Shipment.status).where(match)).all()
        # Boxes are reused, so an open shipment wins over the finished ones that had the same box.
        hits.update([i for i, status in found if status not in CLOSED] or [i for i, _ in found])
    ordered = sorted(codes)
    for start in range(0, len(ordered), 500):
        chunk = ordered[start : start + 500]
        columns = (Shipment.bl_no, Shipment.booking_no, Shipment.customer_ref, Shipment.external_ref)
        hits.update(db.scalars(select(Shipment.id).where(or_(*(code_column(c).in_(chunk) for c in columns)))))
    return get(db, hits.pop()) if len(hits) == 1 else None


# --- Emails to the customer --------------------------------------------------------------------------------


def letter(db: Session, name: Optional[str], paragraphs: Iterable[str]) -> str:
    company = settings_store.company(db)
    sign_off = [company.signature_name, company.signature_title, company.company_name, company.phone]
    closing = "\n".join(["Best regards,", *(x for x in sign_off if x)])
    return "\n\n".join([f"Hello {name}," if name else "Hello,", *paragraphs, closing])


def _contact(shipment: Shipment) -> Optional[str]:
    return shipment.contact_name or (shipment.customer.contact_name if shipment.customer else None)


def _about(shipment: Shipment) -> str:
    details = [route(shipment), f"your reference {shipment.customer_ref}" if shipment.customer_ref else ""]
    details = [d for d in details if d]
    return shipment.ref + (f" ({', '.join(details)})" if details else "")


def document_request_email(db: Session, shipment: Shipment) -> tuple[str, str]:
    """Asks only for documents the customer can send. 409 when there are none."""
    needed = documents_from_customer(shipment)
    if not needed:
        raise HTTPException(409, "There are no documents left that the customer has to send")
    rejected = {d.doc_type for d in shipment.documents if d.status == "rejected"}
    lines = [
        f"- {DOC_LABELS[d].capitalize()}" + (" (a new copy, we could not use the last one)" if d in rejected else "")
        for d in needed
    ]
    today = utcnow().date()
    why = "We need these to clear and deliver your cargo without delay."
    if shipment.eta and shipment.eta >= today and RANK[shipment.status] < RANK["arrived"]:
        why = f"It is due to arrive on {day(shipment.eta)}, and we need these before then to avoid delays."
    what = "one document" if len(needed) == 1 else f"{len(needed)} documents"
    subject = f"{'Document' if len(needed) == 1 else 'Documents'} needed for shipment {shipment.ref}"
    body = letter(
        db,
        _contact(shipment),
        [
            f"We are still missing {what} for shipment {_about(shipment)}:",
            "\n".join(lines),
            why,
            f"You can reply to this email with the files attached, or upload them here:\n{refs.tracking_url(shipment)}",
        ],
    )
    return subject, body


def cutoff_email(db: Session, shipment: Shipment, due: list[tuple[str, date, Optional[str]]]) -> tuple[str, str]:
    """Asks the customer for what the carrier needs from them. The box itself is ours to move."""
    asks = {
        "si": "Shipping instructions: shipper, consignee, notify party, goods, packages and gross weight, as they must appear on the transport document",
        "vgm": "The verified gross mass (VGM) of each container, with the name of the person signing for it",
    }
    lines = [f"- {asks[code]}. Needed by {day(on)}{f' at {at}' if at else ''}." for code, on, at in due]
    paragraphs = [
        f"The carrier's cut-off for shipment {_about(shipment)} is close. Please send us:",
        "\n".join(lines),
        "The times are local time at the port. After that the carrier may move the cargo to a later departure.",
        "If you have already sent this, thank you, and there is nothing more to do.",
    ]
    return f"Needed before the cut-off: shipment {shipment.ref}", letter(db, _contact(shipment), paragraphs)


def status_email(db: Session, shipment: Shipment) -> tuple[str, str]:
    """Only what is on file. Never the vendor, our cost, or how we describe a problem internally."""
    today = utcnow().date()
    facts = [f"Status: {STATUS_LABELS[shipment.status]}"]
    last = _furthest(shipment)
    if last:
        facts.append(f"Latest step: {last.label} on {day(last.done_at)}")
    on_the_way = shipment.status != "cancelled" and RANK[shipment.status] < RANK["arrived"]
    if on_the_way:
        if shipment.etd and RANK[shipment.status] < RANK["in_transit"] and shipment.etd >= today:
            facts.append(f"Planned departure: {day(shipment.etd)}")
        if shipment.eta and shipment.eta >= today:
            facts.append(f"Expected arrival: {day(shipment.eta)}")
        elif shipment.eta:
            facts.append(f"Expected arrival was {day(shipment.eta)}. We are confirming the new date.")
    if shipment.status != "cancelled":
        facts += [f"Container: {shipment.container_no}"] if shipment.container_no else []
        facts += [f"B/L: {shipment.bl_no}"] if shipment.bl_no else []
    parts = [f"Here is the latest on shipment {_about(shipment)}.", "\n".join(facts)]
    if shipment.exception and shipment.status not in CLOSED:
        parts.append("There is a hold-up that we are working on. We will write again as soon as it is solved.")
    needed = documents_from_customer(shipment) if shipment.status not in CLOSED else []
    if needed:
        parts.append(f"We still need from you: {_and([DOC_LABELS[d] for d in needed])}.")
    parts.append(f"You can follow it here at any time:\n{refs.tracking_url(shipment)}")
    return f"Update on shipment {shipment.ref}", letter(db, _contact(shipment), parts)


def draft_to_customer(db: Session, shipment: Shipment, kind: str, user: User) -> OutboxItem:
    """An email for a person to read before it goes. Pressing the button twice gives one draft."""
    from app.domain import outbox

    to = shipment.contact_email or (shipment.customer.email if shipment.customer else None)
    if not to:
        raise HTTPException(409, "Add the customer's email address to the shipment first")
    write, title = {
        "document_request": (document_request_email, f"Ask for documents: {shipment.ref}"),
        "status_update": (status_email, f"Status update: {shipment.ref}"),
    }[kind]
    subject, body = write(db, shipment)
    waiting = db.scalar(
        select(OutboxItem)
        .where(OutboxItem.shipment_id == shipment.id, OutboxItem.kind == kind, OutboxItem.status == "pending")
        .order_by(OutboxItem.id.desc())
        .limit(1)
    )
    if waiting:
        if waiting.original_body is None:  # nobody has edited it: bring it up to date
            waiting.subject, waiting.body, waiting.to_emails = subject, body, [to]
            db.flush()
        return waiting
    item = outbox.queue(
        db,
        author="user",
        kind=kind,
        title=title,
        to=[to],
        subject=subject,
        body=body,
        thread=db.get(Thread, shipment.thread_id) if shipment.thread_id else None,
        shipment=shipment,
        user=user,
    )
    item.status, item.send_at, item.decided_by_id = "pending", None, None
    db.flush()
    return item


# --- API shapes ------------------------------------------------------------------------------------------------


def to_brief(shipment: Optional[Shipment]) -> Optional[s.ShipmentBrief]:
    return s.ShipmentBrief.model_validate(shipment) if shipment else None


def _row_values(shipment: Shipment) -> dict[str, Any]:
    today = utcnow().date()
    step, step_on = next_step(shipment, today)
    due = _due_documents(shipment)
    plain = (
        "mode",
        "commodity",
        "contact_name",
        "container_no",
        "bl_no",
        "etd",
        "eta",
        "exception",
        "exception_kind",
        "created_at",
    )
    return {
        **to_brief(shipment).model_dump(),
        **{name: getattr(shipment, name) for name in plain},
        "customer": s.CustomerBrief.model_validate(shipment.customer) if shipment.customer else None,
        "partner": s.PartnerBrief.model_validate(shipment.partner) if shipment.partner else None,
        "owner": s.UserBrief.model_validate(shipment.owner) if shipment.owner else None,
        "free_time": free_time(shipment, today),
        "milestones": [s.MilestoneOut.model_validate(m) for m in shipment.milestones],
        "docs_missing": len(missing_documents(shipment)),
        "docs_required": len(due),
        "next_step": step,
        "next_step_on": step_on,
    }


def to_row(db: Session, shipment: Shipment) -> s.ShipmentRow:
    return s.ShipmentRow(**_row_values(shipment))


def to_out(db: Session, shipment: Shipment) -> s.ShipmentOut:
    from app.services import carriers, disruptions, invoices, receivables

    company = settings_store.company(db)
    bills = invoices.for_shipment(db, shipment.id)
    billed = [
        settings_store.convert(company, b.total, b.currency, shipment.currency)
        for b in bills
        if not invoices.is_duplicate(b)
    ]
    papers = db.scalars(
        select(File).where(File.shipment_id == shipment.id, File.inline.is_(False)).order_by(File.id.desc())
    )
    plain = (
        *(f for f in CARGO_FIELDS if f not in ("mode", "commodity", "origin", "destination")),
        "contact_email",
        "shipper",
        "consignee",
        "carrier",
        "vessel",
        "booking_no",
        "customer_ref",
        "external_ref",
        "exception_at",
        "free_days",
        "free_time_from",
        "free_time_stopped_on",
        "demurrage_per_day",
        "currency",
        "cost_lines",
        "cost_total",
        "sell_total",
        "delivered_at",
        "thread_id",
    )
    return s.ShipmentOut(
        **_row_values(shipment),
        **{name: getattr(shipment, name) for name in plain},
        # A total that leaves out a bill it could not convert would look like the whole amount.
        billed_total=round(sum(billed), 2) if billed and None not in billed else None,
        quote=s.QuoteBrief.model_validate(shipment.quote) if shipment.quote else None,
        documents=[
            s.DocumentSlotOut(
                id=d.id,
                doc_type=d.doc_type,
                required=d.required,
                status=d.status,
                issues=d.issues or [],
                file=files.to_out(db, d.file),
            )
            for d in shipment.documents
        ],
        files=[files.to_out(db, f) for f in papers],
        invoices=[invoices.to_row(b) for b in bills],
        customer_invoices=[receivables.to_row(i) for i in receivables.for_shipment(db, shipment.id)],
        profit=receivables.profit(db, shipment),
        cutoffs=cutoffs.to_out(shipment),
        tracking_url=refs.tracking_url(shipment),
        tracking=carriers.to_out(db, shipment),
        can_ask_vendor=bool(shipment.partner and shipment.partner.email)
        and (
            bool(shipment.exception)
            and shipment.status not in CLOSED
            or any(disruptions.wanted_from_vendor(shipment, after_days=0))
        ),
    )


def end_of_day(value: Optional[date]) -> Optional[datetime]:
    return datetime.combine(value, time(23, 59)) if value else None
