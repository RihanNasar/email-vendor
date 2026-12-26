"""From a delivered job to the money: our invoices to customers."""

import io
from datetime import date, timedelta

import pytest
from pypdf import PdfReader

from app.core.db import utcnow
from app.domain import models as m
from app.domain import settings_store
from app.domain.events import SYSTEM
from app.mail import sender
from app.services import invoices, quotes, receivables, shipments
from tests import ops
from tests.conftest import make_user, sign_in

API = "/api/v1/customer-invoices"


@pytest.fixture
def us(db, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "mail_transport", "console")
    mine = {
        "company_name": "Fortune Freight", "address": "Office 4, Dubai", "tax_number": "100200300", "tax_pct": 5,
        "payment_details": "Emirates Bank\nIBAN AE07 0331 2345 6789 0123 456", "signature_name": "Layla",
    }  # fmt: skip
    settings_store.save_company(db, settings_store.company(db).model_copy(update=mine))
    db.commit()


@pytest.fixture
def job(db, us):
    """Won at 2,450 with one vendor at 2,000, and delivered."""
    sara, line = ops.customer(db, billing_address="PO Box 7, Jeddah", tax_number="3001"), ops.partner(db)
    fields = {"origin": "Shanghai", "destination": "Jeddah", "mode": "sea", "commodity": "Tiles"}
    quote = quotes.create_quote(
        db, fields=fields, meta={}, contact_name="Sara Khan", contact_email=sara.email, customer=sara, actor=SYSTEM
    )
    quote.sell_lines = [{"label": "Ocean freight", "amount": 2100.0}, {"label": "Handling", "amount": 350.0}]
    quote.sell_total, quote.sell_currency, quote.stage = 2450.0, "USD", "won"
    row = shipments.create_from_quote(db, quote, SYSTEM)
    row.partner, row.cost_lines, row.cost_total, row.currency = line, ops.COST[:1], 1850.0, "USD"
    row.status, row.delivered_at, row.customer_ref = "delivered", utcnow(), "PO-77"
    db.commit()
    return row


def make(client, job):
    made = client.post(API, json={"shipment_id": job.id})
    assert made.status_code == 200, made.text
    return made.json()


def out(client, bill, **body):
    sent = client.post(f"{API}/{bill['id']}/send", json=body)
    assert sent.status_code == 200, sent.text
    return sent.json()


def leave(db):
    for item in db.query(m.OutboxItem).filter_by(status="scheduled"):
        item.send_at = utcnow() - timedelta(seconds=1)
    db.commit()
    count = sender.deliver_due(db)
    db.expire_all()
    return count


def test_from_job_to_money(client, anon, db, job):
    draft = make(client, job)
    assert (draft["number"], draft["status"], draft["subtotal"], draft["tax_amount"], draft["total"]) == (
        None, "draft", 2450, 122.5, 2572.5,
    )  # fmt: skip
    assert draft["bill_to"] == "Al Noor Trading\nPO Box 7, Jeddah\nTax no. 3001" and draft["reference"] == "PO-77"
    assert make(client, job)["id"] == draft["id"]  # asked twice
    item = out(client, draft)
    assert item["status"] == "scheduled" and [f["filename"] for f in item["files"]] == ["INV-1001.pdf"]
    assert leave(db) == 1
    bill = client.get(f"{API}/{draft['id']}").json()
    assert (bill["number"], bill["status"], bool(bill["sent_at"]), bill["overdue"]) == ("INV-1001", "open", True, False)
    assert date.fromisoformat(bill["due_on"]) == utcnow().date() + timedelta(days=30)

    token = bill["public_url"].rsplit("/", 1)[-1]
    page = anon.get(f"/api/v1/public/invoice/{token}").json()
    assert (page["total"], page["status"], page["tax_number"]) == (2572.5, "open", "100200300")
    assert "IBAN" in page["payment_details"] and "Gulf Line" not in str(page) and "1850" not in str(page)
    paper = PdfReader(io.BytesIO(anon.get(page["pdf_url"]).content)).pages[0].extract_text()
    for text in ("INV-1001", "Al Noor Trading", "2,572.50", "VAT 5%", "IBAN AE07", "PO-77"):
        assert text in paper, text
    assert client.get(f"{API}/{draft['id']}").json()["viewed_at"]

    paid = client.post(f"{API}/{draft['id']}/paid", json={}).json()
    assert paid["status"] == "paid" and paid["paid_on"]
    assert anon.get(f"/api/v1/public/invoice/{token}").json()["status"] == "paid"


def test_a_draft_is_nobodys_business(client, anon, db, job):
    make(client, job)
    token = db.query(m.CustomerInvoice).one().public_token
    assert anon.get(f"/api/v1/public/invoice/{token}").status_code == 404
    assert anon.get("/api/v1/public/invoice/guess").status_code == 404


def test_numbers_have_no_gaps_and_are_final(client, db, job):
    first = make(client, job)
    assert client.delete(f"{API}/{first['id']}").status_code == 200
    second = make(client, job)
    out(client, second)
    changed = client.patch(f"{API}/{second['id']}", json={"lines": [{"label": "x", "amount": 1}]})
    assert changed.status_code == 409 and client.delete(f"{API}/{second['id']}").status_code == 409
    again = client.post(f"{API}/{second['id']}/send", json={})
    assert again.status_code == 409  # it is on its way
    assert client.post(f"{API}/{second['id']}/cancel", json={"reason": "Wrong price"}).json()["status"] == "void"
    third = make(client, job)
    assert third["id"] != second["id"] and third["subtotal"] == 2450
    leave(db)
    out(client, third)
    numbers = [x["number"] for x in client.get(API).json()["items"]]
    assert sorted(numbers) == ["INV-1001", "INV-1002"]


def test_taken_back_it_keeps_its_number(client, db, job):
    bill = make(client, job)
    item = out(client, bill)
    client.post(f"/api/v1/outbox/{item['id']}/undo")
    client.post(f"/api/v1/outbox/{item['id']}/dismiss")
    desk = client.get("/api/v1/desk").json()["items"]
    assert any(x["title"] == "INV-1001 for Al Noor Trading was not sent" for x in desk)
    out(client, bill)
    assert client.get(f"{API}/{bill['id']}").json()["number"] == "INV-1001"
    assert db.query(m.File).filter(m.File.filename == "INV-1001.pdf").count() == 1


def test_what_vendors_charged_on_top_is_not_forgotten(client, db, job):
    lines = [{"label": "Ocean freight", "amount": 1850.0}, {"label": "Storage", "amount": 180.0}]
    bill = invoices.create(
        db, partner=job.partner, number="GL-9", currency="USD", lines=lines, shipment=job, source="user", actor=SYSTEM
    )
    db.commit()
    assert make(client, job)["extras"] == []  # we may still refuse to pay it
    invoices.update(db, bill, {"status": "approved"}, SYSTEM)
    db.commit()
    draft = make(client, job)
    assert draft["extras"] == [{"label": "Storage", "amount": 180, "why": "On vendor bill GL-9, not in the price"}]
    more = [*draft["lines"], {"label": "Storage", "amount": 180}]
    after = client.patch(f"{API}/{draft['id']}", json={"lines": more}).json()
    assert after["extras"] == [] and after["subtotal"] == 2630
    assert after["profit"] == {"currency": "USD", "billed": 2630, "cost": 2030, "profit": 600, "expected": False}


def test_a_late_extra_gets_an_invoice_of_its_own(client, db, job):
    out(client, make(client, job))
    leave(db)
    second = make(client, job)
    assert (second["lines"], second["status"], second["currency"]) == ([], "draft", "USD")
    assert client.post(f"{API}/{second['id']}/send", json={}).status_code == 400  # nothing on it


def test_what_is_missing_is_said(client, db, job):
    settings_store.save_company(db, settings_store.company(db).model_copy(update={"payment_details": ""}))
    db.commit()
    bill = make(client, job)
    assert bill["settings_missing"] == ["your bank details"]
    refused = client.post(f"{API}/{bill['id']}/send", json={})
    assert refused.status_code == 400 and "where customers pay" in refused.json()["detail"]
    assert db.query(m.CustomerInvoice).one().number is None


def test_an_old_invoice_keeps_the_bank_it_had(client, anon, db, job):
    bill = make(client, job)
    out(client, bill)
    settings_store.save_company(db, settings_store.company(db).model_copy(update={"payment_details": "New Bank"}))
    db.commit()
    token = client.get(f"{API}/{bill['id']}").json()["public_url"].rsplit("/", 1)[-1]
    assert "Emirates Bank" in anon.get(f"/api/v1/public/invoice/{token}").json()["payment_details"]


def test_a_script_the_paper_cannot_show(client, db, job):
    bill = make(client, job)
    client.patch(f"{API}/{bill['id']}", json={"bill_to": "\u0634\u0631\u0643\u0629 \u0627\u0644\u0646\u0648\u0631"})
    item = out(client, bill)
    assert item["files"] == [] and "/p/invoice/" in item["body"]  # the page shows it


def late(db, client, job, days=5):
    bill = make(client, job)
    out(client, bill)
    leave(db)
    row = db.get(m.CustomerInvoice, bill["id"])
    row.issued_on, row.due_on = utcnow().date() - timedelta(days=days + 30), utcnow().date() - timedelta(days=days)
    db.commit()
    return row


def test_a_reminder_waits_for_a_person_and_stops_when_paid(client, db, job):
    row = late(db, client, job)
    options = {"after_days": 3, "repeat_days": 7, "max_reminders": 2}
    assert receivables.chase(db, **options) == 1 and receivables.chase(db, **options) == 0
    db.commit()
    item = db.query(m.OutboxItem).filter_by(kind="payment_reminder").one()
    assert (item.status, item.author) == ("pending", "payment_chaser") and "5 days ago" in item.body
    client.post(f"{API}/{row.id}/paid", json={})
    db.expire_all()
    assert item.status == "dismissed"
    assert receivables.chase(db, **options) == 0


def test_reminders_are_spaced_and_end(client, db, job):
    late(db, client, job)
    options = {"after_days": 3, "repeat_days": 7, "max_reminders": 2}
    for expected in (1, 1, 0):
        assert receivables.chase(db, **options) == expected
        db.commit()
        for item in db.query(m.OutboxItem).filter_by(kind="payment_reminder", status="pending"):
            client.post(f"/api/v1/outbox/{item.id}/approve")
        leave(db)
        assert receivables.chase(db, **options) == 0  # too soon
        for item in db.query(m.OutboxItem).filter_by(kind="payment_reminder"):
            item.sent_at -= timedelta(days=8)
        db.commit()


def test_not_late_means_no_reminder(client, db, job):
    bill = make(client, job)
    assert client.post(f"{API}/{bill['id']}/remind").status_code == 409
    row = late(db, client, job)
    first, second = client.post(f"{API}/{row.id}/remind").json(), client.post(f"{API}/{row.id}/remind").json()
    assert first["id"] == second["id"] and first["status"] == "pending"


def test_the_agent_prepares_and_does_not_insist(client, db, job):
    old, free = ops.shipment(db, sell_total=100), ops.shipment(db)
    old.status, old.delivered_at = "delivered", utcnow() - timedelta(days=40)
    free.status, free.delivered_at = "delivered", utcnow()
    db.commit()
    assert receivables.prepare_due(db) == 1 and receivables.prepare_due(db) == 0
    db.commit()
    row = db.query(m.CustomerInvoice).one()
    assert row.shipment_id == job.id not in (old.id, free.id)
    desk = client.get("/api/v1/desk").json()["items"]
    assert any(x["title"] == f"Invoice Al Noor Trading for {job.ref}" for x in desk)
    client.delete(f"{API}/{row.id}")
    assert receivables.prepare_due(db) == 0


def test_who_may(client, db, job):
    bill = make(client, job)
    seller = sign_in(db, make_user(db, "sales", "s@example.com"))
    assert seller.get(f"{API}/{bill['id']}").status_code == 200
    assert seller.post(f"{API}/{bill['id']}/send", json={}).status_code == 403
    accounts = sign_in(db, make_user(db, "accounts", "a@example.com"))
    item = out(accounts, bill)
    client.post(f"/api/v1/outbox/{item['id']}/undo")
    assert seller.post(f"/api/v1/outbox/{item['id']}/approve").status_code == 403


def test_owed_and_what_other_screens_show(client, db, job):
    row = late(db, client, job, days=45)
    owed = client.get(f"{API}/owed").json()
    assert (owed["open"], owed["overdue"], owed["over_30"], owed["overdue_count"]) == (2572.5, 2572.5, 2572.5, 1)
    assert client.get("/api/v1/reports").json()["owed"]["open"] == 2572.5
    assert [x["number"] for x in client.get(API, params={"view": "overdue"}).json()["items"]] == [row.number]
    assert client.get("/api/v1/search", params={"q": row.number}).json()[0]["type"] == "customer_invoice"
    shown = client.get(f"/api/v1/shipments/{job.id}").json()
    assert shown["customer_invoices"][0]["number"] == row.number and shown["profit"]["profit"] == 600
    assert shown["profit"]["expected"] is True


def test_the_books_hear_about_it_and_say_what_is_paid(client, anon, db, job):
    key = client.post("/api/v1/api-keys", json={"name": "ERP", "can_write": True}).json()["key"]
    head = {"Authorization": f"Bearer {key}"}
    bill = make(client, job)
    assert anon.get("/api/v1/system/customer-invoices", headers=head).json()["items"] == []
    out(client, bill)
    (seen,) = anon.get("/api/v1/system/customer-invoices", headers=head).json()["items"]
    assert (seen["number"], seen["shipment_ref"], seen["total"]) == ("INV-1001", job.ref, 2572.5)
    paid = anon.post(
        "/api/v1/system/customer-invoices/INV-1001/paid", headers=head, json={"paid_on": str(utcnow().date())}
    )
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert anon.post("/api/v1/system/customer-invoices/INV-9/paid", headers=head, json={}).status_code == 404


def test_cents(client, db, us):
    who = ops.customer(db)
    bill = client.post(API, json={"customer_id": who.id}).json()
    lines = [{"label": "A", "amount": 0.1}, {"label": "B", "amount": 0.2}, {"label": "C", "amount": 10.0}]
    after = client.patch(f"{API}/{bill['id']}", json={"lines": lines, "tax_pct": 5, "currency": "AED"}).json()
    assert (after["subtotal"], after["tax_amount"], after["total"], after["currency"]) == (10.3, 0.52, 10.82, "AED")
    minus = client.patch(f"{API}/{bill['id']}", json={"lines": [{"label": "A", "amount": -5}]}).json()
    assert minus["total"] < 0 and client.post(f"{API}/{bill['id']}/send", json={}).status_code == 400
