"""Delivers what the outbox says is due. The rule: rather once too few than twice.

An email is claimed before it is sent. If the program dies in between, nobody can know whether it left, so it is
shown to a person instead of being tried again.
"""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.automation import config as agent_config
from app.automation.registry import AGENTS
from app.core.config import settings
from app.core.db import utcnow
from app.domain import channels, settings_store
from app.domain.events import SYSTEM, Actor, record
from app.domain.models import (
    CustomerInvoice,
    File,
    Invoice,
    Message,
    OutboxItem,
    Quote,
    RateRequest,
    Shipment,
    Thread,
    User,
)
from app.mail import transport
from app.services import cutoffs, disruptions, files, quotes, receivables, shipments, threads, whatsapp

log = logging.getLogger(__name__)

STUCK_AFTER = timedelta(minutes=5)
MAX_UNATTENDED_PER_DAY = 3  # to one address, so two robots can never keep each other busy
CHECK_FIRST = "It may have been sent, so check the Sent folder before you try again."
MAY_HAVE_LEFT = f"The program stopped while sending this. {CHECK_FIRST}"


# --- Is it still right to send this? ---------------------------------------------------------


def overtaken(db: Session, item: OutboxItem) -> Optional[str]:
    """Why an agent's mail makes no sense any more, or None."""
    if item.author == "user":
        return None
    quote = db.get(Quote, item.quote_id) if item.quote_id else None
    shipment = db.get(Shipment, item.shipment_id) if item.shipment_id else None
    if item.kind == "rate_reminder":
        request = db.get(RateRequest, item.rate_request_id) if item.rate_request_id else None
        if request is None or request.status not in ("sent", "viewed"):
            return "They have already answered"
        if quote is None or quote.stage not in ("new", "sourcing"):
            return "We are no longer collecting rates for this quote"
    elif item.kind == "quote_followup" and (quote is None or quote.stage != "quoted"):
        return "The quote is no longer waiting for an answer"
    elif item.kind == "rate_request":
        request = db.get(RateRequest, item.rate_request_id) if item.rate_request_id else None
        if quote is None or quote.stage not in ("new", "sourcing"):
            return "We are no longer collecting rates for this quote"
        if request and request.respond_by and request.respond_by <= utcnow():
            return "The deadline in this email has passed"
    elif item.kind == "quote":
        if quote is None or quote.stage not in quotes.OPEN_STAGES or quote.sell_total is None:
            return "The quote has moved on"
        if quote.valid_until and quote.valid_until < utcnow().date():
            return "The price in this email has expired"
        if quotes.offer_changed_since_pricing(db, quote):
            return "The vendor's offer changed after this was written"
    elif item.kind == "missing_info" and quote:
        if quote.stage not in ("new", "sourcing"):
            return "The quote has moved on"
        if not quotes.missing_fields(quote):
            return "Nothing is missing any more"
    elif item.kind == "document_request":
        if shipment is None or shipment.status in shipments.CLOSED or not shipments.documents_from_customer(shipment):
            return "All documents have arrived"
    elif item.kind == "cutoff_reminder":
        if shipment is None or not any(c in ("si", "vgm") for c, _, _ in cutoffs.pending(shipment)):
            return "Everything for the cut-off is in"
    elif item.kind == "vendor_request":
        if shipment is None or shipment.partner_id != item.partner_id:
            return "This vendor no longer has the job"
        if not any(disruptions.wanted_from_vendor(shipment, after_days=0)):
            return "They have sent what was missing"
    elif item.kind == "status_update" and item.author == "customer_updates":
        if shipment is None or shipment.status == "cancelled":
            return "The shipment was cancelled"
    elif item.kind == "payment_reminder":
        bill = db.get(CustomerInvoice, item.customer_invoice_id) if item.customer_invoice_id else None
        if bill is None or bill.status != "open":
            return "They have paid"
    elif item.kind == "invoice_dispute":
        invoice = db.get(Invoice, item.invoice_id) if item.invoice_id else None
        if invoice is None or not invoice.findings or invoice.status in ("approved", "paid"):
            return "The invoice has been settled"
    return None


def _needs_a_person(db: Session, item: OutboxItem) -> Optional[str]:
    """For mail that nobody has looked at."""
    if item.thread and item.thread.warnings:
        return "This conversation has a warning, so please check this email first"
    since = utcnow() - timedelta(days=1)
    recent = db.scalars(
        select(OutboxItem.to_emails).where(
            OutboxItem.status == "sent",
            OutboxItem.sent_at >= since,
            OutboxItem.author != "user",
            OutboxItem.decided_by_id.is_(None),
        )
    ).all()
    for address in {a.lower() for a in item.to_emails}:
        if sum(address in (a.lower() for a in to) for to in recent) >= MAX_UNATTENDED_PER_DAY:
            return f"{address} already got {MAX_UNATTENDED_PER_DAY} automatic emails today"
    return None


# --- Moving items along -----------------------------------------------------------------------


def _claim(db: Session) -> Optional[OutboxItem]:
    while True:
        due = select(OutboxItem.id).where(OutboxItem.status == "scheduled", OutboxItem.send_at <= utcnow())
        item_id = db.scalar(due.order_by(OutboxItem.send_at, OutboxItem.id).limit(1))
        if item_id is None:
            db.rollback()
            return None
        won = db.execute(
            update(OutboxItem)
            .where(OutboxItem.id == item_id, OutboxItem.status == "scheduled")
            .values(status="sending")
            .execution_options(synchronize_session=False)
        ).rowcount
        db.commit()
        if won:
            item = db.get(OutboxItem, item_id)
            db.refresh(item)
            return item


def _put_aside(db: Session, item: OutboxItem, status: str, reason: str) -> None:
    item.status, item.error, item.send_at = status, reason, None
    if status == "dismissed":
        for kind, entity_id in (("quote", item.quote_id), ("shipment", item.shipment_id)):
            if entity_id:
                record(db, kind, entity_id, "dismissed", f"Not sent: {item.title}. {reason}", _actor(db, item))
    db.commit()


def _fail(db: Session, item: OutboxItem, error: str) -> None:
    item.status, item.error = "failed", error
    if item.thread_id:
        thread = db.get(Thread, item.thread_id)
        threads.mark_unanswered(db, thread)
        thread.unread = True
        record(db, "thread", thread.id, "send_failed", f"Not sent: {item.title}. {error}", SYSTEM, outbox_id=item.id)
    db.commit()


def _fail_stuck(db: Session) -> None:
    stuck = select(OutboxItem).where(OutboxItem.status == "sending", OutboxItem.updated_at < utcnow() - STUCK_AFTER)
    for item in db.scalars(stuck).all():
        _fail(db, item, MAY_HAVE_LEFT)


# --- Bookkeeping after a mail has left ------------------------------------------------------------


def _actor(db: Session, item: OutboxItem) -> Actor:
    user = db.get(User, item.decided_by_id) if item.decided_by_id else None
    return Actor.user(user) if user else SYSTEM if item.author == "user" else Actor.agent(item.author)


def _conversation(db: Session, item: OutboxItem) -> Thread:
    if item.thread_id and (thread := db.get(Thread, item.thread_id)):
        return thread
    if item.partner_id and item.quote_id:
        # One conversation per vendor per quote, apart from the customer's.
        found = db.scalar(
            select(Thread)
            .where(Thread.quote_id == item.quote_id, Thread.partner_id == item.partner_id)
            .order_by(Thread.id.desc())
            .limit(1)
        )
        if found:
            return found
    quote, shipment, partner = item.quote, item.shipment, item.partner
    names = [partner and partner.contact_name] if partner else [x.contact_name for x in (quote, shipment) if x]
    category = {
        "rate_request": "rate_reply",
        "rate_reminder": "rate_reply",
        "outcome_notice": "rate_reply",
        "quote": "quote_request",
        "quote_followup": "quote_request",
        "missing_info": "quote_request",
        "status_update": "status_check",
        "document_request": "document",
        "invoice_dispute": "invoice",
        "customer_invoice": "invoice",
        "payment_reminder": "invoice",
    }.get(item.kind, "other")
    thread = Thread(
        subject=item.subject,
        state="waiting",
        category=category,
        unread=False,
        needs_reply=False,
        warnings=[],
        message_count=0,
        contact_email=item.to_emails[0].lower()[:255],
        contact_name=(next((n for n in names if n), None) or (partner.company if partner else None) or "")[:255]
        or None,
        partner_id=item.partner_id,
        quote_id=item.quote_id,
        shipment_id=item.shipment_id,
        customer_id=None if partner else next((x.customer_id for x in (quote, shipment) if x and x.customer_id), None),
        last_message_at=utcnow(),
    )
    db.add(thread)
    db.flush()
    if not partner:
        for owner in (quote, shipment):
            if owner is not None and owner.thread_id is None:
                owner.thread_id = thread.id
    return thread


def _keep_books(db: Session, item: OutboxItem, box, result: transport.SendResult, in_reply_to: Optional[str]) -> None:
    from app.mail.sync import update_thread

    now = utcnow()
    thread = _conversation(db, item)
    company = settings_store.company(db)
    # They wrote again after this was approved, so it does not answer their last mail.
    approved_at = max(item.created_at, (item.send_at or now) - timedelta(seconds=company.undo_seconds))
    wrote_again = db.scalar(
        select(Message.id)
        .where(Message.thread_id == thread.id, Message.direction == "in", Message.created_at > approved_at)
        .limit(1)
    )
    turn = (thread.state, thread.needs_reply, thread.reply_due_at)

    message = db.scalar(select(Message).where(Message.message_ref == result.message_ref))
    if message is None:  # else the copy in the Sent folder was quicker
        message = Message(
            thread_id=thread.id,
            direction="out",
            message_ref=result.message_ref,
            in_reply_to=in_reply_to,
            from_name=(company.company_name or None) and company.company_name[:255],
            from_email=box.email_address.lower(),
            to_emails=item.to_emails,
            cc_emails=item.cc_emails,
            subject=item.subject,
            body_text=item.body,
            body_html=None,
            sent_at=now,
            source="user" if item.author == "user" else "agent",
        )
        db.add(message)
        db.flush()
        thread.root_ref = thread.root_ref or result.message_ref
        update_thread(db, thread, message)
    if item.file_ids:
        thread.has_files = True
        for file in db.scalars(select(File).where(File.id.in_(item.file_ids), File.message_id.is_(None))):
            file.message_id = message.id
    if wrote_again:
        thread.state, thread.needs_reply, thread.reply_due_at = turn
    elif item.kind == "outcome_notice" and thread.state == "waiting":
        thread.state = "done"

    item.status, item.sent_at, item.thread_id, item.error = "sent", now, thread.id, None
    if result.refused:
        item.error = f"The mail server did not accept: {', '.join(result.refused)}"
    db.flush()
    actor, text = _actor(db, item), f"Sent: {item.title}" + (f". {item.error}" if item.error else "")
    record(db, "thread", thread.id, "sent", text, actor, outbox_id=item.id)
    if item.author != "user":
        for kind, entity_id in (("quote", item.quote_id), ("shipment", item.shipment_id)):
            if entity_id:
                record(db, kind, entity_id, "sent", text, actor, outbox_id=item.id)
    if item.kind in ("rate_request", "rate_reminder", "quote"):
        quotes.mark_sent(db, item, message_ref=result.message_ref)
    receivables.mark_sent(db, item)
    db.commit()


# --- Sending --------------------------------------------------------------------------------


def _chain(db: Session, item: OutboxItem) -> tuple[Optional[str], list[str]]:
    """(In-Reply-To, References), so the mail lands in the same conversation on their side."""
    refs: list[str] = []
    thread_id = item.thread_id
    if thread_id is None and item.partner_id and item.quote_id:
        thread_id = db.scalar(
            select(func.max(Thread.id)).where(Thread.quote_id == item.quote_id, Thread.partner_id == item.partner_id)
        )
    if thread_id:
        rows = db.scalars(
            select(Message.message_ref).where(Message.thread_id == thread_id).order_by(Message.sent_at, Message.id)
        )
        refs = [r for r in rows if transport.is_real_ref(r)]
    if not refs and item.rate_request and transport.is_real_ref(item.rate_request.message_ref):
        refs = [item.rate_request.message_ref]
    return (refs[-1] if refs else None), refs


def _attachments(db: Session, item: OutboxItem) -> list[transport.Attachment]:
    result = []
    rows = {f.id: f for f in db.scalars(select(File).where(File.id.in_(item.file_ids or [])))}
    for file_id in item.file_ids or []:
        row = rows.get(file_id)
        data = files.load(db, row) if row else None
        if data is None:
            name = f"“{row.filename}”" if row else "One of the attached files"
            raise transport.SendError(f"{name} is no longer available. Remove it or attach it again.")
        result.append((row.filename, row.content_type, data))
    return result


def _deliver(db: Session, item: OutboxItem) -> None:
    if reason := overtaken(db, item):
        return _put_aside(db, item, "dismissed", reason)
    unattended = item.author != "user" and item.decided_by_id is None
    if unattended:
        if agent_config.mode(db, item.author) == "off":
            return _put_aside(db, item, "dismissed", f"{AGENTS[item.author].name} was switched off")
        if reason := _needs_a_person(db, item):
            return _put_aside(db, item, "pending", reason)
    box, on_whatsapp = settings_store.mailbox(db), channels.number_in(item.to_emails[0]) is not None
    if settings.mail_transport == "console":
        box = replace(box, email_address=box.email_address or "demo@example.com")
    elif not box.connected and not on_whatsapp:
        return _fail(db, item, "Connect a mailbox in Settings first")

    in_reply_to, references = _chain(db, item)
    from_name = settings_store.company(db).company_name or ""
    try:
        attachments = _attachments(db, item)
        db.commit()  # nothing stays locked while the mail server takes its time
        if on_whatsapp and settings.mail_transport != "console":
            result, own = whatsapp.send(db, item.to_emails[0], item.body, attachments)
            box = replace(box, email_address=own)
        else:
            result = transport.send(
                box,
                to=item.to_emails,
                cc=item.cc_emails or [],
                bcc=item.bcc_emails or [],
                subject=item.subject,
                text=item.body,
                attachments=attachments,
                in_reply_to=in_reply_to,
                references=references,
                from_name=" ".join(from_name.split()),
                automatic=unattended,
            )
    except transport.SendError as exc:
        db.rollback()
        return _fail(db, item, str(exc))
    except Exception:
        # Not one of the ways sending is known to fail, so we cannot say how far it got.
        log.exception("Sending outbox item %s failed", item.id)
        db.rollback()
        return _fail(db, item, f"Something went wrong while sending. {CHECK_FIRST}")

    try:
        _keep_books(db, item, box, result, in_reply_to)
    except Exception:
        # It has left. Whatever else goes wrong, it must never look unsent.
        log.exception("Outbox item %s was sent, but could not be filed", item.id)
        db.rollback()
        db.execute(
            update(OutboxItem)
            .where(OutboxItem.id == item.id)
            .values(status="sent", sent_at=utcnow(), error="Sent, but it could not be added to the conversation")
        )
        db.commit()
    if not on_whatsapp:
        transport.save_to_sent(box, result.raw)


def deliver_due(db: Session, *, keep_going: Callable[[], bool] = lambda: True) -> int:
    """Send everything that is due, one at a time. keep_going is asked before each."""
    _fail_stuck(db)
    count = 0
    while keep_going() and (item := _claim(db)):
        _deliver(db, item)
        count += 1
    return count
