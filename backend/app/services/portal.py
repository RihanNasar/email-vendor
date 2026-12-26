"""A vendor's own page and the customer's tracking page, both opened with a link instead of a login.

A vendor sees only their own requests, jobs and invoices, and never the customer or what our checks found.
A customer never sees vendors, cost or how we describe a problem.
"""

from pathlib import PurePath
from typing import Optional

from fastapi import HTTPException, UploadFile
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.db import utcnow
from app.domain import refs
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import DocumentSlot, Event, File, Invoice, Partner, Quote, RateRequest, Shipment
from app.services import files, invoices, links, partners, shipments

# The type is decided by the ending, not by what the sender claims it is.
UPLOAD_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
}
# Links get forwarded, so one link cannot fill the disk.
MAX_LINK_FILES = 40

INVOICE_NOTES = {
    "received": "We are checking this invoice.",
    "approved": "Approved for payment.",
    "disputed": "We have a question about this invoice. Please see our email.",
}


def _not_yours() -> HTTPException:
    return HTTPException(404, "We could not find that shipment")


def _store(db: Session, shipment: Shipment, upload: UploadFile, source: str, **links_) -> File:
    from app.ai import documents

    content_type = UPLOAD_TYPES.get(PurePath(upload.filename or "").suffix.lower())
    if content_type is None:
        raise HTTPException(400, "Please send a PDF, a photo, or a Word, Excel or CSV file")
    count = select(func.count(File.id)).where(File.shipment_id == shipment.id, File.source.in_(("partner", "customer")))
    if (db.scalar(count) or 0) >= MAX_LINK_FILES:
        raise HTTPException(409, "This shipment has too many files already. Please send this one by email.")
    row = files.store_upload(db, upload, source=source, shipment_id=shipment.id, **links_)
    row.content_type = content_type
    documents.analyse(db, row)
    return row


# --- Vendors ------------------------------------------------------------------------------------


def find_partner(db: Session, token: str) -> Partner:
    row = links.open_link(db, select(Partner).where(Partner.portal_token == token))
    if row is None:
        raise HTTPException(404, links.NOT_FOUND)
    return row


def _own_job(db: Session, partner: Partner, shipment_id: int) -> Shipment:
    row = db.scalar(
        select(Shipment).where(Shipment.id == shipment_id, Shipment.partner_id == partner.id).options(*shipments.LOAD)
    )
    if row is None:
        raise _not_yours()
    return row


def hub(db: Session, partner: Partner) -> s.PublicHub:
    db.flush()
    requests = db.scalars(
        select(RateRequest)
        .where(RateRequest.partner_id == partner.id, RateRequest.status != "queued")
        .options(joinedload(RateRequest.quote).joinedload(Quote.customer))
        .order_by(RateRequest.id.desc())
        .limit(50)
    ).all()
    jobs = db.scalars(
        select(Shipment)
        .where(Shipment.partner_id == partner.id)
        .options(selectinload(Shipment.milestones), joinedload(Shipment.customer))
        .order_by(case((Shipment.status.in_(shipments.CLOSED), 1), else_=0), Shipment.id.desc())
        .limit(50)
    ).all()
    # Our own words about a problem are not for them.
    open_ones = {j.id: j for j in jobs if j.exception and j.status not in shipments.CLOSED}
    theirs = {
        e.entity_id
        for e in db.scalars(
            select(Event).where(
                Event.entity_type == "shipment",
                Event.verb == "exception",
                Event.actor_type == "partner",
                Event.actor_name == partner.company,
                Event.entity_id.in_(open_ones),
            )
        )
        if e.text == f"Problem: {open_ones[e.entity_id].exception}"
    }
    bills = db.scalars(
        select(Invoice)
        .where(Invoice.partner_id == partner.id)
        .options(joinedload(Invoice.shipment))
        .order_by(Invoice.id.desc())
        .limit(50)
    ).all()
    return s.PublicHub(
        company=links.public_company(db),
        partner_company=partner.company,
        clears_customs=partner.kind == "customs_broker",
        currency=partner.currency,
        scorecard=partners.scorecards(db, [partner.id])[partner.id],
        requests=[_request(r) for r in requests],
        jobs=[_job(partner, j, j.exception if j.id in theirs else None) for j in jobs],
        invoices=[
            s.PublicHubInvoice(
                number=b.number,
                # An invoice can be linked to a job that has since moved to someone else.
                shipment_ref=b.shipment.ref if b.shipment and b.shipment.partner_id == partner.id else None,
                status=b.status,
                currency=b.currency,
                total=b.total,
                due_on=b.due_on,
                paid_at=b.paid_at,
                # Never Invoice.note or the findings: those are for our own team.
                note=INVOICE_NOTES.get(b.status),
            )
            for b in bills
        ],
        license_expires_on=partner.license_expires_on,
        insurance_expires_on=partner.insurance_expires_on,
    )


def _request(r: RateRequest) -> s.PublicHubRequest:
    cargo = links.vendor_cargo(r.quote)
    return s.PublicHubRequest(
        ref=r.quote.ref,
        status=r.status,
        outcome=r.outcome,
        origin=cargo.origin,
        destination=cargo.destination,
        commodity=cargo.commodity,
        respond_by=r.respond_by,
        url=refs.rate_request_url(r),
    )


def _job(partner: Partner, job: Shipment, problem: Optional[str]) -> s.PublicHubJob:
    redact = links._Redactor(job)  # reads the same customer and contact fields as on a quote
    steps = []
    for m in job.milestones:
        step = s.MilestoneOut.model_validate(m)
        if m.updated_by != partner.company:
            step.note = step.updated_by = None
        steps.append(step)
    return s.PublicHubJob(
        ref=job.ref,
        shipment_id=job.id,
        status=job.status,
        origin=redact(job.origin, place=True),
        destination=redact(job.destination, place=True),
        commodity=redact(job.commodity),
        eta=job.eta,
        milestones=steps,
        agreed_total=job.cost_total,
        currency=job.currency,
        problem=problem,
    )


def partner_milestone(db: Session, partner: Partner, body: s.PublicMilestoneIn) -> None:
    job = _own_job(db, partner, body.shipment_id)
    if body.code == "customs_cleared" and partner.kind != "customs_broker":
        raise HTTPException(403, "Only the customs broker can confirm this step")
    links.refuse_bank_details(body.note)
    note = (body.note or "").replace("\x00", "") or None
    shipments.complete_milestone(db, job, body.code, done_at=body.done_at, note=note, actor=Actor.partner(partner))


def partner_problem(db: Session, partner: Partner, body: s.PublicProblemIn) -> None:
    from app.services import disruptions

    disruptions.from_vendor(db, partner, _own_job(db, partner, body.shipment_id), body)


def partner_file(db: Session, partner: Partner, shipment_id: int, doc_type: str, upload: UploadFile) -> None:
    job = _own_job(db, partner, shipment_id)
    if job.status == "cancelled":
        raise HTTPException(409, "This shipment was cancelled")
    _refuse_if_checked(job, doc_type)
    row = _store(db, job, upload, "partner", partner_id=partner.id)
    shipments.attach_file(db, job, row, doc_type=doc_type, actor=Actor.partner(partner))


def _refuse_if_checked(shipment: Shipment, doc_type: str) -> None:
    slot: DocumentSlot | None = next((d for d in shipment.documents if d.doc_type == doc_type), None)
    if slot and slot.status == "verified":
        raise HTTPException(409, "We already have a checked copy of this document. Email us if it has to change.")


def partner_invoice(db: Session, partner: Partner, body: s.PublicInvoiceIn) -> None:
    job = _own_job(db, partner, body.shipment_id) if body.shipment_id else None
    links.refuse_bank_details(body.number, *(line.label for line in body.lines))
    total = round(sum(line.amount for line in body.lines), 2)
    if total <= 0:
        raise HTTPException(400, "The invoice total has to be more than zero")
    same = select(Invoice.id).where(
        Invoice.partner_id == partner.id,
        Invoice.source == "portal",
        Invoice.number == body.number,
        Invoice.currency == body.currency,
        Invoice.total == total,
        Invoice.shipment_id == (job.id if job else None),
        Invoice.status == "received",
    )
    if db.scalar(same.limit(1)):  # the button was pressed twice
        return
    invoices.create(
        db,
        partner=partner,
        number=body.number,
        currency=body.currency,
        lines=body.lines,
        shipment=job,
        issued_on=utcnow().date(),
        due_on=body.due_on,
        source="portal",
        actor=Actor.partner(partner),
    )


# --- Customers ------------------------------------------------------------------------------------


def find_shipment(db: Session, token: str) -> Shipment:
    row = links.open_link(db, select(Shipment).where(Shipment.public_token == token).options(*shipments.LOAD))
    if row is None:
        raise HTTPException(404, links.NOT_FOUND)
    return row


def tracking(db: Session, shipment: Shipment) -> s.PublicTracking:
    shown = shipment.status != "cancelled"
    fields = ("mode", "origin", "destination", "commodity", "container_no", "bl_no", "vessel", "etd", "eta")
    fields += ("delivered_at",)
    steps = [s.MilestoneOut.model_validate(m) for m in shipment.milestones] if shown else []
    for step in steps:
        step.note = step.updated_by = None  # may name the vendor or a colleague
    return s.PublicTracking(
        company=links.public_company(db),
        ref=shipment.ref,
        status=shipment.status,
        **{f: getattr(shipment, f) if shown else None for f in fields},
        on_hold=shown and bool(shipment.exception),
        milestones=steps,
        documents_needed=shipments.documents_from_customer(shipment),
        updated_at=shipment.updated_at,
    )


def customer_file(db: Session, shipment: Shipment, doc_type: str, upload: UploadFile) -> None:
    if shipment.status == "cancelled":
        raise HTTPException(409, "This shipment was cancelled")
    if not shipments.customer_may_send(shipment, doc_type):
        raise HTTPException(409, "We don't need this document from you, or we have already checked it. Thank you!")
    row = _store(db, shipment, upload, "customer")
    name = shipment.customer.name if shipment.customer else shipment.contact_name
    shipments.attach_file(db, shipment, row, doc_type=doc_type, actor=Actor.customer(name))
