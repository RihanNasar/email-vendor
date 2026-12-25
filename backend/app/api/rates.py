from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Partner, RateSheet, User
from app.services import billing, files, rate_reader, rates

router = APIRouter()


@router.get("/rate-sheets", response_model=list[s.RateSheetRow])
def list_rate_sheets(
    partner_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    query = select(RateSheet).order_by(RateSheet.id.desc()).limit(500)
    if partner_id:
        query = query.where(RateSheet.partner_id == partner_id)
    return [rates.to_row(x) for x in db.scalars(query)]


@router.post("/partners/{partner_id}/rate-sheets", response_model=s.RateSheetOut)
def upload_rate_sheet(
    partner_id: int, file: UploadFile = File(), db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Read, but not in use until someone has looked at it."""
    billing.need(db, "contract_rates")
    partner = db.get(Partner, partner_id)
    if partner is None:
        raise HTTPException(404, "No such partner")
    row = files.store_upload(db, file, source="user", partner_id=partner.id)
    try:
        sheet = rates.add(db, partner, row, source="user", actor=Actor.user(user))
    except rate_reader.Unreadable as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from None
    db.commit()
    return rates.to_out(db, rates.get(db, sheet.id))


@router.get("/rate-sheets/{sheet_id}", response_model=s.RateSheetOut)
def get_rate_sheet(sheet_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return rates.to_out(db, rates.get(db, sheet_id))


@router.patch("/rate-sheets/{sheet_id}", response_model=s.RateSheetOut)
def update_rate_sheet(
    sheet_id: int, body: s.RateSheetPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Taking a sheet into use also checks this vendor's open invoices against it."""
    if body.status == "active":
        billing.need(db, "contract_rates")
    sheet = rates.get(db, sheet_id)
    rates.update(db, sheet, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return rates.to_out(db, rates.get(db, sheet_id))
