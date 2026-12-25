from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


@router.get("/partners", response_model=s.Page[s.PartnerRow])
def list_partners(
    q: str = "",
    kind: Optional[s.PartnerKind] = None,
    active: Optional[bool] = True,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    raise NotImplementedError


@router.post("/partners", response_model=s.PartnerOut)
def create_partner(body: s.PartnerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/partners/import", response_model=s.ImportResult)
def import_partners(file: UploadFile = File(), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """CSV with a header row. Matches on email."""
    raise NotImplementedError


@router.get("/partners/{partner_id}", response_model=s.PartnerOut)
def get_partner(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/partners/{partner_id}", response_model=s.PartnerOut)
def update_partner(
    partner_id: int, body: s.PartnerPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.delete("/partners/{partner_id}", response_model=s.Ok)
def delete_partner(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Deactivates a partner that has history, deletes one that has none."""
    raise NotImplementedError


@router.post("/partners/{partner_id}/reset-link", response_model=s.PartnerOut)
def reset_partner_link(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """New hub link; the old one stops working."""
    raise NotImplementedError


@router.get("/partners/{partner_id}/offers", response_model=list[s.OfferOut])
def partner_offers(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.get("/partners/{partner_id}/events", response_model=list[s.EventOut])
def partner_events(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError
