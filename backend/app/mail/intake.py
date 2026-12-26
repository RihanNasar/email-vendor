"""What happens with a mail once it is stored: sort it, read it, and prepare the work it asks for."""

import logging
from collections.abc import Sequence
from datetime import timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai import documents, extract
from app.automation import config as agent_config
from app.core.db import utcnow
from app.domain import channels, outbox
from app.domain.events import Actor, record
from app.domain.models import (
    Event,
    File,
    Invoice,
    Label,
    Message,
    Offer,
    OutboxItem,
    Partner,
    RateRequest,
    Shipment,
    Thread,
)
from app.mail import parser
from app.services import (
    customers,
    cutoffs,
    disruptions,
    edi_invoices,
    invoices,
    partners,
    quotes,
    rates,
    shipments,
    threads,
)

log = logging.getLogger(__name__)

TRIAGE = Actor.agent("triage")
SPAM_SURE = 0.85
MAX_ASKS = 2  # per quote; after that a phone call works better
_REQUESTS = ("quote_request", "customs")


# --- Reading ----------------------------------------------------------------------------


def _file_text(files: list[File]) -> str:
    return "\n\n".join(f"[{f.filename}]\n{f.text[:12_000]}" for f in files if f.text)


def _real_files(message: Message) -> list[File]:
    return [f for f in message.files if not f.inline]


def read_conversation(db: Session, thread: Thread) -> extract.Extraction:
    """Everything they wrote in this conversation, read as one request."""
    messages = [m for m in thread.messages if m.direction == "in"][-15 if thread.channel == "whatsapp" else -5 :]
    parts = [thread.subject, *(parser.new_text(m.body_text, m.subject) for m in messages)]
    parts += [_file_text(_real_files(m)) for m in messages]
    return extract.read_request(db, "\n\n".join(p for p in parts if p), thread_id=thread.id)


def _request_for(db: Session, thread: Thread, partner: Partner, text: str) -> tuple[Optional[RateRequest], list]:
    """(the rate request this vendor is answering, all their open ones)."""
    mine = db.scalars(
        select(RateRequest).where(RateRequest.partner_id == partner.id).order_by(RateRequest.id.desc()).limit(200)
    ).all()
    waiting = [r for r in mine if r.status in partners.OPEN_REQUEST]
    if thread.quote_id:
        return next((r for r in mine if r.quote_id == thread.quote_id), None), waiting
    named = [r for r in mine if r.quote.ref in text.upper()]
    if len(named) == 1:
        return named[0], waiting
    return (waiting[0] if len(waiting) == 1 else None), waiting


# --- Acting -----------------------------------------------------------------------------


def _lookalike(thread: Thread) -> bool:
    return any(w.get("kind") == "lookalike_domain" for w in thread.warnings or [])


def together(db: Session, message: Message) -> list[Message]:
    """On WhatsApp one thought comes in several messages: the ones just before it that belong to it."""
    if message.source != "whatsapp":
        return [message]
    before = db.scalars(
        select(Message)
        .where(Message.thread_id == message.thread_id, Message.sent_at <= message.sent_at, Message.id != message.id)
        .order_by(Message.sent_at.desc(), Message.id.desc())
        .limit(20)
    )
    found = [message]
    for earlier in before:
        if earlier.direction != "in" or found[0].sent_at - earlier.sent_at > timedelta(minutes=10):
            break
        found.insert(0, earlier)
    return found


def _their_only_job(db: Session, message: Message) -> Optional[Shipment]:
    """Nobody types a reference on WhatsApp. With one job on its way there is no doubt which one they mean."""
    number = channels.number_in(message.from_email)
    if number is None:
        return None
    theirs = [Shipment.contact_email == message.from_email]
    if customer := customers.find_by_email(db, message.from_email):
        theirs.append(Shipment.customer_id == customer.id)
    if partner := partners.find_by_email(db, message.from_email):
        theirs = [Shipment.partner_id == partner.id]
    found = db.scalars(select(Shipment).where(or_(*theirs), Shipment.status.not_in(shipments.CLOSED)).limit(2)).all()
    return found[0] if len(found) == 1 else None


def _is_party(shipment: Shipment, thread: Thread, message: Message) -> bool:
    """Anyone can write a container number in an email. Only the people on the job get to act on it."""
    from app.mail.sync import _same_party

    if thread.partner_id:
        return thread.partner_id == shipment.partner_id
    if (number := channels.number_in(message.from_email)) and shipment.customer:
        if channels.digits(shipment.customer.phone) == number:
            return True
    return _same_party(message.from_email, shipment.contact_email, shipment.customer and shipment.customer.email)


def _ask_for_missing(db: Session, thread: Thread, message: Message, quote) -> None:
    missing = quotes.missing_fields(quote)
    why = "A newer email changed what is missing" if missing else "They have sent everything we need"
    outbox.cancel_agent_drafts(db, reason=why, quote_id=quote.id, kind="missing_info")
    if not missing or not quote.contact_email or quote.stage not in ("new", "sourcing"):
        return
    asked = db.scalar(
        select(func.count())
        .select_from(OutboxItem)
        .where(OutboxItem.quote_id == quote.id, OutboxItem.kind == "missing_info", OutboxItem.status == "sent")
    )
    if asked >= MAX_ASKS:
        return
    outbox.queue(
        db,
        author="intake",
        kind="missing_info",
        title=f"Ask for missing details: {quote.ref}",
        reason=f"Not in their email: {', '.join(m.replace('_', ' ') for m in missing)}",
        to=[quote.contact_email],
        subject=threads.reply_subject(message.subject or thread.subject),
        body=quotes.request_info_email(db, quote)[1],
        thread=thread,
        quote=quote,
        dedupe_key=f"intake:quote:{quote.id}:msg:{message.id}",
    )


def _customer_request(
    db: Session, thread: Thread, message: Message, files: list[File], category: str, found: extract.Extraction
) -> None:
    quote = thread.quote
    if quote:
        changed = quotes.merge_fields(db, quote, {**found.fields, "items": found.items}, found.meta, TRIAGE)
        if not changed and category not in _REQUESTS:
            return
    elif category not in _REQUESTS or _lookalike(thread):
        return
    elif category == "customs" and (thread.shipment or not (found.fields or found.items)):
        return  # trouble with cargo that is on its way, not a new job
    else:
        contact = threads.reply_address(db, thread)
        if contact and customers._is_our_own(db, contact):
            contact = None  # a colleague passed it on, and the quote is not for them
        quote = quotes.create_quote(
            db,
            fields=found.fields,
            meta=found.meta,
            kind="customs" if category == "customs" else found.kind,
            items=found.items,
            contact_name=thread.contact_name if contact == thread.contact_email else None,
            contact_email=contact,
            thread=thread,
            actor=TRIAGE,
        )
        thread.quote = quote
        record(db, "thread", thread.id, "quote", f"Started quote {quote.ref}", TRIAGE)
    for file in files:
        file.quote_id = file.quote_id or quote.id
    _ask_for_missing(db, thread, message, quote)


def _vendor_answer(
    db: Session,
    thread: Thread,
    message: Message,
    said: list[Message],
    files: list[File],
    request: Optional[RateRequest],
    waiting: list[RateRequest],
    offer: Optional[extract.OfferReading],
) -> None:
    if request is None:
        if offer and len(waiting) > 1:
            which = ", ".join(sorted(r.quote.ref for r in waiting)[:5])
            text = f"This could be about {which}. Link the conversation to the right quote, then read it again."
            record(db, "thread", thread.id, "unclear", text, TRIAGE)
        return
    outbox.cancel_agent_drafts(db, reason="They replied by email", rate_request_id=request.id, kind="rate_reminder")
    if thread.quote_id is None:
        thread.quote_id, thread.quote = request.quote_id, request.quote
    for file in files:
        file.quote_id, file.partner_id = file.quote_id or request.quote_id, file.partner_id or request.partner_id
    if db.scalar(select(Offer.id).where(Offer.message_id.in_([m.id for m in said])).limit(1)) or _lookalike(thread):
        return
    if offer is None:
        text = "No price found in this email. Have a look, and add their offer by hand if there is one."
        record(db, "thread", thread.id, "unclear", text, TRIAGE)
        return
    try:
        with db.begin_nested():
            if offer.declined:
                quotes.record_decline(db, request, offer.decline_reason, TRIAGE)
            else:
                quotes.record_offer(
                    db,
                    request.quote,
                    request.partner,
                    source="email",
                    message=message,
                    needs_review=True,
                    actor=TRIAGE,
                    **offer.model_dump(exclude={"declined", "decline_reason"}),
                )
    except HTTPException as exc:  # the quote was closed before they answered
        record(db, "thread", thread.id, "unclear", f"Their answer was not added to the quote. {exc.detail}", TRIAGE)
        return
    if not any("?" in parser.new_text(m.body_text, m.subject) for m in said):
        thread.needs_reply, thread.reply_due_at = False, None


def _vendor_invoices(
    db: Session, thread: Thread, written: str, partner: Partner, found: list[tuple[Optional[File], Any]]
) -> None:
    for file, reading in found:
        if file and invoices.already_read(db, file, reading.number):
            continue
        same = db.scalar(
            select(Invoice).where(
                Invoice.partner_id == partner.id,
                func.lower(Invoice.number) == reading.number.lower(),
                Invoice.total == reading.total,
                Invoice.currency == reading.currency,
            )
        )
        if same:
            text = f"They sent invoice {same.number} again. It is already on file, so it was not added twice."
            record(db, "thread", thread.id, "invoice", text, TRIAGE)
            continue
        if file and (file.extracted or {}).get("edi"):
            clue = reading.reference or ""  # one file can hold bills for many jobs
        else:
            clue = "\n".join([written, (file.text if file else "") or "", reading.reference or ""])
        shipment = shipments.find_by_reference(db, clue) or thread.shipment
        invoice = invoices.create(
            db,
            partner=partner,
            number=reading.number,
            currency=reading.currency,
            lines=reading.lines,
            shipment=shipment,
            file=file,
            issued_on=reading.issued_on,
            due_on=reading.due_on,
            source="email",
            actor=TRIAGE,
        )
        if shipment and thread.shipment_id is None:
            thread.shipment_id, thread.shipment = shipment.id, shipment
        record(db, "thread", thread.id, "invoice", f"Added invoice {invoice.number}", TRIAGE, invoice_id=invoice.id)


def _shipment_papers(db: Session, thread: Thread, message: Message, files: list[File], shipment: Shipment) -> None:
    papers = [f for f in files if f.shipment_id is None and f.doc_type not in (None, "other", "vendor_invoice")]
    if not papers:
        return
    if not _is_party(shipment, thread, message):
        text = f"The attached files look like they belong to {shipment.ref}. Check who sent them, then add them there."
        record(db, "thread", thread.id, "unclear", text, TRIAGE)
        return
    for file in papers:
        shipments.attach_file(db, shipment, file, actor=TRIAGE)


def _rate_sheets(db: Session, thread: Thread, partner: Partner, files: list[File]) -> None:
    if agent_config.mode(db, "rate_finder") == "off" or thread.warnings:
        return
    for file in files:
        if sheet := rates.looks_like_rates(db, partner, file, subject=thread.subject):
            text = f"{file.filename} is a rate sheet with {sheet.lane_count} rates. Check it and take it into use."
            record(db, "thread", thread.id, "rate_sheet", text, Actor.agent("rate_finder"), sheet_id=sheet.id)


def _booking_cutoffs(db: Session, thread: Thread, message: Message, text: str, papers: str) -> None:
    """Carriers put their cut-offs in the booking confirmation, where they are easy to overlook."""
    if agent_config.mode(db, "cutoff_watch") == "off" or _lookalike(thread):
        return
    found = cutoffs.read(f"{text}\n\n{papers}")
    if not found:
        return
    shipment = thread.shipment or shipments.find_by_reference(db, f"{message.subject}\n{text}\n{papers}")
    if shipment is None:
        return
    if not _is_party(shipment, thread, message):
        note = (
            f"This gives cut-offs for {shipment.ref}, but not from an address on that job. Check it and add them there."
        )
        record(db, "thread", thread.id, "unclear", note, TRIAGE)
        return
    if thread.shipment_id is None:
        thread.shipment_id, thread.shipment = shipment.id, shipment
    for said in cutoffs.from_mail(db, shipment, found, Actor.agent("cutoff_watch")):
        record(db, "thread", thread.id, "cutoff", f"{shipment.ref}. {said}", Actor.agent("cutoff_watch"))


def _disruption(db: Session, thread: Thread, message: Message, text: str, partner: Optional[Partner]) -> None:
    if agent_config.mode(db, "disruption_watch") == "off" or thread.warnings:
        return
    if disruptions.find(text, from_customer=partner is None) is None:
        return
    shipment = thread.shipment or shipments.find_by_reference(db, f"{message.subject}\n{text}")
    if shipment is None or not _is_party(shipment, thread, message):
        return
    actor = Actor.agent("disruption_watch")
    if what := disruptions.from_mail(db, shipment, text, from_customer=partner is None, actor=actor):
        if thread.shipment_id is None:
            thread.shipment_id, thread.shipment = shipment.id, shipment
        record(db, "thread", thread.id, "problem", f"{what}: marked on {shipment.ref}", actor)


def _answer_status(db: Session, thread: Thread, message: Message, shipment: Shipment) -> None:
    if not _is_party(shipment, thread, message) or thread.partner_id:
        return
    outbox.queue(
        db,
        author="status_responder",
        kind="status_update",
        title=f"Status update: {shipment.ref}",
        reason=f"They asked where {shipment.ref} is",
        to=[message.from_email],
        subject=threads.reply_subject(message.subject or thread.subject),
        body=shipments.status_email(db, shipment)[1],
        thread=thread,
        shipment=shipment,
        dedupe_key=f"status:{message.id}",
    )


# --- The whole way through ------------------------------------------------------------------------


def _apply_triage(
    db: Session,
    thread: Thread,
    message: Message,
    triage: extract.Triage,
    labels: list[Label],
    *,
    again: bool,
    known: bool,
) -> None:
    chosen_by_hand = not again and db.scalar(
        select(Event.id)
        .where(
            Event.entity_type == "thread",
            Event.entity_id == thread.id,
            Event.verb == "category",
            Event.actor_type == "user",
        )
        .limit(1)
    )
    first = again or thread.summary is None
    vague = triage.category in ("question", "other", "spam")
    if not chosen_by_hand and triage.category != thread.category and (first or not vague):
        only_mail = db.scalar(select(func.count()).select_from(Message).where(Message.thread_id == thread.id)) == 1
        if triage.category == "spam" and not (only_mail and not known and triage.confidence >= SPAM_SURE):
            thread.category = thread.category if thread.category != "spam" else "other"
        else:
            thread.category = triage.category
            if triage.category == "spam":
                thread.state, thread.needs_reply, thread.reply_due_at = "spam", False, None
        first = True
    if first:
        thread.summary = triage.summary or thread.summary
        thread.ai_confidence, thread.ai_reason = triage.confidence, triage.reason
    if first or triage.priority == "urgent":
        thread.priority = triage.priority
    if thread.label_id is None and triage.label:
        label = next((x for x in labels if x.name == triage.label), None)
        if label:
            thread.label_id, thread.label = label.id, label
    if not triage.needs_reply and triage.confidence >= 0.6 and thread.needs_reply:
        thread.needs_reply, thread.reply_due_at = False, None
    name = triage.category.replace("_", " ")
    text = f"Sorted as {name}" + (f": {triage.reason}" if triage.reason else "")
    record(db, "thread", thread.id, "triaged", text, TRIAGE, message_id=message.id, category=triage.category)


def process(
    db: Session, thread: Thread, message: Message, *, again: bool = False, burst: Sequence[Message] = ()
) -> None:
    """Commits. The mail itself is safe before anything here can go wrong.

    burst: several messages that are read as one, message being the last of them.

    Reading, which can mean slow calls to a model, comes before any change, so no lock is held meanwhile.
    """
    from app.mail.sync import is_automatic

    db.commit()
    if message.direction != "in" or agent_config.mode(db, "triage") == "off":
        return
    automatic = is_automatic(db, message)
    partner = thread.partner or partners.find_by_email(db, message.from_email)
    said = list(burst) or together(db, message)
    files = [f for m in said for f in _real_files(m)]
    if not automatic or partner:
        for file in files:
            if file.text is None and not file.extracted:
                documents.analyse(db, file, thread_id=thread.id)
                db.commit()

    text = "\n".join(parser.new_text(m.body_text, m.subject) for m in said)
    papers = _file_text(files)
    request, waiting = _request_for(db, thread, partner, f"{message.subject}\n{text}") if partner else (None, [])
    customer = thread.customer or customers.find_by_email(db, message.from_email)
    known = bool(partner or customer)
    ids = {m.id for m in said}
    earlier = [m for m in thread.messages if m.id not in ids and m.sent_at <= message.sent_at]
    earlier = earlier[-6 if thread.channel == "whatsapp" else -2 :]
    labels = list(db.scalars(select(Label).order_by(Label.id)))
    triage, found = extract.read_mail(
        db,
        subject=message.subject,
        sender=message.from_email,
        text=text,
        attachments=papers,
        earlier="\n\n".join(parser.new_text(m.body_text, m.subject) for m in earlier),
        who="a vendor of ours" if partner else "a customer of ours" if customer else "",
        labels=labels,
        is_partner=bool(partner),
        known=known,
        expects_rate=request is not None and request.status in partners.OPEN_REQUEST,
        has_files=bool(files),
        file_types=[f.doc_type for f in files if f.doc_type],
        automatic=automatic,
        thread_id=thread.id,
    )
    db.commit()

    offer, bills, unread = None, [], []
    if partner and not automatic and triage.category not in ("invoice", "spam", "status_check"):
        if triage.category == "rate_reply" or request:
            equipment = request.quote.equipment if request else None
            offer = extract.read_offer(db, text, thread_id=thread.id, equipment=equipment)
            if offer is None and triage.category == "rate_reply" and papers:
                offer = extract.read_offer(db, papers, thread_id=thread.id, equipment=equipment)
            if offer:
                triage.category = "rate_reply"
    if partner and triage.category != "spam":
        sent_as_data = [f for f in files if (f.extracted or {}).get("edi")]
        for file in sent_as_data:
            found_here = edi_invoices.read(db, partner, file)
            bills += [(file, reading) for reading in found_here.invoices]
            unread += [f"{file.filename}: {why}" for why in found_here.problems]
        sources = [(f, f.text) for f in files if f.doc_type == "vendor_invoice" and f.text and f not in sent_as_data]
        if not sources and triage.category == "invoice" and not files:
            sources = [(None, f"{message.subject}\n{text}")]
        for file, content in sources:
            if reading := extract.read_invoice(db, content, thread_id=thread.id):
                bills.append((file, reading))
    db.commit()

    # Somebody may have worked on the conversation while we were reading.
    db.refresh(thread)
    if partner and thread.partner_id is None and thread.customer_id is None:
        thread.partner_id, thread.partner = partner.id, partner
    if thread.customer_id is None and customer and not partner:
        thread.customer_id, thread.customer = customer.id, customer
    _apply_triage(db, thread, message, triage, labels, again=again, known=known)
    if thread.state == "spam" or triage.category == "spam":
        db.commit()
        return

    if partner:
        if triage.category == "rate_reply":
            _vendor_answer(db, thread, message, said, files, request, waiting, offer)
        if bills:
            written = "\n".join([message.subject, *(m.body_text for m in said)])
            _vendor_invoices(db, thread, written, partner, bills)
        for why in unread:
            record(db, "thread", thread.id, "unclear", why, TRIAGE)
    elif not automatic:
        if triage.category in (*_REQUESTS, "question", "other", "document"):
            _customer_request(db, thread, message, files, triage.category, found)

    _booking_cutoffs(db, thread, message, text, papers)
    if not again:
        _disruption(db, thread, message, text, partner)
    if partner:
        _rate_sheets(db, thread, partner, files)
    if triage.category in ("status_check", "document", "question", "other") or (files and not bills):
        clue = "\n".join([message.subject, text, *(str(v) for f in files for v in (f.extracted or {}).values())])
        shipment = thread.shipment or shipments.find_by_reference(db, clue)
        if shipment is None and (triage.category == "status_check" or files):
            shipment = _their_only_job(db, message)
        if shipment:
            if thread.shipment_id is None and (_is_party(shipment, thread, message) or triage.category == "document"):
                thread.shipment_id, thread.shipment = shipment.id, shipment
            _shipment_papers(db, thread, message, files, shipment)
            if triage.category == "status_check" and not automatic:
                _answer_status(db, thread, message, shipment)
    db.commit()


def process_safely(db: Session, thread: Thread, message: Message, burst: Sequence[Message] = ()) -> None:
    """For the mail sync: one strange mail never stops the rest, and a person still sees it."""
    thread_id, message_id = thread.id, message.id
    try:
        process(db, thread, message, burst=burst)
    except Exception:
        log.exception("Could not process message %s", message_id)
        db.rollback()
        text = "This email could not be read automatically. Have a look at it yourself."
        record(db, "thread", thread_id, "triaged", text, TRIAGE, message_id=message_id, failed=True)
        db.commit()


def reprocess(db: Session, thread: Thread) -> None:
    message = threads.last_inbound(db, thread)
    if message is None:
        raise HTTPException(400, "There is no email from them to read yet")
    if agent_config.mode(db, "triage") == "off":
        raise HTTPException(400, "Triage is switched off. Turn it on under Agents first.")
    process(db, thread, message, again=True)


def retry_unprocessed(db: Session) -> int:
    """Mail that was stored just before the program stopped."""
    if agent_config.mode(db, "triage") == "off":
        return 0
    now = utcnow()
    messages = db.scalars(
        select(Message)
        .where(
            Message.direction == "in",
            Message.source == "mailbox",
            Message.created_at.between(now - timedelta(days=1), now - timedelta(minutes=5)),
        )
        .order_by(Message.id)
        .limit(500)
    ).all()
    ids = {m.thread_id for m in messages}
    done = {
        e.data.get("message_id")
        for e in db.scalars(
            select(Event).where(Event.entity_type == "thread", Event.verb == "triaged", Event.entity_id.in_(ids))
        )
    }
    left = [m for m in messages if m.id not in done]
    for message in left:
        process_safely(db, message.thread, message)
    return len(left)
