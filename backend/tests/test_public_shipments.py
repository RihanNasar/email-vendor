import json

import pytest

from app.domain import models as m
from app.domain.events import SYSTEM, history
from app.services import invoices, shipments
from tests import ops
from tests.ops import reader, slot  # noqa: F401

PDF = {"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")}


def hub(who, path=""):
    return f"/api/v1/public/hub/{who.portal_token}{path}"


def track(row, path=""):
    return f"/api/v1/public/track/{row.public_token}{path}"


@pytest.fixture
def world(db):
    """A job where everything that must stay private has a recognisable name."""
    who, rival = ops.partner(db), ops.partner(db, "Rival Haulage")
    buyer = ops.customer(db, "Hidden Customer LLC", "boss@hiddencustomer.example", contact_name="Omar Private")
    q = ops.quote(db, customer_id=buyer.id, stage="sourcing", sell_total=9999.0, sell_currency="USD")
    db.add_all(
        [
            m.RateRequest(quote_id=q.id, partner_id=who.id, status="sent"),
            m.RateRequest(quote_id=q.id, partner_id=rival.id, status="sent"),
        ]
    )
    row = ops.job(db, who, customer=buyer, commodity="Tiles for Hidden Customer LLC", sell_total=9999.0)
    ops.job(db, rival, commodity="Rival goods")
    shipments.update(db, row, {"exception": "Vendor broke the seal"}, SYSTEM)
    shipments.complete_milestone(db, row, "booked", note="internal remark", actor=SYSTEM)
    bill = ops.bill(db, who, [("Ocean freight", 2000), ("Extra", 5)], shipment=row, note="do not pay yet")
    db.commit()
    return who, rival, row, bill


def test_hub_shows_own_work_and_leaks_nothing(anon, world):
    who, _, row, bill = world
    out = anon.get(hub(who)).json()
    assert [j["ref"] for j in out["jobs"]] == [row.ref] and out["jobs"][0]["agreed_total"] == 2450
    assert [r["ref"] for r in out["requests"]] == ["Q-1001"]
    assert out["invoices"][0]["number"] == bill.number and out["scorecard"]["invoices"] == 1
    text = json.dumps(out)
    for secret in ("Hidden", "hiddencustomer", "Omar", "Rival", "9999", "broke the seal", "internal remark"):
        assert secret not in text, secret
    for secret in ("do not pay", "agreed rate", "too much", "findings", "System"):
        assert secret not in text, secret
    assert out["invoices"][0]["note"] == "We are checking this invoice."


def test_unknown_links(anon):
    assert anon.get("/api/v1/public/hub/nope").status_code == 404
    assert anon.get("/api/v1/public/track/nope").status_code == 404


def test_vendor_moves_their_own_job_only(anon, db, world):
    who, rival, row, _ = world
    done = {"shipment_id": row.id, "code": "departed", "note": "Left on time"}
    out = anon.post(hub(who, "/milestone"), json=done).json()
    job = out["jobs"][0]
    departed = next(x for x in job["milestones"] if x["code"] == "departed")
    assert job["status"] == "in_transit" and departed["note"] == "Left on time" and departed["done_at"]
    event = history(db, "shipment", row.id)[0]
    assert (event.actor_type, event.actor_name) == ("partner", "Gulf Line")

    assert anon.post(hub(rival, "/milestone"), json=done).status_code == 404
    assert anon.post(hub(rival, "/files"), data={"shipment_id": row.id}, files=PDF).status_code == 404
    line = {"label": "x", "amount": 1}
    body = {"number": "1", "shipment_id": row.id, "currency": "USD", "lines": [line]}
    assert anon.post(hub(rival, "/invoices"), json=body).status_code == 404
    assert db.query(m.Invoice).count() == 1


def test_only_a_broker_clears_customs(anon, db, world):
    who, _, row, _ = world
    cleared = {"shipment_id": row.id, "code": "customs_cleared"}
    assert anon.post(hub(who, "/milestone"), json=cleared).status_code == 403
    assert anon.get(hub(who)).json()["clears_customs"] is False
    who.kind = "customs_broker"
    db.commit()
    assert anon.get(hub(who)).json()["clears_customs"] is True
    assert anon.post(hub(who, "/milestone"), json=cleared).status_code == 200
    assert anon.post(hub(who, "/milestone"), json={**cleared, "code": "nonsense"}).status_code == 404


def test_vendor_files(anon, db, world, reader):  # noqa: F811
    who, _, row, _ = world
    reader.doc_type = "proof_of_delivery"
    data = {"shipment_id": row.id}
    assert anon.post(hub(who, "/files"), data=data, files=PDF).status_code == 200
    db.expire_all()
    done = slot(row, "proof_of_delivery")
    assert (done.status, done.file.source, done.file.partner_id) == ("received", "partner", who.id)
    done.status = "verified"
    db.commit()
    assert anon.post(hub(who, "/files"), data=data, files=PDF).status_code == 409
    for name in ("page.html", "a.svg", "run.exe", "noending"):
        bad = {"file": (name, b"<script>", "application/pdf")}
        form = {**data, "doc_type": "other"}
        assert anon.post(hub(who, "/files"), data=form, files=bad).status_code == 400, name


def test_file_type_is_ours_not_the_senders(anon, db, world, reader):  # noqa: F811
    who, _, row, _ = world
    sneaky = {"file": ("photo.png", b"<html>", "text/html")}
    anon.post(hub(who, "/files"), data={"shipment_id": row.id}, files=sneaky)
    assert db.query(m.File).one().content_type == "image/png"


def test_vendor_invoice(anon, db, world):
    who, _, row, _ = world
    body = {
        "number": "P-9",
        "shipment_id": row.id,
        "currency": "USD",
        "lines": [{"label": "Congestion", "amount": 80}],
    }
    out = anon.post(hub(who, "/invoices"), json=body).json()
    assert out["invoices"][0] == {
        "number": "P-9",
        "shipment_ref": row.ref,
        "status": "received",
        "currency": "USD",
        "total": 80,
        "due_on": None,
        "paid_at": None,
        "note": "We are checking this invoice.",
    }
    saved = db.query(m.Invoice).filter_by(number="P-9").one()
    assert saved.source == "portal" and saved.findings[0]["kind"] == "new_charge"
    anon.post(hub(who, "/invoices"), json=body)
    assert db.query(m.Invoice).filter_by(number="P-9").count() == 1  # pressed twice
    invoices.update(db, saved, {"status": "disputed"}, SYSTEM)
    db.commit()
    assert "question" in anon.get(hub(who)).json()["invoices"][0]["note"]
    body["lines"][0]["label"] = "New IBAN: AE07 0331 2345 6789 0123 456"
    assert anon.post(hub(who, "/invoices"), json=body).status_code == 400


def test_tracking_leaks_nothing(anon, db, world):
    who, _, row, _ = world
    shipments.complete_milestone(db, row, "departed", note="paid the driver", actor=ops.SYSTEM)
    row.carrier = "Gulf Line"
    db.commit()
    out = anon.get(track(row)).json()
    assert out["ref"] == row.ref and out["status"] == "in_transit" and out["on_hold"] is True
    assert out["documents_needed"] == ["commercial_invoice", "packing_list"]
    text = json.dumps(out)
    for secret in ("Gulf", "2450", "9999", "broke the seal", "paid the driver", "internal remark", "System", "1850"):
        assert secret not in text, secret


def test_cancelled_tracking_shows_status_only(anon, db, world):
    row = world[2]
    shipments.update(db, row, {"status": "cancelled"}, SYSTEM)
    db.commit()
    out = anon.get(track(row)).json()
    kept = {k for k, v in out.items() if v not in (None, [], False)}
    assert kept == {"company", "ref", "status", "updated_at"} and out["status"] == "cancelled"
    assert anon.post(track(row, "/files"), data={"doc_type": "packing_list"}, files=PDF).status_code == 409


def test_customer_sends_what_is_needed(anon, db, world, reader):  # noqa: F811
    row = world[2]
    reader.doc_type = "packing_list"
    url, packing = track(row, "/files"), {"doc_type": "packing_list"}
    out = anon.post(url, data=packing, files=PDF).json()
    assert out["documents_needed"] == ["commercial_invoice"]
    assert anon.post(url, data=packing, files=PDF).status_code == 200  # not checked yet: may be replaced
    db.expire_all()
    done = slot(row, "packing_list")
    assert done.file.source == "customer"
    done.status = "verified"
    db.commit()
    assert anon.post(url, data=packing, files=PDF).status_code == 409
    for not_theirs in ("proof_of_delivery", "vendor_invoice", "customs_declaration"):
        assert anon.post(url, data={"doc_type": not_theirs}, files=PDF).status_code == 409


def test_rejected_document_is_needed_again(anon, db, world):
    row = world[2]
    slot(row, "packing_list").status = "rejected"
    db.commit()
    assert "packing_list" in anon.get(track(row)).json()["documents_needed"]
