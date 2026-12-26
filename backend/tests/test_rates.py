import io
from datetime import date
from itertools import count

import openpyxl
import pytest

from app.automation import runner
from app.domain import models as m
from app.domain.events import SYSTEM
from app.services import insights, invoices, rate_reader, rates, shipments
from tests import ops
from tests.ops import days
from tests.test_mail import take_in

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def book(*tabs):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows, *hidden in tabs:
        sheet = wb.create_sheet(name)
        for row in rows:
            sheet.append(row)
        if hidden:
            sheet.sheet_state = "hidden"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


HEAD = ["POL", "POD", "20' GP", "40' GP", "40' HQ", "BAF 20", "BAF 40", "THC", "Docs per B/L", "T/T (days)", "Free time", "Agent code", "Remarks"]  # fmt: skip
SEA = book(
    ("FCL Q1", [
        ["GULF LINE SHIPPING"],
        ["Rates in USD"],
        [],
        HEAD,
        ["Shanghai / Ningbo", "Jeddah", 1050, 1700, 1850, 110, "USD 220", 180, 45, "22-25", 14, "X1", None],
        [None, "Dammam", "1,150", "1,820", "1.990,00", 110, 220, 180, 45, 28, 10, "X1", "Subject to GRI"],
        ["CNSZX", "JEBEL ALI", 900, None, "on request", 110, 220, "incl", 45, 20, 7, "X2", None],
        ["Hamburg", "Jeddah", "call us"],
        ["Detention after free time USD 80 per day. Non-stackable cargo on request."],
    ]),
    ("Surcharges", [
        ["Surcharge", "Amount", "Per", "Currency"],
        ["Congestion surcharge", 200, "container", "USD"],
        ["Telex release", 35, "B/L", "USD"],
        ["ISPS", "12 to 18", "container", "USD"],
    ]),
    ("Old", [["POL", "POD", "20GP"], ["Shanghai", "Jeddah", 1]], True),
)  # fmt: skip
AIR = b"Air rates EUR;;;;;;;\nOrigin;Destination;Min;N;+45;+100;+500;Fuel per kg;AWB fee\nBOM;DXB;60;2,10;1,85;1,60;1,45;0,30;25\n"


def lanes(reading, **want):
    return [r for r in reading.rows if all(r[k] == v for k, v in want.items())]


def sheet(db, who, data=SEA, name="Gulf Q1.xlsx", start=-60, end=60, use=True):
    file = m.File(filename=name, data=data, size=len(data), partner_id=who.id, source="user")
    db.add(file)
    db.flush()
    row = rates.add(db, who, file, source="user", actor=SYSTEM)
    row.valid_from, row.valid_until = days(start), days(end)
    if use:
        rates.update(db, row, {"status": "active"}, SYSTEM)
    db.commit()
    return row


# --- Reading ----------------------------------------------------------------------------------------


def test_a_messy_workbook():
    r = rate_reader.read(SEA, "q1.xlsx")
    assert {x["origin"] for x in r.rows} == {"Shanghai", "Ningbo", "Shenzhen"}
    (row,) = lanes(
        r, origin="Ningbo", destination="Dammam", equipment="40HC"
    )  # merged origin, "1.990,00", split places
    assert [(c["label"], c["amount"], c["per"], c["cell"]) for c in row["charges"]] == [
        ("Freight", 1990, "container", "E6"),
        ("BAF", 220, "container", "G6"),  # headed "BAF 40", and a high cube is a 40
        ("THC", 180, "container", "H6"),
        ("Docs", 45, "shipment", "I6"),
    ]
    assert (row["row"], row["transit_days"], row["free_days"], row["remarks"]) == (6, 28, 10, "Subject to GRI")
    (cheap,) = lanes(r, destination="Jebel Ali")
    assert cheap["equipment"] == "20" and "Included: THC" in cheap["remarks"]


def test_what_was_not_understood_is_said():
    r = rate_reader.read(SEA, "q1.xlsx")
    said = " | ".join(x["why"] for x in r.skipped)
    assert "Agent code" in said and '"call us" is not a price' in said
    assert [g["check"] for g in r.general if g["charges"][0]["label"] == "ISPS"] == ['"12 to 18" is not one amount']
    assert any("hidden" in n for n in r.notes) and any("Non-stackable" in n for n in r.notes)
    assert min(c["amount"] for x in r.rows for c in x["charges"]) > 1  # nothing from the hidden tab


def test_validity_from_the_small_print():
    r = rate_reader.read(
        b"Rates in USD valid from 1 Dec 2026 to 31 Mar 2027\nPOL,POD,20GP\nShanghai,Jeddah,900\n", "a.csv"
    )
    assert (r.valid_from, r.valid_until, r.currency) == (date(2026, 12, 1), date(2027, 3, 31), "USD")


def test_air_breaks_in_a_european_csv():
    (row,) = rate_reader.read(AIR, "air.csv").rows
    assert (row["mode"], row["origin"], row["destination"], row["minimum"]) == ("air", "Mumbai", "Dubai", 60)
    assert [(b["from"], b["amount"]) for b in row["breaks"]] == [(0, 2.1), (45, 1.85), (100, 1.6), (500, 1.45)]


@pytest.mark.parametrize("data,name", [(b"%PDF-1.4", "r.pdf"), (b"a,b\n1,2\n", "x.csv"), (b"PK\x03\x04junk", "x.xlsx"), (b"\xd0\xcf\x11\xe0", "old.xls")])  # fmt: skip
def test_other_files_get_a_reason(data, name):
    with pytest.raises(rate_reader.Unreadable):
        rate_reader.read(data, name)


# --- Pricing ------------------------------------------------------------------------------------------


def job(db, **kw):
    fields = {
        "origin_country": "China",
        "destination_country": "Saudi Arabia",
        "equipment": "2 x 40HC",
        "contact_email": "a@x.example",
    }
    return ops.quote(db, **{**fields, **kw})  # fmt: skip


def test_a_price_with_its_cells(db):
    who = ops.partner(db)
    (found,) = [sheet(db, who)] and rates.find_for_quote(db, job(db))
    # 2 x (1850 + 220 + 180) + 45 once
    assert found["total"] == 4545 and found["currency"] == "USD" and found["free_days"] == 14
    assert [(x["cell"], x["how"]) for x in found["lines"]][0] == ("E5", "2 x 1,850")
    said = " ".join(rates.assumptions(found))
    assert "Congestion surcharge USD 200 per container" in said and "Non-stackable" in said


def test_mixed_boxes_pay_for_documents_once(db):
    sheet(db, ops.partner(db))
    (found,) = rates.find_for_quote(db, job(db, equipment="1 x 40HC, 1 x 20GP"))
    assert found["total"] == (1850 + 220 + 180) + (1050 + 110 + 180) + 45


@pytest.mark.parametrize(
    "kw", [{"equipment": "1 x 40RF"}, {"equipment": None}, {"origin": "Hamburg"}, {"mode": "air"}, {"destination": "Riyadh"}, {"kind": "customs"}]
)  # fmt: skip
def test_no_guessing(db, kw):
    sheet(db, ops.partner(db))
    assert rates.find_for_quote(db, job(db, **kw)) == []


def test_only_sheets_in_use_and_in_date(db):
    who = ops.partner(db)
    sheet(db, who, use=False)
    sheet(db, who, start=-90, end=-1)
    assert rates.find_for_quote(db, job(db)) == []


def test_air_weight(db):
    sheet(db, ops.partner(db, "Skybridge"), AIR, "air.csv")

    refs = (f"Q-{n}" for n in count(1))

    def total(**kw):
        air = {
            "mode": "air",
            "origin": "Mumbai",
            "destination": "Dubai",
            "origin_country": "India",
            "destination_country": None,
        }
        (found,) = rates.find_for_quote(db, job(db, ref=next(refs), equipment=None, **air, **kw))
        return found["lines"][0]["amount"], " ".join(found["notes"]), found["lines"][0]["how"]

    assert total(weight_kg=200)[0] == 320
    assert total(weight_kg=20)[0] == 60  # the minimum
    assert total(weight_kg=95)[0] == 160 and "cheaper" in total(weight_kg=95)[2]  # 100 kg x 1.60 beats 95 x 1.85
    heavy, note, _ = total(weight_kg=100, volume_cbm=3)
    assert heavy == 725 and "by volume" in note  # 500 kg of volume
    # fmt: skip


# --- Quotes --------------------------------------------------------------------------------------------


def test_offers_from_the_contract(client, db):
    who = ops.partner(db)
    kept = sheet(db, who)
    q = job(db)
    out = client.post(f"{API}/quotes/{q.id}/contract-rates").json()
    (offer,) = out["offers"]
    assert offer["source"] == "sheet" and offer["total"] == 4545 and not offer["needs_review"]
    assert offer["rate_ref"]["sheet_id"] == kept.id and offer["rate_ref"]["row"] == 5
    assert len(client.post(f"{API}/quotes/{q.id}/contract-rates").json()["offers"]) == 1  # again changes nothing
    body = {"lines": [{"label": "Freight", "amount": 4000}]}
    changed = client.patch(f"{API}/quotes/{q.id}/offers/{offer['id']}", json=body).json()["offers"][0]
    assert changed["source"] == "user" and changed["rate_ref"] is None


def test_says_why_there_is_none(client, db):
    q = job(db, equipment=None)
    out = client.post(f"{API}/quotes/{q.id}/contract-rates")
    assert out.status_code == 404 and "containers or the weight" in out.json()["detail"]


def test_their_offer_for_this_job_is_left_alone(client, db):
    who = ops.partner(db)
    sheet(db, who)
    q = job(db)
    ops.offer(db, q, who, total=3900.0)
    assert client.post(f"{API}/quotes/{q.id}/contract-rates").status_code == 404
    assert db.query(m.Offer).one().total == 3900


def test_the_agent_prices_a_new_request_but_sends_nothing(db):
    sheet(db, ops.partner(db))
    q = job(
        db,
        commodity="Sofas",
        weight_kg=9000.0,
        incoterm="FOB",
        ready_on=days(5),
        updated_at=ops.at(-0.1),
        created_at=ops.at(-0.1),
    )
    runner.run_all(db)
    db.expire_all()
    (offer,) = q.offers
    assert offer.source == "sheet"
    mail = db.query(m.OutboxItem).filter_by(kind="quote").one()
    assert mail.status == "pending" and "Check before sending" in mail.reason
    # fmt: skip


# --- Bills ------------------------------------------------------------------------------------------------


def moved(db, who, **kw):
    fields = {"equipment": "1 x 40HC", "etd": days(-20), "eta": days(-2)}
    return ops.shipment(db, partner=who, **{**fields, **kw})


def test_a_bill_against_the_contract_down_to_the_cell(client, db):
    who = ops.partner(db)
    kept = sheet(db, who)
    paper = ops.stored(db, "bill.pdf", text="INVOICE 77\nOcean freight 40HC   1,990.00\nBAF 220.00\nCongestion surcharge 260.00\nTHC 180.00\nDocs 45.00")  # fmt: skip
    lines = [("Ocean freight 40HC", 1990), ("BAF", 220), ("Congestion surcharge", 260), ("THC", 180), ("Docs", 45)]
    bill = ops.bill(db, who, lines, shipment=moved(db, who), file=paper)
    freight, congestion = bill.findings
    assert (freight["expected"], freight["rate_ref"]["cell"], freight["billed_text"]) == (
        1850,
        "E5",
        "Ocean freight 40HC 1,990.00",
    )
    assert (congestion["expected"], congestion["rate_ref"]["tab"]) == (200, "Surcharges")  # allowed, but not that much
    out = client.get(f"{API}/invoices/{bill.id}").json()
    assert out["agreed_from"] == "Contract rates, Gulf Q1.xlsx" and out["overcharge"] == 200
    assert {x["ref"]["sheet_id"] for x in out["expected_lines"]} == {kept.id}
    client.post(f"{API}/invoices/{bill.id}/dispute")
    mail = db.query(m.OutboxItem).filter_by(kind="invoice_dispute").one()
    assert "tab FCL Q1, cell E5" in mail.body and mail.file_ids == [paper.id, kept.file_id]


def test_the_rates_of_the_day_it_sailed(db):
    who = ops.partner(db)
    dearer = book(("FCL", [["POL", "POD", "40HC"], ["Shanghai", "Jeddah", 2400]]))
    sheet(db, who, start=-90, end=-10)
    sheet(db, who, dearer, "Q2.xlsx", start=-9, end=60)
    old, new = moved(db, who), moved(db, who, etd=days(-3), eta=days(9))
    assert ops.bill(db, who, [("Ocean freight", 2400)], "A", shipment=old).findings
    assert not ops.bill(db, who, [("Ocean freight", 2400)], "B", shipment=new).findings


def test_what_was_agreed_for_the_job_goes_first(db):
    who = ops.partner(db)
    sheet(db, who)
    row = ops.job(
        db,
        who,
        [{"label": "Ocean freight", "amount": 1500.0}, {"label": "THC", "amount": 180.0}],
        equipment="1 x 40HC",
        etd=days(-20),
        eta=days(-2),
    )
    bill = ops.bill(db, who, [("Ocean freight", 1500), ("THC", 180), ("Congestion surcharge", 260)], shipment=row)
    (extra,) = bill.findings
    assert extra["kind"] == "new_charge" and extra["expected"] is None
    assert "Their rate sheet has it at USD 200" in extra["message"] and extra["rate_ref"]["cell"] == "B2"
    # fmt: skip


def test_taking_a_sheet_into_use_checks_open_bills(client, db):
    who = ops.partner(db)
    draft = sheet(db, who, use=False)
    bill = ops.bill(
        db, who, [("Ocean freight", 2500), ("BAF", 220), ("THC", 180), ("Docs", 45)], shipment=moved(db, who)
    )
    assert bill.findings == []
    assert client.patch(f"{API}/rate-sheets/{draft.id}", json={"status": "active"}).status_code == 200
    db.expire_all()
    assert bill.findings[0]["expected"] == 1850
    client.patch(f"{API}/rate-sheets/{draft.id}", json={"status": "retired"})
    db.expire_all()
    assert bill.findings == []


def test_missing_proof_of_delivery_is_pointed_out(client, db):
    who = ops.partner(db)
    row = moved(db, who)
    shipments.complete_milestone(db, row, "delivered", actor=SYSTEM)
    bill = ops.bill(db, who, [("Freight", 10)], shipment=row)
    assert "proof of delivery" in client.get(f"{API}/invoices/{bill.id}").json()["reminder"]
    assert invoices.to_row(bill)


# --- Getting them in ------------------------------------------------------------------------------------------


def test_upload_check_and_use(client, db):
    who = ops.partner(db)
    out = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("q1.xlsx", SEA)}).json()
    assert out["status"] == "draft" and out["lane_count"] == len(out["rows"]) and out["skipped"]
    url = f"{API}/rate-sheets/{out['id']}"
    assert "until when" in client.patch(url, json={"status": "active"}).json()["detail"]
    used = client.patch(url, json={"status": "active", "valid_until": days(30).isoformat()}).json()
    assert used["status"] == "active" and used["activated_by"]
    assert used["activated_at"].endswith("Z") and "+" not in used["activated_at"]
    assert [x["id"] for x in client.get(f"{API}/rate-sheets", params={"partner_id": who.id}).json()] == [out["id"]]
    bad = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("a.bin", b"\x00\x01 x")})
    assert bad.status_code == 400 and "Excel" in bad.json()["detail"]
    assert db.query(m.File).count() == 1


def test_a_sheet_that_comes_by_mail_waits_on_today(db):
    who = ops.partner(db)
    take_in(
        db,
        sender=who.email,
        subject="New rates January",
        text="Please find our rates.",
        files=[("Gulf Jan.xlsx", XLSX, SEA)],
    )
    (row,) = db.query(m.RateSheet).all()
    assert (row.status, row.source, row.partner_id) == ("draft", "email", who.id)
    assert any(i.key == f"rates-{row.id}" for i in insights.desk(db).items)


def test_strangers_and_other_spreadsheets_are_ignored(db):
    who = ops.partner(db)
    take_in(db, sender="new@nobody.example", subject="Rates", text="Our rates", files=[("r.xlsx", XLSX, SEA)])
    packing = book(("Packing", [["Item", "Qty", "Weight"], ["Sofa", 10, 400]]))
    take_in(db, sender=who.email, subject="Packing list", text="Attached", files=[("p.xlsx", XLSX, packing)])
    assert db.query(m.RateSheet).count() == 0
