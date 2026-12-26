"""Freight invoices that arrive as EDI: ANSI X12 210 (road) and 310 (ocean), and EDIFACT INVOIC.

These are written for machines, so they are read by code and never by a model. Anything that is not one of these
invoices is left as a file for a person.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from app.ai import rules
from app.ai.extract import InvoiceReading

MAX_SEGMENTS = 50_000
MAX_INVOICES = 200
_X12_INVOICES = {"210": "road freight invoice", "310": "ocean freight invoice"}
# Only codes we are sure of. For any other the code itself is shown.
_CHARGE_CODES = {
    "400": "Freight",
    "405": "Fuel surcharge",
    "FUE": "Fuel surcharge",
    "FSC": "Fuel surcharge",
    "FC": "Freight",
    "DET": "Detention",
    "THC": "Terminal handling",
    "BAF": "BAF",
    "CAF": "CAF",
}
_X12_REFERENCES = {"BM", "BN", "CN", "MB", "OB", "PO", "CR", "SI", "EQ", "2I", "AW", "LO"}
_EDIFACT_REFERENCES = {"BM", "BN", "CN", "MB", "BH", "HWB", "MWB", "AWB", "ON", "CR", "CU", "SI", "FF", "AAQ", "AAS"}


@dataclass
class Interchange:
    kind: str  # "X12 210", "EDIFACT INVOIC"
    invoices: list[InvoiceReading] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # for a person: what was left out, and why


@dataclass
class _Draft:
    number: str = ""
    currency: Optional[str] = None
    total: Optional[float] = None
    credit: bool = False
    issued_on: Optional[date] = None
    due_on: Optional[date] = None
    lines: list[dict] = field(default_factory=list)
    references: list[str] = field(default_factory=list)


def is_edi(text: str) -> bool:
    text = text.lstrip("\ufeff \r\n\t")
    if text.startswith("ISA") and len(text) >= 106:
        return not text[3].isalnum() and text[:106].count(text[3]) == 16
    return bool(re.match(r"UNA.{6}\s*UNB|UNB\+UNO", text, re.S))


def read(text: str, *, currency: str = "USD") -> Optional[Interchange]:
    """currency: what this vendor bills in, for a message that does not say. None when this is not EDI."""
    text = text.lstrip("\ufeff \r\n\t")
    if not is_edi(text):
        return None
    kind, drafts = _x12(text) if text.startswith("ISA") else _edifact(text)
    result = Interchange(kind)
    for draft in drafts[:MAX_INVOICES]:
        _keep(result, draft, currency)
    if len(drafts) > MAX_INVOICES:
        result.problems.append(f"The file holds {len(drafts)} invoices. Only the first {MAX_INVOICES} were read.")
    if not drafts:
        result.problems.append("There is no freight invoice in this file.")
    return result


def _keep(result: Interchange, draft: _Draft, currency: str) -> None:
    name = f"Invoice {draft.number}" if draft.number else "An invoice without a number"
    lines = [x for x in draft.lines if x["amount"]]
    total = draft.total if draft.total is not None else round(sum(x["amount"] for x in lines), 2) or None
    if not draft.number or total is None:
        result.problems.append(f"{name} has no {'total' if draft.number else 'number'}, so it was left out.")
    elif draft.credit or total <= 0:
        result.problems.append(f"{draft.number} is a credit note over {abs(total):,.2f}. Settle it by hand.")
    elif draft.currency and not rules.parse_currency(draft.currency):
        result.problems.append(f"{name} is in {draft.currency[:10]}, a currency we do not know, so it was left out.")
    else:
        result.invoices.append(
            InvoiceReading(
                number=draft.number[:100],
                currency=rules.parse_currency(draft.currency or "") or currency,
                lines=rules.reconcile(lines or [{"label": "Freight", "amount": total}], total),
                total=total,
                issued_on=draft.issued_on,
                due_on=draft.due_on,
                reference="\n".join(dict.fromkeys(draft.references))[:2000] or None,
            )
        )


def as_text(text: str) -> str:
    """The invoices as a person would read them, so a finding can quote the line it is about."""
    found = read(text)
    if found is None or not (found.invoices or found.problems):
        return text
    parts = []
    for i in found.invoices:
        rows = [f"INVOICE {i.number}"]
        rows += [f"Date: {i.issued_on}"] if i.issued_on else []
        rows += [f"Due: {i.due_on}"] if i.due_on else []
        rows += [f"References: {', '.join(i.reference.split())}"] if i.reference else []
        rows += [f"{x['label']}  {x['amount']:,.2f}" for x in i.lines]
        rows.append(f"Total {i.currency} {i.total:,.2f}")
        parts.append("\n".join(rows))
    return "\n\n".join([f"{found.kind}, sent as data (EDI)", *parts, *found.problems])


def _day(text: str) -> Optional[date]:
    text = text.strip()
    for size, pattern in ((8, "%Y%m%d"), (12, "%Y%m%d%H%M"), (6, "%y%m%d")):
        if len(text) == size and text.isdigit():
            try:
                return datetime.strptime(text, pattern).date()
            except ValueError:
                return None
    return None


# --- X12 --------------------------------------------------------------------------------------------


def _cents(text: str) -> Optional[float]:
    """X12 leaves the decimal point out: 185000 is 1,850.00. Some senders write it all the same."""
    text = text.strip()
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        return None
    return round(float(text), 2) if "." in text else round(int(text) / 100, 2)


def _x12(text: str) -> tuple[str, list[_Draft]]:
    element, end = text[3], text[105]
    rows = [[x.strip() for x in row.strip().split(element)] for row in text.split(end)[:MAX_SEGMENTS] if row.strip()]

    def make(row: list[str]) -> Callable[[int], str]:
        return lambda i: row[i] if i < len(row) else ""

    drafts, draft, kind = [], None, "X12"
    for row in rows:
        at = make(row)
        if row[0] == "ST":
            draft = _Draft() if at(1) in _X12_INVOICES else None
            kind = f"X12 {at(1)}"
        elif draft is None:
            continue
        elif row[0] == "SE":
            drafts.append(draft)
            draft = None
        elif row[0] == "B3":
            draft.number, draft.total = at(2), _cents(at(7))
            draft.issued_on = _day(at(6))
            draft.references += [at(3)] if at(3) else []
        elif row[0] == "C3":
            draft.currency = at(1)
        elif row[0] == "N9" and at(1) in _X12_REFERENCES and at(2):
            draft.references.append(at(2))
        elif row[0] == "N7" and at(2):
            draft.references.append(at(1) + at(2))
        elif row[0] == "ITD":
            draft.due_on = _day(at(6))
        elif row[0] == "L1" and (amount := _cents(at(4))) is not None:
            code = at(8).upper()
            label = at(12) or _CHARGE_CODES.get(code) or (f"Charge {code}" if code else "Freight")
            draft.lines.append({"label": rules.squash(label)[:200], "amount": amount})
        elif row[0] == "L3" and draft.total is None:
            draft.total = _cents(at(5))
    return kind, drafts


# --- EDIFACT ------------------------------------------------------------------------------------------


def _split(text: str, mark: str, release: str) -> list[str]:
    """Splits on a mark, except where the release character stands before it."""
    parts, now, i = [], "", 0
    while i < len(text):
        if release.strip() and text[i] == release and i + 1 < len(text):
            now += text[i : i + 2]
            i += 2
            continue
        if text[i] == mark:
            parts.append(now)
            now = ""
        else:
            now += text[i]
        i += 1
    return [*parts, now]


def _edifact(text: str) -> tuple[str, list[_Draft]]:
    component, element, decimal, release, end = ":", "+", ".", "?", "'"
    if text.startswith("UNA"):
        component, element, decimal, release, end = text[3], text[4], text[5], text[6], text[8]
        text = text[9:]

    def plain(value: str) -> str:
        return re.sub(re.escape(release) + r"(.)", r"\1", value).strip() if release.strip() else value.strip()

    def money(value: str) -> Optional[float]:
        value = value.replace(decimal, ".") if decimal == "," else value
        return round(float(value), 2) if re.fullmatch(r"-?\d+(?:\.\d+)?", value) else None

    drafts, draft, kind = [], None, "EDIFACT"
    label, sign, summary, totals, tax = "", 1, False, {}, False
    for raw in _split(text, end, release)[:MAX_SEGMENTS]:
        if not raw.strip():
            continue
        row = [[plain(c) for c in _split(e, component, release)] for e in _split(raw.strip(), element, release)]

        def at(i: int, k: int = 0, row: list[list[str]] = row) -> str:
            return row[i][k] if i < len(row) and k < len(row[i]) else ""

        name = at(0)
        if name == "UNH":
            kind = f"EDIFACT {at(2)}"
            draft = _Draft() if at(2) == "INVOIC" else None
            label, sign, summary, totals, tax = "", 1, False, {}, False
        elif draft is None:
            continue
        elif name == "UNT":
            draft.total = next((totals[c] for c in ("77", "9", "39", "86") if c in totals), None)
            drafts.append(draft)
            draft = None
        elif name == "BGM":
            draft.number, draft.credit = at(2), at(1) in ("381", "261", "396")
        elif name == "DTM" and at(1) in ("137", "3") and draft.issued_on is None:
            draft.issued_on = _day(at(1, 1))
        elif name == "DTM" and at(1) in ("13", "265"):
            draft.due_on = _day(at(1, 1))
        elif name == "RFF" and at(1) in _EDIFACT_REFERENCES and at(1, 1):
            draft.references.append(at(1, 1))
        elif name == "EQD" and at(2):
            draft.references.append(at(2))
        elif name == "CUX":
            draft.currency = at(1, 1)
        elif name == "UNS":
            summary = True
        elif name == "LIN":
            label, sign, tax = at(3), 1, False
        elif name == "IMD":
            label = " ".join(x for x in row[3][3:] if x) if len(row) > 3 else label
        elif name == "ALC":
            code = at(5).upper()
            label, tax = at(5, 3) or _CHARGE_CODES.get(code) or (f"Charge {code}" if code else "Charge"), False
            sign = -1 if at(1) == "A" else 1  # an allowance
        elif name == "TAX":
            tax = True
        elif name == "MOA" and (amount := money(at(1, 1))) is not None:
            code = at(1)
            if code in ("77", "9", "39", "86"):
                totals.setdefault(code, amount)
            elif code == "124" and summary:
                draft.lines.append({"label": "Tax", "amount": amount})
            elif code in ("203", "8", "23") and not summary and not tax:
                shown = _CHARGE_CODES.get(label.upper(), label) or "Freight"
                draft.lines.append({"label": rules.squash(shown)[:200], "amount": sign * amount})
    return kind, drafts
