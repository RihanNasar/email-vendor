"""Shared by the quote, partner, customer and public link tests."""

from datetime import date, timedelta

from sqlalchemy import select

from app.core.db import utcnow
from app.domain.models import OutboxItem, Partner, Quote, RateRequest
from app.services import quotes

FREIGHT = {
    "origin": "Shanghai",
    "origin_country": "China",
    "destination": "Jeddah",
    "destination_country": "Saudi Arabia",
    "mode": "sea",
    "commodity": "Ceramic tiles",
    "weight_kg": 12000,
    "ready_on": "2030-05-01",
}
API = "/api/v1"


def today() -> date:
    return utcnow().date()


def days(n: int) -> date:
    return today() + timedelta(days=n)


def new_quote(client, **extra) -> dict:
    body = {**FREIGHT, "contact_name": "Omar Hassan", "contact_email": "omar@al-noor-trading.com", **extra}
    r = client.post(f"{API}/quotes", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def new_partner(db, company="Gulf Line", email=None, **extra) -> Partner:
    email = email or f"rates@{company.lower().replace(' ', '')}.com"
    partner = Partner(company=company, email=email, **{"kind": "carrier", **extra})
    db.add(partner)
    db.commit()
    return partner


def ask(client, quote: dict, *partners: Partner, **extra) -> dict:
    r = client.post(
        f"{API}/quotes/{quote['id']}/request-rates", json={"partner_ids": [p.id for p in partners], **extra}
    )
    assert r.status_code == 200, r.text
    return r.json()


def offer(client, quote: dict, partner: Partner, total: float, currency="USD", **extra) -> dict:
    body = {
        "partner_id": partner.id,
        "currency": currency,
        "lines": [{"label": "Ocean freight", "amount": total}],
        **extra,
    }
    r = client.post(f"{API}/quotes/{quote['id']}/offers", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def price(client, quote: dict, total=3000, offer_id=None, currency="USD", **extra):
    body = {"offer_id": offer_id, "currency": currency, "lines": [{"label": "Freight", "amount": total}], **extra}
    return client.put(f"{API}/quotes/{quote['id']}/price", json=body)


def deliver(db, *kinds: str) -> list[OutboxItem]:
    """Stands in for the mail sender."""
    db.expire_all()
    items = db.scalars(
        select(OutboxItem).where(OutboxItem.status == "scheduled", OutboxItem.kind.in_(kinds)).order_by(OutboxItem.id)
    ).all()
    for item in items:
        item.status, item.sent_at = "sent", utcnow()
        quotes.mark_sent(db, item, message_ref=f"<{item.id}@test>")
    db.commit()
    return list(items)


def mail(db, kind: str) -> list[OutboxItem]:
    db.expire_all()
    return list(db.scalars(select(OutboxItem).where(OutboxItem.kind == kind).order_by(OutboxItem.id)))


def token_of(db, quote: dict, partner: Partner) -> str:
    return db.scalar(
        select(RateRequest.token).where(RateRequest.quote_id == quote["id"], RateRequest.partner_id == partner.id)
    )


def sent_quote(client, db, **price_extra) -> tuple[dict, Partner]:
    """A quote whose price has reached the customer, built on one offer."""
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    deliver(db, "rate_request")
    out = offer(client, quote, partner, 2450, transit_days=21)
    r = price(client, quote, 2817.5, out["offers"][0]["id"], **price_extra)
    assert r.status_code == 200, r.text
    r = client.post(f"{API}/quotes/{quote['id']}/send", json={})
    assert r.status_code == 200, r.text
    deliver(db, "quote")
    return client.get(f"{API}/quotes/{quote['id']}").json(), partner


def load(db, quote: dict) -> Quote:
    db.expire_all()
    return db.get(Quote, quote["id"])
