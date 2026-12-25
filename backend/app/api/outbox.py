from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


@router.get("/outbox", response_model=s.Page[s.OutboxOut])
def list_outbox(
    status: s.OutboxStatus = "pending",
    author: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    raise NotImplementedError


@router.get("/outbox/{item_id}", response_model=s.OutboxOut)
def get_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/outbox/{item_id}", response_model=s.OutboxOut)
def edit_outbox_item(
    item_id: int, body: s.OutboxPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Only while pending or failed. Keeps the original wording to compare against."""
    raise NotImplementedError


@router.post("/outbox/{item_id}/approve", response_model=s.OutboxOut)
def approve_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """409 if it is no longer waiting."""
    raise NotImplementedError


@router.post("/outbox/{item_id}/undo", response_model=s.OutboxOut)
def undo_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """409 once it has left."""
    raise NotImplementedError


@router.post("/outbox/{item_id}/dismiss", response_model=s.OutboxOut)
def dismiss_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/outbox/approve", response_model=s.BulkResult)
def approve_many(body: s.BulkIdsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/outbox/dismiss", response_model=s.BulkResult)
def dismiss_many(body: s.BulkIdsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError
