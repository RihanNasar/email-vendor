"""Our invoice as a PDF. The font holds Latin, Greek and Cyrillic letters. For anything else, such as Arabic or Chinese,
make() says None, and the customer gets the link alone: that page shows every script, and boxes on an invoice help nobody."""

import io
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from app.domain.models import CustomerInvoice

_FONTS = Path(__file__).parent.parent / "fonts"
INK, MUTED, LINE = "#1d1c1a", "#6b675f", "#d9d5cb"


@lru_cache(maxsize=1)
def _letters() -> frozenset[int]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    plain = TTFont("Purser", str(_FONTS / "DejaVuSans.ttf"))
    pdfmetrics.registerFont(plain)
    pdfmetrics.registerFont(TTFont("Purser-Bold", str(_FONTS / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily(
        "Purser", normal="Purser", bold="Purser-Bold", italic="Purser", boldItalic="Purser-Bold"
    )
    return frozenset(plain.face.charToGlyph)


def _day(value: Optional[date]) -> str:
    return f"{value.day} {value:%b %Y}" if value else ""  # with the year, always: this paper is kept for ten of them


def make(row: "CustomerInvoice") -> Optional[bytes]:
    from app.services import shipments

    sender: dict[str, Any] = row.sender or {}
    job = row.shipment
    about = [
        ("Tax invoice" if row.tax_pct and sender.get("tax_number") else "Invoice", row.number),
        ("Date", _day(row.issued_on)),
        ("To be paid by", _day(row.due_on)),
        ("Your reference", row.reference),
        ("Shipment", job.ref if job else None),
        ("Route", shipments.route(job) if job else None),
        ("Container", job.container_no if job else None),
        ("B/L or AWB", job.bl_no if job else None),
    ]
    every = [*sender.values(), row.bill_to, row.note, *(v for _, v in about), *(x["label"] for x in row.lines)]
    if {ord(c) for text in every for c in str(text or "") if c not in "\n\r\t"} - _letters():
        return None

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    base = ParagraphStyle("base", fontName="Purser", fontSize=9, leading=13.5, textColor=INK)
    small = ParagraphStyle("small", parent=base, textColor=MUTED, fontSize=8, leading=12)
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    strong = ParagraphStyle("strong", parent=right, fontName="Purser-Bold", fontSize=11, leading=15)
    title = ParagraphStyle("title", parent=base, fontSize=20, leading=26)

    def text(value: Any, style: ParagraphStyle = base) -> Paragraph:
        return Paragraph(escape(str(value or "")).replace("\n", "<br/>"), style)

    def amount(value: float) -> str:
        return f"{value:,.2f}"

    who = [text(sender.get("name"), title)]
    lines = [sender.get("address"), sender.get("phone"), sender.get("email")]
    tax_no = sender.get("tax_number")
    who.append(text("\n".join(x for x in [*lines, f"Tax no. {tax_no}" if tax_no else None] if x), small))
    facts = Table(
        [[text(k, small), text(v)] for k, v in about if v], colWidths=[30 * mm, 52 * mm],
        style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]),
    )  # fmt: skip
    top = Table([[[text("For", small), text(row.bill_to)], facts]], colWidths=[88 * mm, 82 * mm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, -1), 0)]))

    rows = [[text("What", small), text(row.currency, ParagraphStyle("h", parent=small, alignment=TA_RIGHT))]]
    rows += [[text(x["label"]), text(amount(x["amount"]), right)] for x in row.lines]
    charges = Table(rows, colWidths=[130 * mm, 40 * mm], repeatRows=1)
    charges.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor(LINE)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, -1), 0),
                ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    sums = []
    if row.tax_pct:
        sums.append([text("Subtotal", right), text(amount(row.subtotal), right)])
        sums.append(
            [text(f"{sender.get('tax_label') or 'Tax'} {row.tax_pct:g}%", right), text(amount(row.tax_amount), right)]
        )
    sums.append([text("Total to pay", strong), text(f"{row.currency} {amount(row.total)}", strong)])
    total = Table(sums, colWidths=[110 * mm, 60 * mm], style=TableStyle([("RIGHTPADDING", (-1, 0), (-1, -1), 0)]))
    for table in (top, charges, total):
        table.hAlign = "LEFT"
    story = [*who, Spacer(1, 10 * mm), top, Spacer(1, 10 * mm), charges, Spacer(1, 3 * mm), total, Spacer(1, 10 * mm)]
    pay = [text("How to pay", small), text(sender.get("payment_details")), text(f"Please mention {row.number}.", small)]
    if row.note:
        pay += [Spacer(1, 6 * mm), text(row.note)]
    story.append(KeepTogether(pay))

    def foot(page, _doc) -> None:
        page.setFont("Purser", 7.5)
        page.setFillColor(MUTED)
        page.drawString(20 * mm, 12 * mm, f"{sender.get('name') or ''}  {row.number}")
        page.drawRightString(190 * mm, 12 * mm, str(page.getPageNumber()))

    out = io.BytesIO()
    SimpleDocTemplate(
        out, pagesize=A4, leftMargin=20 * mm - 6, rightMargin=20 * mm - 6, topMargin=20 * mm, bottomMargin=22 * mm,
        title=f"Invoice {row.number}", author=str(sender.get("name") or ""),
    ).build(story, onFirstPage=foot, onLaterPages=foot)  # fmt: skip
    return out.getvalue()
