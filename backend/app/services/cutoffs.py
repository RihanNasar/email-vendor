"""Cut-offs: the last moment the carrier takes the paperwork, the weight and the box. Miss one and the cargo is
rolled to a later sailing.

Carriers give them in the port's local time and rarely say so. They are kept exactly as written, a day and
perhaps a time, and only ever compared by day, so we never claim more precision than we were given.
"""

import re
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.domain import schemas as s
from app.domain.events import Actor, record

if TYPE_CHECKING:
    from app.domain.models import Shipment

WARN_DAYS = 2
ORDER = ("si", "vgm", "cy")
LABELS = {
    "sea": {"si": "Shipping instructions", "vgm": "Verified weight (VGM)", "cy": "Container at the port"},
    "air": {"si": "Air waybill details", "cy": "Cargo at the airport"},
}
ACTIONS = {
    "sea": {
        "si": "Send shipping instructions",
        "vgm": "Send the verified weight (VGM)",
        "cy": "Get the container to the port",
    },
    "air": {"si": "Send the air waybill details", "cy": "Get the cargo to the airport"},
}


# --- Where they stand ------------------------------------------------------------------------------


def applies(shipment: "Shipment") -> dict[str, str]:
    """code -> label. Only freight that leaves on a ship or a plane has cut-offs."""
    if shipment.quote and shipment.quote.kind != "freight":
        return {}
    return LABELS.get(shipment.mode or "", {})


def waiting_to_leave(shipment: "Shipment") -> bool:
    return shipment.status in ("planned", "booked")


def pending(shipment: "Shipment") -> list[tuple[str, date, Optional[str]]]:
    """(code, day, time) of the ones with a date that nobody has ticked off, soonest first. Empty once it has left."""
    if not waiting_to_leave(shipment):
        return []
    kept = shipment.cutoffs or {}
    found = [
        (code, date.fromisoformat(kept[code]["due_on"]), kept[code].get("due_time"))
        for code in applies(shipment)
        if kept.get(code, {}).get("due_on") and not kept[code].get("done_at")
    ]
    return sorted(found, key=lambda x: (x[1], x[2] or "99", ORDER.index(x[0])))


def pressing(shipment: "Shipment", today: date) -> Optional[tuple[str, date, Optional[str]]]:
    first = next(iter(pending(shipment)), None)
    return first if first and first[1] <= today + timedelta(days=WARN_DAYS) else None


def action(shipment: "Shipment", code: str) -> str:
    return ACTIONS[shipment.mode][code]


def to_out(shipment: "Shipment") -> list[s.CutoffOut]:
    kept = shipment.cutoffs or {}
    return [s.CutoffOut(code=code, label=label, **kept.get(code, {})) for code, label in applies(shipment).items()]


# --- Changing them ---------------------------------------------------------------------------------


def _said(value: dict[str, Any]) -> str:
    from app.services.shipments import day

    text = day(date.fromisoformat(value["due_on"]))
    return f"{text} at {value['due_time']}" if value.get("due_time") else text


def _keep(shipment: "Shipment", code: str, value: dict[str, Any]) -> None:
    # A new dict, because changes inside a JSON column are not noticed.
    shipment.cutoffs = {**(shipment.cutoffs or {}), code: value}
    shipment.updated_at = utcnow()


def change(db: Session, shipment: "Shipment", code: str, body: s.CutoffPatch, actor: Actor) -> None:
    """By a person, so whatever is saved counts as checked."""
    labels = applies(shipment)
    if code not in labels:
        raise HTTPException(404, "This shipment has no such cut-off")
    if shipment.status == "cancelled":
        raise HTTPException(409, "This shipment was cancelled")
    sent = body.model_dump(exclude_unset=True)
    before = dict((shipment.cutoffs or {}).get(code, {}))
    now = {**before, "source": "user"}
    if "due_on" in sent:
        now["due_on"] = body.due_on.isoformat() if body.due_on else None
        if body.due_on is None:
            now["due_time"] = None
    if "due_time" in sent and now.get("due_on"):
        now["due_time"] = body.due_time
    if body.done is not None and body.done != bool(before.get("done_at")):
        now["done_at"] = utcnow().isoformat() if body.done else None
        text = "done" if body.done else "not done yet"
        record(db, "shipment", shipment.id, "cutoff", f"{labels[code]}: {text}", actor, code=code)
    if [now.get(k) for k in ("due_on", "due_time")] != [before.get(k) for k in ("due_on", "due_time")]:
        text = f"cut-off is {_said(now)}" if now.get("due_on") else "cut-off removed"
        record(db, "shipment", shipment.id, "cutoff", f"{labels[code]}: {text}", actor, code=code)
    _keep(shipment, code, now)
    db.flush()


def from_mail(db: Session, shipment: "Shipment", found: dict[str, dict[str, Any]], actor: Actor) -> list[str]:
    """Fill in what a carrier wrote. A date a person has set is never replaced: the difference is pointed out instead."""
    from app.services.shipments import day

    labels, said = applies(shipment), []
    # Reading the mail can take a while. Somebody may have typed a date meanwhile.
    db.flush()
    db.refresh(shipment, ["cutoffs"])
    if not waiting_to_leave(shipment):
        return said
    for code, new in found.items():
        if code not in labels:
            continue
        old = (shipment.cutoffs or {}).get(code, {})
        same = old.get("due_on") == new["due_on"] and (
            not new.get("due_time") or old.get("due_time") == new["due_time"]
        )
        if same:
            continue
        if old.get("due_on") and old.get("source") == "user":
            text = f"{labels[code]}: a new email says the cut-off is {_said(new)}, you have {_said(old)}. Check which is right."
            record(db, "shipment", shipment.id, "cutoff", text, actor, code=code)
            said.append(text)
            continue
        moved = f", it was {day(date.fromisoformat(old['due_on']))}" if old.get("due_on") else ""
        _keep(shipment, code, {**new, "source": "email", "done_at": old.get("done_at")})
        text = f"{labels[code]}: cut-off is {_said(new)}{moved}"
        record(db, "shipment", shipment.id, "cutoff", text, actor, code=code)
        said.append(text)
    db.flush()
    return said


# --- Reading them ----------------------------------------------------------------------------------

_CUT = re.compile(r"\b(?:cut[\s\-]?offs?(?:\s+(?:date|time))?|closing(?:\s+(?:date|time))?|deadline)\b", re.I)
_NAMES = {
    "si": re.compile(r"\bS/?I\b|(?i:\bshipping\s+instructions?\b|\bdoc(?:s|ument(?:s|ation)?)?\b|\bB/?L\s+instructions?\b)"),
    "vgm": re.compile(r"\bVGM\b|(?i:\bverified\s+gross\s+mass\b)"),
    "cy": re.compile(
        r"\bCY\b|(?i:\bgate[\s\-]?in\b|\bport\b|\bterminal\b|\bcargo\b|\bcontainer\b|\bfull\s+return\b)"
    ),
}  # fmt: skip
_TIME = re.compile(r"\b([01]?\d|2[0-3])[:.h]([0-5]\d)\b\s*(am|pm)?|\b([01]\d|2[0-3])([0-5]\d)\s*(?:hrs?|hours|h)\b|\b(1[0-2]|[1-9])\s*(am|pm)\b", re.I)  # fmt: skip


def _time(text: str) -> Optional[str]:
    m = _TIME.search(text)
    if not m:
        return None
    hour, minute = int(m[1] or m[4] or m[6]), int(m[2] or m[5] or 0)
    half = (m[3] or m[7] or "").lower()
    if half == "pm" and hour < 12:
        hour += 12
    elif half == "am" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def read(text: str, today: Optional[date] = None) -> dict[str, dict[str, Any]]:
    """The cut-offs named in a booking confirmation: {"vgm": {"due_on", "due_time", "evidence"}}."""
    from app.ai import rules

    today, found = today or utcnow().date(), {}
    text = text[:60_000]
    cuts = list(_CUT.finditer(text))
    for i, cut in enumerate(cuts):
        start = max(text.rfind("\n", 0, cut.start()) + 1, cuts[i - 1].end() if i else 0, cut.start() - 60)
        end = min(cuts[i + 1].start() if i + 1 < len(cuts) else len(text), cut.end() + 70)
        before, rest = text[start : cut.start()], text[cut.end() : end].split("\n\n")[0]
        when = next(((m, day) for m, day, _ in rules.dates(rest, today)), None)
        if not when or not today - timedelta(days=30) <= when[1] <= today + timedelta(days=180):
            continue
        # "SI and VGM cut-off", else "Cut-off for VGM". What stands before the last full stop is another subject.
        before = re.split(r"[.;]\s", before)[-1]
        codes = [c for c, name in _NAMES.items() if name.search(before)]
        codes = codes or [c for c, name in _NAMES.items() if name.search(rest[: when[0].start()])]
        around = rest[: when[0].start()] + " " + rest[when[0].end() : when[0].end() + 22].split("\n")[0]
        stop = cut.end() + when[0].end()
        line_end = text.find("\n", stop)
        evidence = " ".join(text[start : line_end if 0 <= line_end <= stop + 60 else stop].split())[:200]
        for code in codes:
            found.setdefault(code, {"due_on": when[1].isoformat(), "due_time": _time(around), "evidence": evidence})
    return found
