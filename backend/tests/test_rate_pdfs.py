"""Rate sheets that arrive as a PDF. A figure in the wrong column would be quoted to a customer, so what is unclear
has to be left out and said."""

import io

import numpy as np
import pypdfium2
import pytest
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.paragraph import Paragraph

from app.domain import models as m
from app.services import invoices, pdf_tables, rate_reader, rates, scans
from tests import ops
from tests.ops import days

API = "/api/v1"
STYLES = getSampleStyleSheet()
GRID = [("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONTSIZE", (0, 0), (-1, -1), 8)]  # fmt: skip


def pdf(*parts):
    out = io.BytesIO()
    flow = []
    for part in parts:
        if isinstance(part, str):
            flow.append(Paragraph(part, STYLES["Normal"]))
        else:
            rows, style, *more = part
            flow.append(Table(rows, style=TableStyle(style), repeatRows=0, **(more[0] if more else {})))
        flow.append(Spacer(1, 8))
    SimpleDocTemplate(out, pagesize=landscape(A4)).build(flow)
    return out.getvalue()


HEAD = ["POL", "POD", "20' GP", "40' GP", "40' HQ", "BAF 40", "Docs per B/L", "T/T\n(days)", "Free time", "Remarks"]
ROWS = [
    ["Shanghai", "Jeddah", "1,050", "1,700", "1,850", "220", "45", "22-25", "14", ""],
    ["", "Dammam", "1,150", "1,820", "1,990", "220", "45", "28", "10", "Subject to GRI"],
    ["", "Jebel Ali", "900", "", "on request", "220", "45", "20", "7", ""],
    ["Ningbo", "Jeddah", "1,080", "1,740", "1,890", "220", "45", "24", "14", ""],
]
RULED = pdf(
    "GULF LINE SHIPPING. Rates in USD, valid from 1 Dec 2026 to 31 Mar 2027",
    ([HEAD, *ROWS], [*GRID, ("SPAN", (0, 1), (0, 3))]),
    ([["Surcharge", "Amount", "Per", "Currency"], ["Congestion surcharge", "200", "container", "USD"], ["Telex release", "35", "B/L", "USD"]], GRID),
    "Detention after free time USD 80 per day. Non-stackable cargo on request.",
)  # fmt: skip


def prices(reading):
    return {
        (r["origin"], r["destination"], r["equipment"]): (r["charges"][0]["amount"], r["charges"][0]["cell"])
        for r in reading.rows
    }


def test_a_table_with_lines_and_merged_cells():
    r = rate_reader.read(RULED, "gulf.pdf")
    found = prices(r)
    assert len(found) == 10  # 3 + 3 + 1 + 3: an empty box and "on request" are not prices
    # "Shanghai" stands next to Dammam, in the middle of three rows. The drawn lines say it is for all three.
    assert found["Shanghai", "Jeddah", "40HC"][0] == 1850
    assert found["Shanghai", "Dammam", "20"][0] == 1150
    assert found["Shanghai", "Jebel Ali", "20"][0] == 900
    assert found["Ningbo", "Jeddah", "40"] == (1740, "line 8, column 4")
    dammam = next(x for x in r.rows if x["destination"] == "Dammam" and x["equipment"] == "40HC")
    assert (dammam["transit_days"], dammam["free_days"], dammam["remarks"]) == (28, 10, "Subject to GRI")
    assert [(c["label"], c["amount"], c["per"]) for c in dammam["charges"]] == [
        ("Freight", 1990, "container"),
        ("BAF", 220, "container"),
        ("Docs", 45, "shipment"),
    ]
    assert {c["label"]: (c["amount"], c["per"]) for g in r.general for c in g["charges"]} == {
        "Congestion surcharge": (200, "container"),
        "Telex release": (35, "shipment"),
    }
    assert (str(r.valid_from), str(r.valid_until), r.currency) == ("2026-12-01", "2027-03-31", "USD")
    assert any("Non-stackable" in n for n in r.notes)
    assert {x["tab"] for x in r.rows} == {"Page 1"}


def test_without_lines_a_merged_cell_is_not_guessed():
    """The same table without drawn lines: "Shanghai" could be for the row above it, or below, or both."""
    r = rate_reader.read(pdf("Rates in USD", ([HEAD, *ROWS], [("FONTSIZE", (0, 0), (-1, -1), 8)])), "gulf.pdf")
    ready = {(x["origin"], x["destination"]) for x in r.rows if not x["check"]}
    assert ready == {("Shanghai", "Jeddah"), ("Ningbo", "Jeddah")}
    asked = {(x["origin"], x["destination"]) for x in r.rows if x["check"]}
    assert asked == {("Shanghai", "Dammam"), ("Shanghai", "Jebel Ali")}  # our guess, for a person to confirm
    assert all("above or below" in x["check"] for x in r.rows if x["check"])


def test_an_empty_box_does_not_shift_the_prices():
    rows = [["POL", "POD", "20GP", "40GP", "40HC"], ["Shanghai", "Jeddah", "", "1,700", ""], ["Ningbo", "Jeddah", "900", "", "1,850"]]  # fmt: skip
    found = prices(rate_reader.read(pdf((rows, [])), "a.pdf"))
    assert {k[2]: v[0] for k, v in found.items() if k[0] == "Shanghai"} == {"40": 1700}
    assert {k[2]: v[0] for k, v in found.items() if k[0] == "Ningbo"} == {"20": 900, "40HC": 1850}


def test_a_table_that_runs_over_the_page():
    ports = ["Jeddah", "Dammam", "Jebel Ali", "Hamburg", "Rotterdam", "Mumbai"]
    rows = [["Shanghai", ports[i % 6], f"{1000 + i:,}", f"{2000 + i:,}"] for i in range(60)]
    r = rate_reader.read(pdf(([["Origin", "Destination", "20GP", "40HC"], *rows], GRID)), "long.pdf")
    assert {x["tab"] for x in r.rows} >= {"Page 1", "Page 2"}
    assert sorted(x["charges"][0]["amount"] for x in r.rows) == sorted([1000 + i for i in range(60)] + [2000 + i for i in range(60)])  # fmt: skip


def draw(*texts, size=9):
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=A4)
    page.setFont("Helvetica", size)
    for x, y, text in texts:
        page.drawString(x, 800 - y, text)
    page.save()
    return out.getvalue()


def test_two_prices_never_run_together():
    """Figures that stand under one heading are reported, not joined into 10,501,700."""
    r = rate_reader.read(
        draw(
            (40, 0, "Rates in USD per container for spring"),
            (40, 20, "POL"), (140, 20, "POD"), (260, 20, "20GP and 40GP"), (420, 20, "40HC"),
            (40, 34, "Shanghai"), (140, 34, "Jeddah"), (255, 34, "1050"), (305, 34, "1700"), (420, 34, "1850"),
        ),
        "a.pdf",
    )  # fmt: skip
    assert [(x["charges"][0]["amount"], x["check"]) for x in r.rows] == [
        (None, '"1050 | 1700" is not one price'),
        (1850, None),
    ]


def test_a_price_that_can_be_read_two_ways():
    r = rate_reader.read(b"Rates in EUR\nPOL,POD,20GP,40HC\nHamburg,Jeddah,1.850,2100\n", "a.csv")
    assert [(x["charges"][0]["amount"], bool(x["check"])) for x in r.rows] == [(1850, True), (2100, False)]


def test_a_damaged_file():
    with pytest.raises(rate_reader.Unreadable, match="damaged"):
        rate_reader.read(b"%PDF-1.4 broken", "rates.pdf")


# --- Scans and photos -----------------------------------------------------------------------------------

needs_tesseract = pytest.mark.skipif(not scans.available(), reason="tesseract is not installed")


def scan(data, *, angle=0.0, turn=0, dpi=170, noise=6, cover=None, kind="PDF"):
    """What comes out of an office scanner: crooked, grey, a little blurred."""
    page = pypdfium2.PdfDocument(data)[0].render(scale=dpi / 72).to_pil().convert("L")
    if cover:
        ImageDraw.Draw(page).rectangle([v * dpi / 72 for v in cover], fill=90)
    page = page.rotate(angle, Image.Resampling.BICUBIC, fillcolor=250).filter(ImageFilter.GaussianBlur(0.6))
    dirt = np.random.default_rng(1).normal(8, noise, (page.height, page.width))
    page = Image.fromarray((np.asarray(page) * 0.93 + dirt).clip(0, 255).astype("uint8")).rotate(turn, expand=True)
    out = io.BytesIO()
    page.save(out, kind, resolution=dpi, quality=60)
    return out.getvalue()


@needs_tesseract
@pytest.mark.parametrize(
    "how, name", [({"angle": 1.3}, "a.pdf"), ({"turn": 90}, "a.pdf"), ({"kind": "JPEG", "angle": -0.8}, "photo.jpg")]
)
def test_a_scan_reads_like_the_file_it_was_made_from(how, name):
    r, want = rate_reader.read(scan(RULED, **how), name), rate_reader.read(RULED, "a.pdf")

    def all_of(reading, everything):
        return {
            (x["origin"], x["destination"], x["equipment"]): [c["amount"] for c in x["charges"]]
            for x in reading.rows
            if everything or not x["check"]
        }

    truth = all_of(want, True)
    sure = all_of(r, False)
    assert len(sure) >= 8 and all(truth[lane] == amounts for lane, amounts in sure.items())  # none silently wrong
    assert (str(r.valid_until), r.currency) == ("2027-03-31", "USD") and len(r.general) == 2
    assert any("picture" in n for n in r.notes)


@needs_tesseract
def test_a_page_without_a_table_is_kept_to_fill_in_by_hand(client, db):
    who = ops.partner(db)
    for name, data in (("blank.pdf", draw((40, 40, ""))), ("letter.pdf", draw(*[(40, 20 * i, "We wish you a good year and thank you") for i in range(4)]))):  # fmt: skip
        out = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": (name, data)})
        assert out.status_code == 200, out.text
        assert out.json()["rows"] == [] and any("by hand" in n for n in out.json()["notes"])


def test_without_tesseract_it_says_who_can_help(monkeypatch):
    def missing(*_, **__):
        raise scans.NoReader

    monkeypatch.setattr(scans, "read", missing)
    with pytest.raises(rate_reader.Unreadable, match="tesseract-ocr"):
        rate_reader.read(draw((40, 40, "")), "a.pdf")


def test_a_figure_that_two_readings_disagree_on_is_not_sure():
    word = lambda text, x: {"text": text, "box": (x, 0, x + 50, 20), "sure": True}  # noqa: E731
    other = [word("1,350", 0), word("900", 100), word("45", 200)]
    out = scans._agreed([word("1,850", 0), word("900", 100)], other, [word("1,860", 0)])
    assert [(w["text"], w["sure"]) for w in out] == [("1,850", False), ("900", True), ("45", False)]
    out = scans._agreed([word("1,850", 0)], [word("1,350", 0)], [word("1,350", 0)])
    assert [(w["text"], w["sure"]) for w in out] == [("1,350", True)]  # outvoted


# --- Putting rows right -------------------------------------------------------------------------------------


def test_a_row_to_check_counts_only_after_somebody_did(client, db):
    who = ops.partner(db)
    plain = pdf("Rates in USD", ([HEAD, *ROWS], [("FONTSIZE", (0, 0), (-1, -1), 8)]))
    out = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("q1.pdf", plain)}).json()
    url = f"{API}/rate-sheets/{out['id']}"
    assert out["check_count"] == 4 and out["lane_count"] == 6
    use = {"status": "active", "valid_from": str(days(-60)), "valid_until": str(days(60))}
    client.patch(url, json=use)
    job = ops.shipment(db, partner=who, destination="Dammam", equipment="1 x 40HC", etd=days(-2))
    bill = ops.bill(db, who, [("Ocean freight", 2500)], shipment=job)
    assert bill.findings == []  # nothing to hold it against yet
    row = next(x for x in out["rows"] if x["destination"] == "Dammam" and x["equipment"] == "40HC")
    body = {"index": row["index"], "tab": row["tab"], "row": row["row"], "origin": "Shanghai", "destination": "Dammam", "equipment": "40HC",
            "charges": [{"label": c["label"], "amount": c["amount"], "per": c["per"]} for c in row["charges"]]}  # fmt: skip
    after = client.put(f"{url}/row", json=body).json()
    assert after["check_count"] == 3 and after["rows"][row["index"]]["by"] == "Owner"
    db.refresh(bill)
    (finding,) = bill.findings  # checked again by itself
    assert finding["expected"] == 1990 and finding["rate_ref"]["cell"] == row["charges"][0]["cell"]
    assert client.put(f"{url}/row", json=body | {"row": 99}).status_code == 409
    gone = client.put(
        f"{url}/row", json={"index": row["index"], "tab": row["tab"], "row": row["row"], "out": True}
    ).json()
    assert gone["lane_count"] == 6
    db.refresh(bill)
    assert bill.findings == []


def test_confirming_many_at_once_skips_what_lacks_a_price(client, db):
    who = ops.partner(db)
    plain = pdf("Rates in USD", ([HEAD, *ROWS], [("FONTSIZE", (0, 0), (-1, -1), 8)]))
    out = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("q1.pdf", plain)}).json()
    sheet = rates.get(db, out["id"])
    rows = [dict(r) for r in sheet.rows]
    waiting = [i for i, r in enumerate(rows) if r["check"]]
    rows[waiting[0]] = rows[waiting[0]] | {"charges": [rows[waiting[0]]["charges"][0] | {"amount": None}]}
    sheet.rows = rows
    db.commit()
    after = client.post(f"{API}/rate-sheets/{sheet.id}/confirm", json={"indexes": [*waiting, 9999]}).json()
    assert after["check_count"] == 1 and after["rows"][waiting[0]]["check"]


@needs_tesseract
def test_a_very_bad_scan_never_gives_a_wrong_price_without_saying_so():
    """120 dots to the inch, dusty and crooked. Reading it all is not the point, being honest about it is."""
    want = {(x["origin"], x["destination"], x["equipment"]): [c["amount"] for c in x["charges"]] for x in rate_reader.read(RULED, "a.pdf").rows}  # fmt: skip
    r = rate_reader.read(scan(RULED, dpi=120, noise=10, angle=-1), "fax.pdf")
    assert r.rows
    for x in r.rows:
        lane = (x["origin"], x["destination"], x["equipment"])
        assert x["check"] or want.get(lane) == [c["amount"] for c in x["charges"]], x


def test_ink_nobody_could_read_is_a_row_to_check():
    grid = [["POL", "POD", "20GP", "40HC"], ["Shanghai", "Jeddah", "1050", pdf_tables.Unsure("skcs")], ["Ningbo", "Jeddah", "990", ""]]  # fmt: skip
    r = rate_reader.Reading(paged=True, scanned=True)
    rate_reader._read_tab(r, "Page 1", grid, rate_reader._Table())
    assert [(x["equipment"], x["charges"][0]["amount"], bool(x["check"])) for x in r.rows] == [
        ("20", 1050, False),
        ("40HC", None, True),
        ("20", 990, False),
    ]


def test_a_table_whose_headings_are_lost_is_still_read(client, db):
    data = draw((40, 0, "Rates in USD for our good friends in the trade"), (40, 20, "P0I"), (140, 20, "xx"), (40, 34, "Shanghai"), (140, 34, "Jeddah"), (260, 34, "1050"), (330, 34, "1850"))  # fmt: skip
    out = client.post(f"{API}/partners/{ops.partner(db).id}/rate-sheets", files={"file": ("q1.pdf", data)}).json()
    assert [(r["destination"], r["charges"][0]["amount"]) for r in out["rows"]] == [("Jeddah", 1050), ("Jeddah", 1850)]
    assert out["lane_count"] == 0 and out["check_count"] == 2
    # Nobody can wave them through: which box a price is for is missing.
    assert client.post(f"{API}/rate-sheets/{out['id']}/confirm", json={"indexes": [0, 1]}).json()["check_count"] == 2


def test_rates_typed_in_by_hand(client, db):
    who = ops.partner(db)
    data = draw(*[(40, 20 * i, "Please see our rates in the picture below, thank you") for i in range(3)])
    out = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("q1.pdf", data)}).json()
    url = f"{API}/rate-sheets/{out['id']}"
    assert (
        "no rate to use" in client.patch(url, json={"status": "active", "valid_until": str(days(9))}).json()["detail"]
    )
    lane = {"origin": "CNSHA", "destination": "Jeddah", "currency": "USD", "charges": [{"label": "Freight", "amount": 1850, "per": "container"}]}  # fmt: skip
    assert "which container" in client.put(f"{url}/row", json=lane).json()["detail"]
    made = client.put(f"{url}/row", json=lane | {"equipment": "40 HQ"}).json()["rows"][0]
    assert (made["origin"], made["equipment"], made["tab"]) == ("Shanghai", "40HC", "Added by hand")
    fee = {"general": True, "charges": [{"label": "Telex release", "amount": 35, "per": "shipment"}]}
    assert client.put(f"{url}/row", json=fee).json()["general"][0]["charges"][0]["amount"] == 35
    assert client.patch(url, json={"status": "active", "valid_until": str(days(60))}).status_code == 200
    job = ops.shipment(db, partner=who, equipment="1 x 40HC")
    bill = ops.bill(db, who, [("Ocean freight", 2100)], shipment=job)
    assert bill.findings[0]["expected"] == 1850
    assert "your rate sheet" not in invoices.dispute_email(db, bill)[1]  # what we typed is no proof


def test_from_upload_to_a_disputed_bill(client, db):
    who = ops.partner(db, payment_terms_days=30)
    sent = client.post(
        f"{API}/partners/{who.id}/rate-sheets", files={"file": ("Gulf Q1.pdf", RULED, "application/pdf")}
    )
    assert sent.status_code == 200, sent.text
    use = {"status": "active", "valid_from": str(days(-60)), "valid_until": str(days(60))}
    assert client.patch(f"{API}/rate-sheets/{sent.json()['id']}", json=use).status_code == 200
    job = ops.shipment(db, partner=who, equipment="1 x 40HC", etd=days(-2))
    bill = ops.bill(db, who, [("Ocean freight", 2100), ("BAF", 220), ("Documentation", 45)], shipment=job)
    (finding,) = bill.findings
    assert finding["expected"] == 1850 and finding["rate_ref"]["cell"] == "line 5, column 5"
    assert "(your rate sheet Gulf Q1.pdf, page 1, line 5, column 5)" in invoices.dispute_email(db, bill)[1]


def test_one_that_comes_by_mail_waits_for_a_person(db):
    who = ops.partner(db)
    file = m.File(filename="rates.pdf", data=RULED, size=len(RULED), partner_id=who.id, source="mailbox")
    db.add(file)
    db.flush()
    assert rates.looks_like_rates(db, who, file).status == "draft"
    file2 = m.File(filename="bl.pdf", data=RULED, doc_type="bill_of_lading", partner_id=who.id, source="mailbox")
    db.add(file2)
    db.flush()
    assert rates.looks_like_rates(db, who, file2) is None
