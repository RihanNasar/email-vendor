"""Builders shared by the shipment, invoice, desk and portal tests."""

import sys
import types
from datetime import date, datetime, timedelta

import pytest

from app.core.db import utcnow
from app.domain import models as m
from app.domain import settings_store
from app.domain.events import SYSTEM
from app.services import files, invoices, shipments


def today() -> date:
    return utcnow().date()


def days(n: int) -> date:
    return today() + timedelta(days=n)


def at(n: int) -> datetime:
    return utcnow() + timedelta(days=n)


def customer(db, name="Al Noor Trading", email="sara@alnoor.example", **kw):
    row = m.Customer(name=name, email=email, contact_name=kw.pop("contact_name", "Sara Khan"), **kw)
    db.add(row)
    db.commit()
    return row


def partner(db, company="Gulf Line", kind="carrier", **kw):
    email = kw.pop("email", f"ops@{company.lower().replace(' ', '')}.example")
    row = m.Partner(company=company, email=email, kind=kind, **kw)
    db.add(row)
    db.commit()
    return row


def shipment(db, **kw):
    links = {k: kw.pop(k) for k in ("customer", "partner", "quote", "contact_name", "contact_email") if k in kw}
    fields = {"mode": "sea", "origin": "Shanghai", "origin_country": "China", "destination": "Jeddah"}
    fields |= {"destination_country": "Saudi Arabia", **kw}
    row = shipments.create(db, fields=fields, actor=SYSTEM, **links)
    db.commit()
    return row


COST = [{"label": "Ocean freight", "amount": 1850.0}, {"label": "THC", "amount": 600.0}]


def job(db, who, lines=None, currency="USD", **kw):
    lines = COST if lines is None else lines
    total = sum(x["amount"] for x in lines)
    return shipment(db, partner=who, cost_lines=lines, cost_total=total, currency=currency, **kw)


def bill(db, who, lines, number="INV-1", currency="USD", **kw):
    lines = [{"label": a, "amount": b} for a, b in lines]
    row = invoices.create(
        db, partner=who, number=number, currency=currency, lines=lines, source="user", actor=SYSTEM, **kw
    )
    db.commit()
    return row


def stored(db, name="file.pdf", **kw):
    row = files.store(db, filename=name, data=b"%PDF-1.4 x", content_type="application/pdf", source="user")
    for key, value in kw.items():
        setattr(row, key, value)
    db.commit()
    return row


def quote(db, ref="Q-1001", **kw):
    fields = {"mode": "sea", "origin": "Shanghai", "destination": "Jeddah", "contact_name": "Sara Khan"}
    row = m.Quote(ref=ref, **{**fields, **kw})
    db.add(row)
    db.commit()
    return row


def offer(db, q, who, total=2450.0, currency="USD", **kw):
    lines = kw.pop("lines", [{"label": "Ocean freight", "amount": total}])
    row = m.Offer(quote_id=q.id, partner_id=who.id, total=total, currency=currency, lines=lines, **kw)
    db.add(row)
    db.commit()
    db.refresh(q)
    return row


def save_company(db, **kw):
    settings_store.save_company(db, settings_store.company(db).model_copy(update=kw))
    db.commit()


def step(row, code):
    return next(x for x in row.milestones if x.code == code)


def slot(row, doc_type):
    return next(x for x in row.documents if x.doc_type == doc_type)


@pytest.fixture
def reader(monkeypatch):
    """Stands in for app.ai.documents. Set .doc_type and .extracted to what the document "says"."""
    fake = types.ModuleType("app.ai.documents")
    fake.doc_type, fake.confidence, fake.extracted = None, 0.95, {}

    def analyse(db, file, *, thread_id=None):
        file.doc_type, file.doc_confidence, file.extracted = fake.doc_type, fake.confidence, dict(fake.extracted)

    fake.analyse = analyse
    import app.ai

    monkeypatch.setitem(sys.modules, "app.ai.documents", fake)
    monkeypatch.setattr(app.ai, "documents", fake, raising=False)
    return fake
