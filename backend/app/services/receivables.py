"""Our own invoices to customers, the last step of a job: made from the price that was agreed, sent, and followed until
the money is in.

A number is only given when an invoice goes out, so there are no gaps to explain to an auditor. From then on it is not
changed any more: it is cancelled and made anew. Whether something was paid, a person says, or the ERP does.
"""

import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.db import utcnow
from app.core.security import file_url
from app.domain import outbox, refs, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import Customer, CustomerInvoice, Event, OutboxItem, Shipment, Thread, User
from app.services import checks, files, invoice_pdf, invoices, links, shipments

LOAD = (joinedload(CustomerInvoice.customer), joinedload(CustomerInvoice.shipment).joinedload(Shipment.quote))
LIVE = ("draft", "open", "paid")
money = links.money


# --- What goes on it --------------------------------------------------------------------------------


def _cents(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _add_up(row: CustomerInvoice) -> None:
    row.subtotal = _cents(sum(Decimal(str(x["amount"])) for x in row.lines))
    row.tax_amount = _cents(Decimal(str(row.subtotal)) * Decimal(str(row.tax_pct)) / 100)
    row.total = _cents(Decimal(str(row.subtotal)) + Decimal(str(row.tax_amount)))


def _agreed(shipment: Shipment) -> tuple[str, list[dict]]:
    """(currency, lines) of the price the customer accepted."""
    quote = shipment.quote
    if quote and quote.sell_lines:
        return quote.sell_currency, [{"label": x["label"], "amount": float(x["amount"])} for x in quote.sell_lines]
    if quote and quote.sell_total:
        return quote.sell_currency, [{"label": "As quoted", "amount": quote.sell_total}]
    if shipment.sell_total:
        way = shipments.route(shipment)
        return shipment.currency, [{"label": f"Freight, {way}" if way else "Freight", "amount": shipment.sell_total}]
    return shipment.currency, []


def _of_job(db: Session, shipment_id: int) -> list[CustomerInvoice]:
    query = select(CustomerInvoice).where(CustomerInvoice.shipment_id == shipment_id, CustomerInvoice.status.in_(LIVE))
    return list(db.scalars(query.options(*LOAD).order_by(CustomerInvoice.id)))


def for_shipment(db: Session, shipment_id: int) -> list[CustomerInvoice]:
    query = select(CustomerInvoice).where(CustomerInvoice.shipment_id == shipment_id).options(*LOAD)
    return list(db.scalars(query.order_by(CustomerInvoice.id)))


def extras(db: Session, shipment: Optional[Shipment], currency: str) -> list[s.ExtraCharge]:
    """What this job cost on top and nobody has charged on. Easy to forget, and it comes straight out of the margin."""
    if shipment is None:
        return []
    company = settings_store.company(db)
    charged = {re.sub(r"\W", "", x["label"]).lower() for i in _of_job(db, shipment.id) for x in i.lines}
    found: list[tuple[str, float, str, str]] = []
    for bill in invoices.for_shipment(db, shipment.id):
        if bill.status not in ("approved", "paid") or invoices.is_duplicate(bill):
            continue  # what we may not have to pay ourselves is not charged on
        for f in bill.findings or []:
            over = (f.get("billed") or 0) - (f.get("expected") or 0)
            if f["kind"] in ("new_charge", "amount") and over > 0:
                why = f"On vendor bill {bill.number}, not in the price"
                found.append((f["label"], over, bill.currency, why))
    clock = shipments.free_time(shipment)
    if clock and clock.exposure:
        over = f"Free time ended on {shipments.day(clock.last_free_day)}"
        found.append(("Demurrage", clock.exposure, clock.currency, over))
    result = []
    for label, amount, was, why in found:
        if re.sub(r"\W", "", label).lower() in charged:
            continue
        converted = settings_store.convert(company, amount, was, currency)
        if converted is None:
            why += f". {money(was, amount)}, and there is no exchange rate to {currency}"
        result.append(s.ExtraCharge(label=label, amount=converted, why=why))
    return result


# --- Making and changing ------------------------------------------------------------------------------


def get(db: Session, row_id: int) -> CustomerInvoice:
    row = db.scalar(select(CustomerInvoice).where(CustomerInvoice.id == row_id).options(*LOAD))
    if row is None:
        raise HTTPException(404, "No such invoice")
    return row


def _terms(db: Session, customer: Optional[Customer]) -> int:
    if customer and customer.payment_terms_days is not None:
        return customer.payment_terms_days
    return settings_store.company(db).payment_terms_days


def _bill_to(customer: Optional[Customer]) -> Optional[str]:
    if customer is None:
        return None
    tax = f"Tax no. {customer.tax_number}" if customer.tax_number else None
    return "\n".join(x for x in (customer.name, customer.billing_address, tax) if x)


def prepare(
    db: Session, *, shipment: Optional[Shipment] = None, customer: Optional[Customer] = None, actor: Actor
) -> CustomerInvoice:
    """A draft. For a shipment there is never more than one open draft."""
    customer = shipment.customer if shipment and shipment.customer else customer
    company = settings_store.company(db)
    currency, lines = company.base_currency, []
    if shipment:
        # Two people pressing the button at the same moment must not bill the job twice.
        db.flush()
        db.execute(select(Shipment.id).where(Shipment.id == shipment.id).with_for_update())
        before = _of_job(db, shipment.id)
        if draft := next((i for i in before if i.status == "draft"), None):
            return draft
        currency, lines = _agreed(shipment)
        if before:  # the price itself is billed already, so this one is for what came on top
            currency, lines = before[0].currency, []
    row = CustomerInvoice(
        status="draft",
        currency=currency,
        lines=lines,
        tax_pct=company.tax_pct,
        customer=customer,
        shipment=shipment,
        bill_to=_bill_to(customer) or (shipment.contact_name if shipment else None),
        contact_name=(shipment.contact_name if shipment else None) or (customer.contact_name if customer else None),
        contact_email=(shipment.contact_email if shipment else None) or (customer.email if customer else None),
        reference=shipment.customer_ref if shipment else None,
    )
    _add_up(row)
    db.add(row)
    db.flush()
    about = f" for {shipment.ref}" if shipment else f" for {customer.name}" if customer else ""
    text = f"Prepared an invoice{about}" + (f": {money(currency, row.total)}" if lines else "")
    record(db, "customer_invoice", row.id, "created", text, actor)
    if shipment:
        record(db, "shipment", shipment.id, "customer_invoice", text, actor, customer_invoice_id=row.id)
    return row


def _only_draft(row: CustomerInvoice) -> None:
    if row.status != "draft":
        raise HTTPException(
            409, f"{row.number} has a number and may be with the customer. Cancel it and make a new one."
        )


def change(db: Session, row: CustomerInvoice, changes: dict[str, Any], actor: Actor) -> None:
    """changes: only what was sent."""
    if set(changes) - {"note"}:
        _only_draft(row)
    changes = checks.fit(CustomerInvoice, changes)
    if "customer_id" in changes:
        customer = checks.linked(db, Customer, changes.pop("customer_id"), "customer")
        if customer is not row.customer:
            row.customer = customer
            if customer:
                row.contact_name, row.contact_email = customer.contact_name, customer.email
                row.bill_to = _bill_to(customer)
    if changes.get("lines") is not None:
        lines = changes.pop("lines")
        row.lines = [
            {"label": links.one_line(str(x["label"])) or "Charge", "amount": _cents(x["amount"])} for x in lines
        ]
    changes.pop("lines", None)
    for name in ("currency", "tax_pct"):
        if name in changes and changes[name] is None:
            del changes[name]
    for name, value in changes.items():
        setattr(row, name, (value or None) if isinstance(value, str) else value)
    _add_up(row)
    row.updated_at = utcnow()
    db.flush()


def drop(db: Session, row: CustomerInvoice, actor: Actor) -> None:
    _only_draft(row)
    if row.shipment:  # also tells the agent not to make it again
        text = "Threw away the draft of the customer's invoice"
        record(db, "shipment", row.shipment.id, "customer_invoice_dropped", text, actor)
    db.delete(row)
    db.flush()


# --- Out of the door -----------------------------------------------------------------------------------------


def _check(db: Session, row: CustomerInvoice) -> None:
    company = settings_store.company(db)
    if row.status == "void":
        raise HTTPException(409, f"{row.number} is cancelled")
    if row.status == "paid":
        raise HTTPException(409, f"{row.number} is already paid")
    if not row.lines:
        raise HTTPException(400, "Add at least one line")
    if row.total <= 0:
        raise HTTPException(400, "The total has to be more than zero")
    if not (row.bill_to or "").strip():
        raise HTTPException(400, "Fill in who the invoice is for")
    if not company.company_name:
        raise HTTPException(
            400, "Fill in your company name under Settings, Company first. It has to be on the invoice."
        )
    if not company.payment_details:
        raise HTTPException(
            400, "Fill in where customers pay, under Settings, Company. Without it nobody can pay this invoice."
        )


def issue(db: Session, row: CustomerInvoice, actor: Actor) -> None:
    """Gives it a number and freezes it, with the paper as it went out."""
    if row.status != "draft":
        return
    company, today = settings_store.company(db), utcnow().date()
    row.number = refs.next_ref(db, "INV").replace("INV", company.invoice_prefix, 1)
    row.status, row.issued_on = "open", today
    row.due_on = row.due_on or today + timedelta(days=_terms(db, row.customer))
    if row.due_on < today:
        raise HTTPException(400, "The date to pay by has passed. Choose another one.")
    # Kept as they are now: a new bank account next year must not change what this invoice said.
    row.sender = {
        "name": company.company_name,
        "address": company.address,
        "tax_number": company.tax_number,
        "payment_details": company.payment_details,
        "tax_label": company.tax_label,
        "phone": company.phone,
        "email": settings_store.mailbox(db).email_address,
    }
    db.flush()
    if (paper := invoice_pdf.make(row)) is not None:
        row.file = files.store(
            db,
            filename=f"{row.number}.pdf",
            data=paper,
            content_type="application/pdf",
            source="user",
            shipment_id=row.shipment_id,
            doc_type="other",
        )
    text = f"Invoice {row.number} made: {money(row.currency, row.total)}, to be paid by {shipments.day(row.due_on)}"
    _tell(db, row, "issued", text, actor)


def _tell(db: Session, row: CustomerInvoice, verb: str, text: str, actor: Actor, **data: Any) -> None:
    record(db, "customer_invoice", row.id, verb, text, actor, **data)
    if row.shipment_id:
        record(db, "shipment", row.shipment_id, "customer_invoice", text, actor, customer_invoice_id=row.id)


def _about(row: CustomerInvoice) -> str:
    job = row.shipment
    if job is None:
        return ""
    way = shipments.route(job)
    return f" for shipment {job.ref}{f' ({way})' if way else ''}"


def invoice_email(db: Session, row: CustomerInvoice, message: Optional[str] = None) -> tuple[str, str]:
    subject = f"Invoice {row.number}{_about(row)}"
    link = f"See it here:\n{refs.customer_invoice_url(row)}"
    if message and message.strip():
        return subject, f"{message.strip()}\n\n{link}"
    paragraphs = [
        f"Here is our invoice {row.number}{_about(row)}.",
        f"Amount: {money(row.currency, row.total)}\nTo be paid by: {shipments.day(row.due_on)}",
    ]
    if row.reference:
        paragraphs.append(f"Your reference: {row.reference}")
    paragraphs += [
        f"{link}\nThe bank details are on the invoice.",
        "If anything is not right, tell us and we will look at it.",
    ]
    return subject, shipments.letter(db, row.contact_name, paragraphs)


def reminder_email(db: Session, row: CustomerInvoice, count: int = 0) -> tuple[str, str]:
    late = (utcnow().date() - row.due_on).days
    days = "1 day" if late == 1 else f"{late} days"
    opening = (
        "This may have slipped through, so a short reminder." if count == 0 else "We have not seen this payment yet."
    )
    paragraphs = [
        f"{opening} Invoice {row.number}{_about(row)} was to be paid by {shipments.day(row.due_on)}, {days} ago.",
        f"Open amount: {money(row.currency, row.total)}",
        f"The invoice, with our bank details:\n{refs.customer_invoice_url(row)}",
        "If you have paid it in the meantime, thank you, and please ignore this. If something is holding it up, tell us.",
    ]
    return f"Reminder: invoice {row.number}", shipments.letter(db, row.contact_name, paragraphs)


def send(db: Session, row: CustomerInvoice, message: Optional[str], user: User) -> OutboxItem:
    """Leaves after the undo window. Taken back, it keeps its number and can be sent again."""
    _check(db, row)
    if not row.contact_email:
        raise HTTPException(400, "Add the customer's email address or WhatsApp number first")
    on_its_way = select(OutboxItem.id).where(
        OutboxItem.customer_invoice_id == row.id,
        OutboxItem.kind == "customer_invoice",
        OutboxItem.status.in_(("pending", "scheduled", "sending")),
    )
    if db.scalar(on_its_way.limit(1)):
        raise HTTPException(409, "This invoice is already on its way. Look under Outgoing mail.")
    issue(db, row, Actor.user(user))
    subject, body = invoice_email(db, row, message)
    return outbox.queue(
        db,
        author="user",
        kind="customer_invoice",
        title=f"Invoice {row.number} to {_who(row)}",
        to=[row.contact_email],
        subject=subject,
        body=body,
        file_ids=[row.file_id] if row.file_id else [],
        thread=_thread(db, row),
        shipment=row.shipment,
        customer_invoice=row,
        user=user,
    )


def _thread(db: Session, row: CustomerInvoice) -> Optional[Thread]:
    """In the conversation about the job, if it is with the same person."""
    thread = db.get(Thread, row.shipment.thread_id) if row.shipment and row.shipment.thread_id else None
    same = thread and (thread.contact_email or "").lower() == (row.contact_email or "").lower()
    return thread if same else None


def remind(db: Session, row: CustomerInvoice, *, user: Optional[User] = None, count: int = 0) -> Optional[OutboxItem]:
    """A draft, whoever asks for it: somebody may know that they paid yesterday."""
    if row.status != "open" or not row.due_on or row.due_on >= utcnow().date():
        raise HTTPException(409, "There is nothing to remind them of: this invoice is not late")
    if not row.contact_email:
        raise HTTPException(400, "Add the customer's email address or WhatsApp number first")
    waiting = db.scalar(
        select(OutboxItem)
        .where(
            OutboxItem.customer_invoice_id == row.id,
            OutboxItem.kind == "payment_reminder",
            OutboxItem.status == "pending",
        )
        .limit(1)
    )
    if waiting:
        return waiting
    subject, body = reminder_email(db, row, count)
    late = (utcnow().date() - row.due_on).days
    item = outbox.queue(
        db,
        author="user" if user else "payment_chaser",
        kind="payment_reminder",
        title=f"Remind {_who(row)} of {row.number}",
        reason=f"{money(row.currency, row.total)}, {late} {'day' if late == 1 else 'days'} late",
        to=[row.contact_email],
        subject=subject,
        body=body,
        file_ids=[row.file_id] if row.file_id else [],
        thread=_thread(db, row),
        shipment=row.shipment,
        customer_invoice=row,
        user=user,
        dedupe_key=None if user else f"payment:{row.id}:{count}",
    )
    if item and user:
        item.status, item.send_at, item.decided_by_id = "pending", None, None
        db.flush()
    return item


def mark_sent(db: Session, item: OutboxItem) -> None:
    """Called by the sender."""
    row = db.get(CustomerInvoice, item.customer_invoice_id) if item.customer_invoice_id else None
    if row and item.kind == "customer_invoice":
        row.sent_at = utcnow()


# --- The money --------------------------------------------------------------------------------------------------


def mark_paid(db: Session, row: CustomerInvoice, on: Optional[date], actor: Actor) -> None:
    if row.status == "paid":
        return
    if row.status != "open":
        raise HTTPException(409, "Send the invoice first" if row.status == "draft" else f"{row.number} is cancelled")
    on = on or utcnow().date()
    if on > utcnow().date() + timedelta(days=1):
        raise HTTPException(400, "That day has not come yet")
    row.status, row.paid_on = "paid", on
    outbox.cancel_agent_drafts(db, reason="It has been paid", customer_invoice_id=row.id, kind="payment_reminder")
    _tell(db, row, "paid", f"Invoice {row.number} paid on {shipments.day(on)}", actor)


def mark_unpaid(db: Session, row: CustomerInvoice, actor: Actor) -> None:
    if row.status != "paid":
        raise HTTPException(409, "This invoice is not marked as paid")
    row.status, row.paid_on = "open", None
    _tell(db, row, "unpaid", f"Invoice {row.number} marked as not paid", actor)


def cancel(db: Session, row: CustomerInvoice, reason: str, actor: Actor) -> None:
    if row.status == "draft":
        raise HTTPException(409, "This is only a draft. You can throw it away.")
    if row.status == "paid":
        raise HTTPException(409, "This invoice is paid. Mark it as not paid first.")
    if row.status == "void":
        return
    row.status, row.void_reason = "void", links.one_line(reason)[:255]
    outbox.cancel_agent_drafts(db, reason="The invoice was cancelled", customer_invoice_id=row.id)
    _tell(db, row, "void", f"Invoice {row.number} cancelled: {row.void_reason}", actor)


def overdue(row: CustomerInvoice, today: Optional[date] = None) -> bool:
    return row.status == "open" and bool(row.due_on and row.due_on < (today or utcnow().date()))


# --- The agents -------------------------------------------------------------------------------------------------

FRESH_DAYS = 7  # older deliveries were billed some other way before this was switched on


def prepare_due(db: Session) -> int:
    """Jobs that were delivered and have a price, but no invoice yet."""
    has_one = select(CustomerInvoice.id).where(CustomerInvoice.shipment_id == Shipment.id).exists()
    refused = select(Event.id).where(
        Event.entity_type == "shipment", Event.entity_id == Shipment.id, Event.verb == "customer_invoice_dropped"
    )
    rows = db.scalars(
        select(Shipment)
        .where(
            Shipment.status == "delivered",
            Shipment.delivered_at >= utcnow() - timedelta(days=FRESH_DAYS),
            or_(Shipment.sell_total > 0, Shipment.quote_id.is_not(None)),
            ~has_one,
            ~refused.exists(),
        )
        .options(*shipments.LOAD)
        .limit(50)
    ).unique()
    count = 0
    for shipment in rows.all():
        if _agreed(shipment)[1]:
            prepare(db, shipment=shipment, actor=Actor.agent("biller"))
            count += 1
    return count


def chase(db: Session, *, after_days: float, repeat_days: float, max_reminders: float) -> int:
    today, now, count = utcnow().date(), utcnow(), 0
    rows = db.scalars(
        select(CustomerInvoice)
        .where(
            CustomerInvoice.status == "open",
            CustomerInvoice.sent_at.is_not(None),
            CustomerInvoice.contact_email.is_not(None),
            CustomerInvoice.due_on <= today - timedelta(days=max(1, int(after_days))),
        )
        .options(*LOAD)
        .order_by(CustomerInvoice.due_on)
        .limit(200)
    ).all()
    for row in rows:
        mine = and_(OutboxItem.customer_invoice_id == row.id, OutboxItem.kind == "payment_reminder")
        waiting = OutboxItem.status.in_(("pending", "scheduled", "sending", "failed"))
        if db.scalar(select(OutboxItem.id).where(mine, waiting).limit(1)):
            continue
        sent, last = db.execute(
            select(func.count(), func.max(OutboxItem.sent_at)).where(mine, OutboxItem.status == "sent")
        ).one()
        if sent >= max_reminders or (last and now - last < timedelta(days=repeat_days)):
            continue
        if remind(db, row, count=sent):
            count += 1
    return count


# --- API shapes ------------------------------------------------------------------------------------------------------


def _who(row: CustomerInvoice) -> str:
    if row.customer:
        return row.customer.name
    return row.contact_name or (row.bill_to or "").split("\n")[0] or "the customer"


def to_row(row: CustomerInvoice) -> s.CustomerInvoiceRow:
    plain = ("id", "number", "status", "currency", "total", "issued_on", "due_on", "sent_at", "viewed_at", "paid_on")
    return s.CustomerInvoiceRow(
        **{name: getattr(row, name) for name in plain},
        who=_who(row),
        customer=s.CustomerBrief.model_validate(row.customer) if row.customer else None,
        shipment=shipments.to_brief(row.shipment),
        overdue=overdue(row),
        created_at=row.created_at,
    )


def to_out(db: Session, row: CustomerInvoice) -> s.CustomerInvoiceOut:
    plain = ("lines", "tax_pct", "tax_amount", "subtotal", "bill_to", "contact_name", "contact_email", "reference")
    company = settings_store.company(db)
    ready = [
        text
        for text, there in (
            ("your company name", company.company_name),
            ("your bank details", company.payment_details),
        )
        if not there
    ]
    return s.CustomerInvoiceOut(
        **to_row(row).model_dump(),
        **{name: getattr(row, name) for name in plain},
        tax_label=(row.sender or {}).get("tax_label") or company.tax_label,
        note=row.note,
        void_reason=row.void_reason,
        extras=extras(db, row.shipment, row.currency) if row.status == "draft" else [],
        file=files.to_out(db, row.file) if row.file else None,
        public_url=refs.customer_invoice_url(row) if row.number else None,
        payment_terms_days=_terms(db, row.customer),
        settings_missing=ready if row.status == "draft" else [],
        profit=profit(db, row.shipment) if row.shipment else None,
    )


def profit(db: Session, shipment: Shipment) -> Optional[s.JobProfit]:
    """In the currency the customer pays in, without tax. None where an exchange rate is missing: never a guess."""
    company, ours = settings_store.company(db), _of_job(db, shipment.id)
    if not ours:
        return None
    currency = ours[0].currency
    billed = [settings_store.convert(company, i.subtotal, i.currency, currency) for i in ours]
    bills = [i for i in invoices.for_shipment(db, shipment.id) if not invoices.is_duplicate(i)]
    costs = [settings_store.convert(company, i.total, i.currency, currency) for i in bills]
    expected = not bills
    if expected:  # no vendor has sent a bill yet, so what was agreed has to do
        costs = [settings_store.convert(company, shipment.cost_total, shipment.currency, currency)]
    if None in billed or None in costs:
        return None
    income, cost = _cents(sum(billed)), _cents(sum(costs))
    return s.JobProfit(currency=currency, billed=income, cost=cost, profit=_cents(income - cost), expected=expected)


def public(db: Session, row: CustomerInvoice) -> s.PublicInvoice:
    sender = row.sender or {}
    plain = (
        "number",
        "currency",
        "lines",
        "subtotal",
        "tax_pct",
        "tax_amount",
        "total",
        "issued_on",
        "due_on",
        "bill_to",
    )
    job = row.shipment
    return s.PublicInvoice(
        **{name: getattr(row, name) for name in plain},
        company=s.PublicCompany(
            name=sender.get("name") or "", phone=sender.get("phone") or "", email=sender.get("email") or ""
        ),
        address=sender.get("address") or "",
        tax_number=sender.get("tax_number") or "",
        tax_label=sender.get("tax_label") or "Tax",
        payment_details=sender.get("payment_details") or "",
        reference=row.reference,
        job=", ".join(x for x in (job.ref, shipments.route(job), job.container_no, job.bl_no) if x) if job else None,
        status="cancelled" if row.status == "void" else "paid" if row.status == "paid" else "open",
        overdue=overdue(row),
        pdf_url=file_url(db, row.file_id) if row.file_id else None,
        tracking_url=refs.tracking_url(job) if job else None,
    )


def find_public(db: Session, token: str) -> CustomerInvoice:
    row = links.open_link(db, select(CustomerInvoice).where(CustomerInvoice.public_token == token).options(*LOAD))
    if row is None or row.status == "draft":
        raise HTTPException(404, links.NOT_FOUND)
    return row


def search_filter(q: str) -> ColumnElement[bool]:
    q = q.strip()
    return or_(
        shipments.contains(CustomerInvoice.number, q),
        shipments.contains(CustomerInvoice.bill_to, q),
        shipments.contains(CustomerInvoice.reference, q),
        CustomerInvoice.customer_id.in_(select(Customer.id).where(shipments.contains(Customer.name, q))),
        CustomerInvoice.shipment_id.in_(select(Shipment.id).where(shipments.contains(Shipment.ref, q))),
    )


def owed(db: Session) -> s.Receivables:
    """What customers owe, in our own currency, by how late it is."""
    company, today = settings_store.company(db), utcnow().date()
    out = s.Receivables(
        currency=company.base_currency, open=0, overdue=0, over_30=0, left_out=0, count=0, overdue_count=0
    )
    for total, currency, due in db.execute(
        select(CustomerInvoice.total, CustomerInvoice.currency, CustomerInvoice.due_on).where(
            CustomerInvoice.status == "open"
        )
    ):
        amount = settings_store.convert(company, total, currency, company.base_currency)
        out.count += 1
        late = (today - due).days if due else 0
        out.overdue_count += late > 0
        if amount is None:
            out.left_out += 1
            continue
        out.open += amount
        out.overdue += amount if late > 0 else 0
        out.over_30 += amount if late > 30 else 0
    for name in ("open", "overdue", "over_30"):
        setattr(out, name, round(getattr(out, name), 2))
    return out
