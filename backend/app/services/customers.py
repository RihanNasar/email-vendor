import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.domain import channels, settings_store
from app.domain import schemas as s
from app.domain.events import SYSTEM, Actor, record
from app.domain.models import Customer, Quote, Shipment, Thread
from app.services import checks

# Shared by strangers, so the domain says nothing about the company.
FREE_MAIL = {
    *("gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "yahoo.co.in", "yahoo.fr", "yahoo.de", "ymail.com"),
    *("rocketmail.com", "hotmail.com", "hotmail.co.uk", "hotmail.fr", "outlook.com", "outlook.sa", "live.com"),
    *("live.co.uk", "msn.com", "icloud.com", "me.com", "mac.com", "aol.com", "proton.me", "protonmail.com", "pm.me"),
    *("gmx.com", "gmx.de", "gmx.net", "web.de", "mail.com", "mail.ru", "yandex.com", "yandex.ru", "zoho.com"),
    *("zohomail.com", "qq.com", "163.com", "126.com", "sina.com", "foxmail.com", "aliyun.com", "naver.com"),
    channels.WHATSAPP,
    *("hanmail.net", "daum.net", "rediffmail.com", "fastmail.com", "hey.com", "tutanota.com", "libero.it"),
    *(
        "orange.fr",
        "free.fr",
        "wanadoo.fr",
        "t-online.de",
        "btinternet.com",
        "comcast.net",
        "eim.ae",
        "emirates.net.ae",
    ),
}


def _host(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip().lower().rstrip(".")


def company_domain(email: str) -> Optional[str]:
    """None for free mail, where the domain does not identify a company."""
    host = _host(email)
    return None if host in FREE_MAIL or "." not in host else host


def _title(text: str) -> str:
    words = [w for w in re.split(r"[-_.+\s]+", text) if w]
    return " ".join(w.upper() if len(w) <= 3 and len(words) == 1 else w.capitalize() for w in words)


def name_from_domain(domain: str) -> str:
    """ "al-noor-trading.com.sa" -> "Al Noor Trading" """
    parts = domain.split(".")
    second_level = len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in {"co", "com", "net", "org", "gov", "ac"}
    return _title(parts[-3 if second_level else -2]) or domain


def _is_our_own(db: Session, email: str) -> bool:
    ours = settings_store.mailbox(db).email_address.lower()
    if not ours:
        return False
    return email == ours or (company_domain(ours) is not None and company_domain(ours) == company_domain(email))


def with_number(db: Session, model: type, number: str) -> Any:
    """The one customer or vendor with this phone number, country code included. None when two have it."""
    known = db.execute(select(model.id, model.phone).where(model.phone.is_not(None)).order_by(model.id)).all()
    ids = [row_id for row_id, phone in known if channels.digits(phone) == number]
    return db.get(model, ids[0]) if len(ids) == 1 else None


def find_by_email(db: Session, email: str) -> Optional[Customer]:
    if number := channels.number_in(email):
        return with_number(db, Customer, number)
    return db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()).order_by(Customer.id).limit(1))


def resolve(db: Session, *, email: str, name: Optional[str] = None) -> Optional[Customer]:
    """Find or create. None for our own addresses: a colleague is not a customer."""
    email = email.strip().lower()
    if "@" not in email or _is_our_own(db, email):
        return None
    if found := find_by_email(db, email):
        return found
    domain = company_domain(email)
    if domain:
        found = db.scalar(select(Customer).where(func.lower(Customer.domain) == domain).order_by(Customer.id).limit(1))
        if found:
            return found
    number = channels.number_in(email)
    person = (name or "").strip() or None
    if person and "@" in person:  # mail clients often put the address where the name goes
        person = None
    values = checks.fit(
        Customer,
        {
            "name": name_from_domain(domain)
            if domain
            else person or (f"+{number}" if number else _title(email.split("@")[0]) or email),
            "contact_name": person,
            "email": None if number else email,
            "phone": f"+{number}" if number else None,
            "domain": domain,
        },
        truncate=True,
    )
    customer = Customer(**values)
    db.add(customer)
    db.flush()
    record(db, "customer", customer.id, "created", f"Added {customer.name} from {channels.shown(email)}", SYSTEM)
    return customer


def _clean(db: Session, values: dict[str, Any], customer_id: Optional[int] = None) -> dict[str, Any]:
    values = checks.fit(Customer, values)
    if values.get("domain"):
        domain = _host(re.sub(r"^https?://", "", values["domain"].lower()).removeprefix("www.").split("/")[0])
        if domain in FREE_MAIL:
            raise HTTPException(400, f"{domain} is used by many different people, so it cannot identify a customer")
        if "." not in domain:
            raise HTTPException(400, "Enter the domain like company.com")
        values["domain"] = domain
    elif "domain" in values:
        values["domain"] = None
    if values.get("email"):
        values["email"] = values["email"].lower()
        other = find_by_email(db, values["email"])
        if other and other.id != customer_id:
            raise HTTPException(409, f"{other.name} already uses {values['email']}")
    return values


def create(db: Session, values: dict[str, Any], actor: Actor) -> Customer:
    if not values.get("domain") and values.get("email"):
        values = {**values, "domain": company_domain(values["email"])}
    customer = Customer(**_clean(db, values))
    db.add(customer)
    db.flush()
    record(db, "customer", customer.id, "created", f"Added {customer.name}", actor)
    return customer


def update(db: Session, customer: Customer, values: dict[str, Any], actor: Actor) -> Customer:
    values = _clean(db, values, customer.id)
    if "name" in values and not values["name"]:
        raise HTTPException(400, "A customer needs a name")
    changed = [k for k, v in values.items() if getattr(customer, k) != v]
    for key in changed:
        setattr(customer, key, values[key])
    db.flush()
    if changed:
        names = ", ".join(k.replace("_pct", "").replace("_", " ") for k in changed)
        record(db, "customer", customer.id, "updated", f"Changed {names}", actor, fields=changed)
    return customer


def to_rows(db: Session, customers: Sequence[Customer]) -> list[s.CustomerRow]:
    ids = [c.id for c in customers]
    if not ids:
        return []
    counts = {
        customer_id: (total, won, lost)
        for customer_id, total, won, lost in db.execute(
            select(
                Quote.customer_id,
                func.count(Quote.id),
                func.sum(case((Quote.stage == "won", 1), else_=0)),
                func.sum(case((Quote.stage == "lost", 1), else_=0)),
            )
            .where(Quote.customer_id.in_(ids))
            .group_by(Quote.customer_id)
        )
    }
    company = settings_store.company(db)
    revenue: dict[int, float] = defaultdict(float)
    for customer_id, currency, total in db.execute(
        select(Quote.customer_id, Quote.sell_currency, func.sum(Quote.sell_total))
        .where(Quote.customer_id.in_(ids), Quote.stage == "won", Quote.sell_total.is_not(None))
        .group_by(Quote.customer_id, Quote.sell_currency)
    ):
        # Without an exchange rate it is left out: the total is then too low, never made up.
        revenue[customer_id] += settings_store.convert(company, total, currency, company.base_currency) or 0
    active = dict(
        db.execute(
            select(Shipment.customer_id, func.count(Shipment.id))
            .where(Shipment.customer_id.in_(ids), Shipment.status.not_in(("delivered", "cancelled")))
            .group_by(Shipment.customer_id)
        ).all()
    )
    last_contact = dict(
        db.execute(
            select(Thread.customer_id, func.max(Thread.last_message_at))
            .where(Thread.customer_id.in_(ids))
            .group_by(Thread.customer_id)
        ).all()
    )
    rows = []
    for c in customers:
        total, won, lost = counts.get(c.id, (0, 0, 0))
        rows.append(
            s.CustomerRow(
                id=c.id,
                name=c.name,
                contact_name=c.contact_name,
                email=c.email,
                phone=c.phone,
                quotes=total,
                won=won,
                win_rate_pct=round(100 * won / (won + lost), 1) if won + lost else None,
                active_shipments=active.get(c.id, 0),
                revenue_base=round(revenue[c.id], 2),
                last_contact_at=last_contact.get(c.id),
            )
        )
    return rows


def to_out(db: Session, customer: Customer) -> s.CustomerOut:
    from app.services import quotes, shipments

    recent_quotes = db.scalars(
        select(Quote)
        .where(Quote.customer_id == customer.id)
        .options(*quotes.ROW_LOAD)
        .order_by(Quote.created_at.desc(), Quote.id.desc())
        .limit(10)
    ).all()
    recent_shipments = db.scalars(
        select(Shipment)
        .where(Shipment.customer_id == customer.id)
        .options(*shipments.LOAD)
        .order_by(Shipment.created_at.desc(), Shipment.id.desc())
        .limit(10)
    ).all()
    return s.CustomerOut(
        **dict(to_rows(db, [customer])[0]),
        domain=customer.domain,
        default_markup_pct=customer.default_markup_pct,
        payment_terms_days=customer.payment_terms_days,
        billing_address=customer.billing_address,
        tax_number=customer.tax_number,
        notes=customer.notes,
        recent_quotes=quotes.to_rows(db, recent_quotes),
        recent_shipments=[shipments.to_row(db, row) for row in recent_shipments],
    )
