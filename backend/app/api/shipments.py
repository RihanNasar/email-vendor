from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import get_db, utcnow
from app.core.security import RateLimiter, current_user
from app.domain import schemas as s
from app.domain.events import Actor, history, record
from app.domain.models import Customer, Partner, User
from app.domain.models import File as FileRow
from app.services import carriers, checks, customers, cutoffs, disruptions, files, job_sheets, shipments

router = APIRouter()
# Each click is a call to somebody else's system, in the client's name.
track_limiter = RateLimiter(limit=30, seconds=300)


@router.get("/shipments", response_model=s.Page[s.ShipmentRow])
def list_shipments(
    view: Literal["active", "attention", "delivered", "all"] = "active",
    status: Optional[s.ShipmentStatus] = None,
    customer_id: Optional[int] = None,
    partner_id: Optional[int] = None,
    q: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Sorted by next step date. attention: exception open, cut-off close, step overdue, free time running out, or documents missing near arrival."""
    rows, total = shipments.listing(
        db,
        view=view,
        status=status,
        customer_id=customer_id,
        partner_id=partner_id,
        q=q,
        limit=limit,
        offset=offset,
    )
    return {"items": [shipments.to_row(db, row) for row in rows], "total": total}


@router.post("/shipments", response_model=s.ShipmentOut)
def create_shipment(body: s.ShipmentIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    fields = body.model_dump(exclude_unset=True)
    customer = checks.linked(db, Customer, fields.pop("customer_id", None), "customer")
    partner = checks.linked(db, Partner, fields.pop("partner_id", None), "vendor")
    contact_name, contact_email = fields.pop("contact_name", None), fields.pop("contact_email", None)
    if customer is None and contact_email:
        customer = customers.resolve(db, email=contact_email, name=contact_name)
    shipment = shipments.create(
        db,
        fields=fields,
        customer=customer,
        partner=partner,
        owner=user,
        contact_name=contact_name,
        contact_email=contact_email,
        actor=Actor.user(user),
    )
    db.commit()
    return shipments.to_out(db, shipment)


# --- The team's Excel sheet -------------------------------------------------------------------


def _sheet(db: Session, file_id: int) -> FileRow:
    row = db.get(FileRow, file_id)
    if row is None or row.source != "job_sheet":
        raise HTTPException(404, "That file is gone. Choose it again.")
    return row


@router.get("/shipments/sheet", response_class=Response)
def download_sheet(
    view: Literal["active", "all"] = "active", db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """An Excel file that can be changed and read back in."""
    return Response(
        job_sheets.for_download(db, view),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="Shipments {utcnow():%Y-%m-%d}.xlsx"'},
    )


@router.post("/shipments/sheet", response_model=s.JobSheetOut)
def read_sheet(file: UploadFile = File(), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Shows what would change. Nothing is saved yet."""
    row = files.store_upload(db, file, source="job_sheet")
    out = job_sheets.preview(db, row)
    db.commit()
    return out


@router.post("/shipments/sheet/{file_id}/preview", response_model=s.JobSheetOut)
def read_sheet_again(
    file_id: int, body: s.JobSheetChoice, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return job_sheets.preview(db, _sheet(db, file_id), body)


@router.post("/shipments/sheet/{file_id}/apply", response_model=s.JobSheetResult)
def take_sheet_over(
    file_id: int, body: s.JobSheetChoice, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    result = job_sheets.apply(db, _sheet(db, file_id), body, user)
    db.commit()
    return result


@router.get("/shipments/{shipment_id}", response_model=s.ShipmentOut)
def get_shipment(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return shipments.to_out(db, shipments.get(db, shipment_id))


@router.patch("/shipments/{shipment_id}", response_model=s.ShipmentOut)
def update_shipment(
    shipment_id: int, body: s.ShipmentPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    shipment = shipments.get(db, shipment_id)
    shipments.update(db, shipment, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return shipments.to_out(db, shipment)


@router.patch("/shipments/{shipment_id}/milestones/{milestone_id}", response_model=s.ShipmentOut)
def update_milestone(
    shipment_id: int,
    milestone_id: int,
    body: s.MilestonePatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Completing one moves the shipment status along."""
    shipment = shipments.get(db, shipment_id)
    milestone = next((m for m in shipment.milestones if m.id == milestone_id), None)
    if milestone is None:
        raise HTTPException(404, "This shipment has no such step")
    shipments.update_milestone(db, shipment, milestone, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return shipments.to_out(db, shipment)


@router.patch("/shipments/{shipment_id}/cutoffs/{code}", response_model=s.ShipmentOut)
def update_cutoff(
    shipment_id: int,
    code: s.CutoffCode,
    body: s.CutoffPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    shipment = shipments.get(db, shipment_id)
    cutoffs.change(db, shipment, code, body, Actor.user(user))
    db.commit()
    return shipments.to_out(db, shipment)


@router.patch("/shipments/{shipment_id}/documents/{slot_id}", response_model=s.ShipmentOut)
def update_document_slot(
    shipment_id: int,
    slot_id: int,
    body: s.DocumentSlotPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    shipment = shipments.get(db, shipment_id)
    slot = next((d for d in shipment.documents if d.id == slot_id), None)
    if slot is None:
        raise HTTPException(404, "That document is not on this shipment's list")
    shipments.update_slot(db, shipment, slot, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return shipments.to_out(db, shipment)


@router.post("/shipments/{shipment_id}/files", response_model=s.ShipmentOut)
def upload_shipment_file(
    shipment_id: int,
    file: UploadFile = File(),
    doc_type: Optional[s.DocType] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Without doc_type the document is recognised and filed on the checklist."""
    from app.ai import documents

    shipment = shipments.get(db, shipment_id)
    row = files.store_upload(db, file, source="user", shipment_id=shipment.id)
    documents.analyse(db, row)
    shipments.attach_file(db, shipment, row, doc_type=doc_type, actor=Actor.user(user))
    db.commit()
    return shipments.to_out(db, shipment)


@router.post("/shipments/{shipment_id}/request-documents", response_model=s.OutboxOut)
def request_documents(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft an email asking the customer for what is missing. Returned as pending."""
    from app.services import threads

    item = shipments.draft_to_customer(db, shipments.get(db, shipment_id), "document_request", user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/shipments/{shipment_id}/send-update", response_model=s.OutboxOut)
def send_status_update(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft a status update to the customer with the tracking link. Returned as pending."""
    from app.services import threads

    item = shipments.draft_to_customer(db, shipments.get(db, shipment_id), "status_update", user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/shipments/{shipment_id}/track", response_model=s.ShipmentOut)
def track_shipment(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Ask the shipping line now, instead of waiting for the next round."""
    track_limiter.check(str(tenancy.required(db)))
    carriers.check_now(db, shipments.get(db, shipment_id))
    return shipments.to_out(db, shipments.get(db, shipment_id))


@router.get("/shipments/{shipment_id}/replacements", response_model=list[s.PartnerSuggestion])
def suggest_replacements(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Vendors who could take over, best first."""
    return disruptions.replacements(db, shipments.get(db, shipment_id))


@router.post("/shipments/{shipment_id}/replacements", response_model=list[s.OutboxOut])
def ask_replacements(
    shipment_id: int, body: s.ReplacementIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Draft an email to each. Returned as pending."""
    from app.services import threads

    items = disruptions.ask_replacements(db, shipments.get(db, shipment_id), body.partner_ids, body.note, user)
    db.commit()
    return [threads.outbox_out(db, item) for item in items]


@router.post("/shipments/{shipment_id}/ask-vendor", response_model=s.OutboxOut)
def ask_vendor(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft an email to the vendor about the open problem, the late step or the missing paper. Returned as pending."""
    from app.services import threads

    item = disruptions.ask_vendor(db, shipments.get(db, shipment_id), user)
    db.commit()
    return threads.outbox_out(db, item)


@router.get("/shipments/{shipment_id}/events", response_model=list[s.EventOut])
def shipment_events(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    shipments.get(db, shipment_id)
    return history(db, "shipment", shipment_id)


@router.post("/shipments/{shipment_id}/notes", response_model=s.EventOut)
def add_shipment_note(
    shipment_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    shipments.get(db, shipment_id)
    event = record(db, "shipment", shipment_id, "note", body.text.replace("\x00", ""), Actor.user(user))
    db.commit()
    return event
