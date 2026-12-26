from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.domain import models as m
from app.domain.events import SYSTEM, Actor
from app.main import app
from app.services import invoices, shipments
from tests import ops
from tests.conftest import make_user

API = "/api/v1/invoices"


def kinds(row):
    return [f["kind"] for f in row.findings]


def test_same_charges_under_other_names(db):
    who = ops.partner(db)
    lines = [
        {"label": "Ocean freight", "amount": 1850.0},
        {"label": "THC", "amount": 300.0},
        {"label": "Documentation fee", "amount": 50.0},
        {"label": "BAF", "amount": 120.0},
        {"label": "Customs clearance", "amount": 200.0},
    ]
    row = ops.bill(
        db,
        who,
        [
            ("Sea Freight 1x40HC", 1850),
            ("Destination terminal handling charges", 300),
            ("Docs", 50),
            ("Fuel surcharge", 120),
            ("Customs brokerage", 200),
        ],
        shipment=ops.job(db, who, lines),
    )
    assert row.findings == []
    assert (row.expected_total, invoices.overcharge(row)) == (2520.0, 0.0)


def test_new_charge_and_too_much(db):
    who = ops.partner(db)
    row = ops.bill(db, who, [("Ocean freight", 2000), ("THC", 600), ("Congestion", 75.5)], shipment=ops.job(db, who))
    assert kinds(row) == ["amount", "new_charge"]
    assert (row.findings[0]["expected"], row.findings[0]["billed"]) == (1850.0, 2000.0)
    assert row.findings[0]["message"] == "Ocean freight: billed USD 2,000, agreed USD 1,850. USD 150 too much"
    assert (row.expected_total, invoices.overcharge(row)) == (2450.0, 225.5)


@pytest.mark.parametrize("billed,found", [(1887.00, []), (1887.01, ["amount"]), (1500, [])])
def test_tolerance_is_two_percent(db, billed, found):
    who = ops.partner(db)
    row = ops.bill(db, who, [("Ocean freight", billed)], shipment=ops.job(db, who))
    assert kinds(row) == found


def test_part_invoices_add_up(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    first = ops.bill(db, who, [("Ocean freight", 1000)], "A-1", shipment=job)
    second = ops.bill(db, who, [("Ocean freight", 850), ("THC", 600)], "A-2", shipment=job)
    assert first.findings == second.findings == []
    third = ops.bill(db, who, [("Ocean freight", 200)], "A-3", shipment=job)
    assert kinds(third) == ["amount"]
    assert "USD 1,850 was already billed" in third.findings[0]["message"]
    assert (third.expected_total, invoices.overcharge(third)) == (0.0, 200.0)


def test_equal_halves_are_not_duplicates(db):
    who = ops.partner(db)
    job = ops.job(db, who, [{"label": "Freight", "amount": 2000.0}])
    assert ops.bill(db, who, [("Freight", 1000)], "H-1", shipment=job).findings == []
    assert ops.bill(db, who, [("Freight", 1000)], "H-2", shipment=job).findings == []
    assert kinds(ops.bill(db, who, [("Freight", 1000)], "H-3", shipment=job)) == ["duplicate"]


def test_one_figure_for_everything(db):
    who = ops.partner(db)
    assert ops.bill(db, who, [("Total as agreed", 2450)], "T-1", shipment=ops.job(db, who)).findings == []
    row = ops.bill(db, who, [("Total as agreed", 2600)], "T-2", shipment=ops.job(db, who))
    assert kinds(row) == ["amount"] and invoices.overcharge(row) == 150.0
    # Agreed as one price, billed in parts.
    job = ops.job(db, who, [{"label": "All-in rate", "amount": 2450.0}])
    assert ops.bill(db, who, [("Freight", 2000), ("THC", 400), ("Docs", 50)], "T-3", shipment=job).findings == []


def test_duplicates(db):
    who, other = ops.partner(db), ops.partner(db, "Red Sea")
    job = ops.job(db, who)
    lines = [("Ocean freight", 1850), ("THC", 600)]
    ops.bill(db, who, lines, "INV-001", shipment=job)
    again = ops.bill(db, who, lines, "inv 001", shipment=job)
    assert kinds(again) == ["duplicate"] and invoices.overcharge(again) == 2450.0
    assert kinds(ops.bill(db, who, lines, "INV-777", shipment=job)) == ["duplicate"]
    assert ops.bill(db, other, [("Storage", 10)], "INV-001").findings == []
    assert shipments.to_out(db, job).billed_total == 2450.0


def test_corrected_invoice_after_a_dispute(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    wrong = ops.bill(db, who, [("Ocean freight", 2600), ("THC", 600)], "D-1", shipment=job)
    invoices.update(db, wrong, {"status": "disputed"}, SYSTEM)
    assert ops.bill(db, who, [("Ocean freight", 1850), ("THC", 600)], "D-1", shipment=job).findings == []


def test_currency(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    ops.save_company(db, exchange_rates={"AED": 0.25})
    row = ops.bill(db, who, [("Freight", 7400), ("THC", 2400)], "C-1", "AED", shipment=job)
    assert (row.findings, row.expected_total) == ([], 9800.0)
    row = ops.bill(db, who, [("Freight", 100)], "C-2", "JPY", shipment=job)
    assert kinds(row) == ["currency"] and row.expected_total is None


def test_nothing_to_compare_with(db):
    who, other = ops.partner(db), ops.partner(db, "Red Sea")
    assert ops.bill(db, who, [("Storage", 10)], "N-1").expected_total is None
    assert ops.bill(db, who, [("Storage", 10)], "N-2", shipment=ops.shipment(db)).findings == []
    stranger = ops.bill(db, other, [("Storage", 10)], "N-3", shipment=ops.job(db, who))
    assert kinds(stranger) == ["new_charge"] and "Gulf Line" not in str(stranger.findings)


def test_due_date_from_payment_terms(db):
    who = ops.partner(db, payment_terms_days=30)
    row = ops.bill(db, who, [("Freight", 1)], issued_on=ops.days(-2))
    assert row.due_on == ops.days(28)
    assert ops.bill(db, who, [("Freight", 1)], "X", due_on=ops.days(3)).due_on == ops.days(3)


def test_changes_are_checked_again(client, db):
    who = ops.partner(db)
    job = ops.job(db, who)
    lines = [{"label": "Ocean freight", "amount": 1850}, {"label": "Congestion", "amount": 100}]
    body = {"number": "E-1", "partner_id": who.id, "currency": "USD", "lines": lines}
    out = client.post(API, json=body).json()
    assert (out["findings"], out["expected_total"], out["total"]) == ([], None, 1950)
    url = f"{API}/{out['id']}"
    out = client.patch(url, json={"shipment_id": job.id}).json()
    assert [f["kind"] for f in out["findings"]] == ["new_charge"] and out["overcharge"] == 100
    assert out["expected_lines"] == [{**line, "ref": None} for line in ops.COST]
    later = ops.bill(db, who, [("Ocean freight", 1850)], "E-2", shipment=job)
    assert later.findings
    out = client.patch(url, json={"lines": [{"label": "THC", "amount": 600}]}).json()
    assert out["findings"] == [] and out["total"] == 600
    db.refresh(later)
    assert later.findings == []  # no longer billed twice
    assert client.patch(url, json={"shipment_id": 999}).status_code == 400
    assert client.patch(url, json={"lines": []}).status_code == 400
    assert client.patch(url, json={"shipment_id": None}).json()["shipment"] is None


def test_status_steps(client, db):
    row = ops.bill(db, ops.partner(db), [("Freight", 10)])
    url = f"{API}/{row.id}"

    def to(status):
        return client.patch(url, json={"status": status})

    assert to("disputed").json()["status"] == "disputed"
    assert to("paid").status_code == 409
    assert to("approved").status_code == 200
    assert to("paid").json()["paid_at"]
    assert client.patch(url, json={"lines": [{"label": "x", "amount": 1}]}).status_code == 409
    assert to("disputed").status_code == 409
    assert to("approved").json()["paid_at"] is None


def test_dispute_lists_each_difference(db, owner):
    who = ops.partner(db, contact_name="Ravi")
    row = ops.bill(db, who, [("Ocean freight", 2000), ("THC", 600), ("Congestion", 75)], shipment=ops.job(db, who))
    item = invoices.dispute(db, row, owner)
    assert (item.status, item.kind, item.to_emails, item.send_at) == ("pending", "invoice_dispute", [who.email], None)
    assert item.invoice_id == row.id and row.status == "disputed"
    for text in (
        "Hello Ravi",
        "billed USD 2,000, we expected USD 1,850. Difference: USD 150",
        "Congestion",
        "USD 2,450",
    ):
        assert text in item.body
    assert invoices.dispute(db, row, owner).id == item.id
    clean = ops.bill(db, who, [("Freight", 5)], "OK-1")
    with pytest.raises(Exception) as error:
        invoices.dispute(db, clean, owner)
    assert error.value.status_code == 409


def test_list_filters(client, db):
    who = ops.partner(db)
    ops.bill(db, who, [("Congestion", 100)], "BAD_1", shipment=ops.job(db, who))
    ops.bill(db, ops.partner(db, "Red Sea"), [("Freight", 1)], "GOOD-1")

    def numbers(**params):
        page = client.get(API, params=params).json()
        assert page["total"] == len(page["items"])
        return [i["number"] for i in page["items"]]

    assert numbers() == ["GOOD-1", "BAD_1"]
    assert numbers(flagged=True) == ["BAD_1"] == numbers(q="D_1") == numbers(partner_id=who.id)
    assert numbers(q="red sea") == ["GOOD-1"] and numbers(status="paid") == []


def test_viewer_cannot_change(db):
    viewer = make_user(db, "viewer", "v@example.com")
    c = TestClient(app, headers={"Authorization": f"Bearer {security.issue_token(db, viewer, 1)}"})
    row = ops.bill(db, ops.partner(db), [("Freight", 1)])
    assert c.get(f"{API}/{row.id}").status_code == 200
    assert c.patch(f"{API}/{row.id}", json={"status": "paid"}).status_code == 403
    assert c.post(f"{API}/{row.id}/dispute").status_code == 403


def test_history(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    row = ops.bill(db, who, [("Ocean freight", 2000)], shipment=job)
    invoices.update(db, row, {"due_on": ops.today() + timedelta(days=1)}, Actor("user", "Mia"))
    texts = [e.text for e in db.query(m.Event).filter_by(entity_type="invoice", entity_id=row.id)]
    assert texts[0] == "Invoice INV-1 from Gulf Line: USD 2,000, USD 150 over the agreed rate"
    assert texts[1].startswith("Due on")


def test_another_vendor_on_the_job_means_another_check(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    row = ops.bill(db, who, [("Ocean freight", 1850)], shipment=job)
    shipments.update(db, job, {"partner_id": ops.partner(db, "Red Sea").id}, SYSTEM)
    assert kinds(row) == ["new_charge"]


def test_dispute_route(client, db):
    pytest.importorskip("app.services.threads")
    who = ops.partner(db)
    row = ops.bill(db, who, [("Ocean freight", 2000)], shipment=ops.job(db, who))
    out = client.post(f"{API}/{row.id}/dispute").json()
    assert (out["status"], out["kind"]) == ("pending", "invoice_dispute")
    assert client.get(f"{API}/{row.id}").json()["status"] == "disputed"
