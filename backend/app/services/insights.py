"""The home screen, the reports and search: everything that reads across the whole workspace."""

import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import case, false, func, not_, or_, select, true
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.db import utcnow
from app.core.roles import mail_out_of_reach
from app.domain import channels, settings_store
from app.domain import schemas as s
from app.domain.models import (
    AICall,
    Customer,
    CustomerInvoice,
    Event,
    Invoice,
    Offer,
    OutboxItem,
    Partner,
    Quote,
    Shipment,
    Thread,
)
from app.services import cutoffs, invoices, partners, rates, receivables, shipments
from app.services.invoices import money

MAX_ITEMS = 60
OPEN_STAGES = ("new", "sourcing", "quoted")
SEVERITY = {"over": 0, "soon": 1, "info": 2}
GROUPS = {"overdue": 0, "decide": 1, "award": 2, "shipments": 3, "money": 4}
# Mail about a request is answered by moving the quote along, so it does not get a line of its own.
QUOTE_MAIL = ("quote_request", "customs", "rate_reply")
EXPIRING_QUOTE_DAYS = 2
DUE_SOON_DAYS = 5


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _ago(moment: datetime, now: datetime) -> str:
    minutes = max(1, int((now - moment).total_seconds() // 60))
    if minutes < 60:
        return _plural(minutes, "minute")
    return _plural(minutes // 60, "hour") if minutes < 48 * 60 else _plural(minutes // 1440, "day")


def _days(target: date, today: date) -> str:
    gap = (target - today).days
    if gap < 0:
        return f"{_plural(-gap, 'day')} ago"
    return ("today", "tomorrow")[gap] if gap < 2 else f"in {gap} days"


def _join(*parts: Optional[str]) -> str:
    return ", ".join(p for p in parts if p)


# --- Desk ------------------------------------------------------------------------------------


def pending_approvals(db: Session, can: Optional[Collection[str]] = None) -> int:
    query = select(func.count()).select_from(OutboxItem).where(OutboxItem.status == "pending", _for(can))
    return db.scalar(query) or 0


def _for(can: Optional[Collection[str]]):
    """Outgoing mail that someone with these permissions decides on. None is everything."""
    if can is None:
        return true()
    return OutboxItem.kind.not_in(mail_out_of_reach(can)) if "mail" in can else false()


def desk(db: Session, can: Optional[Collection[str]] = None) -> s.DeskOut:
    """can: what this person's role covers, so accounts is not told to ask vendors for rates. None is everything."""

    def mine(permission: str) -> bool:
        return can is None or permission in can

    now = utcnow()
    late = _late_threads(db, now) if mine("mail") else []
    quote_items = _quote_items(db, now, late) if mine("quotes") else {}
    items = [
        *quote_items.values(),
        *(_thread_item(t, now) for t in late if not (t.category in QUOTE_MAIL and t.quote_id in quote_items)),
        *_approval_items(db, can),
        *(_shipment_items(db, now.date()) if mine("shipments") else []),
        *(_invoice_items(db, now.date()) if mine("invoices") else []),
        *(_customer_invoice_items(db, now.date()) if mine("invoices") else []),
        *(_rate_items(db) if mine("contacts") else []),
        *(_vendor_items(db, now.date()) if mine("contacts") else []),
    ]
    items.sort(key=lambda i: (SEVERITY[i.severity], i.due_at or datetime.max, GROUPS[i.group], i.key))
    # Possible fraud comes first: someone may be about to answer it or pay.
    items = [*_suspicious_items(db, now), *items]
    month = _quote_hours(db, now - timedelta(days=30))
    return s.DeskOut(
        items=items[:MAX_ITEMS],
        handled=[s.EventOut.model_validate(e) for e in _handled(db, now)],
        pending_approvals=pending_approvals(db, can),
        quotes_open=db.scalar(select(func.count()).select_from(Quote).where(Quote.stage.in_(OPEN_STAGES))) or 0,
        shipments_active=db.scalar(
            select(func.count()).select_from(Shipment).where(Shipment.status.not_in(shipments.CLOSED))
        )
        or 0,
        median_quote_hours_30d=_median([hours for _, hours in month]),
    )


def _handled(db: Session, now: datetime) -> list[Event]:
    """What agents did in the last day. One email is on the history of its thread, quote and shipment, but
    was written once."""
    rows = db.scalars(
        select(Event)
        .where(Event.actor_type == "agent", Event.created_at >= now - timedelta(hours=24))
        .order_by(Event.created_at.desc(), Event.id.desc())
        .limit(500)
    )
    unique = {(e.data or {}).get("outbox_id") or f"event-{e.id}": e for e in reversed(rows.all())}
    return sorted(unique.values(), key=lambda e: (e.created_at, e.id), reverse=True)[:50]


def _flagged():
    return func.json_array_length(Thread.warnings) > 0


def _suspicious_items(db: Session, now: datetime) -> list[s.DeskItem]:
    """Never a "Reply" and never the name it gives: that is the name of whoever is being imitated."""
    rows = db.scalars(
        select(Thread)
        .where(Thread.state == "open", _flagged())
        .order_by(Thread.last_message_at.desc(), Thread.id.desc())
        .limit(20)
    )
    return [
        s.DeskItem(
            key=f"thread-{t.id}",
            group="overdue",
            severity="over",
            title=f"Check a suspicious {'email' if t.channel == 'email' else 'message'} from "
            f"{channels.shown(t.contact_email or 'an unknown sender')}",
            detail=t.warnings[0].get("message") or t.subject,
            party=channels.shown(t.contact_email) if t.contact_email else None,
            due_at=t.reply_due_at if t.reply_due_at and t.reply_due_at < now else None,
            action="Check",
            href=f"/inbox/{t.id}",
        )
        for t in rows
    ]


def _late_threads(db: Session, now: datetime) -> list[Thread]:
    """Without the suspicious ones, which are listed on their own."""
    query = (
        select(Thread)
        .where(Thread.state == "open", Thread.needs_reply.is_(True), Thread.reply_due_at < now, not_(_flagged()))
        .options(joinedload(Thread.customer), joinedload(Thread.partner))
        .order_by(Thread.reply_due_at)
        .limit(200)
    )
    return list(db.scalars(query))


def _thread_item(t: Thread, now: datetime) -> s.DeskItem:
    who = (t.customer and t.customer.name) or (t.partner and t.partner.company) or t.contact_name or t.contact_email
    return s.DeskItem(
        key=f"thread-{t.id}",
        group="overdue",
        severity="over",
        title=f"Reply to {who}" if who else "Reply overdue",
        detail=_join(t.subject or "No subject", f"due {_ago(t.reply_due_at, now)} ago"),
        party=who,
        due_at=t.reply_due_at,
        action="Reply",
        href=f"/inbox/{t.id}",
    )


def _approval_items(db: Session, can: Optional[Collection[str]]) -> list[s.DeskItem]:
    counts = dict(
        db.execute(
            select(OutboxItem.status, func.count(OutboxItem.id))
            .where(OutboxItem.status.in_(("pending", "failed")), _for(can))
            .group_by(OutboxItem.status)
        ).all()
    )
    result = []
    for status in ("failed", "pending"):
        if not (count := counts.get(status, 0)):
            continue
        newest = db.scalars(
            select(OutboxItem).where(OutboxItem.status == status, _for(can)).order_by(OutboxItem.id.desc()).limit(3)
        ).all()
        failed = status == "failed"
        verb = "not sent" if failed else "to approve"
        result.append(
            s.DeskItem(
                key=status if failed else "approvals",
                group="decide",
                severity="over" if failed else "soon",
                title=f"{_plural(count, 'email')} {verb}",
                detail="; ".join(i.title for i in newest) + (f" and {count - 3} more" if count > 3 else ""),
                due_at=None,
                action="See what went wrong" if failed else "Review",
                href="/approvals",
            )
        )
    return result


def _quote_items(db: Session, now: datetime, late: list[Thread]) -> dict[int, s.DeskItem]:
    rows = db.scalars(
        select(Quote)
        .where(Quote.stage.in_(OPEN_STAGES))
        .options(
            joinedload(Quote.customer),
            selectinload(Quote.rate_requests),
            selectinload(Quote.offers).joinedload(Offer.partner),
        )
        .order_by(Quote.id)
    ).all()
    # Someone is already looking at, or sending, an email that is the next move on these.
    on_its_way = select(OutboxItem.quote_id).where(
        OutboxItem.quote_id.is_not(None),
        OutboxItem.status.in_(("pending", "scheduled", "sending")),
        OutboxItem.kind.in_(("missing_info", "quote", "quote_followup")),
    )
    waiting = set(db.scalars(on_its_way))
    overdue = {t.quote_id: t for t in reversed(late) if t.quote_id and t.category in QUOTE_MAIL}
    result = {}
    for quote in rows:
        step = None if quote.id in waiting else _quote_step(quote, now)
        if step is None:
            continue
        title, detail, action, group, severity, due = step
        if quote.stage != "quoted" and quote.due_at:
            due = quote.due_at
            severity = "over" if due < now else "soon" if due < now + timedelta(hours=24) else severity
        thread = overdue.get(quote.id)
        if thread:
            severity, due = "over", min(thread.reply_due_at, due or datetime.max)
            detail = _join(detail, f"reply was due {_ago(thread.reply_due_at, now)} ago")
        who = quote.customer.name if quote.customer else quote.contact_name or quote.contact_email
        priced = quote.sell_total is not None
        result[quote.id] = s.DeskItem(
            key=f"quote-{quote.id}",
            group=group,
            severity=severity,
            title=title,
            detail=detail,
            party=who,
            due_at=due,
            amount=quote.sell_total if priced else None,
            currency=quote.sell_currency if priced else None,
            action=action,
            href=f"/quotes/{quote.id}",
        )
    return result


def _quote_step(quote: Quote, now: datetime) -> Optional[tuple[str, str, str, str, str, Optional[datetime]]]:
    """(title, detail, button, group, severity, due), or None when it is someone else's turn."""
    from app.services import quotes

    where, today = shipments.route(quote) or quote.commodity or "", now.date()
    if quote.stage == "quoted":
        if quote.valid_until is None or quote.valid_until > today + timedelta(days=EXPIRING_QUOTE_DAYS):
            return None
        due = shipments.end_of_day(quote.valid_until)
        when = _days(quote.valid_until, today)
        if quote.valid_until < today:
            return f"{quote.ref} has expired", _join(where, f"expired {when}"), "Renew or close", "decide", "soon", due
        return f"{quote.ref} expires {when}", _join(where, "no answer yet"), "Follow up", "decide", "soon", due

    if quote.sell_total is not None and quote.sent_at is None:
        chosen = next((o for o in quote.offers if o.id == quote.selected_offer_id), None)
        if not (chosen and chosen.needs_review):
            price = money(quote.sell_total, quote.sell_currency)
            return f"Send the price for {quote.ref}", _join(where, price), "Send", "award", "soon", None

    unchecked = [o for o in quote.offers if o.needs_review]
    if unchecked:
        names = ", ".join(dict.fromkeys(o.partner.company for o in unchecked))
        title = f"Check {_plural(len(unchecked), 'rate')} for {quote.ref}"
        return title, _join(where, f"read from email: {names}"), "Check", "award", "soon", None

    asked = quote.rate_requests
    # Asked again counts from the latest deadline: the round is over when nobody has time left.
    open_ = [r for r in asked if r.status in ("queued", "sent", "viewed")]
    closed = not [r for r in open_ if r.respond_by is None or r.respond_by > now]
    if quote.offers and closed:
        count = len(quote.offers)
        late = f"{_plural(len(open_), 'vendor')} did not answer" if open_ else ""
        action = f"Compare {_plural(count, 'offer')}" if count > 1 else "Set the price"
        title = f"{_plural(count, 'offer')} in for {quote.ref}"
        return title, _join(where, late or "everyone has answered"), action, "award", "soon", None
    if asked:
        if not closed or quote.offers:
            return None
        said_no = sum(r.status == "declined" for r in asked)
        why = "every vendor declined" if said_no == len(asked) else "the deadline has passed"
        return f"No rates for {quote.ref}", _join(where, why), "Ask more vendors", "decide", "soon", None

    missing = quotes.missing_fields(quote)
    if missing:
        labels = [quotes.FIELD_LABELS.get(f, f.replace("_", " ")) for f in missing]
        shown = labels[:3] + ([f"{len(labels) - 3} more"] if len(labels) > 3 else [])
        detail = _join(where, f"missing {', '.join(shown)}")
        return f"Ask for details on {quote.ref}", detail, "Ask the customer", "decide", "info", None
    return f"Get rates for {quote.ref}", _join(where, "ready to send to vendors"), "Ask vendors", "decide", "info", None


def _shipment_items(db: Session, today: date) -> list[s.DeskItem]:
    result = []
    for row in shipments.active(db):
        reason = shipments.attention(row, today)
        if reason is None:
            continue
        where, amount = shipments.route(row), None
        clock = shipments.free_time_ending(row, today)
        severity, action, due = "soon", "Open", None
        if reason == "exception":
            severity, title, detail = "over", f"Problem on {row.ref}", row.exception
            action, due = "Solve", row.exception_at
        elif reason == "cutoff":
            code, on, at = cutoffs.pressing(row, today)
            severity, title = "over" if on < today else "soon", f"{cutoffs.action(row, code)}: {row.ref}"
            detail = _join(f"cut-off {_days(on, today)}{f' at {at}' if at else ''}", where)
            action, due = "Open", shipments.end_of_day(on)
        elif reason == "free_time":
            due, action = shipments.end_of_day(clock.last_free_day), "Arrange pickup"
            if clock.days_left < 0:
                severity, amount = "over", clock.exposure
                title = f"{row.ref} is {_plural(-clock.days_left, 'day')} past free time"
                cost = f"{money(amount, row.currency)} so far" if amount else "charges are running"
                detail = _join(row.container_no, cost)
            else:
                title = f"Free time on {row.ref} ends {_days(clock.last_free_day, today)}"
                rate = row.demurrage_per_day
                cost = f"then {money(rate, row.currency)} a day" if rate else ""
                detail = _join(row.container_no, cost) or where
        elif reason == "eta_passed":
            severity, title = "over", f"Has {row.ref} arrived?"
            detail, action = _join(where, f"ETA was {_days(row.eta, today)}"), "Update"
            due = shipments.end_of_day(row.eta)
        elif reason == "overdue":
            step = shipments.next_milestone(row)
            severity, title = "over", f"{shipments.STEP_ACTIONS.get(step.code, step.label)}: {row.ref}"
            detail, action = _join(where, f"planned {_days(step.planned_on, today)}"), "Update"
            due = shipments.end_of_day(step.planned_on)
        else:
            missing = shipments.docs_near_arrival(row, today)
            names = [shipments.DOC_LABELS[d] for d in missing]
            title = f"{_plural(len(missing), 'document')} missing for {row.ref}"
            arrival = f"arrives {_days(row.eta, today)}" if row.eta and row.eta >= today else "already arrived"
            detail, action, due = f"{', '.join(names)}; {arrival}", "Get documents", shipments.end_of_day(row.eta)
        result.append(
            s.DeskItem(
                key=f"shipment-{row.id}",
                group="shipments",
                severity=severity,
                title=title,
                detail=detail,
                party=row.customer.name if row.customer else row.contact_name,
                due_at=due,
                amount=amount or None,
                currency=row.currency if amount else None,
                action=action,
                href=f"/shipments/{row.id}",
            )
        )
    return result


def _invoice_items(db: Session, today: date) -> list[s.DeskItem]:
    rows = db.scalars(
        select(Invoice)
        .where(
            or_(
                (Invoice.status == "received") & (func.json_array_length(Invoice.findings) > 0),
                Invoice.status.in_(("received", "approved"))
                & (Invoice.due_on <= today + timedelta(days=DUE_SOON_DAYS)),
            )
        )
        .options(*invoices.LOAD)
    )
    result = []
    for row in rows:
        late = bool(row.due_on and row.due_on < today)
        amount = row.total
        due_text = f"due {_days(row.due_on, today)}" if row.due_on else ""
        if row.status == "received" and row.findings:
            over = invoices.overcharge(row)
            kinds = {f["kind"] for f in row.findings}
            if "duplicate" in kinds:
                title = f"Invoice {row.number} looks like a duplicate"
            elif over and over > 0:
                title, amount = f"Invoice {row.number} is {money(over, row.currency)} too high", over
            else:
                title = f"Check invoice {row.number}"
            first = row.findings[0]["message"]
            more = f" (and {len(row.findings) - 1} more)" if len(row.findings) > 1 else ""
            detail, action = f"{first}{more}", "Query it"
        else:
            title = f"{'Pay' if row.status == 'approved' else 'Check'} invoice {row.number}"
            detail = _join(money(row.total, row.currency), due_text)
            action = "Pay" if row.status == "approved" else "Check"
        result.append(
            s.DeskItem(
                key=f"invoice-{row.id}",
                group="money",
                severity="over" if late else "soon",
                title=title,
                detail=detail,
                party=row.partner.company,
                due_at=shipments.end_of_day(row.due_on),
                amount=amount,
                currency=row.currency,
                action=action,
                href=f"/invoices/{row.id}",
            )
        )
    return result


def _customer_invoice_items(db: Session, today: date) -> list[s.DeskItem]:
    """Money to ask for, and money that is late. A late one with a reminder waiting is under Outgoing mail already."""
    reminded = select(OutboxItem.customer_invoice_id).where(
        OutboxItem.customer_invoice_id.is_not(None),
        OutboxItem.kind == "payment_reminder",
        OutboxItem.status.in_(("pending", "scheduled", "sending")),
    )
    rows = db.scalars(
        select(CustomerInvoice)
        .where(
            or_(
                CustomerInvoice.status == "draft",
                (CustomerInvoice.status == "open")
                & (CustomerInvoice.due_on < today)
                & CustomerInvoice.id.not_in(reminded),
                # It has a number, but taking the mail back stopped it from leaving.
                (CustomerInvoice.status == "open") & CustomerInvoice.sent_at.is_(None),
            )
        )
        .options(*receivables.LOAD)
        .order_by(CustomerInvoice.due_on, CustomerInvoice.id)
        .limit(100)
    )
    result = []
    for row in rows:
        late, job = receivables.overdue(row, today), row.shipment.ref if row.shipment else None
        who = receivables._who(row)
        if late:
            title, detail, action = f"{who} is late with {row.number}", f"due {_days(row.due_on, today)}", "Remind them"
        elif row.status == "open":
            title, detail, action = f"{row.number} for {who} was not sent", "It has a number already", "Send it"
        else:
            more = len(receivables.extras(db, row.shipment, row.currency))
            title, action = f"Invoice {who}{f' for {job}' if job else ''}", "Check and send"
            detail = _join(
                "Delivered" if row.shipment and row.shipment.status == "delivered" else "",
                f"{_plural(more, 'extra cost')} not charged on yet" if more else "",
            )
        result.append(
            s.DeskItem(
                key=f"customer-invoice-{row.id}",
                group="money",
                severity="over" if late else "soon",
                title=title,
                detail=_join(money(row.total, row.currency) if row.total else "", detail),
                party=who,
                due_at=shipments.end_of_day(row.due_on) if late else None,
                amount=row.total or None,
                currency=row.currency,
                action=action,
                href=f"/invoices/customers/{row.id}",
            )
        )
    return result


def _rate_items(db: Session) -> list[s.DeskItem]:
    return [
        s.DeskItem(
            key=f"rates-{sheet.id}",
            group="decide",
            severity="soon",
            title=f"New rates from {sheet.partner.company}",
            detail=f"{_plural(sheet.lane_count, 'rate')} in {sheet.filename}. Not used until you approve them",
            party=sheet.partner.company,
            due_at=None,
            action="Check the rates",
            href=f"/rates/{sheet.id}",
        )
        for sheet in rates.waiting(db)
    ]


def _vendor_items(db: Session, today: date) -> list[s.DeskItem]:
    soon = today + timedelta(days=partners.EXPIRING_DAYS)
    rows = db.scalars(
        select(Partner).where(
            Partner.active.is_(True), or_(Partner.insurance_expires_on <= soon, Partner.license_expires_on <= soon)
        )
    )
    result = []
    for row in rows:
        papers = [("insurance", row.insurance_expires_on), ("licence", row.license_expires_on)]
        expiring = sorted(((on, what) for what, on in papers if on and on <= soon), key=lambda x: x[0])
        on, what = expiring[0]
        gone = on < today
        title = f"{row.company}: {what} {'expired' if gone else 'expires'} {_days(on, today)}"
        parts = [f"{w} {'expired' if d < today else 'valid until'} {shipments.day(d)}" for d, w in expiring]
        result.append(
            s.DeskItem(
                key=f"vendor-{row.id}",
                group="decide",
                severity="soon" if gone or on <= today + timedelta(days=7) else "info",
                title=title,
                detail=parts[0][0].upper() + ", ".join(parts)[1:],
                party=row.company,
                due_at=shipments.end_of_day(on),
                action="Ask for the new one",
                href=f"/vendors/{row.id}",
            )
        )
    return result


# --- Reports ------------------------------------------------------------------------------------


def _median(values: Iterable[float]) -> Optional[float]:
    values = list(values)
    return round(statistics.median(values), 1) if values else None


def _pct(part: float, whole: float) -> Optional[float]:
    return round(100 * part / whole, 1) if whole else None


def _quote_hours(db: Session, since: datetime) -> list[tuple[datetime, float]]:
    """(when it was sent, hours it took) for each quote sent since."""
    rows = db.execute(select(Quote.created_at, Quote.sent_at).where(Quote.sent_at >= since)).all()
    return [(sent, (sent - created).total_seconds() / 3600) for created, sent in rows if sent >= created]


def _monday(moment: datetime) -> date:
    return moment.date() - timedelta(days=moment.weekday())


def _top(values: dict[str, float], counts: dict[str, int], limit: int = 8) -> list[s.NameValue]:
    ranked = sorted(counts, key=lambda name: (-values.get(name, 0), -counts[name], name))
    return [s.NameValue(name=n, value=round(values.get(n, 0), 2), count=counts[n]) for n in ranked[:limit]]


def report(db: Session, days: int = 90) -> s.ReportOut:
    """Each step counts on the day it happened: requests when they came in, quotes when sent, wins when decided."""
    now = utcnow()
    since = now - timedelta(days=days)
    company = settings_store.company(db)

    def base(amount: Optional[float], currency: str) -> Optional[float]:
        return settings_store.convert(company, amount, currency, company.base_currency)

    created = db.scalars(select(Quote.created_at).where(Quote.created_at >= since)).all()
    sent = db.scalars(select(Quote.sent_at).where(Quote.sent_at >= since)).all()
    took = _quote_hours(db, since)
    decided = db.scalars(
        select(Quote)
        .where(Quote.stage.in_(("won", "lost")), Quote.decided_at >= since)
        .options(joinedload(Quote.customer))
    ).all()
    won = [q for q in decided if q.stage == "won"]

    revenue = cost = margin = priced = 0.0
    by_customer: dict[str, float] = defaultdict(float)
    by_lane: dict[str, float] = defaultdict(float)
    customer_wins: Counter[str] = Counter()
    lane_wins: Counter[str] = Counter()
    for quote in won:
        sell = base(quote.sell_total, quote.sell_currency)
        if sell is None:  # no price or no exchange rate: left out, never counted as zero
            continue
        paid = base(quote.cost_total, quote.sell_currency)
        revenue += sell
        if paid is not None:
            cost += paid
            margin += sell - paid
            priced += sell
        name = quote.customer.name if quote.customer else quote.contact_name or quote.contact_email or "Unknown"
        by_customer[name] += sell
        customer_wins[name] += 1
        if lane := shipments.route(quote):
            by_lane[lane] += sell
            lane_wins[lane] += 1

    over = [
        base(invoices.overcharge(i), i.currency)
        for i in db.scalars(
            select(Invoice).where(Invoice.created_at >= since, func.json_array_length(Invoice.findings) > 0)
        )
    ]
    # Every box whose clock is running, and those that stopped within the period.
    clocks = db.scalars(
        select(Shipment).where(
            Shipment.free_time_from.is_not(None),
            Shipment.free_days.is_not(None),
            Shipment.demurrage_per_day.is_not(None),
            Shipment.status != "cancelled",
            or_(Shipment.free_time_stopped_on.is_(None), Shipment.free_time_stopped_on >= since.date()),
        )
    )
    exposure = [base(shipments.free_time(x).exposure, x.currency) for x in clocks]

    weeks: dict[date, dict[str, Any]] = {}
    week = _monday(since)
    while week <= now.date():
        weeks[week] = {"requests": 0, "quoted": 0, "won": 0, "hours": []}
        week += timedelta(days=7)
    for name, moments in (("requests", created), ("quoted", sent), ("won", [q.decided_at for q in won])):
        for moment in moments:
            if (point := weeks.get(_monday(moment))) is not None:
                point[name] += 1
    for moment, hours in took:
        if (point := weeks.get(_monday(moment))) is not None:
            point["hours"].append(hours)

    reasons = Counter((q.lost_reason or "").strip() or "No reason given" for q in decided if q.stage == "lost")
    mail = db.execute(
        select(Thread.category, func.count(Thread.id)).where(Thread.created_at >= since).group_by(Thread.category)
    ).all()
    calls = db.execute(
        select(AICall.operation, func.count(AICall.id), func.sum(AICall.cost_usd))
        .where(AICall.created_at >= since)
        .group_by(AICall.operation)
    ).all()
    return s.ReportOut(
        days=days,
        base_currency=company.base_currency,
        requests=len(created),
        quoted=len(sent),
        won=len(won),
        lost=len(decided) - len(won),
        win_rate_pct=_pct(len(won), len(decided)),
        median_quote_hours=_median(hours for _, hours in took),
        revenue=round(revenue, 2),
        cost=round(cost, 2),
        # Only where both sides are known. A win without a cost on file would otherwise look like pure profit.
        margin=round(margin, 2),
        margin_pct=_pct(margin, priced),
        owed=receivables.owed(db),
        overcharges_found=round(sum(x for x in over if x and x > 0), 2),
        demurrage_exposure=round(sum(x for x in exposure if x), 2),
        weekly=[
            s.WeekPoint(
                week=day,
                requests=p["requests"],
                quoted=p["quoted"],
                won=p["won"],
                median_quote_hours=_median(p["hours"]),
            )
            for day, p in weeks.items()
        ],
        lost_reasons=[s.NameValue(name=n, value=c, count=c) for n, c in reasons.most_common(8)],
        top_customers=_top(by_customer, customer_wins),
        top_lanes=_top(by_lane, lane_wins),
        mail_by_category=[
            s.NameValue(name=n, value=c, count=c) for n, c in sorted(mail, key=lambda row: (-row[1], row[0]))
        ],
        ai_cost_usd=round(sum(c or 0 for _, _, c in calls), 4),
        ai_calls=sum(n for _, n, _ in calls),
        ai_by_operation=sorted(
            (s.NameValue(name=op, value=round(c or 0, 4), count=n) for op, n, c in calls),
            key=lambda x: (-x.value, -x.count, x.name),
        ),
    )


# --- Search -----------------------------------------------------------------------------------------


def hit(row: Any) -> s.SearchHit:
    if isinstance(row, Quote):
        who = row.customer.name if row.customer else row.contact_name
        parts = ("quote", row.ref, _join(who, shipments.route(row), row.commodity), "quotes")
    elif isinstance(row, Shipment):
        status = shipments.STATUS_LABELS[row.status].lower()
        parts = ("shipment", row.ref, _join(shipments.route(row), status, row.container_no, row.bl_no), "shipments")
    elif isinstance(row, Partner):
        parts = ("partner", row.company, _join(row.contact_name, row.email), "vendors")
    elif isinstance(row, Customer):
        parts = ("customer", row.name, _join(row.contact_name, row.email), "customers")
    elif isinstance(row, CustomerInvoice):
        detail = _join(receivables._who(row), money(row.total, row.currency), row.status)
        parts = ("customer_invoice", f"Invoice {row.number}", detail, "invoices/customers")
    elif isinstance(row, Invoice):
        detail = _join(row.partner.company, money(row.total, row.currency), row.status)
        parts = ("invoice", f"Invoice {row.number}", detail, "invoices")
    else:
        parts = ("thread", row.subject or "No subject", _join(row.contact_name, row.contact_email), "inbox")
    kind, title, detail, page = parts
    return s.SearchHit(type=kind, id=row.id, title=title, detail=detail, href=f"/{page}/{row.id}")


def search(db: Session, q: str, limit: int = 20) -> list[s.SearchHit]:
    """Exact references first, then what starts with the text, then what contains it. Mixed across types."""
    q = q.replace("\x00", "").strip()
    if len(q) < 2:
        raise HTTPException(400, "Type at least 2 characters")
    box = re.sub(r"[\s-]", "", q) if shipments.container_check(q) is not None else None
    route = (joinedload(Quote.customer),)
    plan = [
        # model, columns that identify it, other columns, what to load
        (Quote, [Quote.ref], [Quote.contact_name, Quote.contact_email, Quote.commodity], route),
        (
            Shipment,
            [Shipment.ref, Shipment.container_no, Shipment.bl_no, Shipment.booking_no, Shipment.customer_ref],
            [Shipment.contact_name, Shipment.commodity, Shipment.consignee, Shipment.vessel],
            (),
        ),
        (Invoice, [Invoice.number], [], (joinedload(Invoice.partner),)),
        (CustomerInvoice, [CustomerInvoice.number], [CustomerInvoice.reference], (*receivables.LOAD,)),
        (Partner, [Partner.company, Partner.email], [Partner.contact_name], ()),
        (Customer, [Customer.name, Customer.email], [Customer.contact_name, Customer.domain], ()),
        (Thread, [Thread.subject], [Thread.contact_name, Thread.contact_email], ()),
    ]
    found = []
    for order, (model, main, other, load) in enumerate(plan):
        exact = [func.lower(c) == q.lower() for c in main]
        starts = [c.istartswith(q, autoescape=True) for c in main]
        match = [shipments.contains(c, q) for c in [*main, *other]]
        if model is Shipment and box:
            exact.append(shipments.contains(Shipment.container_no, box))
            match.append(shipments.contains(Shipment.container_no, box))
        if model in (Quote, Shipment):  # a company's work, and lanes
            match.append(model.customer_id.in_(select(Customer.id).where(shipments.contains(Customer.name, q))))
            match += [shipments.contains(model.origin, q), shipments.contains(model.destination, q)]
        score = case((or_(*exact), 0), (or_(*starts), 1), else_=2)
        rows = db.execute(
            select(model, score).where(or_(*match)).options(*load).order_by(score, model.id.desc()).limit(limit)
        ).all()
        # The rank within its type keeps ten matching emails from hiding the one matching vendor.
        found += [(points, rank, order, row) for rank, (row, points) in enumerate(rows)]
    found.sort(key=lambda x: x[:3])
    return [hit(row) for *_, row in found[:limit]]
