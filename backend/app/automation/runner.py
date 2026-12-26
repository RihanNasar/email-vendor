"""The agents that act on time passing. The ones that act on mail (triage, intake, status responder, disruption watch)
start in app/mail/intake.py, and carrier tracking, which waits for other people's computers, in app/services/carriers.py. Everything they write goes through outbox.queue(), which decides whether a person sees it first.
"""

import hashlib
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.automation import config as agent_config
from app.automation import quoting
from app.core.db import utcnow
from app.domain import channels, outbox
from app.domain.events import Actor, record
from app.domain.models import Event, Invoice, Message, OutboxItem, Quote, RateRequest, Shipment, Thread
from app.mail import sender
from app.services import carriers, cutoffs, disruptions, invoices, quotes, receivables, shipments

log = logging.getLogger(__name__)

MAX_DOCUMENT_REQUESTS = 4  # per shipment


def _hours(value: float) -> str:
    if value >= 48:
        return f"{round(value / 24)} days"
    return "1 hour" if round(value) == 1 else f"{round(value)} hours"


def _open_mail(db: Session, *kinds: str, **links: int) -> bool:
    """Something like it is waiting or leaving already, whoever wrote it."""
    where = [getattr(OutboxItem, column) == value for column, value in links.items()]
    waiting = OutboxItem.status.in_(("pending", "scheduled", "sending", "failed"))
    return db.scalar(select(OutboxItem.id).where(OutboxItem.kind.in_(kinds), waiting, *where).limit(1)) is not None


def _sent(db: Session, *kinds: str, **links: int) -> tuple[int, datetime | None]:
    where = [getattr(OutboxItem, column) == value for column, value in links.items()]
    return db.execute(
        select(func.count(), func.max(OutboxItem.sent_at)).where(
            OutboxItem.kind.in_(kinds), OutboxItem.status == "sent", *where
        )
    ).one()


def withdraw_overtaken(db: Session) -> None:
    """Drafts in Approvals that make no sense any more, so nobody has to work that out."""
    waiting = select(OutboxItem).where(OutboxItem.status == "pending", OutboxItem.author != "user")
    for item in db.scalars(waiting).all():
        if reason := sender.overtaken(db, item):
            outbox.cancel_agent_drafts(db, reason=reason, id=item.id)


def rate_chaser(db: Session) -> None:
    options, now = agent_config.options(db, "rate_chaser"), utcnow()
    requests = db.scalars(
        select(RateRequest)
        .join(RateRequest.quote)
        .where(
            RateRequest.status.in_(("sent", "viewed")),
            RateRequest.sent_at.is_not(None),
            RateRequest.reminder_count < options["max_reminders"],
            Quote.stage.in_(("new", "sourcing")),
        )
        .options(selectinload(RateRequest.quote), selectinload(RateRequest.partner))
    )
    for r in requests.all():
        silent = now - max(r.sent_at, r.last_reminder_at or r.sent_at)
        # A day after the deadline a reminder only shows we lost track.
        if silent < timedelta(hours=options["after_hours"]) or (
            r.respond_by and now > r.respond_by + timedelta(days=1)
        ):
            continue
        wrote = (
            select(Message.id)
            .join(Message.thread)
            .where(
                Thread.quote_id == r.quote_id,
                Thread.partner_id == r.partner_id,
                Message.direction == "in",
                Message.sent_at >= r.sent_at,
            )
        )
        if db.scalar(wrote.limit(1)) or _open_mail(db, "rate_reminder", rate_request_id=r.id):
            continue
        subject, body = quotes.reminder_email(db, r)
        outbox.queue(
            db,
            author="rate_chaser",
            kind="rate_reminder",
            title=f"Remind {r.partner.company}: {r.quote.ref}",
            reason=f"No answer for {_hours(silent.total_seconds() / 3600)}",
            to=[channels.address_of(r.partner)],
            subject=subject,
            body=body,
            quote=r.quote,
            partner=r.partner,
            rate_request=r,
            dedupe_key=f"rate_reminder:{r.id}:{(r.reminder_count or 0) + 1}",
        )


def document_chaser(db: Session) -> None:
    options, now = agent_config.options(db, "document_chaser"), utcnow()
    today = now.date()
    due = shipments.active(db, Shipment.eta <= today + timedelta(days=options["days_before_eta"]))
    for shipment in due:
        needed = shipments.documents_from_customer(shipment)
        to = shipment.contact_email or (shipment.customer.email if shipment.customer else None)
        # Weeks after arrival it is not about a reminder any more.
        if not needed or not to or shipment.eta < today - timedelta(days=14):
            continue
        count, last = _sent(db, "document_request", shipment_id=shipment.id)
        if count >= MAX_DOCUMENT_REQUESTS or (last and now - last < timedelta(days=options["repeat_days"])):
            continue
        if _open_mail(db, "document_request", shipment_id=shipment.id):
            continue
        subject, body = shipments.document_request_email(db, shipment)
        days = (shipment.eta - today).days
        if days < 0:
            when = "Arrived already"
        else:
            when = f"Arrives in {days} days" if days > 1 else "Arrives tomorrow" if days else "Arrives today"
        missing = hashlib.sha256(",".join(sorted(needed)).encode()).hexdigest()[:12]
        outbox.queue(
            db,
            author="document_chaser",
            kind="document_request",
            title=f"Ask for documents: {shipment.ref}",
            reason=f"{when}, missing: {', '.join(d.replace('_', ' ') for d in needed)}",
            to=[to],
            subject=subject,
            body=body,
            thread=db.get(Thread, shipment.thread_id) if shipment.thread_id else None,
            shipment=shipment,
            dedupe_key=f"docs:{shipment.id}:{missing}:{count}",
        )


def customer_updates(db: Session) -> None:
    """One mail for what happened since the last one, so three steps ticked off in a row are one update."""
    delay, now = agent_config.options(db, "customer_updates")["delay_days"], utcnow()
    news = db.scalars(
        select(Event)
        .where(
            Event.entity_type == "shipment",
            Event.verb.in_(("milestone", "eta_changed")),
            Event.created_at >= now - timedelta(days=2),
        )
        .order_by(Event.id)
    )
    latest: dict[int, tuple[Event, str, str]] = {}
    for event in news.all():
        shipment = db.get(Shipment, event.entity_id)
        if shipment is None or shipment.status == "cancelled":
            continue
        if event.verb == "milestone":
            code = event.data.get("code")
            step = next((x for x in shipment.milestones if x.code == code), None)
            # Old steps filled in later are bookkeeping, not news.
            if code not in ("departed", "arrived", "delivered") or not step or not step.done_at:
                continue
            if step.done_at < now - timedelta(days=5):
                continue
            latest[shipment.id] = (event, code, f"{step.label} on {shipments.day(step.done_at)}")
        else:
            before, after = event.data.get("from"), event.data.get("to")
            if not before or not after or shipment.eta is None or shipment.eta.isoformat() != after:
                continue
            days = (datetime.fromisoformat(after) - datetime.fromisoformat(before)).days
            if days >= delay and shipment.status in ("planned", "booked", "in_transit"):
                what = f"Arrival moved {days} days, to {shipments.day(shipment.eta)}"
                latest[shipment.id] = (event, f"eta:{after}", what)
    for shipment_id, (event, what, reason) in latest.items():
        shipment = db.get(Shipment, shipment_id)
        to = shipment.contact_email or (shipment.customer.email if shipment.customer else None)
        key = f"update:{shipment.id}:{what}"
        if not to or db.scalar(select(OutboxItem.id).where(OutboxItem.dedupe_key == key)):
            continue
        told = _sent(db, "status_update", shipment_id=shipment.id)[1]
        if told and told >= event.created_at:
            continue  # somebody has written to them since
        outbox.cancel_agent_drafts(
            db, reason="There is newer news", shipment_id=shipment.id, kind="status_update", author="customer_updates"
        )
        if _open_mail(db, "status_update", shipment_id=shipment.id):
            continue
        subject, body = shipments.status_email(db, shipment)
        outbox.queue(
            db,
            author="customer_updates",
            kind="status_update",
            title=f"Tell the customer: {shipment.ref}",
            reason=reason,
            to=[to],
            subject=subject,
            body=body,
            thread=db.get(Thread, shipment.thread_id) if shipment.thread_id else None,
            shipment=shipment,
            dedupe_key=key,
        )


def cutoff_watch(db: Session) -> None:
    until = utcnow().date() + timedelta(days=agent_config.options(db, "cutoff_watch")["days_before"])
    today = utcnow().date()
    for shipment in shipments.active(db, Shipment.status.in_(("planned", "booked"))):
        due = [c for c in cutoffs.pending(shipment) if c[0] in ("si", "vgm") and today <= c[1] <= until]
        to = shipment.contact_email or (shipment.customer.email if shipment.customer else None)
        if not due or not to or _open_mail(db, "cutoff_reminder", shipment_id=shipment.id):
            continue
        subject, body = shipments.cutoff_email(db, shipment, due)
        code, on, at = due[0]
        outbox.queue(
            db,
            author="cutoff_watch",
            kind="cutoff_reminder",
            title=f"Ask before the cut-off: {shipment.ref}",
            reason=f"{cutoffs.applies(shipment)[code]}: cut-off {shipments.day(on)}{f' at {at}' if at else ''}",
            to=[to],
            subject=subject,
            body=body,
            thread=db.get(Thread, shipment.thread_id) if shipment.thread_id else None,
            shipment=shipment,
            dedupe_key=f"cutoff:{shipment.id}:" + ",".join(f"{c}{d:%m%d}" for c, d, _ in due),
        )


def quote_followup(db: Session) -> None:
    options, now = agent_config.options(db, "quote_followup"), utcnow()
    waiting = db.scalars(
        select(Quote)
        .where(Quote.stage == "quoted", Quote.sent_at <= now - timedelta(days=options["after_days"]))
        .options(selectinload(Quote.thread), selectinload(Quote.customer))
    )
    for quote in waiting.all():
        if not quote.contact_email or (quote.valid_until and quote.valid_until < now.date()):
            continue
        # They wrote back, so a person is on it.
        if quote.thread and quote.thread.last_inbound_at and quote.thread.last_inbound_at > quote.sent_at:
            continue
        count, last = db.execute(
            select(func.count(), func.max(OutboxItem.sent_at)).where(
                OutboxItem.quote_id == quote.id,
                OutboxItem.kind == "quote_followup",
                OutboxItem.status == "sent",
                OutboxItem.sent_at >= quote.sent_at,  # a new price starts a new count
            )
        ).one()
        if count >= options["max_followups"] or now - (last or quote.sent_at) < timedelta(days=options["after_days"]):
            continue
        if _open_mail(db, "quote_followup", "quote", quote_id=quote.id):
            continue
        subject, body = quotes.followup_email(db, quote)
        silent = (now - (last or quote.sent_at)).total_seconds() / 3600
        seen = " They have opened it." if quote.viewed_at else ""
        outbox.queue(
            db,
            author="quote_followup",
            kind="quote_followup",
            title=f"Follow up on {quote.ref}",
            reason=f"No answer to our price for {_hours(silent)}.{seen}",
            to=[quote.contact_email],
            subject=subject,
            body=body,
            thread=quote.thread,
            quote=quote,
            dedupe_key=f"followup:{quote.id}:{quote.sent_at:%Y%m%d%H%M%S}:{count + 1}",
        )


def free_time_watch(db: Session) -> None:
    """Writes on the shipment, once per step: getting close, last day, over, and then once a week."""
    warn_days = agent_config.options(db, "free_time_watch")["warn_days"]
    running = shipments.active(db, Shipment.free_time_from.is_not(None), Shipment.free_days.is_not(None))
    clocks = [(x, c) for x in running if (c := shipments.free_time(x)) and not c.stopped and c.days_left <= warn_days]
    if not clocks:
        return
    said = {
        (e.entity_id, e.data.get("step"), e.data.get("last_free_day"))
        for e in db.scalars(
            select(Event).where(
                Event.entity_type == "shipment",
                Event.verb == "free_time",
                Event.entity_id.in_([x.id for x, _ in clocks]),
            )
        )
    }
    for shipment, clock in clocks:
        left, last = clock.days_left, shipments.day(clock.last_free_day)
        cost = f" So far {clock.currency} {clock.exposure:,.0f}." if clock.exposure else ""
        if left < 0:
            step = f"over:{(-left - 1) // 7}"
            text = f"Free time ended on {last}, {-left} day{'s' if left < -1 else ''} ago.{cost}"
        elif left == 0:
            step, text = "last_day", "Today is the last free day. Demurrage starts tomorrow."
        else:
            step, text = "warn", f"Free time ends on {last}, in {left} day{'s' if left > 1 else ''}."
        if (shipment.id, step, clock.last_free_day.isoformat()) not in said:
            record(
                db,
                "shipment",
                shipment.id,
                "free_time",
                text,
                Actor.agent("free_time_watch"),
                step=step,
                last_free_day=clock.last_free_day.isoformat(),
            )


def invoice_auditor(db: Session) -> None:
    recent = db.scalars(
        select(Invoice)
        .where(Invoice.status == "received", Invoice.created_at > utcnow() - timedelta(days=30))
        .options(selectinload(Invoice.partner), selectinload(Invoice.shipment), selectinload(Invoice.file))
    )
    for invoice in recent.all():
        key = f"dispute:{invoice.id}"
        if not invoice.findings or not invoice.partner.email:
            continue
        if db.scalar(select(OutboxItem.id).where(OutboxItem.invoice_id == invoice.id).limit(1)):
            continue  # raised before, by an agent or a person
        subject, body = invoices.dispute_email(db, invoice)
        over = invoices.overcharge(invoice)
        reason = "; ".join(f["message"] for f in invoice.findings[:3])
        if over and over > 0:
            reason = f"{invoices.money(over, invoice.currency)} more than agreed. {reason}"
        mail = db.get(Message, invoice.file.message_id) if invoice.file and invoice.file.message_id else None
        outbox.queue(
            db,
            author="invoice_auditor",
            kind="invoice_dispute",
            title=f"Query invoice {invoice.number} from {invoice.partner.company}",
            reason=reason,
            to=[invoice.partner.email],
            subject=subject,
            body=body,
            thread=mail.thread if mail and mail.thread.partner_id == invoice.partner_id else None,
            shipment=invoice.shipment,
            partner=invoice.partner,
            invoice=invoice,
            file_ids=invoices.proof(db, invoice),
            dedupe_key=key,
        )


def vendor_chaser(db: Session) -> None:
    options, now = agent_config.options(db, "vendor_chaser"), utcnow()
    lines = carriers.lines(db)
    recent = select(Shipment).where(Shipment.status == "delivered", Shipment.delivered_at >= now - timedelta(days=21))
    finished = db.scalars(recent.options(*shipments.LOAD)).all()
    for shipment in [*shipments.active(db), *finished]:
        # While a problem is open a person is talking to them.
        if shipment.exception or shipment.partner is None or not shipment.partner.email:
            continue
        tracked = carriers.desk_for(shipment, lines) is not None
        step, papers = disruptions.wanted_from_vendor(shipment, now.date(), options["after_days"], tracked=tracked)
        if step is None and not papers:
            continue
        if step and step.planned_on < now.date() - timedelta(days=30):
            continue  # nobody keeps this one up to date, and a reminder will not change that
        count, last = _sent(db, "vendor_request", shipment_id=shipment.id)
        if count >= options["max_requests"] or (last and now - last < timedelta(days=options["repeat_days"])):
            continue
        if _open_mail(db, "vendor_request", "replacement_request", shipment_id=shipment.id):
            continue
        what = [f"{step.label} was planned for {shipments.day(step.planned_on)}"] if step else []
        what += [f"no {shipments.DOC_LABELS[d]}" for d in papers]
        subject, body = disruptions.vendor_email(db, shipment, after_days=options["after_days"], tracked=tracked)
        wanted = ",".join([*([step.code, step.planned_on.isoformat()] if step else []), *papers])
        outbox.queue(
            db,
            author="vendor_chaser",
            kind="vendor_request",
            title=f"Ask {shipment.partner.company}: {shipment.ref}",
            reason="; ".join(what),
            to=[channels.address_of(shipment.partner)],
            subject=subject,
            body=body,
            shipment=shipment,
            partner=shipment.partner,
            dedupe_key=f"vendor:{shipment.id}:{wanted}:{count}",
        )


def payment_chaser(db: Session) -> None:
    receivables.chase(db, **agent_config.options(db, "payment_chaser"))


JOBS: dict[str, Callable[[Session], None]] = {
    "biller": receivables.prepare_due,
    "payment_chaser": payment_chaser,
    "rate_finder": quoting.rate_finder,
    "rate_buyer": quoting.rate_buyer,
    "price_builder": quoting.price_builder,
    "rate_chaser": rate_chaser,
    "document_chaser": document_chaser,
    "customer_updates": customer_updates,
    "cutoff_watch": cutoff_watch,
    "quote_followup": quote_followup,
    "free_time_watch": free_time_watch,
    "invoice_auditor": invoice_auditor,
    "vendor_chaser": vendor_chaser,
}


def run_all(db: Session) -> None:
    """Commits after each agent, so one that fails leaves the others alone."""
    for key, job in (("", withdraw_overtaken), *JOBS.items()):
        try:
            if key and agent_config.mode(db, key) == "off":
                continue
            job(db)
            db.commit()
        except Exception:
            log.exception("Agent %s failed", key or "clean-up")
            db.rollback()
