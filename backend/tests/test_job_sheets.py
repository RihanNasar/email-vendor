"""The Excel sheet a team keeps its jobs in, coming in and going out."""

import io
from datetime import date, datetime

import openpyxl
import pytest

from app.domain import models as m
from app.domain.events import SYSTEM
from app.services import invoices, shipments
from tests import ops
from tests.conftest import make_user, sign_in

HEAD = ["Job No", "Client Name", "POL", "POD", "MBL No.", "Container No", "ETD", "ETA", "Status", "Buying", "Remarks"]


def job(no="J-501", client="Acme Trading LLC", bl="MAEU123456789", box="MSKU1234565", eta=date(2027, 2, 20), **kw):
    row = [no, client, "Shanghai", "Jeddah", bl, box, date(2027, 1, 25), eta, "Booked", 1850, "call first"]
    for name, value in kw.items():
        row[HEAD.index(name.replace("_", " "))] = value
    return row


def book(*rows, head=HEAD, above=(), tab="Jobs 2027"):
    out = openpyxl.Workbook()
    page = out.active
    page.title = tab
    for row in (*above, head, *rows):
        page.append(row)
    data = io.BytesIO()
    out.save(data)
    return data.getvalue()


def look(client, data, name="jobs.xlsx"):
    return client.post("/api/v1/shipments/sheet", files={"file": (name, data, "application/octet-stream")})


def take(client, data, choice=None, name="jobs.xlsx"):
    seen = look(client, data, name)
    assert seen.status_code == 200, seen.text
    done = client.post(f"/api/v1/shipments/sheet/{seen.json()['file_id']}/apply", json=choice or {})
    assert done.status_code == 200, done.text
    return done.json()


def test_their_sheet_as_it_is(client, db):
    ops.partner(db, "Gulf Line")
    above = [["ACME FORWARDING, OPEN JOBS"], []]
    data = book(job(), job("J-502", bl="ONEY55512345", box=None, Status="On board"), above=above)
    seen = look(client, data).json()
    assert (seen["new"], seen["changed"], seen["skipped"], seen["problem"]) == (2, 0, 0, None)
    got = {c["title"]: c["field"] for c in seen["columns"]}
    assert (got["Job No"], got["POL"], got["Buying"], got["Remarks"]) == ("external_ref", "origin", "cost_total", None)
    assert db.query(m.Shipment).count() == 0  # only looked
    assert take(client, data) == {"created": 2, "updated": 0, "same": 0, "skipped": [], "left": 0}
    db.expire_all()
    one, two = db.query(m.Shipment).order_by(m.Shipment.id)
    assert (one.external_ref, one.customer.name, one.origin, one.eta, one.status) == (
        "J-501", "Acme Trading LLC", "Shanghai", date(2027, 2, 20), "booked",
    )  # fmt: skip
    assert (one.container_no, one.cost_total, two.status) == ("MSKU1234565", 1850, "in_transit")
    assert one.customer_id == two.customer_id
    assert take(client, data) == {"created": 0, "updated": 0, "same": 2, "skipped": [], "left": 0}


def test_an_old_cell_does_not_undo_what_the_line_said(client, db):
    take(client, book(job()))
    row = db.query(m.Shipment).one()
    shipments.update(db, row, {"eta": date(2027, 3, 2), "status": "in_transit"}, SYSTEM)
    db.commit()
    seen = look(client, book(job())).json()
    assert (seen["same"], seen["changed"]) == (1, 0)
    # Somebody typed a new date: that counts.
    data = book(job(eta=date(2027, 3, 5)))
    (change,) = look(client, data).json()["rows"]
    assert change["says"] == ["Arrival: 2 Mar 2027 → 5 Mar 2027"]
    take(client, data)
    db.expire_all()
    assert (row.eta, row.status) == (date(2027, 3, 5), "in_transit")


def test_an_empty_cell_empties_nothing(client, db):
    take(client, book(job()))
    assert take(client, book(job(bl=None, box=None, eta=None, Status=None)))["same"] == 1
    assert db.query(m.Shipment).one().bl_no == "MAEU123456789"


def test_our_own_download_comes_back(client, db):
    sara = ops.customer(db, "=1+1 Trading")
    row = ops.shipment(
        db, customer=sara, bl_no="MAEU1", eta=date(2027, 2, 1), partner=ops.partner(db), container_no="MSKU1234565"
    )
    other = ops.shipment(db, customer=sara, bl_no="MAEU2", eta=date(2027, 2, 1))
    got = client.get("/api/v1/shipments/sheet")
    assert got.status_code == 200
    file = openpyxl.load_workbook(io.BytesIO(got.content))
    page = file["Shipments"]
    heads = {c.value: c.column for c in page[1]}
    assert page.cell(2, heads["Customer"]).value == "=1+1 Trading" and page.cell(2, heads["Customer"]).data_type == "s"
    # In between the line moved both, and the person only wrote in one cell of the first.
    for x in (row, other):
        shipments.update(db, x, {"eta": date(2027, 2, 9)}, SYSTEM)
    db.commit()
    page.cell(2, heads["Vessel, flight or truck"]).value = "MSC ANNA 12W"
    data = io.BytesIO()
    file.save(data)
    seen = look(client, data.getvalue()).json()
    assert (seen["changed"], seen["same"], seen["new"]) == (1, 1, 0)
    take(client, data.getvalue())
    db.expire_all()
    assert (row.vessel, row.eta, other.eta) == ("MSC ANNA 12W", date(2027, 2, 9), date(2027, 2, 9))


def test_a_row_for_each_container(client, db):
    take(client, book(job(), job(box="TCLU7654321"), job(box="TCLU7654321")))
    assert db.query(m.Shipment).one().container_no == "MSKU1234565, TCLU7654321"


def test_rows_that_are_not_certain_are_left(client, db):
    ops.shipment(db, bl_no="SAME-1234")
    ops.shipment(db, bl_no="SAME-1234")
    head = ["BL No", "From", "To"]
    rows = [
        ["SAME-1234", "A", "B"],
        [None, "Shanghai", "Jeddah"],
        ["NEW-55512", "Shanghai", None],
        ["NEW-55513", "Shanghai", "Dammam"],
    ]
    done = take(client, book(*rows, head=head))
    assert done["created"] == 1
    assert [(x["row"], x["why"].split(",")[0]) for x in done["skipped"]] == [
        (2, "B/L or AWB SAME-1234 is on 2 shipments here"), (3, "No job number"), (4, "New here"),
    ]  # fmt: skip


def test_without_a_number_nothing_is_taken(client, db):
    seen = look(client, book(["Acme", "Shanghai", "Jeddah"], head=["Customer", "From", "To"])).json()
    assert "Without one" in seen["problem"]
    done = client.post(f"/api/v1/shipments/sheet/{seen['file_id']}/apply", json={})
    assert done.status_code == 400 and db.query(m.Shipment).count() == 0


def test_a_person_says_what_a_column_is_once(client, db):
    data = book(["X9-1001", "Shanghai", "Jeddah", "Acme"], head=["Zz", "From", "To", "Kunde"])
    seen = look(client, data).json()
    assert seen["problem"]
    choice = {"columns": {"0": "external_ref", "1": "origin", "2": "destination", "3": "customer"}}
    again = client.post(f"/api/v1/shipments/sheet/{seen['file_id']}/preview", json=choice).json()
    assert (again["problem"], again["new"]) == (None, 1)
    take(client, data, choice)
    assert db.query(m.Shipment).one().customer.name == "Acme"
    assert look(client, data).json()["same"] == 1  # remembered
    twice = {"columns": {"0": "origin", "1": "origin"}}
    assert client.post(f"/api/v1/shipments/sheet/{seen['file_id']}/preview", json=twice).status_code == 400


@pytest.mark.parametrize(
    "cells, first, sure, eta",
    [
        (["05/02/2027", "25/02/2027"], True, True, date(2027, 2, 5)),
        (["05/02/2027", "02/25/2027"], False, True, date(2027, 5, 2)),
        (["05/02/2027"], True, False, date(2027, 2, 5)),
        (["5 Feb 2027"], True, True, date(2027, 2, 5)),
        ([datetime(2027, 2, 5, 14, 0)], True, True, date(2027, 2, 5)),
        ([46058], True, True, date(2026, 2, 5)),
    ],
)
def test_dates(client, db, cells, first, sure, eta):
    data = book(
        *[[f"J-{i}", "Shanghai", "Jeddah", c] for i, c in enumerate(cells, 100)], head=["Job No", "From", "To", "ETA"]
    )
    seen = look(client, data).json()
    assert (seen["day_first"], seen["dates_sure"]) == (first, sure)
    take(client, data)
    assert db.query(m.Shipment).order_by(m.Shipment.id).first().eta == eta


def test_the_other_way_round_when_a_person_says_so(client, db):
    data = book(["J-1000", "Shanghai", "Jeddah", "05/02/2027"], head=["Job No", "From", "To", "ETA"])
    take(client, data, {"day_first": False})
    assert db.query(m.Shipment).one().eta == date(2027, 5, 2)


def test_csv_and_what_is_not_a_sheet(client, db):
    text = "Job No;Route;Status;Selling\nJ-77001;Jebel Ali - Riyadh;Delivered;AED 3,200\n"
    assert take(client, text.encode(), name="jobs.csv")["created"] == 1
    row = db.query(m.Shipment).one()
    assert (row.origin, row.destination, row.status) == ("Jebel Ali", "Riyadh", "delivered")
    assert (row.currency, row.sell_total) == ("AED", 3200)
    assert look(client, b"%PDF-1.4", "jobs.pdf").status_code == 400
    assert look(client, b"\xd0\xcf\x11\xe0 old", "jobs.xls").status_code == 400
    assert look(client, b"hello", "x.xlsx").status_code == 400


def test_the_cost_in_the_sheet_checks_the_bill(client, db):
    vendor = ops.partner(db, "Gulf Line")
    head = [*HEAD, "Agent"]
    take(client, book([*job(), "gulf line LLC"], head=head))
    row = db.query(m.Shipment).one()
    assert row.partner_id == vendor.id
    lines = [{"label": "Ocean freight", "amount": 2100.0}]
    bill = invoices.create(
        db, partner=vendor, number="B1", currency="USD", lines=lines, shipment=row, source="user", actor=SYSTEM
    )
    assert bill.findings and bill.expected_total == 1850


def test_who_may(client, db):
    seen = look(client, book(job())).json()
    accounts = sign_in(db, make_user(db, "accounts", "a@example.com"))
    assert look(accounts, book(job())).status_code == 403
    assert accounts.post(f"/api/v1/shipments/sheet/{seen['file_id']}/apply", json={}).status_code == 403
    assert accounts.get("/api/v1/shipments/sheet").status_code == 200
    other = client.post("/api/v1/files", files={"file": ("x.xlsx", book(job()), "x")}).json()["id"]
    assert client.post(f"/api/v1/shipments/sheet/{other}/apply", json={}).status_code == 404


def test_a_large_sheet_goes_in_steps(client, db, monkeypatch):
    from app.services import job_sheets

    monkeypatch.setattr(job_sheets, "MAX_SECONDS", -1)
    data = book(job(), job("J-502", bl="ONEY55512345", box=None))
    first = take(client, data)
    assert (first["created"], first["left"]) == (0, 2)
    monkeypatch.setattr(job_sheets, "MAX_SECONDS", 20)
    assert take(client, data)["created"] == 2
