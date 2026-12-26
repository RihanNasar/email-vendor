import pytest

from app.ai import edi
from app.domain import models as m
from app.services import invoices
from tests import ops
from tests.mail_servers import make_mail
from tests.test_mail import own_mailbox, take_in  # noqa: F401

API = "/api/v1"
ISA = "ISA*00*          *00*          *02*GULF           *ZZ*PURSER         *261201*0930*U*00401*000000001*0*P*>~"


def x12(*sets, kind="310"):
    body = "~".join("~".join([f"ST*{kind}*{i:04}", *rows, f"SE*{len(rows) + 2}*{i:04}"]) for i, rows in enumerate(sets, 1))  # fmt: skip
    return f"{ISA}\nGS*IM*GULF*PURSER*20261201*0930*1*X*004010~\n{body}~\nGE*{len(sets)}*1~IEA*1*000000001~"


def ocean(number="GL-9001", bl="GULF7788123", freight="185000", thc="60000", total="245000", *extra):
    return [
        f"B3**{number}*{bl}*CC**20261201*{total}****GULF", "C3*USD", "ITD*01*3****20261231", f"N9*BM*{bl}",
        "N7*MSKU*1234565", "LX*1", f"L1*1*{freight}*FR*{freight}****400****OCEAN FREIGHT", f"L1*2***{thc}****THC",
        *extra, f"L3*****{total}",
    ]  # fmt: skip


INVOIC = (
    "UNA:+,? '\nUNB+UNOC:3+GULF+PURSER+261201:0930+1'\nUNH+1+INVOIC:D:96A:UN'BGM+380+GL?+77+9'"
    "DTM+137:20261201:102'DTM+13:20261231:102'RFF+BM:GULF7788123'CUX+2:EUR:4'"
    "LIN+1'IMD+F++:::OCEAN FREIGHT'MOA+203:1850,00'ALC+C++++FC:::BUNKER ADJUSTMENT'MOA+8:120,50'"
    "ALC+A++++:::LOYALTY DISCOUNT'MOA+8:20,50'UNS+S'MOA+77:1950'UNT+15+1'UNZ+1+1'"
)


def test_an_ocean_invoice():
    found = edi.read(x12(ocean()))
    (bill,) = found.invoices
    assert found.kind == "X12 310" and not found.problems
    assert (bill.number, bill.currency, bill.total) == ("GL-9001", "USD", 2450)
    assert bill.lines == [{"label": "OCEAN FREIGHT", "amount": 1850}, {"label": "Terminal handling", "amount": 600}]
    assert (str(bill.issued_on), str(bill.due_on)) == ("2026-12-01", "2026-12-31")
    assert bill.reference.split() == ["GULF7788123", "MSKU1234565"]


def test_edifact_with_its_own_marks_and_decimals():
    (bill,) = edi.read(INVOIC).invoices
    assert (bill.number, bill.currency, bill.total) == ("GL+77", "EUR", 1950)
    assert [(x["label"], x["amount"]) for x in bill.lines] == [
        ("OCEAN FREIGHT", 1850), ("BUNKER ADJUSTMENT", 120.5), ("LOYALTY DISCOUNT", -20.5),
    ]  # fmt: skip


def test_lines_that_do_not_add_up_are_said():
    (bill,) = edi.read(x12(ocean(total="260000"))).invoices
    assert bill.total == 2600 and bill.lines[-1] == {"label": "Not itemised", "amount": 150}


def test_credit_notes_and_other_messages_are_left_for_a_person():
    found = edi.read(x12(ocean(total="-5000"), ocean(number="")))
    assert not found.invoices and "credit note" in found.problems[0] and "no number" in found.problems[1]
    assert edi.read(INVOIC.replace("BGM+380", "BGM+381")).problems[0].startswith("GL+77 is a credit note")
    assert "no freight invoice" in edi.read(x12(["B10*1*2*GULF"], kind="214")).problems[0]
    assert "do not know" in edi.read(INVOIC.replace("EUR", "XXQ")).problems[0]


@pytest.mark.parametrize("text", ["", "ISABEL sent you an invoice " * 9, "UNB is not edi", "Invoice 12, total USD 100"])
def test_what_is_not_edi(text):
    assert edi.read(text) is None


def test_an_upload_is_checked_against_what_was_agreed(client, db):
    who = ops.partner(db)
    one, two = ops.job(db, who, bl_no="GULF7788123"), ops.job(db, who, bl_no="GULF555001")
    text = x12(ocean(), ocean("GL-9002", "GULF555001", "185000", "75000", "260000"))
    sent = client.post(f"{API}/invoices/edi", data={"partner_id": who.id}, files={"file": ("bills.edi", text)})
    assert sent.status_code == 200, sent.text
    clean, wrong = sent.json()["invoices"]
    assert (clean["shipment"]["ref"], clean["findings"]) == (one.ref, [])
    assert (wrong["shipment"]["ref"], wrong["overcharge"]) == (two.ref, 150)
    assert wrong["findings"][0]["billed_text"] == "Terminal handling 750.00"  # from the second bill, not the first
    again = client.post(f"{API}/invoices/edi", data={"partner_id": who.id}, files={"file": ("bills.edi", text)})
    assert again.status_code == 400 and "already on file" in again.json()["detail"]
    other = client.post(f"{API}/invoices/edi", data={"partner_id": who.id}, files={"file": ("a.txt", "Dear all")})
    assert other.status_code == 400 and "not an EDI file" in other.json()["detail"]


def test_by_mail_every_bill_finds_its_own_job(db):
    who = ops.partner(db, email="billing@gulfline.example")
    one, two = ops.job(db, who, bl_no="GULF7788123"), ops.job(db, who, bl_no="GULF555001")
    text = x12(ocean(), ocean("GL-9002", "GULF555001"), ocean("GL-9003", total="-100")).encode()
    raw = make_mail(
        sender="Gulf Line <billing@gulfline.example>", subject="EDI 310", text="See file.",
        files=[("batch.edi", "application/octet-stream", text)],
    )  # fmt: skip
    thread = take_in(db, raw)
    bills = db.query(m.Invoice).order_by(m.Invoice.id).all()
    assert [(b.number, b.shipment_id, b.total, b.source) for b in bills] == [
        ("GL-9001", one.id, 2450, "email"),
        ("GL-9002", two.id, 2450, "email"),
    ]
    said = [e.text for e in db.query(m.Event).filter_by(entity_type="thread", entity_id=thread.id, verb="unclear")]
    assert any("GL-9003 is a credit note" in t for t in said)
    assert "Terminal handling  600.00" in bills[0].file.text and invoices.proof(db, bills[0]) == [bills[0].file_id]
