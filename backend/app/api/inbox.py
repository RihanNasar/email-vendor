from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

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
    raise NotImplementedError


@router.get("/threads/counts", response_model=s.ThreadCounts)
def thread_counts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/threads/bulk", response_model=s.BulkResult)
def bulk_update_threads(body: s.BulkThreadsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.get("/threads/{thread_id}", response_model=s.ThreadOut)
def get_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Does not mark it read; the client PATCHes unread=false when a person opens it."""
    raise NotImplementedError


@router.patch("/threads/{thread_id}", response_model=s.ThreadOut)
def update_thread(
    thread_id: int, body: s.ThreadPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError


@router.post("/threads/{thread_id}/reply", response_model=s.OutboxOut)
def reply(thread_id: int, body: s.ReplyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Queues the reply with the undo window and moves the thread to waiting."""
    raise NotImplementedError


@router.post("/threads/{thread_id}/draft", response_model=s.DraftOut)
def draft_reply(thread_id: int, body: s.DraftIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Suggests wording. Nothing is saved or sent."""
    raise NotImplementedError


@router.post("/threads/{thread_id}/notes", response_model=s.EventOut)
def add_thread_note(thread_id: int, body: s.NoteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Internal. Never leaves the workspace."""
    raise NotImplementedError


@router.post("/threads/{thread_id}/reprocess", response_model=s.ThreadOut)
def reprocess_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Run triage again, e.g. after adding an AI key."""
    raise NotImplementedError


@router.post("/threads/{thread_id}/quote", response_model=s.QuoteOut)
def create_quote_from_thread(thread_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Start a quote from this conversation, or return the one it already has."""
    raise NotImplementedError


@router.post("/mail/compose", response_model=s.OutboxOut)
def compose(body: s.ComposeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.post("/mail/sync", response_model=s.Ok)
def sync_now(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Ask the worker to check the mailbox now."""
    raise NotImplementedError
