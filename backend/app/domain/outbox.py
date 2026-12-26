"""The only way an email leaves the system.

Nothing else may call the mail transport. queue() decides whether a message waits for a
person or gets an undo window; app/mail/sender.py delivers what is due.
"""

from collections.abc import Iterable
from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.automation import config as agent_config
from app.automation.registry import AGENTS, ALWAYS_ASK_KINDS
from app.core import tenancy
from app.core.db import utcnow
from app.domain import channels, plans, settings_store
from app.domain.events import Actor, record
from app.domain.models import (
    Customer,
    CustomerInvoice,
    Invoice,
    Message,
    OutboxItem,
    Partner,
    Quote,
    RateRequest,
    Shipment,
    Thread,
    User,
    Workspace,
)


def is_known_recipient(db: Session, address: str) -> bool:
    """Have they written to us, or have we mailed them, or did someone add them by hand?"""
    address = address.lower()
    if number := channels.number_in(address):
        for model in (Partner, Customer):
            if any(
                channels.digits(p) == number for p in db.scalars(select(model.phone).where(model.phone.is_not(None)))
            ):
                return True
    for model, column in ((Message, Message.from_email), (Partner, Partner.email), (Customer, Customer.email)):
        if db.scalar(select(model.id).where(func.lower(column) == address).limit(1)):
            return True
    sent = db.scalars(
        select(OutboxItem.to_emails).where(OutboxItem.status == "sent").order_by(OutboxItem.id.desc()).limit(2000)
    )
    return any(address in (a.lower() for a in to) for to in sent)


def _initial_status(db: Session, author: str, kind: str, to: list[str], thread: Optional[Thread]) -> str:
    if author == "user":
        return "scheduled"
    if (
        agent_config.mode(db, author) == "auto"
        and kind not in ALWAYS_ASK_KINDS
        and plans.has(db.get(Workspace, tenancy.required(db)), "auto_send")
        and not (thread and thread.warnings)  # suspected fraud: a person looks first
        and all(is_known_recipient(db, a) for a in to)
    ):
        return "scheduled"
    return "pending"


def queue(
    db: Session,
    *,
    author: str,
    kind: str,
    title: str,
    to: Iterable[str],
    subject: str,
    body: str,
    reason: Optional[str] = None,
    cc: Iterable[str] = (),
    bcc: Iterable[str] = (),
    file_ids: Iterable[int] = (),
    thread: Optional[Thread] = None,
    quote: Optional[Quote] = None,
    shipment: Optional[Shipment] = None,
    partner: Optional[Partner] = None,
    invoice: Optional[Invoice] = None,
    customer_invoice: Optional[CustomerInvoice] = None,
    rate_request: Optional[RateRequest] = None,
    user: Optional[User] = None,
    dedupe_key: Optional[str] = None,
) -> Optional[OutboxItem]:
    """author is "user" (then pass user=) or an agent key.

    Returns None when an agent is off, or this dedupe_key was used before, even if that
    message was dismissed: a person saying no once is enough.
    """
    if author != "user":
        if author not in AGENTS:
            raise ValueError(f"Unknown agent: {author}")
        if agent_config.mode(db, author) == "off":
            return None
    to = [a.strip() for a in to if a and a.strip()]
    if not to:
        raise ValueError("An email needs at least one recipient")
    cc, bcc = list(cc), list(bcc)
    channels.check(to, cc, bcc)
    if dedupe_key and db.scalar(select(OutboxItem.id).where(OutboxItem.dedupe_key == dedupe_key)):
        return None

    status = _initial_status(db, author, kind, to, thread)
    undo = timedelta(seconds=settings_store.company(db).undo_seconds)
    item = OutboxItem(
        author=author,
        kind=kind,
        title=title[:255],
        reason=reason,
        to_emails=to,
        cc_emails=[a for a in cc if a],
        bcc_emails=[a for a in bcc if a],
        subject=subject,
        body=body,
        file_ids=list(file_ids),
        dedupe_key=dedupe_key,
        status=status,
        send_at=utcnow() + undo if status == "scheduled" else None,
        thread_id=thread.id if thread else None,
        quote_id=quote.id if quote else None,
        shipment_id=shipment.id if shipment else None,
        partner_id=partner.id if partner else None,
        invoice_id=invoice.id if invoice else None,
        customer_invoice_id=customer_invoice.id if customer_invoice else None,
        rate_request_id=rate_request.id if rate_request else None,
        decided_by_id=user.id if user else None,
    )
    try:
        with db.begin_nested():
            db.add(item)
    except IntegrityError:  # same dedupe_key, queued by another process just now
        return None
    actor = Actor.user(user) if user else Actor.agent(author)
    if author != "user":
        verb, text = ("drafted", f"Drafted: {title}") if status == "pending" else ("queued", f"Sending: {title}")
        _record_everywhere(db, item, verb, text, actor)
    return item


def _record_everywhere(db: Session, item: OutboxItem, verb: str, text: str, actor: Actor) -> None:
    targets = [("thread", item.thread_id), ("quote", item.quote_id), ("shipment", item.shipment_id)]
    targets = [(t, i) for t, i in targets if i] or [("workspace", 0)]
    for entity_type, entity_id in targets:
        record(db, entity_type, entity_id, verb, text, actor, outbox_id=item.id)


def _transition(db: Session, item: OutboxItem, allowed: tuple[str, ...], **values) -> bool:
    """Compare-and-set, so a click and the worker can never both win."""
    changed = db.execute(
        update(OutboxItem)
        .where(OutboxItem.id == item.id, OutboxItem.status.in_(allowed))
        .values(**values)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.refresh(item)
    return changed == 1


def approve(db: Session, item: OutboxItem, user: User) -> bool:
    """Also the way to retry something that failed."""
    undo = timedelta(seconds=settings_store.company(db).undo_seconds)
    ok = _transition(
        db, item, ("pending", "failed"), status="scheduled", send_at=utcnow() + undo, error=None, decided_by_id=user.id
    )
    if ok:
        _record_everywhere(db, item, "approved", f"Approved: {item.title}", Actor.user(user))
    return ok


def undo(db: Session, item: OutboxItem, user: User) -> bool:
    """Back to a draft. Only works while the message is still here."""
    ok = _transition(db, item, ("scheduled",), status="pending", send_at=None)
    if ok:
        _record_everywhere(db, item, "undone", f"Stopped before sending: {item.title}", Actor.user(user))
    return ok


def dismiss(db: Session, item: OutboxItem, user: User) -> bool:
    ok = _transition(
        db, item, ("pending", "scheduled", "failed"), status="dismissed", send_at=None, decided_by_id=user.id
    )
    if ok:
        _record_everywhere(db, item, "dismissed", f"Dismissed: {item.title}", Actor.user(user))
    return ok


def cancel_agent_drafts(db: Session, *, reason: str, **links: int) -> int:
    """Withdraw agent mail that events have overtaken, e.g. a reminder to a vendor who just replied.

    links are column filters: cancel_agent_drafts(db, reason="...", rate_request_id=5, kind="rate_reminder")
    """
    query = update(OutboxItem).where(OutboxItem.status.in_(("pending", "scheduled")), OutboxItem.author != "user")
    for column, value in links.items():
        query = query.where(getattr(OutboxItem, column) == value)
    return db.execute(
        query.values(status="dismissed", send_at=None, error=reason).execution_options(synchronize_session="fetch")
    ).rowcount
