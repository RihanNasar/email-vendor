"""Vendor bills, checked line by line against the rate the vendor agreed to."""

import re
from collections.abc import Iterable
from datetime import date, timedelta
from difflib import SequenceMatcher
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import ColumnElement, false, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.db import utcnow
from app.domain import outbox, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import File, Invoice, OutboxItem, Partner, Shipment, User
from app.services import checks, files, shipments

LOAD = (joinedload(Invoice.partner), joinedload(Invoice.shipment), joinedload(Invoice.file))

# Where each status may go next. Paid can be taken back, in case it was the wrong row.
NEXT = {
    "received": ("approved", "disputed", "paid"),
    "approved": ("paid", "disputed", "received"),
    "disputed": ("approved", "received"),
    "paid": ("approved",),
}


def money(amount: float, currency: str) -> str:
    text = f"{abs(amount):,.2f}".removesuffix(".00")
    return f"{'-' if amount < 0 else ''}{currency} {text}"


# --- Recognising the same charge under another name ----------------------------------------------

# First match wins, so the specific names come before the general ones.
_CHARGES = [
    ("thc", r"\b[od]?thc\b|terminal handling|\bterminal (charge|fee)"),
    ("fuel", r"\bfuel\b|\bfsc\b|\bbaf\b|\bbunker\b|\bebs\b|\blss\b|low sulphur"),
    ("currency adjustment", r"\bcaf\b|currency adjustment"),
    ("peak season", r"\bpss\b|peak season"),
    ("rate increase", r"\bgri\b|general rate increase"),
    ("security", r"\bisps\b|\bssc\b|security"),
    ("manifest", r"\bens\b|\bams\b|\baci\b|manifest"),
    ("demurrage", r"demurrage"),
    ("detention", r"detention|waiting time|truck waiting"),
    ("storage", r"\bstorage\b|warehous"),
    ("insurance", r"insurance"),
    ("customs", r"customs|clearance|brokerage|declaration"),
    (
        "documentation",
        r"\bdocs?\b|document|\bb ?l (fee|charge|issu\w*)|bill of lading|\bawb (fee|charge)|air ?waybill|telex",
    ),
    ("delivery order", r"\bd ?o (fee|charge)|delivery order"),
    ("pickup", r"pick ?up|collection|pre carriage|origin haulage"),
    ("delivery", r"deliver|last mile|on carriage|destination haulage"),
    ("haulage", r"haulage|trucking|drayage|cartage|inland|transport"),
    ("tax", r"\bvat\b|\bgst\b|\btax\b"),
    ("handling", r"handling"),
    ("freight", r"\bfreight\b|\bo ?f\b|\bbof\b|\bocean\b|\bsea\b"),
]
_CHARGES = [(name, re.compile(pattern)) for name, pattern in _CHARGES]
_NOISE = {"fee", "fees", "charge", "charges", "cost", "costs", "surcharge", "per", "the", "for", "of", "and", "x"}
_LUMP = re.compile(
    r"\ball ?in\b|\btotal\b|lump|as agreed|as per (quot|agree)|door to door|agreed (rate|price)|package rate"
)


def _plain(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", label.lower().replace("&", " and ").replace("/", " ")).strip()


def charge_key(label: str) -> tuple[str, str]:
    """(what is charged, at which end). "Sea freight" and "Ocean freight 40HC" both give ("freight", "")."""
    text = _plain(label)
    end = ""
    if re.search(r"\borigin\b|\bothc\b|\bexport\b|\bpol\b", text):
        end = "origin"
    elif re.search(r"\bdestination\b|\bdest\b|\bdthc\b|\bimport\b|\bpod\b", text):
        end = "destination"
    for name, pattern in _CHARGES:
        if pattern.search(text):
            return name, end
    words = [w for w in text.split() if w not in _NOISE and not w.isdigit()]
    return " ".join(sorted(words)) or text, end


def known_charge(label: str) -> bool:
    text = _plain(label)
    return any(pattern.search(text) for _, pattern in _CHARGES)


def _match(key: tuple[str, str], agreed: Iterable[tuple[str, str]]) -> Optional[tuple[str, str]]:
    agreed = list(agreed)
    if key in agreed:
        return key
    # "THC" on one side and "Destination THC" on the other is the same charge, unless both ends were agreed.
    same = [k for k in agreed if k[0] == key[0] and (not key[1] or not k[1])]
    if len(same) == 1:
        return same[0]
    known = {name for name, _ in _CHARGES}
    if key[0] in known:
        return None
    close = [(SequenceMatcher(None, key[0], k[0]).ratio(), k) for k in agreed if k[0] not in known]
    best = max(close, default=(0, None))
    return best[1] if best[0] >= 0.85 else None


# --- The audit --------------------------------------------------------------------------------------


def _number(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def is_duplicate(invoice: Invoice) -> bool:
    return any(f["kind"] == "duplicate" for f in invoice.findings or [])


def agreed_lines(db: Session, invoice: Invoice) -> Optional[list[dict[str, Any]]]:
    """The shipment's agreed cost in the invoice's currency. None: nothing agreed with this vendor, or no rate."""
    return _basis(db, invoice)[0]


def _basis(db: Session, invoice: Invoice) -> tuple[Optional[list[dict[str, Any]]], Optional[dict[str, Any]]]:
    """(agreed lines, the contract they came from). A price agreed for this very job goes before the general contract."""
    if (lines := _job_rate(db, invoice)) is not None:
        return lines, None
    return _contract_rate(db, invoice)


def _contract_rate(db: Session, invoice: Invoice) -> tuple[Optional[list[dict[str, Any]]], Optional[dict[str, Any]]]:
    from app.services import rates

    found = rates.for_bill(db, invoice)
    if found is None:
        return None, None
    lines = list(found["lines"])
    known = {charge_key(line["label"]) for line in lines}
    for billed in invoice.lines or []:
        if _match(charge_key(billed["label"]), known) is None:
            if extra := rates.general_charge(found, billed["label"], invoice.shipment):
                lines.append(extra)
                known.add(charge_key(extra["label"]))
    company, sheet, result = settings_store.company(db), found["sheet"], []
    for line in lines:
        amount = settings_store.convert(company, line["amount"], found["currency"], invoice.currency)
        if amount is None:
            return None, None
        result.append({"label": line["label"], "amount": amount, "ref": _ref(sheet, line)})
    return result, found


def _ref(sheet: Any, line: dict[str, Any]) -> dict[str, Any]:
    where = {k: line[k] for k in ("tab", "row", "cell", "how")}
    return {"sheet_id": sheet.id, "filename": sheet.filename, **where}


def _job_rate(db: Session, invoice: Invoice) -> Optional[list[dict[str, Any]]]:
    job = invoice.shipment
    if job is None or (job.partner_id and job.partner_id != invoice.partner_id):
        return None
    lines = job.cost_lines or ([{"label": "Agreed total", "amount": job.cost_total}] if job.cost_total else [])
    company = settings_store.company(db)
    result = []
    for line in lines:
        amount = settings_store.convert(company, line["amount"], job.currency, invoice.currency)
        if amount is None:
            return None
        result.append({"label": line["label"], "amount": amount})
    return result or None


def _earlier(db: Session, invoice: Invoice) -> list[Invoice]:
    """This vendor's invoices that came before this one, for the same job or with the same number."""
    same_number = shipments.code_column(Invoice.number) == _number(invoice.number)
    same_job = Invoice.shipment_id == invoice.shipment.id if invoice.shipment else false()
    query = (
        select(Invoice)
        .where(Invoice.partner_id == invoice.partner_id, or_(same_number, same_job))
        .options(*LOAD)
        .order_by(Invoice.id)
    )
    if invoice.id:
        query = query.where(Invoice.id < invoice.id)
    return [i for i in db.scalars(query) if i is not invoice]


def _add(groups: dict, key: tuple[str, str], label: str, amount: float) -> None:
    known = groups.setdefault(key, [label, 0.0])
    known[1] = round(known[1] + amount, 2)


def _trace(db: Session, invoice: Invoice) -> None:
    """Every finding points at both papers: the line on the bill, and the cell in the rate sheet."""
    from app.services import rates

    findings = [dict(f) for f in invoice.findings or []]
    if not findings or is_duplicate(invoice):
        return
    lines, contract = _basis(db, invoice)
    contract_only = contract is not None
    contract = contract or rates.for_bill(db, invoice)
    text = invoice.file.text if invoice.file else None
    if text and (invoice.file.extracted or {}).get("edi"):  # many bills in one file: only quote from this one
        text = next((x for x in text.split("\n\n") if x.startswith(f"INVOICE {invoice.number}\n")), None)
    for f in findings:
        f["billed_text"] = _on_paper(text, f["label"], f.get("billed"))
        if contract is None or f["kind"] not in ("amount", "new_charge"):
            continue
        key = charge_key(f["label"])
        if contract_only:
            f["rate_ref"] = next((x["ref"] for x in lines or [] if _match(key, [charge_key(x["label"])])), None)
            continue
        same = next((x for x in contract["lines"] if _match(key, [charge_key(x["label"])])), None)
        if same := same or rates.general_charge(contract, f["label"], invoice.shipment):
            f["rate_ref"] = _ref(contract["sheet"], same)
            f["message"] += f". Their rate sheet has it at {money(same['amount'], contract['currency'])}"
    invoice.findings = findings


def _on_paper(text: Optional[str], label: str, amount: Optional[float]) -> Optional[str]:
    """The line of the bill that says so, word for word."""
    if not text or amount is None:
        return None
    figures = {f"{amount:,.2f}", f"{amount:.2f}", f"{amount:,.2f}".removesuffix(".00")}
    words = {w for w in _plain(label).split() if w not in _NOISE and len(w) > 2}
    with_amount = [
        line
        for line in text.splitlines()
        if any(re.search(rf"(?<![\d.,]){re.escape(n)}(?![\d]|[.,]\d)", line) for n in figures)
    ]
    best = [line for line in with_amount if words & set(_plain(line).split())]
    return " ".join((best or [""])[0].split())[:200] or None  # fmt: skip


def _finding(kind: str, label: str, message: str, expected: Optional[float] = None, billed: Optional[float] = None):
    return {"kind": kind, "label": label, "expected": expected, "billed": billed, "message": message}


def audit(db: Session, invoice: Invoice) -> list[dict]:
    """Fills findings and expected_total: what this invoice should have come to.

    Earlier invoices for the same job count towards the agreed amount, so part-billing passes and billing the
    same thing twice does not. Billing less than agreed is never a finding.
    """
    db.flush()
    invoice.findings, invoice.expected_total = _check(db, invoice)
    _trace(db, invoice)
    db.flush()
    return invoice.findings


def _check(db: Session, invoice: Invoice) -> tuple[list[dict], Optional[float]]:
    currency, job = invoice.currency, invoice.shipment
    earlier = _earlier(db, invoice)
    for other in earlier:
        # A vendor often corrects a disputed invoice and sends it again under the same number.
        corrected = other.status == "disputed" and round(other.total - invoice.total, 2) != 0
        if _number(other.number) == _number(invoice.number) and not corrected and not is_duplicate(other):
            text = f"Invoice {other.number} was already received on {shipments.day(other.created_at)}"
            return [_finding("duplicate", invoice.number, text, 0.0, invoice.total)], 0.0
    if job is None:
        return [], None

    # What is disputed is expected to be replaced, so it does not use up the agreed amount.
    before = [i for i in earlier if i.shipment_id == job.id and i.status != "disputed" and not is_duplicate(i)]
    agreed = agreed_lines(db, invoice)
    company = settings_store.company(db)
    tolerance = company.invoice_tolerance_pct / 100
    billed_before: Optional[float] = 0.0
    for other in before:
        amount = settings_store.convert(company, other.total, other.currency, currency)
        billed_before = None if amount is None or billed_before is None else round(billed_before + amount, 2)

    twin = next((i for i in before if i.currency == currency and round(i.total - invoice.total, 2) == 0), None)
    if twin:
        # Two equal instalments of one agreed price are fine; the same bill under a new number is not.
        limit = sum(line["amount"] for line in agreed) * (1 + tolerance) if agreed else None
        if limit is None or billed_before is None or billed_before + invoice.total > limit + 0.005:
            text = f"Same shipment and same amount as invoice {twin.number}"
            return [_finding("duplicate", invoice.number, text, 0.0, invoice.total)], 0.0

    if agreed is None and job.partner_id and job.partner_id != invoice.partner_id:
        if not (job.cost_lines or job.cost_total):
            return [], None
        text = f"There is no agreed rate with this vendor for {job.ref}"
        return [_finding("new_charge", "No agreed rate", text, None, invoice.total)], None
    if agreed is None:
        if job.cost_lines or job.cost_total:
            text = (
                f"Billed in {currency}, agreed in {job.currency}, and there is no exchange rate to compare them. "
                "Add one in Settings."
            )
            return [_finding("currency", "Currency", text, None, invoice.total)], None
        return [], None
    return _compare(db, invoice, agreed, before, billed_before, tolerance)


def _compare(
    db: Session,
    invoice: Invoice,
    agreed: list[dict],
    before: list[Invoice],
    billed_before: Optional[float],
    tolerance: float,
) -> tuple[list[dict], Optional[float]]:
    currency = invoice.currency
    company = settings_store.company(db)
    allowed: dict[tuple[str, str], list] = {}
    for line in agreed:
        _add(allowed, charge_key(line["label"]), line["label"], line["amount"])

    def group(lines: Iterable[dict], rate_from: str, into: dict) -> bool:
        for line in lines:
            amount = settings_store.convert(company, line["amount"], rate_from, currency)
            if amount is None:
                return False
            key = charge_key(line["label"])
            _add(into, _match(key, allowed) or key, line["label"], amount)
        return True

    billed: dict[tuple[str, str], list] = {}
    group(invoice.lines or [], currency, billed)
    used: dict[tuple[str, str], list] = {}
    all_known = all([group(other.lines or [], other.currency, used) for other in before])
    if billed_before is None or not all_known:
        text = (
            "An earlier invoice for this job is in a currency without an exchange rate, so the total can't be checked"
        )
        return [_finding("currency", "Currency", text, None, invoice.total)], None

    # One figure for everything, on either side, can only be compared as a total.
    agreed_total = round(sum(line["amount"] for line in agreed), 2)
    slack = agreed_total * tolerance + 0.005
    within = billed_before + invoice.total <= agreed_total + slack

    def one_figure(groups: dict[tuple[str, str], list]) -> bool:
        if len(groups) != 1:
            return False
        label, amount = next(iter(groups.values()))
        return bool(_LUMP.search(_plain(label))) or (len(allowed) > 1 and abs(amount - agreed_total) <= slack)

    # A single agreed price split into its parts on the invoice: "Freight 2,450" billed as freight, THC and docs.
    main = next(iter(allowed))
    split = len(allowed) == 1 and within and main in billed and billed[main][1] < allowed[main][1]
    if one_figure(allowed) or one_figure(billed) or one_figure(used) or split:
        left = max(0.0, round(agreed_total - billed_before, 2))
        if within:
            return [], round(min(invoice.total, left), 2)
        text = _amount_text("Total", invoice.total, agreed_total, billed_before, currency)
        return [_finding("amount", "Total", text, left, invoice.total)], left

    findings, expected = [], 0.0
    for key, (label, amount) in billed.items():
        if key not in allowed:
            if amount > 0:
                text = f"{label}: {money(amount, currency)} is not in the agreed rate"
                findings.append(_finding("new_charge", label, text, None, amount))
            else:
                expected += amount  # a credit
            continue
        limit, so_far = allowed[key][1], used.get(key, ["", 0.0])[1]
        left = max(0.0, round(limit - so_far, 2))
        expected += min(amount, left)
        if amount > 0 and so_far + amount > limit + abs(limit) * tolerance + 0.005:
            text = _amount_text(label, amount, limit, so_far, currency)
            findings.append(_finding("amount", label, text, left, amount))
    return findings, round(expected, 2)


def _amount_text(label: str, billed: float, agreed: float, before: float, currency: str) -> str:
    over = money(billed - max(0.0, agreed - before), currency)
    already = f", of which {money(before, currency)} was already billed" if before else ""
    return f"{label}: billed {money(billed, currency)}, agreed {money(agreed, currency)}{already}. {over} too much"


# --- Creating and changing -----------------------------------------------------------------------------


def _clean(lines: Iterable[Any]) -> list[dict]:
    rows = [line.model_dump() if isinstance(line, s.ChargeLine) else dict(line) for line in lines]
    return [{"label": str(r["label"]).strip() or "Charge", "amount": round(float(r["amount"]), 2)} for r in rows]


def _summary(invoice: Invoice) -> str:
    if is_duplicate(invoice):
        return "looks like a duplicate"
    if invoice.findings:
        over = overcharge(invoice)
        if over and over > 0:
            return f"{money(over, invoice.currency)} over the agreed rate"
        return "needs checking"
    return "matches the agreed rate" if invoice.expected_total is not None else "no agreed rate to compare with"


def create(
    db: Session,
    *,
    partner: Partner,
    number: str,
    currency: str,
    lines: Iterable[Any],
    shipment: Optional[Shipment] = None,
    file: Optional[File] = None,
    issued_on: Optional[date] = None,
    due_on: Optional[date] = None,
    note: Optional[str] = None,
    source: str,
    actor: Actor,
) -> Invoice:
    lines = _clean(lines)
    number = checks.fit(Invoice, {"number": number.strip()}, truncate=True)["number"]
    if due_on is None and partner.payment_terms_days is not None:
        due_on = (issued_on or utcnow().date()) + timedelta(days=partner.payment_terms_days)
    invoice = Invoice(
        partner=partner,
        partner_id=partner.id,
        number=number,
        currency=currency,
        lines=lines,
        total=round(sum(line["amount"] for line in lines), 2),
        shipment=shipment,
        file=file,
        issued_on=issued_on,
        due_on=due_on,
        note=note,
        source=source,
        status="received",
        findings=[],
    )
    if file:
        file.doc_type = file.doc_type or "vendor_invoice"
        file.partner_id = file.partner_id or partner.id
        file.shipment_id = file.shipment_id or (shipment.id if shipment else None)
    db.add(invoice)
    audit(db, invoice)
    text = f"Invoice {invoice.number} from {partner.company}: {money(invoice.total, currency)}, {_summary(invoice)}"
    record(db, "invoice", invoice.id, "created", text, actor)
    if shipment:
        record(db, "shipment", shipment.id, "invoice", text, actor, invoice_id=invoice.id)
    return invoice


def already_read(db: Session, file: File, number: str) -> bool:
    """A document is one bill, however its number is read the second time. A data file can hold many."""
    query = select(Invoice.id).where(Invoice.file_id == file.id)
    if (file.extracted or {}).get("edi"):
        query = query.where(Invoice.number == number)
    return db.scalar(query.limit(1)) is not None


def get(db: Session, invoice_id: int) -> Invoice:
    row = db.scalar(select(Invoice).where(Invoice.id == invoice_id).options(*LOAD))
    if row is None:
        raise HTTPException(404, "No such invoice")
    return row


def for_shipment(db: Session, shipment_id: int) -> list[Invoice]:
    return list(
        db.scalars(select(Invoice).where(Invoice.shipment_id == shipment_id).options(*LOAD).order_by(Invoice.id))
    )


def _recheck_later(
    db: Session, partner_id: int, after: int, shipment_ids: set[Optional[int]], numbers: set[str]
) -> None:
    """Later unsettled invoices were judged with this one in mind."""
    query = (
        select(Invoice)
        .where(Invoice.partner_id == partner_id, Invoice.id > after, Invoice.status == "received")
        .options(*LOAD)
        .order_by(Invoice.id)
    )
    for other in db.scalars(query).all():
        if (other.shipment_id and other.shipment_id in shipment_ids) or _number(other.number) in numbers:
            audit(db, other)


def _set_status(db: Session, invoice: Invoice, status: str, actor: Actor) -> None:
    if status == invoice.status:
        return
    if status not in NEXT[invoice.status]:
        if invoice.status == "disputed" and status == "paid":
            raise HTTPException(409, "This invoice is disputed. Approve it first, then mark it paid.")
        raise HTTPException(409, f"An invoice that is {invoice.status} cannot become {status}")
    was_paid = invoice.status == "paid"
    invoice.status = status
    invoice.paid_at = utcnow() if status == "paid" else None
    text = f"Invoice {invoice.number} {'marked as not paid' if was_paid else status}"
    record(db, "invoice", invoice.id, "status", text, actor, status=status)
    if invoice.shipment_id:
        record(db, "shipment", invoice.shipment_id, "invoice", text, actor, invoice_id=invoice.id)


def update(db: Session, invoice: Invoice, changes: dict[str, Any], actor: Actor) -> None:
    """changes: only what was sent."""
    changes = checks.fit(Invoice, changes)
    before = {"shipments": {invoice.shipment_id}, "numbers": {_number(invoice.number)}, "status": invoice.status}
    said = []
    status = changes.get("status")
    content = {"number", "shipment_id", "lines"} & {
        k for k, v in changes.items() if v is not None or k == "shipment_id"
    }
    if invoice.status == "paid" and content and status != "approved":
        raise HTTPException(409, "This invoice is paid. Mark it as not paid before changing it.")
    if changes.get("number") and changes["number"] != invoice.number:
        said.append(f"Number changed from {invoice.number} to {changes['number']}")
        invoice.number = changes["number"]
    if "shipment_id" in changes and changes["shipment_id"] != invoice.shipment_id:
        invoice.shipment = checks.linked(db, Shipment, changes["shipment_id"], "shipment")
        said.append(f"Linked to {invoice.shipment.ref}" if invoice.shipment else "Shipment removed")
    if changes.get("lines") is not None:
        if not changes["lines"]:
            raise HTTPException(400, "An invoice needs at least one line")
        old = invoice.total
        invoice.lines = _clean(changes["lines"])
        invoice.total = round(sum(line["amount"] for line in invoice.lines), 2)
        moved = f": total {money(old, invoice.currency)} to {money(invoice.total, invoice.currency)}"
        said.append("Lines changed" + (moved if old != invoice.total else ""))
    if "due_on" in changes and changes["due_on"] != invoice.due_on:
        invoice.due_on = changes["due_on"]
        said.append(f"Due on {shipments.day(invoice.due_on)}" if invoice.due_on else "Due date removed")
    if "note" in changes:
        invoice.note = changes["note"] or None
    if content:
        audit(db, invoice)
    if said:
        record(db, "invoice", invoice.id, "updated", ". ".join(said), actor)
    if status:
        _set_status(db, invoice, status, actor)
    if content or "disputed" in (before["status"], invoice.status):
        db.flush()
        _recheck_later(
            db,
            invoice.partner_id,
            invoice.id,
            before["shipments"] | {invoice.shipment_id},
            before["numbers"] | {_number(invoice.number)},
        )
    db.flush()


# --- Disputes --------------------------------------------------------------------------------------------


def dispute_email(db: Session, invoice: Invoice) -> tuple[str, str]:
    """A polite query listing each difference with its numbers."""
    c = invoice.currency
    lines = []

    def source(f: dict) -> str:
        ref = f.get("rate_ref")
        if not ref or ref["tab"] == "Added by hand":
            return ""
        paged = ref["cell"].startswith("line ")  # a PDF has pages and lines, not tabs and cells
        where = f"{ref['tab'].lower()}, {ref['cell']}" if paged else f"tab {ref['tab']}, cell {ref['cell']}"
        return f" (your rate sheet {ref['filename']}, {where})"

    for f in invoice.findings or []:
        label, expected, billed = f["label"], f.get("expected"), f.get("billed")
        if f["kind"] == "duplicate":
            lines.append(f"- {f['message']}. Please confirm that this one can be cancelled.")
        elif f["kind"] == "amount":
            over = money((billed or 0) - (expected or 0), c)
            lines.append(
                f"- {label}: billed {money(billed, c)}, we expected {money(expected, c)}. Difference: {over}{source(f)}"
            )
        elif f["kind"] == "currency":
            agreed = invoice.shipment.currency if invoice.shipment else "another currency"
            lines.append(f"- Currency: billed in {c}, while the rate we agreed is in {agreed}")
        elif invoice.expected_total is None:
            lines.append(f"- We have no agreed rate on file with you for this job ({money(billed, c)} billed)")
        else:
            lines.append(f"- {label}: billed {money(billed, c)}, which is not part of the agreed rate{source(f)}")
    job = f" for shipment {invoice.shipment.ref}" if invoice.shipment else ""
    paragraphs = [f"Thank you for invoice {invoice.number}{job}, total {money(invoice.total, c)}."]
    if lines:
        paragraphs += ["When we compared it with the rate we agreed, we found this:", "\n".join(lines)]
    over = overcharge(invoice)
    if over and over > 0 and not is_duplicate(invoice):
        paragraphs.append(f"By our count the total should be {money(invoice.expected_total, c)}.")
    ask = "Could you send a corrected invoice or a credit note, or tell us what the difference is for?"
    paragraphs.append(ask if lines else "Could you help us with a question about this invoice?")
    body = shipments.letter(db, invoice.partner.contact_name, paragraphs)
    return f"Question about invoice {invoice.number}{job}", body


def proof(db: Session, invoice: Invoice) -> list[int]:
    """What goes with a query: their own bill and their own rate sheet."""
    from app.domain.models import RateSheet

    ids = [invoice.file_id or (invoice.file.id if invoice.file else None)]
    for f in invoice.findings or []:
        sheet = db.get(RateSheet, f["rate_ref"]["sheet_id"]) if f.get("rate_ref") else None
        ids.append(sheet.file_id if sheet and sheet.partner_id == invoice.partner_id else None)
    return list(dict.fromkeys(i for i in ids if i))


def dispute(db: Session, invoice: Invoice, user: User) -> OutboxItem:
    if invoice.status == "paid":
        raise HTTPException(409, "This invoice is already paid. Mark it as not paid first.")
    if not invoice.findings:
        raise HTTPException(409, "Nothing to query: this invoice has no differences")
    waiting = db.scalar(
        select(OutboxItem)
        .where(
            OutboxItem.invoice_id == invoice.id, OutboxItem.kind == "invoice_dispute", OutboxItem.status == "pending"
        )
        .order_by(OutboxItem.id.desc())
        .limit(1)
    )
    subject, body = dispute_email(db, invoice)
    update(db, invoice, {"status": "disputed"}, Actor.user(user))
    if waiting:
        return waiting
    item = outbox.queue(
        db,
        author="user",
        kind="invoice_dispute",
        title=f"Query invoice {invoice.number} from {invoice.partner.company}",
        to=[invoice.partner.email],
        subject=subject,
        body=body,
        shipment=invoice.shipment,
        partner=invoice.partner,
        invoice=invoice,
        file_ids=proof(db, invoice),
        user=user,
    )
    item.status, item.send_at, item.decided_by_id = "pending", None, None
    db.flush()
    return item


# --- API shapes ---------------------------------------------------------------------------------------------


def overcharge(invoice: Invoice) -> Optional[float]:
    return None if invoice.expected_total is None else round(invoice.total - invoice.expected_total, 2)


def to_row(invoice: Invoice) -> s.InvoiceRow:
    plain = ("id", "number", "status", "currency", "total", "expected_total", "issued_on", "due_on", "source")
    return s.InvoiceRow(
        **{name: getattr(invoice, name) for name in plain},
        created_at=invoice.created_at,
        partner=s.PartnerBrief.model_validate(invoice.partner),
        shipment=shipments.to_brief(invoice.shipment),
        overcharge=overcharge(invoice),
        findings=invoice.findings or [],
    )


def _missing_proof(invoice: Invoice) -> Optional[str]:
    job = invoice.shipment
    if job is None or invoice.status == "paid":
        return None
    slot = next((d for d in job.documents if d.doc_type == "proof_of_delivery" and d.required), None)
    if slot is None or slot.status in ("received", "verified"):
        return None
    if any(charge_key(line["label"])[0] in ("delivery", "haulage") for line in invoice.lines or []) or job.delivered_at:
        return f"There is no proof of delivery on {job.ref} yet."
    return None


def to_out(db: Session, invoice: Invoice) -> s.InvoiceOut:
    lines, contract = _basis(db, invoice)
    job = invoice.shipment
    source = None
    if contract:
        source = f"Contract rates, {contract['sheet'].filename}"
    elif lines:
        source = f"The price agreed for {job.quote.ref}" if job.quote else f"The price agreed for {job.ref}"
    return s.InvoiceOut(
        **to_row(invoice).model_dump(),
        lines=invoice.lines or [],
        expected_lines=lines or [],
        agreed_from=source,
        reminder=_missing_proof(invoice),
        note=invoice.note,
        paid_at=invoice.paid_at,
        file=files.to_out(db, invoice.file),
    )


def search_filter(q: str) -> ColumnElement[bool]:
    q = q.strip()
    return or_(
        shipments.contains(Invoice.number, q),
        Invoice.partner_id.in_(select(Partner.id).where(shipments.contains(Partner.company, q))),
        Invoice.shipment_id.in_(select(Shipment.id).where(shipments.contains(Shipment.ref, q))),
    )
