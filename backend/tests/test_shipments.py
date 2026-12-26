import re
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core import security
from app.domain import models as m
from app.domain.events import SYSTEM, Actor, history
from app.main import app
from app.services import shipments
from tests import ops
from tests.conftest import make_user
from tests.ops import at, days, reader, slot, step  # noqa: F401

API = "/api/v1/shipments"


def codes(row):
    return [x.code for x in row.milestones]


def docs(row):
    return {x.doc_type: x.required for x in row.documents}


# --- Plan -------------------------------------------------------------------------------


def test_sea_plan_has_customs_and_bill_of_lading(db):
    row = ops.shipment(db, etd=date(2030, 1, 10), eta=date(2030, 2, 1))
    assert codes(row) == [
        "booked",
        "picked_up",
        "departed",
        "arrived",
        "customs_cleared",
        "out_for_delivery",
        "delivered",
    ]
    assert docs(row) == {
        "commercial_invoice": True,
        "packing_list": True,
        "bill_of_lading": True,
        "certificate_of_origin": False,
        "customs_declaration": True,
        "proof_of_delivery": True,
    }
    assert step(row, "departed").planned_on == date(2030, 1, 10)
    assert step(row, "arrived").planned_on == date(2030, 2, 1)
    assert step(row, "customs_cleared").planned_on > date(2030, 2, 1)


def test_air_uses_an_air_waybill(db):
    assert "air_waybill" in docs(ops.shipment(db, mode="air"))
    assert "bill_of_lading" not in docs(ops.shipment(db, mode="air"))


@pytest.mark.parametrize(
    "origin,destination,customs", [("UAE", "United Arab Emirates", False), ("UAE", "Oman", True), (None, None, True)]
)
def test_road_has_customs_only_across_a_border(db, origin, destination, customs):
    row = ops.shipment(db, mode="road", origin_country=origin, destination_country=destination)
    assert ("customs_cleared" in codes(row)) is customs
    assert ("customs_declaration" in docs(row)) is customs


def test_customs_and_supply_quotes_get_shorter_plans(db):
    broker = ops.shipment(db, quote=ops.quote(db, "Q-1", kind="customs"))
    goods = ops.shipment(db, quote=ops.quote(db, "Q-2", kind="supply"))
    assert codes(broker) == ["booked", "arrived", "customs_cleared", "delivered"]
    assert codes(goods) == ["booked", "departed", "delivered"]
    assert "customs_declaration" not in docs(goods)


def test_from_quote_copies_everything_once(db):
    ops.save_company(db, exchange_rates={"AED": 0.25})
    who, buyer = ops.partner(db), ops.customer(db)
    q = ops.quote(db, customer_id=buyer.id, weight_kg=1200.0, commodity="Tiles", sell_total=3000.0)
    lines = [{"label": "Freight", "amount": 8000.0}, {"label": "THC", "amount": 1000.0}]
    o = ops.offer(db, q, who, 9000.0, "AED", lines=lines, free_days=10, carrier="MSC")
    thread = m.Thread(subject="Rate please")
    db.add(thread)
    db.flush()
    q.selected_offer_id, q.thread_id = o.id, thread.id
    paper = ops.stored(db, "pl.pdf", quote_id=q.id, doc_type="packing_list")
    db.refresh(q)

    row = shipments.create_from_quote(db, q, SYSTEM)
    db.commit()
    assert (row.customer.id, row.partner.id, row.thread_id) == (buyer.id, who.id, thread.id)
    assert (row.weight_kg, row.commodity, row.free_days, row.carrier) == (1200.0, "Tiles", 10, "MSC")
    assert (row.currency, row.cost_total, row.cost_lines) == ("AED", 9000.0, lines)
    assert row.sell_total == 12000.0  # 3000 USD in the shipment's own currency
    assert thread.shipment_id == row.id
    assert slot(row, "packing_list").file_id == paper.id
    assert shipments.create_from_quote(db, q, SYSTEM).id == row.id


# --- Status and steps ----------------------------------------------------------------------


def test_status_follows_the_furthest_step_and_earlier_ones_stay_open(db):
    row = ops.shipment(db)
    shipments.complete_milestone(db, row, "booked", actor=SYSTEM)
    assert row.status == "booked"
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    assert row.status == "in_transit"
    assert step(row, "picked_up").done_at is None
    shipments.complete_milestone(db, row, "picked_up", actor=SYSTEM)
    assert row.status == "in_transit"


def test_arrival_starts_and_gate_out_stops_free_time(db):
    row = ops.shipment(db, free_days=5)
    shipments.complete_milestone(db, row, "arrived", done_at=at(-4), actor=SYSTEM)
    assert (row.status, row.free_time_from) == ("arrived", days(-4))
    shipments.complete_milestone(db, row, "out_for_delivery", done_at=at(-1), actor=SYSTEM)
    assert row.free_time_stopped_on == days(-1)
    shipments.complete_milestone(db, row, "delivered", done_at=at(0), actor=SYSTEM)
    assert row.free_time_stopped_on == days(-1)
    assert row.status == "delivered" and row.delivered_at.date() == days(0)


def test_free_time_set_by_hand_is_kept(db):
    row = ops.shipment(db, free_days=5, free_time_from=days(-10))
    shipments.complete_milestone(db, row, "arrived", actor=SYSTEM)
    assert row.free_time_from == days(-10)


def test_reopening_goes_back(client, db):
    row = ops.shipment(db)
    for code in ("departed", "arrived", "delivered"):
        shipments.complete_milestone(db, row, code, actor=SYSTEM)
    db.commit()
    url = f"{API}/{row.id}/milestones/"
    out = client.patch(f"{url}{step(row, 'delivered').id}", json={"done_at": None}).json()
    assert (out["status"], out["delivered_at"], out["free_time_stopped_on"]) == ("arrived", None, None)
    out = client.patch(f"{url}{step(row, 'arrived').id}", json={"done_at": None}).json()
    assert (out["status"], out["free_time_from"]) == ("in_transit", None)


def test_future_and_cancelled_steps_are_refused(db):
    row = ops.shipment(db)
    with pytest.raises(HTTPException) as error:
        shipments.complete_milestone(db, row, "departed", done_at=at(3), actor=SYSTEM)
    assert error.value.status_code == 400
    shipments.update(db, row, {"status": "cancelled"}, SYSTEM)
    with pytest.raises(HTTPException) as error:
        shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    assert error.value.status_code == 409


def test_status_by_hand_moves_the_steps(client, db):
    row = ops.shipment(db)
    url = f"{API}/{row.id}"

    def done(out):
        return [x["code"] for x in out["milestones"] if x["done_at"]]

    out = client.patch(url, json={"status": "delivered"}).json()
    assert done(out) == ["delivered"] and out["delivered_at"]
    out = client.patch(url, json={"status": "in_transit"}).json()
    assert done(out) == ["departed"] and out["delivered_at"] is None
    out = client.patch(url, json={"status": "customs"}).json()
    assert out["status"] == "customs" and done(out) == ["departed", "arrived"]
    assert out["free_time_from"] == days(0).isoformat()
    out = client.patch(url, json={"status": "planned"}).json()
    assert done(out) == [] and out["free_time_from"] is None


def test_customs_by_hand_survives_an_old_step_and_ends_when_cleared(db):
    row = ops.shipment(db)
    shipments.update(db, row, {"status": "customs"}, SYSTEM)
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    assert row.status == "customs"
    shipments.complete_milestone(db, row, "customs_cleared", actor=SYSTEM)
    assert row.status == "arrived"


# --- Free time ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "today,left,exposure",
    [
        (date(2026, 3, 1), 6, 0),
        (date(2026, 3, 7), 0, 0),  # the last free day
        (date(2026, 3, 8), -1, 100),
        (date(2026, 3, 10), -3, 300),
    ],
)
def test_free_time_days(today, left, exposure):
    row = m.Shipment(free_days=7, free_time_from=date(2026, 3, 1), demurrage_per_day=100.0, currency="USD")
    clock = shipments.free_time(row, today)
    assert (clock.last_free_day, clock.days_left, clock.exposure) == (date(2026, 3, 7), left, exposure)


def test_free_time_stops_and_unknowns():
    row = m.Shipment(free_days=7, free_time_from=date(2026, 3, 1), demurrage_per_day=100.0, currency="USD")
    row.free_time_stopped_on = date(2026, 3, 9)
    clock = shipments.free_time(row, date(2026, 5, 1))
    assert clock.stopped and clock.exposure == 200
    row.demurrage_per_day = None
    assert shipments.free_time(row, date(2026, 5, 1)).exposure is None
    row.free_days = None
    assert shipments.free_time(row) is None
    row.free_days = 0  # charged from the first day
    row.free_time_stopped_on, row.demurrage_per_day = None, 50.0
    assert shipments.free_time(row, date(2026, 3, 1)).exposure == 50


# --- Next step and attention ----------------------------------------------------------------------


def test_next_step(db):
    row = ops.shipment(db, etd=days(20), eta=days(40))
    assert shipments.next_step(row) == ("Confirm booking", days(17))
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    # Papers are due five days before arrival, which comes before the arrival itself.
    assert shipments.next_step(row) == ("Get commercial invoice and 3 more documents", days(35))
    for x in row.documents:
        x.status = "received"
    assert shipments.next_step(row) == ("Confirm arrival", days(40))
    row.exception = "HS code mismatch"
    assert shipments.next_step(row)[0] == "Solve: HS code mismatch"


def test_next_step_when_free_time_is_ending(db):
    row = ops.shipment(db, free_days=5, free_time_from=days(-2))
    row.status = "arrived"
    assert shipments.next_step(row) == (f"Move the box: free time ends {days(2):%A}", days(2))
    row.free_time_from = days(-6)
    assert shipments.next_step(row)[0] == "Move the box: 2 days past free time"


def test_attention(client, db):
    ops.shipment(db, etd=days(20), eta=days(40), commodity="fine")
    ops.shipment(db, etd=days(1), eta=days(40), commodity="overdue")  # should have been booked by now
    problem = ops.shipment(db, commodity="problem")
    shipments.update(db, problem, {"exception": "Held"}, SYSTEM)
    near = ops.shipment(db, commodity="papers", eta=days(3))
    shipments.complete_milestone(db, near, "departed", actor=SYSTEM)
    late = ops.shipment(db, commodity="late", eta=days(-1))
    shipments.complete_milestone(db, late, "departed", actor=SYSTEM)
    clock = ops.shipment(db, commodity="clock", free_days=3)
    shipments.complete_milestone(db, clock, "arrived", actor=SYSTEM)
    db.commit()
    page = client.get(API, params={"view": "attention"}).json()
    assert {x["commodity"] for x in page["items"]} == {"overdue", "problem", "papers", "late", "clock"}
    assert page["total"] == 5
    assert shipments.attention(late) == "eta_passed"


def test_proof_of_delivery_is_not_missing_from_day_one(db):
    row = ops.shipment(db)
    assert "proof_of_delivery" not in shipments.missing_documents(row)
    before = shipments.to_row(db, row)
    shipments.complete_milestone(db, row, "delivered", actor=SYSTEM)
    after = shipments.to_row(db, row)
    assert "proof_of_delivery" in shipments.missing_documents(row)
    assert (after.docs_missing, after.docs_required) == (before.docs_missing + 1, before.docs_required + 1)


# --- Container numbers and lookup ---------------------------------------------------------------------


def test_container_check():
    assert shipments.container_check("CSQU3054383") is True
    assert shipments.container_check("csqu 305438-3") is True
    assert shipments.container_check("CSQU3054384") is False
    assert shipments.container_check("12345") is None
    assert shipments.container_check(None) is None


def test_container_is_normalised_but_never_refused(client, db):
    row = ops.shipment(db)
    out = client.patch(f"{API}/{row.id}", json={"container_no": "csqu 305438-3 / tclu1234567"}).json()
    assert out["container_no"] == "CSQU3054383, TCLU1234567"
    out = client.patch(f"{API}/{row.id}", json={"container_no": "Truck 12"}).json()
    assert out["container_no"] == "TRUCK12"


def test_find_by_reference(db):
    a = ops.shipment(db, container_no="CSQU3054383", bl_no="MAEU 123456789", customer_ref="PO/2026/118")
    b = ops.shipment(db, booking_no="BK-778899", customer_ref="12")

    def find(text):
        row = shipments.find_by_reference(db, text)
        return row and row.id

    assert find(f"Where is {a.ref.lower()}?") == a.id
    assert find(f"Ref {a.ref}99") is None
    assert find("box CSQU 305438-3 please") == a.id
    assert find("B/L MAEU123456789") == a.id and find("bl maeu 123456789.") == a.id
    assert find("our PO/2026/118 is late") == a.id
    assert find("booking BK778899") == b.id
    assert find("we need 12 pallets") is None  # too short to mean anything
    assert find("BK-7788991") is None and find("XBK778899") is None
    assert find(f"{a.ref} and {b.ref}") is None
    assert find("") is None and find(None) is None


def test_a_reused_container_means_the_open_shipment(db):
    old = ops.shipment(db, container_no="CSQU3054383")
    new = ops.shipment(db, container_no="CSQU3054383")
    assert shipments.find_by_reference(db, "CSQU3054383") is None
    shipments.update(db, old, {"status": "delivered"}, SYSTEM)
    db.commit()
    assert shipments.find_by_reference(db, "CSQU3054383").id == new.id


# --- Documents ------------------------------------------------------------------------------------------


def test_attach_compares_with_the_shipment(db):
    row = ops.shipment(
        db,
        weight_kg=1000.0,
        container_no="CSQU3054383",
        bl_no="MAEU123",
        packages="20 pallets",
        consignee="Al Noor Trading LLC",
    )
    said = {
        "weight_kg": 1020,
        "container_no": "CSQU3054390",
        "bl_no": "MAEU-124",
        "packages": "18 pallets",
        "consignee": "Red Sea Imports",
    }
    done = shipments.attach_file(db, row, ops.stored(db, doc_type="bill_of_lading", extracted=said), actor=SYSTEM)
    assert done.status == "received"
    assert [i["field"] for i in done.issues] == ["Weight", "Container number", "B/L number", "Packages", "Consignee"]
    assert done.issues[0] == {"field": "Weight", "expected": "1,000 kg", "found": "1,020 kg"}
    assert "5 differences to check" in history(db, "shipment", row.id)[0].text


def test_attach_ignores_what_agrees(db):
    row = ops.shipment(
        db, weight_kg=1000.0, container_no="CSQU3054383, TCLU1234567", packages="20 pallets", consignee="Al Noor LLC"
    )
    said = {
        "weight_kg": "1,010 kg",  # exactly 1%
        "container_no": "csqu 3054383",
        "bl_no": "NEW1234",  # nothing on file to compare with
        "packages": "800 cartons",  # another unit says nothing about pallets
        "consignee": "AL NOOR L.L.C., Jeddah, Saudi Arabia",
    }
    file = ops.stored(db, doc_type="packing_list", extracted=said)
    assert shipments.attach_file(db, row, file, actor=SYSTEM).issues == []


def test_replacing_a_verified_document(db):
    row = ops.shipment(db)
    first, second = ops.stored(db, doc_type="packing_list"), ops.stored(db, doc_type="packing_list")
    done = shipments.attach_file(db, row, first, actor=SYSTEM)
    done.status = "verified"
    shipments.attach_file(db, row, first, actor=SYSTEM)
    assert done.status == "verified"  # the same mail read again changes nothing
    shipments.attach_file(db, row, second, actor=SYSTEM)
    db.commit()
    assert (done.status, done.file_id) == ("received", second.id)
    assert {f.id for f in shipments.to_out(db, row).files} == {first.id, second.id}


def test_other_files_are_kept_without_a_slot(db):
    row = ops.shipment(db)
    file = ops.stored(db)
    assert shipments.attach_file(db, row, file, actor=SYSTEM) is None
    assert file.shipment_id == row.id


def test_upload_and_slot_edits(client, db, reader):  # noqa: F811
    row = ops.shipment(db, weight_kg=500.0)
    reader.doc_type, reader.extracted = "packing_list", {"weight_kg": 900}
    out = client.post(f"{API}/{row.id}/files", files={"file": ("a.pdf", b"%PDF", "application/pdf")}).json()
    packing = next(d for d in out["documents"] if d["doc_type"] == "packing_list")
    assert packing["status"] == "received" and packing["issues"][0]["field"] == "Weight"
    assert packing["file"]["url"].startswith("/api/v1/files/")

    # Correcting the shipment settles the difference.
    out = client.patch(f"{API}/{row.id}", json={"weight_kg": 900}).json()
    assert next(d for d in out["documents"] if d["doc_type"] == "packing_list")["issues"] == []

    url = f"{API}/{row.id}/documents/{packing['id']}"
    assert client.patch(url, json={"status": "verified"}).json()["docs_missing"] == out["docs_missing"]
    out = client.patch(url, json={"file_id": None}).json()
    assert next(d for d in out["documents"] if d["id"] == packing["id"])["status"] == "missing"
    assert client.patch(url, json={"status": "verified"}).status_code == 409

    # Filed as one thing, recognised as another.
    form = {"doc_type": "commercial_invoice"}
    out = client.post(f"{API}/{row.id}/files", files={"file": ("b.pdf", b"%PDF")}, data=form).json()
    invoice = next(d for d in out["documents"] if d["doc_type"] == "commercial_invoice")
    assert invoice["issues"][0]["field"] == "Document type"


def test_a_file_from_another_shipment_cannot_be_borrowed(client, db):
    a, b = ops.shipment(db), ops.shipment(db)
    file = ops.stored(db, shipment_id=b.id)
    url = f"{API}/{a.id}/documents/{slot(a, 'packing_list').id}"
    assert client.patch(url, json={"file_id": file.id}).status_code == 409
    assert client.patch(url, json={"file_id": 9999}).status_code == 400


# --- Editing ---------------------------------------------------------------------------------------------


def test_eta_change_is_its_own_event_and_moves_the_plan(client, db):
    row = ops.shipment(db, etd=days(5), eta=days(20))
    hand_set = step(row, "delivered")
    hand_set.planned_on = days(50)
    db.commit()
    client.patch(f"{API}/{row.id}", json={"eta": days(25).isoformat(), "vessel": "MSC Anna"})
    events = client.get(f"{API}/{row.id}/events").json()
    moved = next(e for e in events if e["verb"] == "eta_changed")
    assert moved["text"] == f"ETA moved from {shipments.day(days(20))} to {shipments.day(days(25))}"
    assert next(e for e in events if e["verb"] == "updated")["text"] == "Vessel set to MSC Anna"
    db.expire_all()
    assert step(row, "arrived").planned_on == days(25)
    assert step(row, "delivered").planned_on == days(50)


def test_patch_only_touches_what_was_sent_and_null_clears(client, db):
    who = ops.partner(db)
    row = ops.shipment(db, partner=who, commodity="Tiles")
    out = client.patch(f"{API}/{row.id}", json={"exception": "Held at customs"}).json()
    assert out["exception_at"] and out["commodity"] == "Tiles"
    out = client.patch(f"{API}/{row.id}", json={"exception": None, "partner_id": None}).json()
    assert (out["exception"], out["exception_at"], out["partner"]) == (None, None, None)
    assert client.patch(f"{API}/{row.id}", json={"partner_id": 999}).status_code == 400
    assert client.patch(f"{API}/{row.id}", json={"carrier": "x" * 300}).status_code == 400
    bad = {"etd": days(10).isoformat(), "eta": days(1).isoformat()}
    assert client.patch(f"{API}/{row.id}", json=bad).status_code == 400


def test_changing_the_mode_changes_the_checklist_but_keeps_what_arrived(db):
    row = ops.shipment(db)
    shipments.attach_file(db, row, ops.stored(db, doc_type="certificate_of_origin"), actor=SYSTEM)
    shipments.complete_milestone(db, row, "booked", actor=SYSTEM)
    shipments.update(db, row, {"mode": "road", "destination_country": "China"}, SYSTEM)
    db.commit()
    assert "bill_of_lading" not in docs(row) and "certificate_of_origin" in docs(row)
    assert codes(row) == ["booked", "picked_up", "departed", "arrived", "out_for_delivery", "delivered"]
    assert [x.position for x in row.milestones] == list(range(6))
    assert step(row, "booked").done_at


# --- Emails ----------------------------------------------------------------------------------------------------


def test_customer_emails_say_only_what_a_customer_may_know(db):
    who = ops.partner(db, "Secret Carrier")
    row = ops.shipment(
        db, customer=ops.customer(db), partner=who, cost_total=1234.0, carrier="Secret Carrier", eta=days(4)
    )
    shipments.complete_milestone(db, row, "departed", note="driver paid 77", actor=Actor.partner(who))
    shipments.update(db, row, {"exception": "Vendor lost the papers"}, SYSTEM)
    for subject, body in (shipments.status_email(db, row), shipments.document_request_email(db, row)):
        text = subject + body
        assert row.public_token in body and row.ref in subject and "Sara Khan" in body
        assert not re.search(r"Secret|1234|1,234|lost the papers|paid 77", text)
    body = shipments.document_request_email(db, row)[1]
    assert "Commercial invoice" in body and "Packing list" in body
    assert "declaration" not in body and "lading" not in body  # not the customer's to send
    for name in ("commercial_invoice", "packing_list"):
        slot(row, name).status = "received"
    with pytest.raises(HTTPException):
        shipments.document_request_email(db, row)


def test_drafts_wait_for_a_person(db, owner):
    row = ops.shipment(db, customer=ops.customer(db))
    item = shipments.draft_to_customer(db, row, "document_request", owner)
    assert (item.status, item.send_at, item.to_emails) == ("pending", None, ["sara@alnoor.example"])
    assert shipments.draft_to_customer(db, row, "document_request", owner).id == item.id
    with pytest.raises(HTTPException) as error:
        shipments.draft_to_customer(db, ops.shipment(db), "status_update", owner)
    assert error.value.status_code == 409


# --- Lists and access ----------------------------------------------------------------------------------------------


def test_lists(client, db):
    buyer = ops.customer(db)
    late = ops.shipment(db, etd=days(30), customer=buyer)
    soon = ops.shipment(db, etd=days(10), commodity="100% cotton")
    gone = ops.shipment(db)
    shipments.update(db, gone, {"status": "delivered"}, SYSTEM)
    db.commit()

    def ids(**params):
        return [x["id"] for x in client.get(API, params=params).json()["items"]]

    assert ids() == [soon.id, late.id]
    assert ids(view="delivered") == [gone.id]
    assert ids(view="all") == [soon.id, late.id, gone.id]
    assert ids(view="all", limit=1, offset=2) == [gone.id]
    assert ids(view="all", limit=2, offset=1) == [late.id, gone.id]
    assert ids(q="noor") == [late.id] == ids(customer_id=buyer.id)
    assert ids(q="100%") == [soon.id] and ids(q="1_0") == []


def test_create_links_the_customer(client, db):
    body = {"origin": "Dubai", "mode": "air", "contact_email": "omar@newco.example", "contact_name": "Omar"}
    out = client.post(API, json=body).json()
    assert out["customer"]["name"] == "Newco" and out["ref"] == "S-1001" and out["owner"]["name"] == "Owner"
    assert client.post(API, json={"customer_id": 99}).status_code == 400
    assert client.get(f"{API}/999").status_code == 404


def test_viewer_cannot_change(db):
    viewer = make_user(db, "viewer", "v@example.com")
    c = TestClient(app, headers={"Authorization": f"Bearer {security.issue_token(db, viewer, 1)}"})
    row = ops.shipment(db)
    assert c.get(f"{API}/{row.id}").status_code == 200
    assert c.patch(f"{API}/{row.id}", json={"vessel": "x"}).status_code == 403
    assert c.post(API, json={}).status_code == 403
    assert TestClient(app).get(API).status_code == 401


def test_naive_and_aware_times(client, db):
    row = ops.shipment(db)
    url = f"{API}/{row.id}/milestones/{step(row, 'departed').id}"
    out = client.patch(url, json={"done_at": "2026-01-05T02:00:00+04:00"}).json()
    done = next(x for x in out["milestones"] if x["code"] == "departed")["done_at"]
    assert done == "2026-01-04T22:00:00Z"


def test_email_routes(client, db):
    pytest.importorskip("app.services.threads")
    row = ops.shipment(db, customer=ops.customer(db))
    for path, kind in (("request-documents", "document_request"), ("send-update", "status_update")):
        out = client.post(f"{API}/{row.id}/{path}").json()
        assert (out["status"], out["kind"], out["shipment"]["ref"]) == ("pending", kind, row.ref)


def test_upload_read_by_the_real_reader(client, db):
    """No AI key here, so this is the rule-based reading."""
    row = ops.shipment(db, weight_kg=1000.0, container_no="CSQU3054383")
    text = b"PACKING LIST\nContainer: TCLU1234568\nPackages: 20 pallets\nTotal gross weight: 1500 kg\n"
    out = client.post(f"{API}/{row.id}/files", files={"file": ("packing list.txt", text, "text/plain")}).json()
    packing = next(d for d in out["documents"] if d["doc_type"] == "packing_list")
    assert packing["status"] == "received"
    assert {i["field"] for i in packing["issues"]} == {"Weight", "Container number"}
