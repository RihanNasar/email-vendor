from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import current_user
from app.domain import events
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Partner, User, new_token
from app.services import partners, quotes

router = APIRouter()


def _get(db: Session, partner_id: int) -> Partner:
    partner = db.get(Partner, partner_id)
    if partner is None:
        raise HTTPException(404, "No such partner")
    return partner


def _saved(db: Session, partner: Partner) -> s.PartnerOut:
    db.commit()
    return partners.to_out(db, partner)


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
    where = []
    if kind:
        where.append(Partner.kind == kind)
    if active is not None:
        where.append(Partner.active.is_(active))
    if q := q.replace("\x00", "").strip():
        columns = (Partner.company, Partner.contact_name, Partner.email, Partner.phone, Partner.address)
        where.append(or_(*(c.icontains(q, autoescape=True) for c in columns)))
    order = (Partner.preferred.desc(), func.lower(Partner.company), Partner.id)
    rows = db.scalars(select(Partner).where(*where).order_by(*order).limit(limit).offset(offset)).all()
    total = db.scalar(select(func.count(Partner.id)).where(*where)) or 0
    return s.Page[s.PartnerRow](items=partners.to_rows(db, rows), total=total)


@router.post("/partners", response_model=s.PartnerOut)
def create_partner(body: s.PartnerIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _saved(db, partners.create(db, body.model_dump(), Actor.user(user)))


@router.post("/partners/import", response_model=s.ImportResult)
def import_partners(file: UploadFile = File(), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """CSV with a header row. Matches on email."""
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Files can be up to {settings.max_upload_mb} MB")
    result = partners.import_csv(db, data, Actor.user(user))
    db.commit()
    return result


@router.get("/partners/{partner_id}", response_model=s.PartnerOut)
def get_partner(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return partners.to_out(db, _get(db, partner_id))


@router.patch("/partners/{partner_id}", response_model=s.PartnerOut)
def update_partner(
    partner_id: int, body: s.PartnerPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    values = body.model_dump(exclude_unset=True)
    return _saved(db, partners.update(db, _get(db, partner_id), values, Actor.user(user)))


@router.delete("/partners/{partner_id}", response_model=s.Ok)
def delete_partner(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Deactivates a partner that has history, deletes one that has none."""
    partners.delete(db, _get(db, partner_id), Actor.user(user))
    db.commit()
    return s.Ok()


@router.post("/partners/{partner_id}/reset-link", response_model=s.PartnerOut)
def reset_partner_link(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """New hub link; the old one stops working."""
    partner = _get(db, partner_id)
    partner.portal_token = new_token()
    events.record(
        db, "partner", partner.id, "link_reset", "Made a new link; the old one stopped working", Actor.user(user)
    )
    return _saved(db, partner)


@router.get("/partners/{partner_id}/offers", response_model=list[s.OfferOut])
def partner_offers(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return quotes.partner_offers(db, _get(db, partner_id))


@router.get("/partners/{partner_id}/events", response_model=list[s.EventOut])
def partner_events(partner_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return events.history(db, "partner", _get(db, partner_id).id)
