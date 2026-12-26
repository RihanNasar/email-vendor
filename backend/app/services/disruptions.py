"""Trouble on the way: a sick driver, a closed road, a box that missed its ship, cargo added late.

Spotted in the mail of the people on the job, or reported by the vendor on their own page. Read by fixed rules, with
the sentence it was read from, so a person sees at once whether it is right. All it does by itself is mark the
shipment; who takes over the job and what the customer is told is decided by a person.
"""

import re
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.domain import channels, outbox, refs
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import OutboxItem, Partner, Shipment, User
from app.services import links, partners, shipments

KINDS = {
    "driver": "No driver",
    "vehicle": "Vehicle trouble",
    "road": "Road closed or blocked",
    "weather": "Bad weather",
    "port": "Trouble at the port",
    "missed_pickup": "Pickup missed",
    "missed_departure": "Missed the departure",
    "customs": "Held at customs",
    "late_addition": "Customer wants to add cargo",
    "damage": "Damage",
    "documents": "Papers are not in order",
    "other": "Problem",
}
# Somebody else could still do the job.
REPLACEABLE = ("driver", "vehicle", "missed_pickup")

_THING = r"(?:driver|chauffeur)s?"
_TRUCK = r"(?:truck|lorry|vehicle|trailer|tractor|reefer unit)s?"
_CARGO = r"(?:pallets?|plts?|cartons?|ctns?|boxes|crates?|drums?|bags?|packages?|pieces?|pcs|cbm|m3|kgs?|tons?|tonnes?|containers?|\d{2}\s?(?:ft|gp|hc|hq))"
_SIGNS = [
    ("late_addition", rf"\b(?:add|adding|include|squeeze in|fit in)\b[^.\n]{{0,40}}\b\d[\d.,]*\s*(?:x\s*)?(?:more |extra |additional )?{_CARGO}\b"),
    ("late_addition", rf"\b(?:extra|additional|another|more)\s+\d[\d.,]*\s*(?:x\s*)?{_CARGO}\b|\b\d[\d.,]*\s*(?:x\s*)?(?:more|extra|additional)\s+{_CARGO}\b"),
    ("driver", rf"\b{_THING}\b[^.\n]{{0,40}}\b(?:sick|ill|in hospital|unavailable|not available|did not (?:show|turn up)|no.?show|resigned|had an accident|ran out of hours|out of hours)\b"),
    ("driver", rf"\b(?:no|without a|short of|shortage of|lack of|don'?t have a) (?:available )?{_THING}\b|\b{_THING} shortage\b"),
    ("vehicle", rf"\b{_TRUCK}\b[^.\n]{{0,40}}\b(?:broke(?:n)? down|breakdown|broken|flat tyre|flat tire|puncture|engine (?:failure|trouble|problem)|had an accident|in the workshop|not available|unavailable)\b"),
    ("vehicle", rf"\b(?:break ?down|engine failure|flat tyre|flat tire)\b|\b(?:no|don'?t have an?y?) (?:available )?{_TRUCK}\b"),
    ("road", r"\b(?:road|highway|motorway|bridge|border|crossing|tunnel|route)s?\b[^.\n]{0,40}\b(?:is |are |was |were |has been |have been )?(?:closed|blocked|shut|flooded|impassable)\b"),
    ("road", r"\broad ?(?:closure|block)s?\b|\bborder (?:closure|closed)\b"),
    ("weather", r"\b(?:storm|cyclone|typhoon|hurricane|sandstorm|heavy (?:rain|snow|fog)|flood(?:ing|s)?|bad weather|adverse weather|weather conditions)\b[^.\n]{0,80}\b(?:delay\w*|clos\w*|suspend\w*|stop\w*|cancel\w*|cannot|can'?t|unable|postpon\w*|late)\b"),
    ("weather", r"\b(?:delay\w*|clos\w*|suspend\w*|stop\w*|cancel\w*|cannot|can'?t|unable|postpon\w*)\b[^.\n]{0,60}\b(?:storm|cyclone|typhoon|hurricane|sandstorm|heavy (?:rain|snow|fog)|flood(?:ing|s)?|(?:bad|adverse) weather)\b"),
    ("missed_departure", r"\b(?:cargo|container|box|shipment|booking|it)s?\b[^.\n]{0,40}\b(?:rolled(?: over)?|roll(?:ed)? to the next|bumped|offloaded|left behind|short.?shipped|missed the (?:vessel|ship|sailing|flight|cut.?off))\b"),
    ("missed_departure", r"\b(?:blank sailing|blanked sailing|(?:vessel|sailing|flight) (?:has been |was |is )?(?:cancelled|canceled|omitted|omitting)|port omission)\b"),
    ("missed_pickup", r"\b(?:missed|unable to|could ?n[o']t|cannot|can'?t|failed to|did not|will not|won'?t)\b[^.\n]{0,20}\b(?:the )?(?:pick ?-?up|collect(?:ion)?)\b"),
    ("missed_pickup", r"\b(?:cargo|goods|shipment)s?\b[^.\n]{0,20}\b(?:not ready|was refused|were refused|refused loading)\b"),
    ("customs", r"\b(?:customs|authorities)\b[^.\n]{0,50}\b(?:held|hold|holding|stopped|seized|rejected|detained|inspection|inspect\w*|query|queried)\b|\b(?:held|stopped|detained|stuck) (?:at|by|in) customs\b"),
    ("port", r"\b(?:port|terminal|berth)\b[^.\n]{0,40}\b(?:congest\w*|strike|closed|shut down|system (?:down|outage))\b|\b(?:port|terminal) congestion\b|\bstrike at\b"),
    ("damage", r"\b(?:cargo|goods|container|pallets?|cartons?|boxes|shipment)\b[^.\n]{0,40}\b(?:damaged|broken|crushed|wet|leaking|dented)\b"),
]  # fmt: skip
_SIGNS = [(kind, re.compile(pattern, re.I)) for kind, pattern in _SIGNS]
_NOT_SO = re.compile(
    r"\b(?:no longer|re-?opened|has been (?:solved|fixed|repaired|released|resolved)|is (?:fixed|solved|resolved)|all clear"
    r"|if (?:the|there|your|our|a|any)|in case|in the event|unless|should (?:the|there)|to avoid|prevent|insurance|terms|policy|no damage|not damaged|without (?:any )?(?:damage|delay))\b",
    re.I,
)


def find(text: str, *, from_customer: bool = False) -> Optional[tuple[str, str]]:
    """(kind, the sentence that says so). A customer adds cargo; the rest is for vendors to report."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text[:20_000]):
        sentence = " ".join(sentence.split())
        if not 8 <= len(sentence) <= 500 or _NOT_SO.search(sentence):
            continue
        for kind, sign in _SIGNS:
            if (kind == "late_addition") == from_customer and sign.search(sentence):
                return kind, sentence[:240]
    return None


def mark(db: Session, shipment: Shipment, kind: str, text: str, actor: Actor) -> bool:
    """Puts it on the shipment, unless there is a problem open already: then it goes in the history only."""
    said = f"{KINDS[kind]}: {text}" if text else KINDS[kind]
    if shipment.exception:
        if shipment.exception != said:
            record(db, "shipment", shipment.id, "reported", f"Also reported. {said}", actor)
        return False
    shipments.update(db, shipment, {"exception": said, "exception_kind": kind}, actor)
    return True


def from_mail(db: Session, shipment: Shipment, text: str, *, from_customer: bool, actor: Actor) -> Optional[str]:
    if shipment.status in shipments.CLOSED:
        return None
    if from_customer and shipment.status not in ("planned", "booked"):
        return None  # once it is moving nothing can be added
    found = find(text, from_customer=from_customer)
    if found is None:
        return None
    kind, sentence = found
    mark(db, shipment, kind, f"“{sentence}”", actor)
    return KINDS[kind]


# --- Reported by the vendor --------------------------------------------------------------------------


def from_vendor(db: Session, partner: Partner, shipment: Shipment, body: s.PublicProblemIn) -> None:
    if shipment.status in shipments.CLOSED:
        raise HTTPException(409, "This job is closed. Please send us an email instead.")
    links.refuse_bank_details(body.note)
    actor = Actor.partner(partner)
    note = " ".join((body.note or "").replace("\x00", "").split())
    mark(db, shipment, body.kind, note, actor)
    step = shipments.next_milestone(shipment)
    if body.new_date and step:
        if not utcnow().date() - timedelta(days=1) <= body.new_date <= utcnow().date() + timedelta(days=180):
            raise HTTPException(400, "Check the new date, please")
        shipments.update_milestone(db, shipment, step, {"planned_on": body.new_date}, actor)


# --- Somebody else for the job ------------------------------------------------------------------------


def _job(shipment: Shipment) -> Any:
    """What partners.rank looks at. For a truck that does not come we need another truck, whatever ship follows."""
    road = shipment.exception_kind in REPLACEABLE and shipments.RANK[shipment.status] < shipments.RANK["in_transit"]
    plain = ("origin", "origin_country", "destination", "destination_country")
    return SimpleNamespace(
        id=shipment.quote_id or 0,
        kind=shipment.quote.kind if shipment.quote else "freight",
        mode="road" if road else shipment.mode,
        **{name: getattr(shipment, name) for name in plain},
    )


def replacements(db: Session, shipment: Shipment) -> list[s.PartnerSuggestion]:
    """Vendors who could take over, best first. Not the one who has the job now."""
    asked = set(
        db.scalars(
            select(OutboxItem.partner_id).where(
                OutboxItem.shipment_id == shipment.id,
                OutboxItem.kind == "replacement_request",
                OutboxItem.status.in_(("pending", "scheduled", "sending", "sent")),
            )
        )
    )
    job = _job(shipment)
    ranked = partners.rank(db, job, asked)
    modes = dict(db.execute(select(Partner.id, Partner.modes)).all())
    fits = [
        x
        for points, x in ranked
        if points > 20
        and x.partner.id != shipment.partner_id
        and (not job.mode or not modes[x.partner.id] or job.mode in modes[x.partner.id])
    ]
    return fits[:12]


def _facts(shipment: Shipment) -> str:
    """The job, without the customer, our price or who has it now."""
    redact = links._Redactor(shipment)
    step = shipments.next_milestone(shipment)
    rows = [
        ("From", redact(shipment.origin, place=True)),
        ("To", redact(shipment.destination, place=True)),
        ("Goods", redact(shipment.commodity)),
        ("Packages", redact(shipment.packages)),
        ("Weight", f"{shipment.weight_kg:,.10g} kg" if shipment.weight_kg else None),
        ("Volume", f"{shipment.volume_cbm:,.10g} cbm" if shipment.volume_cbm else None),
        ("Equipment", redact(shipment.equipment)),
        ("Dangerous goods", "Yes" if shipment.hazardous else None),
        ("Temperature", redact(shipment.temperature)),
        (
            step.label if step else "",
            f"planned for {shipments.day(step.planned_on)}" if step and step.planned_on else None,
        ),
    ]
    return "\n".join(f"{name}: {value}" for name, value in rows if name and value)


def _draft(
    db: Session, shipment: Shipment, partner: Partner, kind: str, title: str, mail: tuple[str, str], user: User
) -> OutboxItem:
    waiting = db.scalar(
        select(OutboxItem).where(
            OutboxItem.shipment_id == shipment.id,
            OutboxItem.partner_id == partner.id,
            OutboxItem.kind == kind,
            OutboxItem.status == "pending",
        )
    )
    if waiting:
        return waiting
    item = outbox.queue(
        db, author="user", kind=kind, title=title, to=[channels.address_of(partner)], subject=mail[0], body=mail[1],
        shipment=shipment, partner=partner, user=user,
    )  # fmt: skip
    item.status, item.send_at, item.decided_by_id = "pending", None, None
    db.flush()
    return item


def ask_replacements(
    db: Session, shipment: Shipment, partner_ids: list[int], note: Optional[str], user: User
) -> list[OutboxItem]:
    """A separate email per vendor, for a person to approve. Nobody is booked by it."""
    if shipment.status in shipments.CLOSED:
        raise HTTPException(409, "This shipment is closed")
    chosen = list(
        db.scalars(select(Partner).where(Partner.id.in_(partner_ids), Partner.active.is_(True)).order_by(Partner.id))
    )
    if len(chosen) != len(set(partner_ids)) or any(p.id == shipment.partner_id for p in chosen):
        raise HTTPException(400, "Choose other vendors, who are active")
    items = []
    for partner in chosen:
        body = shipments.letter(
            db,
            partner.contact_name,
            [
                "We need someone at short notice for this job:",
                _facts(shipment),
                *([note.strip()] if note and note.strip() else []),
                "Could you take it? Please tell us by reply: the earliest time you can do it, and your full price.",
                "Please do not start before we have confirmed it.",
            ],
        )
        subject = f"Can you take this job at short notice? {shipment.ref}"
        items.append(
            _draft(
                db,
                shipment,
                partner,
                "replacement_request",
                f"Ask {partner.company} to take over {shipment.ref}",
                (subject, body),
                user,
            )
        )
    record(
        db,
        "shipment",
        shipment.id,
        "replacement",
        f"Asking {shipments._and([p.company for p in chosen])} to take over",
        Actor.user(user),
    )
    return items


# --- Asking the vendor who has the job ------------------------------------------------------------------

_FROM_VENDOR = {"bill_of_lading", "air_waybill", "customs_declaration", "proof_of_delivery"}


def wanted_from_vendor(
    shipment: Shipment, today: Optional[date] = None, after_days: float = 1, *, tracked: bool = False
) -> tuple[Optional[Any], list[str]]:
    """(the step that is late, the documents that are theirs to send).

    tracked: the shipping line tells us about departure and arrival itself."""
    today = today or utcnow().date()
    if shipment.partner is None or shipment.status == "cancelled":
        return None, []
    step = shipments.next_milestone(shipment) if shipment.status != "delivered" else None
    broker = shipment.partner.kind == "customs_broker"
    if step and (
        step.planned_on is None
        or step.planned_on + timedelta(days=after_days) > today
        or (step.code == "customs_cleared" and not broker)
        or (tracked and step.code in ("departed", "arrived"))
    ):
        step = None
    theirs = _FROM_VENDOR if broker else _FROM_VENDOR - {"customs_declaration"}
    since = {
        "bill_of_lading": "departed",
        "air_waybill": "departed",
        "proof_of_delivery": "delivered",
        "customs_declaration": "customs_cleared",
    }
    papers = []
    for doc in shipments.missing_documents(shipment):
        done = shipments._milestone(shipment, since.get(doc, ""))
        if doc in theirs and done and done.done_at and done.done_at.date() + timedelta(days=after_days) <= today:
            papers.append(doc)
    return step, papers


def vendor_email(db: Session, shipment: Shipment, *, after_days: float = 0, tracked: bool = False) -> tuple[str, str]:
    """To the vendor who has the job, about the most pressing thing. 409 when there is nobody or nothing to ask."""
    partner = shipment.partner
    if partner is None or not partner.email:
        raise HTTPException(409, "This shipment has no vendor to write to")
    redact = links._Redactor(shipment)
    way = " to ".join(x for x in (redact(shipment.origin, place=True), redact(shipment.destination, place=True)) if x)
    about = f"{shipment.ref}{f' ({way})' if way else ''}"
    link = f"You can also fill it in here, no login needed:\n{refs.hub_url(partner)}"
    if shipment.exception_kind == "late_addition":
        added = redact((shipment.exception or "").split(": ", 1)[-1].strip("“”"))
        parts = [
            f"Our customer wants to add cargo to {about}:",
            added,
            "Can you still take it? Please tell us what it costs extra, and until when we have to decide.",
        ]
        return f"Extra cargo for {shipment.ref}", shipments.letter(db, partner.contact_name, parts)
    if shipment.exception:
        parts = [
            f"There is a problem with {about}, and we need to tell our customer what happens next.",
            "Please tell us:\n- where the cargo is now\n- what you are doing about it\n- the new date we can count on",
            link,
        ]
        return f"What is the plan for {shipment.ref}?", shipments.letter(db, partner.contact_name, parts)
    step, papers = wanted_from_vendor(shipment, after_days=after_days, tracked=tracked)
    if step is None and not papers:
        raise HTTPException(409, "There is nothing to ask this vendor right now")
    asks = []
    if step:
        asks.append(
            f"- {step.label}: this was planned for {shipments.day(step.planned_on)}. Has it happened, and on which day? If not, what is the new date?"
        )
    asks += [f"- {shipments.DOC_LABELS[d].capitalize()}: please send us a copy" for d in papers]
    parts = [f"We are missing something from you for {about}:", "\n".join(asks), link]
    return f"Please update us on {shipment.ref}", shipments.letter(db, partner.contact_name, parts)


def ask_vendor(db: Session, shipment: Shipment, user: User) -> OutboxItem:
    mail = vendor_email(db, shipment)
    return _draft(
        db, shipment, shipment.partner, "vendor_request", f"Ask {shipment.partner.company}: {shipment.ref}", mail, user
    )
