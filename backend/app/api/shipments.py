from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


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
    """Sorted by next step date. attention: exception open, step overdue, free time running out, or documents missing near arrival."""
    raise NotImplementedError


@router.post("/shipments", response_model=s.ShipmentOut)
def create_shipment(body: s.ShipmentIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.get("/shipments/{shipment_id}", response_model=s.ShipmentOut)
def get_shipment(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/shipments/{shipment_id}", response_model=s.ShipmentOut)
def update_shipment(
    shipment_id: int, body: s.ShipmentPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.patch("/shipments/{shipment_id}/milestones/{milestone_id}", response_model=s.ShipmentOut)
def update_milestone(
    shipment_id: int,
    milestone_id: int,
    body: s.MilestonePatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Completing one moves the shipment status along."""
    raise NotImplementedError


@router.patch("/shipments/{shipment_id}/documents/{slot_id}", response_model=s.ShipmentOut)
def update_document_slot(
    shipment_id: int,
    slot_id: int,
    body: s.DocumentSlotPatch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    raise NotImplementedError


@router.post("/shipments/{shipment_id}/files", response_model=s.ShipmentOut)
def upload_shipment_file(
    shipment_id: int,
    file: UploadFile = File(),
    doc_type: Optional[s.DocType] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Without doc_type the document is recognised and filed on the checklist."""
    raise NotImplementedError


@router.post("/shipments/{shipment_id}/request-documents", response_model=s.OutboxOut)
def request_documents(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft an email asking the customer for what is missing. Returned as pending."""
    raise NotImplementedError


@router.post("/shipments/{shipment_id}/send-update", response_model=s.OutboxOut)
def send_status_update(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Draft a status update to the customer with the tracking link. Returned as pending."""
    raise NotImplementedError


@router.get("/shipments/{shipment_id}/events", response_model=list[s.EventOut])
def shipment_events(shipment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/shipments/{shipment_id}/notes", response_model=s.EventOut)
def add_shipment_note(
    shipment_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError
