from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.security import current_user
from app.domain import schemas as s
from app.domain import settings_store
from app.domain.events import Actor, record
from app.domain.models import Thread, User
from app.services import threads

router = APIRouter()


@router.get("/threads", response_model=s.Page[s.ThreadRow])
def list_threads(
    view: Literal["needs_reply", "open", "waiting", "snoozed", "done", "spam", "all", "mine", "unassigned"] = "open",
    category: Optional[s.Category] = None,
    label_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    partner_id: Optional[int] = None,
    q: str = "",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Newest first, except needs_reply: earliest deadline first. q searches subject, contact, message text and linked references."""
    rows, total = threads.search(
        db,
        user_id=user.id,
        view=view,
        category=category,
        label_id=label_id,
        customer_id=customer_id,
        partner_id=partner_id,
        q=q,
        limit=limit,
        offset=offset,
    )
    return s.Page(items=[threads.to_row(t) for t in rows], total=total)


@router.get("/threads/counts", response_model=s.ThreadCounts)
def thread_counts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return threads.counts(db, user.id)


@router.post("/threads/bulk", response_model=s.BulkResult)
def bulk_update_threads(body: s.BulkThreadsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    checked = threads.check_patch(db, body.patch.model_dump(exclude_unset=True))
    found = {t.id: t for t in db.scalars(select(Thread).where(Thread.id.in_(body.ids)))}
    for thread in found.values():
        threads.apply_patch(db, thread, checked, user)
    db.commit()
    ids = list(dict.fromkeys(body.ids))
    return s.BulkResult(
        done=[i for i in ids if i in found], skipped={i: "No such conversation" for i in ids if i not in found}
    )


@router.get("/threads/{thread_id}", response_model=s.ThreadOut)
def get_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Does not mark it read; the client PATCHes unread=false when a person opens it."""
    return threads.to_out(db, threads.get(db, thread_id))


@router.patch("/threads/{thread_id}", response_model=s.ThreadOut)
def update_thread(
    thread_id: int, body: s.ThreadPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    thread = threads.get(db, thread_id)
    threads.apply_patch(db, thread, threads.check_patch(db, body.model_dump(exclude_unset=True)), user)
    db.commit()
    return threads.to_out(db, thread)


@router.post("/threads/{thread_id}/reply", response_model=s.OutboxOut)
def reply(thread_id: int, body: s.ReplyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Queues the reply with the undo window and moves the thread to waiting."""
    item = threads.queue_reply(db, threads.get(db, thread_id), body, user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/threads/{thread_id}/draft", response_model=s.DraftOut)
def draft_reply(thread_id: int, body: s.DraftIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Suggests wording. Nothing is saved or sent."""
    from app.ai import draft

    result = draft.draft_reply(db, threads.get(db, thread_id), body.instruction)
    db.commit()  # keeps the AI usage log
    return result


@router.post("/threads/{thread_id}/notes", response_model=s.EventOut)
def add_thread_note(thread_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Internal. Never leaves the workspace."""
    thread = threads.get(db, thread_id)
    event = record(db, "thread", thread.id, "note", body.text.replace("\x00", ""), Actor.user(user))
    db.commit()
    return event


@router.post("/threads/{thread_id}/reprocess", response_model=s.ThreadOut)
def reprocess_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Run triage again, e.g. after adding an AI key."""
    from app.mail import intake

    thread = threads.get(db, thread_id)
    intake.reprocess(db, thread)
    db.commit()
    return threads.to_out(db, threads.get(db, thread_id))


@router.post("/threads/{thread_id}/quote", response_model=s.QuoteOut)
def create_quote_from_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Start a quote from this conversation, or return the one it already has."""
    from app.services import quotes

    quote = threads.start_quote(db, threads.get(db, thread_id), user)
    db.commit()
    return quotes.to_out(db, quotes.get(db, quote.id))


@router.post("/mail/compose", response_model=s.OutboxOut)
def compose(body: s.ComposeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = threads.compose(db, body, user)
    db.commit()
    return threads.outbox_out(db, item)


@router.post("/mail/sync", response_model=s.Ok)
def sync_now(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Ask the worker to check the mailbox now."""
    if settings.mail_transport != "console" and not settings_store.mailbox(db).connected:
        raise HTTPException(400, "Connect a mailbox in Settings first")
    settings_store.put(db, "sync_requested", utcnow().isoformat())
    db.commit()
    return s.Ok()
