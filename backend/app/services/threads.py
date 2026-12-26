"""Conversations: lists, counts, changes, and the outbox as the API shows it."""

import re
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.db import to_naive_utc, utcnow
from app.domain import channels, outbox, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, history, record
from app.domain.models import (
    Customer,
    File,
    Label,
    Message,
    OutboxItem,
    Partner,
    Quote,
    Shipment,
    Thread,
    User,
)
from app.services import checks, files

ACTIVE = ("open", "waiting")
STATES = {"open": "open", "waiting": "waiting", "snoozed": "snoozed", "done": "done", "spam": "spam"}
# Drafts that make no sense any more once a person has answered.
ANSWER_KINDS = ("reply", "missing_info", "status_update")

ROW_LOAD = tuple(
    selectinload(getattr(Thread, name)) for name in ("assignee", "label", "customer", "partner", "quote", "shipment")
)
OUTBOX_LOAD = tuple(selectinload(getattr(OutboxItem, name)) for name in ("quote", "shipment", "partner"))


# --- Finding ----------------------------------------------------------------------------


def like(text: str) -> str:
    """A LIKE pattern that finds the text itself, even when it holds % or _."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", text.replace("\x00", "").strip()) + "%"


def _view(view: str, user_id: int) -> list[ColumnElement[bool]]:
    if view == "needs_reply":
        return [Thread.needs_reply.is_(True), Thread.state.in_(ACTIVE)]
    if view == "mine":
        return [Thread.assignee_id == user_id, Thread.state.in_(ACTIVE)]
    if view == "unassigned":
        return [Thread.assignee_id.is_(None), Thread.state == "open"]
    if view == "all":
        return [Thread.state != "spam"]
    return [Thread.state == STATES[view]]


def _matches(q: str) -> ColumnElement[bool]:
    pattern = like(q)

    def has(*columns) -> ColumnElement[bool]:
        return or_(*(c.ilike(pattern, escape="\\") for c in columns))

    return or_(
        has(Thread.subject, Thread.contact_name, Thread.contact_email),
        Thread.id.in_(select(Message.thread_id).where(has(Message.body_text, Message.subject, Message.from_email))),
        Thread.quote_id.in_(select(Quote.id).where(has(Quote.ref))),
        Thread.shipment_id.in_(
            select(Shipment.id).where(
                has(Shipment.ref, Shipment.container_no, Shipment.bl_no, Shipment.booking_no, Shipment.customer_ref)
            )
        ),
        Thread.customer_id.in_(select(Customer.id).where(has(Customer.name))),
        Thread.partner_id.in_(select(Partner.id).where(has(Partner.company))),
    )


def search(
    db: Session,
    *,
    user_id: int,
    view: str = "open",
    category: Optional[str] = None,
    label_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    partner_id: Optional[int] = None,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Thread], int]:
    where = _view(view, user_id)
    for column, value in (
        (Thread.category, category),
        (Thread.label_id, label_id),
        (Thread.customer_id, customer_id),
        (Thread.partner_id, partner_id),
    ):
        if value is not None:
            where.append(column == value)
    if q.strip():
        where.append(_matches(q))
    order = [Thread.last_message_at.desc(), Thread.id.desc()]
    if view == "needs_reply":
        order = [Thread.reply_due_at.asc().nulls_last(), *order]
    total = db.scalar(select(func.count()).select_from(Thread).where(*where)) or 0
    rows = db.scalars(select(Thread).where(*where).options(*ROW_LOAD).order_by(*order).limit(limit).offset(offset))
    return list(rows), total


def counts(db: Session, user_id: int) -> s.ThreadCounts:
    names = ("needs_reply", "open", "waiting", "snoozed", "unassigned", "mine")
    sums = [func.coalesce(func.sum(case((and_(*w), 1), else_=0)), 0) for w in (_view(name, user_id) for name in names)]
    row = db.execute(select(*sums)).one()
    by_category = db.execute(
        select(Thread.category, func.count()).where(Thread.state.in_(ACTIVE)).group_by(Thread.category)
    )
    return s.ThreadCounts(
        **dict(zip(names, map(int, row), strict=True)), by_category={c: n for c, n in by_category.all()}
    )


def get(db: Session, thread_id: int) -> Thread:
    row = db.scalar(select(Thread).where(Thread.id == thread_id).options(*ROW_LOAD))
    if row is None:
        raise HTTPException(404, "No such conversation")
    return row


# --- API shapes -------------------------------------------------------------------------


def to_row(thread: Thread) -> s.ThreadRow:
    return s.ThreadRow.model_validate(thread)


def _known(db: Session, addresses: set[str]) -> set[str]:
    """outbox.is_known_recipient for many addresses at once."""
    known: set[str] = set()
    if not addresses:
        return known
    for column in (Message.from_email, Partner.email, Customer.email):
        known.update(db.scalars(select(func.lower(column)).where(func.lower(column).in_(addresses)).distinct()))
    if any(channels.number_in(a) for a in addresses):
        for column in (Partner.phone, Customer.phone):
            phones = {channels.digits(p) for p in db.scalars(select(column).where(column.is_not(None)))} - {None}
            known |= {channels.whatsapp_address(p) for p in phones} & addresses
    if addresses - known:
        sent = db.scalars(
            select(OutboxItem.to_emails).where(OutboxItem.status == "sent").order_by(OutboxItem.id.desc()).limit(2000)
        )
        known.update(a.lower() for to in sent for a in to)
    return known


def outbox_rows(db: Session, items: Sequence[OutboxItem]) -> list[s.OutboxOut]:
    # Once it has left there is nothing to look at twice.
    waiting = [i for i in items if i.status in ("pending", "scheduled", "failed")]
    known = _known(db, {a.lower() for i in waiting for a in i.to_emails})
    file_ids = {f for i in items for f in i.file_ids or []}
    found = {f.id: f for f in db.scalars(select(File).where(File.id.in_(file_ids)))} if file_ids else {}
    plain = [n for n in s.OutboxOut.model_fields if n not in ("edited", "files", "first_time_recipient")]
    return [
        s.OutboxOut.model_validate(
            {
                **{name: getattr(item, name) for name in plain},
                "edited": item.original_body is not None,
                "files": [files.to_out(db, found[f]) for f in item.file_ids or [] if f in found],
                "first_time_recipient": item in waiting and any(a.lower() not in known for a in item.to_emails),
            }
        )
        for item in items
    ]


def outbox_out(db: Session, item: OutboxItem) -> s.OutboxOut:
    return outbox_rows(db, [item])[0]


def _message_out(db: Session, message: Message) -> s.MessageOut:
    out = s.MessageOut.model_validate(message)
    out.files = [files.to_out(db, f) for f in message.files]
    return out


def to_out(db: Session, thread: Thread) -> s.ThreadOut:
    from app.services import whatsapp

    messages = db.scalars(
        select(Message)
        .where(Message.thread_id == thread.id)
        .options(selectinload(Message.files))
        .order_by(Message.sent_at, Message.id)
    ).all()
    items = db.scalars(
        select(OutboxItem)
        .where(OutboxItem.thread_id == thread.id, OutboxItem.status.in_(("pending", "scheduled", "sending", "failed")))
        .options(*OUTBOX_LOAD)
        .order_by(OutboxItem.id)
    ).all()
    return s.ThreadOut(
        **to_row(thread).__dict__,
        ai_reason=thread.ai_reason,
        ai_confidence=thread.ai_confidence,
        whatsapp_until=whatsapp.free_until(db, thread.contact_email),
        messages=[_message_out(db, m) for m in messages],
        outbox=outbox_rows(db, items),
        events=[s.EventOut.model_validate(e) for e in history(db, "thread", thread.id)],
    )


# --- Whose turn it is -------------------------------------------------------------------


def reply_deadline(db: Session, since: datetime) -> datetime:
    return since + timedelta(hours=settings_store.company(db).reply_target_hours)


def mark_answered(thread: Thread) -> None:
    """An answer is on its way, so the ball is in their court."""
    thread.needs_reply = False
    thread.reply_due_at = None
    if thread.state in ("open", "snoozed", "done"):
        thread.state = "waiting"
        thread.snoozed_until = None


def mark_unanswered(db: Session, thread: Optional[Thread]) -> None:
    """The answer did not leave after all: give the conversation back to a person."""
    if thread is None or thread.state != "waiting":
        return
    thread.state = "open"
    inbound, outbound = thread.last_inbound_at, thread.last_outbound_at
    if inbound and (outbound is None or outbound < inbound):
        thread.needs_reply = True
        thread.reply_due_at = reply_deadline(db, inbound)


# --- Changes made by a person -----------------------------------------------------------

_LINKS = {
    "assignee_id": (User, "team member"),
    "label_id": (Label, "label"),
    "customer_id": (Customer, "customer"),
    "partner_id": (Partner, "vendor"),
    "quote_id": (Quote, "quote"),
    "shipment_id": (Shipment, "shipment"),
}
_STATE_TEXT = {
    "open": "Moved back to open",
    "waiting": "Marked as waiting for an answer",
    "done": "Marked as done",
    "spam": "Marked as spam",
}


def _link_text(field: str, row: Any) -> str:
    if field == "assignee_id":
        return f"Assigned to {row.name}" if row else "Unassigned"
    if field == "label_id":
        return f"Labelled {row.name}" if row else "Removed the label"
    what = _LINKS[field][1]
    name = row and (getattr(row, "ref", None) or getattr(row, "company", None) or getattr(row, "name", ""))
    return f"Linked to {what} {name}" if row else f"Removed the link to the {what}"


def check_patch(db: Session, changes: dict[str, Any]) -> dict[str, Any]:
    """Turns ids into rows once, so a bulk change does not look them up per conversation."""
    checked = dict(changes)
    for name in ("state", "category", "priority", "unread"):
        if checked.get(name, "") is None:
            raise HTTPException(400, f"{name.capitalize()} cannot be empty")
    for name, (model, what) in _LINKS.items():
        if name in checked:
            row = checks.linked(db, model, checked[name], what)
            if name == "assignee_id" and row and not row.active:
                raise HTTPException(400, f"{row.name} no longer has access")
            checked[name] = row
    if checked.get("snoozed_until") is not None:
        checked["snoozed_until"] = to_naive_utc(checked["snoozed_until"])
        if checked["snoozed_until"] <= utcnow():
            raise HTTPException(400, "Choose a time in the future to snooze until")
        if checked.get("state", "snoozed") != "snoozed":
            raise HTTPException(400, "A snoozed conversation cannot have another state")
        checked["state"] = "snoozed"
    elif checked.get("state") == "snoozed":
        raise HTTPException(400, "Choose when this conversation should come back")
    return checked


def apply_patch(db: Session, thread: Thread, checked: dict[str, Any], user: User) -> None:
    """checked comes from check_patch()."""
    actor = Actor.user(user)
    said: list[tuple[str, str]] = []

    state = checked.get("state")
    if "snoozed_until" in checked and checked["snoozed_until"] is None and not state and thread.state == "snoozed":
        state = "open"
    if state == "snoozed":
        until = checked["snoozed_until"]
        thread.state, thread.snoozed_until = "snoozed", until
        said.append(("state", f"Snoozed until {until.day} {until:%b, %H:%M} UTC"))
    elif state:
        was = thread.state
        thread.snoozed_until = None
        thread.state = state
        if state in ("done", "waiting", "spam"):
            thread.needs_reply, thread.reply_due_at = False, None
        if state in ("done", "spam"):
            outbox.cancel_agent_drafts(db, reason=f"The conversation was marked as {state}", thread_id=thread.id)
        if state == "spam":
            thread.category = "spam"
        elif was == "spam":
            if thread.category == "spam" and "category" not in checked:
                thread.category = "other"
            if state == "open":
                thread.state = "waiting"
                mark_unanswered(db, thread)
        if was != state:
            said.append(("state", _STATE_TEXT[state]))

    if "category" in checked and checked["category"] != thread.category:
        thread.category = checked["category"]
        said.append(("category", f"Changed the category to {thread.category.replace('_', ' ')}"))
    if "priority" in checked and checked["priority"] != thread.priority:
        thread.priority = checked["priority"]
        said.append(("priority", f"Set the priority to {thread.priority}"))
    if "unread" in checked:
        thread.unread = checked["unread"]
    for name in _LINKS:
        if name not in checked:
            continue
        row = checked[name]
        if getattr(thread, name) != (row.id if row else None):
            setattr(thread, name.removesuffix("_id"), row)
            setattr(thread, name, row.id if row else None)
            said.append((name.removesuffix("_id"), _link_text(name, row)))
            if name == "quote_id" and row and row.thread_id is None and thread.partner_id is None:
                row.thread_id = thread.id
    db.flush()
    for verb, text in said:
        record(db, "thread", thread.id, verb, text, actor)


# --- Writing ----------------------------------------------------------------------------


def one_line(text: str) -> str:
    """Subjects are headers: a line break in one could add headers of its own."""
    return " ".join(text.replace("\x00", "").split())


def reply_subject(subject: str) -> str:
    subject = one_line(subject) or "Your message"
    return subject if re.match(r"re\s*:", subject, re.IGNORECASE) else f"Re: {subject}"


def last_inbound(db: Session, thread: Thread) -> Optional[Message]:
    return db.scalar(
        select(Message)
        .where(Message.thread_id == thread.id, Message.direction == "in")
        .order_by(Message.sent_at.desc(), Message.id.desc())
        .limit(1)
    )


def reply_address(db: Session, thread: Thread) -> Optional[str]:
    """Whoever wrote last. The contact wins when the sender was only a web form on our own site."""
    own = settings_store.mailbox(db).email_address.lower()
    last = last_inbound(db, thread)
    if last and last.from_email != own and thread.contact_email:
        from app.mail.parser import is_robot

        if is_robot(last.from_email) and thread.contact_email != last.from_email:
            return thread.contact_email
    options = [last.from_email if last else None, thread.contact_email]
    return next(
        (a for a in options if a and a.lower() != own and (channels.number_in(a) or not a.endswith(".invalid"))),
        None,
    )


def check_files(db: Session, file_ids: Iterable[int]) -> list[int]:
    ids = list(dict.fromkeys(file_ids))
    if ids and db.scalar(select(func.count()).select_from(File).where(File.id.in_(ids))) != len(ids):
        raise HTTPException(400, "One of the attached files no longer exists. Attach it again.")
    return ids


def _just_queued(
    db: Session, *, user: User, to: list[str], subject: str, body: str, thread: Optional[Thread]
) -> Optional[OutboxItem]:
    """The same mail again within a minute is a double click, not a second mail."""
    recent = db.scalars(
        select(OutboxItem).where(
            OutboxItem.author == "user",
            OutboxItem.decided_by_id == user.id,
            OutboxItem.thread_id == (thread.id if thread else None),
            OutboxItem.status.in_(("scheduled", "sending", "sent")),
            OutboxItem.created_at > utcnow() - timedelta(seconds=60),
        )
    )
    return next((i for i in recent if (i.to_emails, i.subject, i.body) == (to, subject, body)), None)


def queue_reply(db: Session, thread: Thread, body: s.ReplyIn, user: User) -> OutboxItem:
    if body.to is not None and not body.to:
        raise HTTPException(400, "Add at least one recipient")
    default = None if body.to else reply_address(db, thread)
    to = body.to or ([default] if default else [])
    if not to:
        raise HTTPException(400, "Who should this go to? Add a recipient.")
    file_ids = check_files(db, body.file_ids)
    text, subject = body.body.replace("\x00", ""), reply_subject(thread.subject)
    if again := _just_queued(db, user=user, to=to, subject=subject, body=text, thread=thread):
        return again
    item = outbox.queue(
        db,
        author="user",
        kind="reply",
        title=f"Reply to {thread.contact_name or channels.shown(to[0])}",
        to=to,
        cc=body.cc,
        bcc=body.bcc,
        subject=subject,
        body=text,
        file_ids=file_ids,
        thread=thread,
        quote=thread.quote,
        shipment=thread.shipment,
        partner=thread.partner,
        user=user,
    )
    for kind in ANSWER_KINDS:
        outbox.cancel_agent_drafts(db, reason=f"{user.name} already replied", thread_id=thread.id, kind=kind)
    mark_answered(thread)
    db.flush()
    return item


def compose(db: Session, body: s.ComposeIn, user: User) -> OutboxItem:
    file_ids = check_files(db, body.file_ids)
    subject, text = one_line(body.subject), body.body.replace("\x00", "")
    if not subject:
        raise HTTPException(400, "Add a subject")
    if again := _just_queued(db, user=user, to=body.to, subject=subject, body=text, thread=None):
        return again
    return outbox.queue(
        db,
        author="user",
        kind="reply",
        title=f"Message to {channels.shown(body.to[0])}"
        if channels.number_in(body.to[0])
        else f"Email to {', '.join(body.to)}",
        to=body.to,
        cc=body.cc,
        bcc=body.bcc,
        subject=subject,
        body=text,
        file_ids=file_ids,
        user=user,
    )


def start_quote(db: Session, thread: Thread, user: User) -> Quote:
    """The quote this conversation already has, or a new one read from it."""
    from app.mail import intake
    from app.services import quotes

    if thread.quote_id and (existing := db.get(Quote, thread.quote_id)):
        return existing
    reading = intake.read_conversation(db, thread)
    contact = None if thread.partner_id else (reply_address(db, thread) or thread.contact_email)
    quote = quotes.create_quote(
        db,
        fields=reading.fields,
        meta=reading.meta,
        kind=reading.kind,
        items=reading.items,
        contact_name=None if thread.partner_id else thread.contact_name,
        contact_email=contact,
        customer=thread.customer,
        thread=thread,
        actor=Actor.user(user),
        owner=user,
    )
    record(db, "thread", thread.id, "quote", f"Started quote {quote.ref}", Actor.user(user))
    return quote
