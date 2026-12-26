from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.roles import MAIL_KIND_NEEDS
from app.core.security import current_user, refuse_without
from app.domain import channels, outbox
from app.domain import schemas as s
from app.domain.models import OutboxItem, User
from app.services import threads

router = APIRouter()

_NOW = {
    "pending": "is waiting for approval",
    "scheduled": "is already on its way",
    "sending": "is being sent right now",
    "sent": "has already been sent",
    "dismissed": "was dismissed",
    "failed": "could not be sent",
}


def _get(db: Session, item_id: int) -> OutboxItem:
    item = db.scalar(select(OutboxItem).where(OutboxItem.id == item_id).options(*threads.OUTBOX_LOAD))
    if item is None:
        raise HTTPException(404, "No such email")
    return item


def _too_late(item: OutboxItem) -> str:
    return f"This email {_NOW[item.status]}"


def _may(user: User, item: OutboxItem) -> None:
    """Mail about prices or invoices needs the right for those, whoever may answer mail."""
    if needed := MAIL_KIND_NEEDS.get(item.kind):
        refuse_without(user, needed)


def _approve(db: Session, item: OutboxItem, user: User) -> bool:
    _may(user, item)
    if not outbox.approve(db, item, user):
        return False
    if item.thread and item.kind in threads.ANSWER_KINDS:
        threads.mark_answered(item.thread)
    return True


def _dismiss(db: Session, item: OutboxItem, user: User) -> bool:
    _may(user, item)
    was_leaving = item.status == "scheduled"
    if not outbox.dismiss(db, item, user):
        return False
    if was_leaving and item.kind in threads.ANSWER_KINDS:
        threads.mark_unanswered(db, item.thread)
    return True


def _many(db: Session, ids: list[int], act, user: User) -> s.BulkResult:
    ids = list(dict.fromkeys(ids))
    found = {i.id: i for i in db.scalars(select(OutboxItem).where(OutboxItem.id.in_(ids)))}
    result = s.BulkResult(done=[], skipped={})
    for item_id in ids:
        item = found.get(item_id)
        if item is None:
            result.skipped[item_id] = "No such email"
            continue
        try:
            done = act(db, item, user)
        except HTTPException as exc:
            result.skipped[item_id] = str(exc.detail)
            continue
        if done:
            result.done.append(item_id)
        else:
            result.skipped[item_id] = _too_late(item)
    db.commit()
    return result


@router.get("/outbox", response_model=s.Page[s.OutboxOut])
def list_outbox(
    status: s.OutboxStatus = "pending",
    author: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    where = [OutboxItem.status == status]
    if author:
        where.append(OutboxItem.author == author)
    # What waits longest comes first; what is finished, newest first.
    order = [OutboxItem.id.asc()] if status in ("pending", "scheduled", "sending") else [OutboxItem.updated_at.desc()]
    rows = db.scalars(
        select(OutboxItem)
        .where(*where)
        .options(*threads.OUTBOX_LOAD)
        .order_by(*order, OutboxItem.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count()).select_from(OutboxItem).where(*where))
    return s.Page(items=threads.outbox_rows(db, rows), total=total)


@router.get("/outbox/{item_id}", response_model=s.OutboxOut)
def get_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return threads.outbox_out(db, _get(db, item_id))


@router.patch("/outbox/{item_id}", response_model=s.OutboxOut)
def edit_outbox_item(
    item_id: int, body: s.OutboxPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Only while pending or failed. Keeps the original wording to compare against."""
    item = _get(db, item_id)
    _may(user, item)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    values = {}
    if "to" in changes:
        values["to_emails"] = changes["to"]
    if "cc" in changes:
        values["cc_emails"] = changes["cc"]
    if "subject" in changes:
        values["subject"] = threads.one_line(changes["subject"])
        if not values["subject"]:
            raise HTTPException(400, "Add a subject")
    if "body" in changes:
        values["body"] = changes["body"].replace("\x00", "")
        original = item.original_body if item.original_body is not None else item.body
        # Typing the first wording back in means it was not edited after all.
        values["original_body"] = None if values["body"] == original else original
    now = {"to_emails": item.to_emails, "cc_emails": item.cc_emails or []} | values
    channels.check(now["to_emails"], now["cc_emails"], item.bcc_emails or [])
    if values:
        # In one step with the check, so an edit never lands on a mail that is just leaving.
        changed = db.execute(
            update(OutboxItem)
            .where(OutboxItem.id == item.id, OutboxItem.status.in_(("pending", "failed")))
            .values(**values)
            .execution_options(synchronize_session=False)
        ).rowcount
        db.refresh(item)
        if not changed:
            hint = ". Undo it first to change it" if item.status == "scheduled" else ""
            raise HTTPException(409, _too_late(item) + hint)
        db.commit()
    return threads.outbox_out(db, item)


@router.post("/outbox/{item_id}/approve", response_model=s.OutboxOut)
def approve_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """409 if it is no longer waiting."""
    item = _get(db, item_id)
    if not _approve(db, item, user):
        raise HTTPException(409, _too_late(item))
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/outbox/{item_id}/undo", response_model=s.OutboxOut)
def undo_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """409 once it has left."""
    item = _get(db, item_id)
    _may(user, item)
    if not outbox.undo(db, item, user):
        raise HTTPException(409, _too_late(item))
    if item.kind in threads.ANSWER_KINDS:
        threads.mark_unanswered(db, item.thread)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/outbox/{item_id}/dismiss", response_model=s.OutboxOut)
def dismiss_outbox_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = _get(db, item_id)
    if not _dismiss(db, item, user):
        raise HTTPException(409, _too_late(item))
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/outbox/approve", response_model=s.BulkResult)
def approve_many(body: s.BulkIdsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _many(db, body.ids, _approve, user)


@router.post("/outbox/dismiss", response_model=s.BulkResult)
def dismiss_many(body: s.BulkIdsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _many(db, body.ids, _dismiss, user)
