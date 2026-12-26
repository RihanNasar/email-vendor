"""Contracted rates: keeping them, finding the one for a job, and working out what it comes to.

All arithmetic is here, in code. Every line of a price says which cell it came from.
"""

import math
import re
from datetime import date, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.core.db import utcnow
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import File, Invoice, Offer, Partner, Quote, RateSheet, Shipment
from app.services import billing, files, rate_reader
from app.services.partners import _same_place

AIR_KG_PER_CBM = 1000 / 6
FULL = (undefer(RateSheet.rows), undefer(RateSheet.general))


# --- Keeping them -----------------------------------------------------------------------------------


def get(db: Session, sheet_id: int) -> RateSheet:
    row = db.scalar(select(RateSheet).where(RateSheet.id == sheet_id).options(*FULL))
    if row is None:
        raise HTTPException(404, "No such rate sheet")
    return row


HAND = "Added by hand"


def usable(row: dict[str, Any]) -> bool:
    """A row somebody still has to look at counts for nothing, and neither does one they left out."""
    return not row.get("check") and not row.get("out")


def to_check(sheet: RateSheet) -> int:
    return sum(bool(r.get("check")) and not r.get("out") for r in [*sheet.rows, *sheet.general])


def add(db: Session, partner: Partner, file: File, *, source: str, actor: Actor) -> RateSheet:
    """A draft, for a person to look at. Raises rate_reader.Unreadable."""
    reading = rate_reader.read(files.load(db, file) or b"", file.filename)
    for row in [*reading.rows, *reading.general]:
        row["currency"] = row["currency"] or partner.currency
    sheet = RateSheet(
        partner=partner,
        file_id=file.id,
        filename=file.filename,
        source=source,
        status="draft",
        valid_from=reading.valid_from,
        valid_until=reading.valid_until,
        lane_count=sum(usable(r) for r in reading.rows),
        rows=reading.rows,
        general=reading.general,
        notes=reading.notes,
        skipped=reading.skipped[:200],
    )
    db.add(sheet)
    db.flush()
    waiting_ = to_check(sheet)
    text = f"Rate sheet {file.filename} read: {sheet.lane_count} rates"
    text += f", {waiting_} more to check." if waiting_ else ". Check it before it is used."
    record(db, "partner", partner.id, "rate_sheet", text, actor, sheet_id=sheet.id)
    return sheet


def update(db: Session, sheet: RateSheet, changes: dict[str, Any], actor: Actor) -> None:
    for name in ("valid_from", "valid_until"):
        if name in changes:
            setattr(sheet, name, changes[name])
    if sheet.valid_from and sheet.valid_until and sheet.valid_until < sheet.valid_from:
        raise HTTPException(400, "The rates end before they start")
    status = changes.get("status")
    if status == "active" and not any(map(usable, sheet.rows)):
        raise HTTPException(400, "There is no rate to use yet. Check the rows first, or add them by hand.")
    if status == "active" and sheet.valid_until is None:
        if any(row.get("valid_until") is None for row in sheet.rows if usable(row)) or not any(map(usable, sheet.rows)):
            raise HTTPException(400, "Say until when these rates hold. The sheet does not give an end date.")
    if status and status != sheet.status:
        sheet.status = status
        if status == "active":
            sheet.activated_at, sheet.activated_by = utcnow(), actor.name[:255]
        said = {"active": "is now used for quotes and invoice checks", "retired": "is no longer used"}[status]
        record(db, "partner", sheet.partner_id, "rate_sheet", f"Rate sheet {sheet.filename} {said}", actor)
    db.flush()
    if status or {"valid_from", "valid_until"} & set(changes):
        _recheck(db, sheet.partner_id)


def edit_row(db: Session, sheet: RateSheet, body: s.RateRowIn, actor: Actor) -> None:
    """A person completes, corrects, adds or leaves out one row. What they save counts as checked."""
    if sheet.status == "retired":
        raise HTTPException(409, "This sheet is no longer used")
    general = body.general
    # New lists, because changes inside a JSON column are not noticed.
    rows = [dict(r) for r in (sheet.general if general else sheet.rows)]
    if body.index is None:
        if len(rows) >= rate_reader.MAX_LANES:
            raise HTTPException(409, "This sheet has too many rows already")
        old: dict[str, Any] = {"tab": HAND, "row": sum(r["tab"] == HAND for r in rows) + 1, "charges": [], "breaks": []}
        rows.append(old)
        at = len(rows) - 1
    else:
        at = body.index
        if at >= len(rows) or (rows[at]["tab"], rows[at]["row"]) != (body.tab, body.row):
            raise HTTPException(409, "This sheet changed a moment ago. Reload the page and try again.")
        old = rows[at]
    if body.out is not None and body.index is not None and not body.charges and not body.breaks:
        rows[at] = {**old, "out": body.out}
        said = "left out" if body.out else "taken back"
    else:
        rows[at] = _edited(sheet, old, body, general) | {"by": actor.name[:255]}
        said = "added by hand" if body.index is None else "checked"
    if general:
        sheet.general = rows
    else:
        sheet.rows, sheet.lane_count = rows, sum(usable(r) for r in rows)
    db.flush()
    row = rows[at]
    what = row["charges"][0]["label"] if general else f"{row['origin']} to {row['destination']}"
    where = "" if row["tab"] == HAND else f" ({row['tab']}, {row['row']})"
    record(db, "partner", sheet.partner_id, "rate_sheet", f"{sheet.filename}: {what}{where} {said}", actor)
    if sheet.status == "active":
        _recheck(db, sheet.partner_id)


def confirm(db: Session, sheet: RateSheet, indexes: list[int], actor: Actor) -> int:
    """A person compared these with the file and they are right as they were read. What still lacks something stays."""
    rows, done = [dict(r) for r in sheet.rows], 0
    for i in set(indexes):
        if i >= len(rows) or not rows[i].get("check") or rows[i].get("out"):
            continue
        row = rows[i]
        priced = [c["amount"] for c in row["charges"]] + [b["amount"] for b in row["breaks"]]
        boxed = row["unit"] != "container" or row["equipment"]
        if row["origin"] and row["destination"] and boxed and priced and all(priced):
            rows[i], done = row | {"check": None, "by": actor.name[:255]}, done + 1
    if done:
        sheet.rows, sheet.lane_count = rows, sum(usable(r) for r in rows)
        db.flush()
        record(db, "partner", sheet.partner_id, "rate_sheet", f"{sheet.filename}: {done} rates checked", actor)
        if sheet.status == "active":
            _recheck(db, sheet.partner_id)
    return done


def _edited(sheet: RateSheet, old: dict[str, Any], body: s.RateRowIn, general: bool) -> dict[str, Any]:
    currency = body.currency or old.get("currency") or sheet.partner.currency
    before = [*old.get("charges", [])]
    charges = []
    for i, c in enumerate(body.charges):
        # The place on the page stays with the figure it was read from, also when the figure is put right.
        was = before[i] if i < len(before) else None
        cell = was["cell"] if was else f"row {old['row']}"
        charges.append({**c.model_dump(), "size": was.get("size") if was else None, "cell": cell})
    new = {**old, "currency": currency, "check": None, "out": False, "charges": charges}
    if general:
        if len(charges) != 1:
            raise HTTPException(400, "Give the charge a name and an amount")
        return new
    origin, destination = (rate_reader.city(x.strip()) if x else "" for x in (body.origin, body.destination))
    if not origin or not destination:
        raise HTTPException(400, "Fill in where the lane begins and where it ends")
    cells = {b["from"]: b["cell"] for b in old.get("breaks", [])}
    breaks = [
        {"from": b.from_kg, "amount": b.amount, "cell": cells.get(b.from_kg, f"row {old['row']}")}
        for b in sorted(body.breaks, key=lambda b: b.from_kg)
    ]
    if not charges and not breaks:
        raise HTTPException(400, "A rate needs a price")
    unit = "kg" if breaks else next((c["per"] for c in charges if c["label"] == "Freight"), charges[0]["per"])
    equipment = rate_reader.box(body.equipment or "") if unit == "container" else None
    if unit == "container" and equipment is None:
        raise HTTPException(400, "Say which container this price is for, such as 20 or 40HC")
    mode = body.mode or old.get("mode") or ("air" if breaks else "sea" if unit in ("container", "cbm") else None)
    empty = {
        "transit_days": None,
        "free_days": None,
        "valid_from": None,
        "valid_until": None,
        "carrier": None,
        "remarks": None,
    }
    return empty | new | {
        "origin": origin[:120], "destination": destination[:120], "unit": unit, "equipment": equipment, "mode": mode,
        "breaks": breaks, "minimum": body.minimum,
    }  # fmt: skip


def _recheck(db: Session, partner_id: int) -> None:
    """Bills that are still open are judged by the rates we have now."""
    from app.services import invoices

    waiting = select(Invoice).where(Invoice.partner_id == partner_id, Invoice.status == "received")
    for bill in db.scalars(waiting.options(*invoices.LOAD).order_by(Invoice.id)).all():
        invoices.audit(db, bill)


def _date(text: Optional[str]) -> Optional[date]:
    return date.fromisoformat(text) if text else None


def _holds(sheet: RateSheet, row: dict[str, Any], on: date) -> bool:
    start, end = _date(row.get("valid_from")) or sheet.valid_from, _date(row.get("valid_until")) or sheet.valid_until
    return (start is None or start <= on) and (end is None or on <= end)


def _sheets(db: Session, partner_id: Optional[int] = None) -> list[RateSheet]:
    """The one taken into use last comes first, so a correction wins over what it corrects."""
    query = select(RateSheet).join(RateSheet.partner).where(RateSheet.status == "active").options(*FULL)
    if partner_id:
        query = query.where(RateSheet.partner_id == partner_id)
    else:
        query = query.where(Partner.active.is_(True))
    return list(db.scalars(query.order_by(RateSheet.activated_at.desc(), RateSheet.id.desc())))


# --- The price of one job -----------------------------------------------------------------------------


def boxes(equipment: Optional[str]) -> list[tuple[int, str]]:
    """ "2 x 40HC, 1 x 20GP" -> [(2, "40HC"), (1, "20")]."""
    from app.ai import rules

    hit = rules.containers(equipment or "")
    found = re.findall(r"(\d+) x (\S+)", str(hit.value)) if hit else []
    return [(int(n), kind) for n, text in found if (kind := rate_reader.box(text))]


def _place(name: Optional[str]) -> Optional[str]:
    return rate_reader.city(name) if name else None


def _on_lane(job: Quote | Shipment, row: dict[str, Any]) -> bool:
    if job.mode and row["mode"] and row["mode"] != job.mode:
        return False
    return _same_place(row["origin"], _place(job.origin), job.origin_country) and _same_place(
        row["destination"], _place(job.destination), job.destination_country
    )


def _line(label: str, amount: float, row: dict[str, Any], cell: str, how: str) -> dict[str, Any]:
    return {"label": label, "amount": round(amount, 2), "tab": row["tab"], "row": row["row"], "cell": cell, "how": how}


def _count(charge: dict[str, Any], units: dict[str, float]) -> Optional[float]:
    return units.get(charge["per"])


def _figure(value: float) -> str:
    return f"{value:,.2f}".removesuffix(".00")


def _priced(job: Quote | Shipment, row: dict[str, Any], count: float) -> Optional[tuple[list[dict], list[str]]]:
    """(lines, assumptions) for one row, or None when the job does not say how much there is."""
    lines, notes = [], []
    weight, volume = job.weight_kg or 0.0, job.volume_cbm or 0.0
    units: dict[str, float] = {"shipment": 1}
    if row["unit"] == "container":
        units["container"] = count
    if row["unit"] == "kg" or any(c["per"] == "kg" for c in row["charges"]):
        if not weight:
            return None
        units["kg"] = weight
        if row["mode"] == "air":
            heavy = math.ceil(round(max(weight, volume * AIR_KG_PER_CBM), 3))
            units["kg"] = heavy
            by = "volume" if volume * AIR_KG_PER_CBM > weight else "weight"
            notes.append(f"Charged on {heavy:,} kg, by {by}." + ("" if volume else " The volume is not known."))
    if row["unit"] == "cbm" or any(c["per"] == "cbm" for c in row["charges"]):
        if not volume:
            return None
        units["cbm"] = max(1.0, volume, weight / 1000)
        notes.append(f"Charged on {_figure(units['cbm'])} cbm or tonnes, whichever is more.")

    if row["breaks"]:
        kilos = units["kg"]
        fits = [b for b in row["breaks"] if b["from"] <= kilos]
        if not fits:
            return None
        used = fits[-1]
        total, how = used["amount"] * kilos, f"{_figure(kilos)} kg x {used['amount']:g}"
        # Paying for more weight at the next, lower rate can be cheaper, and carriers bill it that way.
        for step in row["breaks"]:
            if step["from"] > kilos and step["amount"] * step["from"] < total:
                used, total = step, step["amount"] * step["from"]
                how = f"{step['from']} kg x {step['amount']:g}, cheaper than the rate for {_figure(kilos)} kg"
        if row["minimum"] and total < row["minimum"]:
            total, how = row["minimum"], "the minimum charge"
        lines.append(_line("Air freight" if row["mode"] == "air" else "Freight", total, row, used["cell"], how))
    for charge in row["charges"]:
        many = _count(charge, units)
        if many is None:
            notes.append(f"{charge['label']} is not included: the sheet gives it per {charge['per']}.")
            continue
        total = charge["amount"] * many
        how = f"{_figure(many)} x {_figure(charge['amount'])}" if many != 1 else f"per {charge['per']}"
        if charge["label"] == "Freight" and row["minimum"] and total < row["minimum"]:
            total, how = row["minimum"], "the minimum charge"
        label = {"sea": "Ocean freight", "road": "Trucking"}.get(row["mode"] or "", "Freight")
        lines.append(_line(label if charge["label"] == "Freight" else charge["label"], total, row, charge["cell"], how))
    return lines, notes


def _add_up(groups: list[list[dict]]) -> list[dict]:
    """A documentation fee is per shipment, so two kinds of container do not pay it twice."""
    result: list[dict] = []
    for lines in groups:
        for line in lines:
            twin = next((x for x in result if x["label"] == line["label"] and x["row"] == line["row"]), None)
            if twin and line["how"] == "per shipment":
                continue
            result.append(line)
    return result


def _total(lines: list[dict]) -> float:
    return round(sum(x["amount"] for x in lines), 2)


def price(job: Quote | Shipment, sheet: RateSheet, on: date, *, highest: bool = False) -> Optional[dict[str, Any]]:
    """What this sheet asks for this job on this day. None when it has no rate, or the job lacks a detail.

    Where several rows fit, a quote takes the cheapest and says so. A bill is held against the dearest: we do not
    accuse a carrier over a row they may not have meant.
    """
    lane = [r for r in sheet.rows if usable(r) and _on_lane(job, r) and _holds(sheet, r, on)]
    exact = [r for r in lane if r["destination"] == _place(job.destination) and r["origin"] == _place(job.origin)]
    lane = exact or lane
    wanted = boxes(job.equipment)
    needs: list[tuple[float, list[dict]]] = []
    if wanted and any(r["unit"] == "container" for r in lane):
        needs = [(n, [r for r in lane if r["equipment"] == kind]) for n, kind in wanted]
    elif lane:
        loose = [r for r in lane if r["unit"] != "container"]
        needs = [(1, loose)]
    if not needs or not all(rows for _, rows in needs):
        return None
    pick, groups, notes, used = (max if highest else min), [], [], []
    for count, rows in needs:
        options = [(r, p) for r in rows if (p := _priced(job, r, count)) and p[0]]
        if len({r["currency"] for r, _ in options}) != 1:
            return None
        row, (lines, said) = pick(options, key=lambda x: _total(x[1][0]))
        if len({_total(p[0]) for _, p in options}) > 1 and not highest:
            notes.append(f"{len(options)} rows fit this lane. This is the cheapest, row {row['row']}.")
        groups.append(lines)
        notes += said
        used.append(row)
    if len({r["currency"] for r in used}) != 1:
        return None
    lines = _add_up(groups)
    until = min((d for d in [sheet.valid_until, *(_date(r.get("valid_until")) for r in used)] if d), default=None)
    return {
        "sheet": sheet,
        "rows": used,
        "currency": used[0]["currency"],
        "lines": lines,
        "total": _total(lines),
        "valid_until": until,
        "transit_days": max((r["transit_days"] for r in used if r["transit_days"] is not None), default=None),
        "free_days": min((r["free_days"] for r in used if r["free_days"] is not None), default=None),
        "carrier": next((r["carrier"] for r in used if r["carrier"]), None),
        "notes": list(dict.fromkeys(notes)),
    }


_SMALL_PRINT = re.compile(
    r"stack|subject to|exclu|not includ|on request|surcharge|detention|demurrage|hazard|dangerous|imo\b|overweight|dimension|validity|space",
    re.I,
)


def assumptions(found: dict[str, Any]) -> list[str]:
    """What the price takes for granted, so nobody learns it from the invoice."""
    sheet, said = found["sheet"], list(found["notes"])
    said += [
        f"{r['remarks']}." if not r["remarks"].endswith(".") else r["remarks"]
        for r in found["rows"]
        if r.get("remarks")
    ]
    if any(map(usable, sheet.general)):
        listed = [
            f"{c['label']} {g['currency']} {_figure(c['amount'])} per {c['per']}"
            for g in filter(usable, sheet.general)
            for c in g["charges"]
        ]
        more = f" and {len(listed) - 4} more" if len(listed) > 4 else ""
        said.append(f"Not added, but on the sheet: {', '.join(listed[:4])}{more}.")
    said += [n for n in sheet.notes if _SMALL_PRINT.search(n) and "hidden" not in n][:4]
    return list(dict.fromkeys(said))[:8]


def ref(found: dict[str, Any]) -> dict[str, Any]:
    sheet, first = found["sheet"], found["rows"][0]
    cells = [line["cell"] for line in found["lines"]]
    return {"sheet_id": sheet.id, "filename": sheet.filename, "tab": first["tab"], "row": first["row"], "cells": cells}


# --- For a quote -----------------------------------------------------------------------------------------


def find_for_quote(db: Session, quote: Quote) -> list[dict[str, Any]]:
    """The best contracted rate of each vendor, cheapest first as far as they can be compared."""
    if not billing.includes(db, "contract_rates"):
        return []
    if quote.kind != "freight" or not quote.origin or not quote.destination:
        return []
    on = max(quote.ready_on or utcnow().date(), utcnow().date())
    found: dict[int, dict[str, Any]] = {}
    for sheet in _sheets(db):
        if sheet.partner_id not in found and (hit := price(quote, sheet, on)):
            found[sheet.partner_id] = hit
    return sorted(found.values(), key=lambda x: x["total"])


def add_offers(db: Session, quote: Quote, actor: Actor) -> list[Offer]:
    """An offer per contracted rate. What a vendor offered for this very job stays as it is."""
    from app.services import quotes

    has = {o.partner_id for o in quote.offers if o.source != "sheet"}
    added = []
    for found in find_for_quote(db, quote):
        partner = found["sheet"].partner
        if partner.id in has:
            continue
        offer = quotes.record_offer(
            db,
            quote,
            partner,
            source="sheet",
            currency=found["currency"],
            lines=found["lines"],
            transit_days=found["transit_days"],
            free_days=found["free_days"],
            valid_until=found["valid_until"],
            carrier=found["carrier"],
            notes=" ".join(assumptions(found)) or None,
            rate_ref=ref(found),
            actor=actor,
        )
        added.append(offer)
    return added


# --- For a bill ----------------------------------------------------------------------------------------------


def moved_on(shipment: Shipment) -> date:
    """The day whose rates count: when it left, or was due to."""
    left = next((m.done_at for m in shipment.milestones if m.code == "departed" and m.done_at), None)
    return left.date() if left else shipment.etd or shipment.created_at.date()


def for_bill(db: Session, invoice: Invoice) -> Optional[dict[str, Any]]:
    """The contracted price of the job this bill is for, plus the sheet's general charges."""
    if invoice.shipment is None or not billing.includes(db, "contract_rates"):
        return None
    on = moved_on(invoice.shipment)
    for sheet in _sheets(db, invoice.partner_id):
        if found := price(invoice.shipment, sheet, on, highest=True):
            return found
    return None


def general_charge(found: dict[str, Any], label: str, shipment: Shipment) -> Optional[dict[str, Any]]:
    """A charge that is not part of the lane price, but is in the contract."""
    from app.services.invoices import charge_key

    many = {"container": sum(n for n, _ in boxes(shipment.equipment)) or 1, "shipment": 1}
    many |= {"kg": shipment.weight_kg or 0, "cbm": shipment.volume_cbm or 0}
    for group in filter(usable, found["sheet"].general):
        for charge in group["charges"]:
            if charge_key(charge["label"]) == charge_key(label) and group["currency"] == found["currency"]:
                total = charge["amount"] * many[charge["per"]]
                if total:
                    how = f"{_figure(many[charge['per']])} x {_figure(charge['amount'])}"
                    return _line(charge["label"], total, group, charge["cell"], how)
    return None


# --- API shapes ------------------------------------------------------------------------------------------------


def to_row(sheet: RateSheet, today: Optional[date] = None) -> s.RateSheetRow:
    today = today or utcnow().date()
    ended = sheet.valid_until is not None and sheet.valid_until < today
    return s.RateSheetRow(
        id=sheet.id,
        partner=s.PartnerBrief.model_validate(sheet.partner),
        filename=sheet.filename,
        status=sheet.status,
        source=sheet.source,
        valid_from=sheet.valid_from,
        valid_until=sheet.valid_until,
        ended=ended,
        lane_count=sheet.lane_count,
        skipped_count=len(sheet.skipped or []),
        check_count=to_check(sheet),
        activated_at=sheet.activated_at,
        activated_by=sheet.activated_by,
        created_at=sheet.created_at,
    )


def to_out(db: Session, sheet: RateSheet) -> s.RateSheetOut:
    return s.RateSheetOut(
        **to_row(sheet).model_dump(),
        rows=[{**r, "index": i} for i, r in enumerate(sheet.rows)],
        general=[{**r, "index": i} for i, r in enumerate(sheet.general)],
        notes=sheet.notes or [],
        skipped=sheet.skipped or [],
        file=files.to_out(db, db.get(File, sheet.file_id) if sheet.file_id else None),
    )


_PICTURES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")
_ABOUT_RATES = re.compile(r"\b(?:rates?|tariffs?|pricelist|prices?|pricing|contract)\b", re.I)


def looks_like_rates(db: Session, partner: Partner, file: File, *, subject: str = "") -> Optional[RateSheet]:
    """A sheet that came by mail. Silent when it is any other spreadsheet."""
    name = file.filename.lower()
    if not name.endswith((".xlsx", ".xlsm", ".csv", ".pdf", *_PICTURES)):
        return None
    if name.endswith(_PICTURES) or (name.endswith(".pdf") and len(file.text or "") < 50):
        # Reading a picture takes a while, and most of them are signatures and delivery notes.
        if not _ABOUT_RATES.search(re.sub(r"[_\W\d]+", " ", f"{file.filename} {subject}")):
            return None
    if file.filename.lower().endswith(".pdf") and (file.doc_type or "other") != "other":
        return None  # a bill of lading also has a port of loading and a list of figures
    if db.scalar(select(RateSheet.id).where(RateSheet.file_id == file.id)):
        return None
    try:
        reading = rate_reader.read(files.load(db, file) or b"", file.filename)
    except rate_reader.Unreadable:
        return None
    if sum(map(usable, reading.rows)) < 3 and not (
        reading.scanned and len(reading.rows) >= 3
    ):  # a price or two is an answer to a question, not a rate sheet
        return None
    return add(db, partner, file, source="email", actor=Actor.agent("rate_finder"))


def waiting(db: Session) -> list[RateSheet]:
    since = utcnow() - timedelta(days=60)
    return list(
        db.scalars(
            select(RateSheet).where(RateSheet.status == "draft", RateSheet.created_at >= since).order_by(RateSheet.id)
        )
    )
