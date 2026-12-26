"""Asks shipping lines where a shipment is, and acts on the answer.

The lines share one standard for this, DCSA Track & Trace 2.2: GET /events with a B/L, booking or container number.
They differ in how one signs in, and a little in spelling: Maersk names terminals without a port code, MSC writes
"unLocationCode". What they report is taken over only where it is certain which step it is about: a departure counts
when it is from our port of origin, not from the port where the box changes ships.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.automation import config as agent_config
from app.core import outbound, tenancy
from app.core.db import to_naive_utc, utcnow
from app.domain import plans
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import Connection, Shipment, Tracking, Workspace
from app.services import rate_reader, shipments
from app.services.partners import _same_place

log = logging.getLogger(__name__)
KEY = "carrier_tracking"
BATCH = 25  # shipments per company and round
MAX_PAGES = 5
KEEP = 60  # events shown per shipment
RETRY_HOURS = (0.25, 1, 4, 12)


@dataclass(frozen=True)
class Line:
    name: str
    url: Optional[str]
    words: tuple[str, ...]  # how people write its name
    codes: tuple[str, ...]  # what its B/L numbers begin with
    token_url: Optional[str] = None
    headers: tuple[tuple[str, str], ...] = ()  # (header, which secret goes in it)


LINES = {
    "maersk": Line(
        "Maersk", "https://api.maersk.com/track-and-trace-private/events", ("maersk", "sealand"), ("MAEU", "SEAU", "MCPU"),
        "https://api.maersk.com/customer-identity/oauth/v2/access_token", (("Consumer-Key", "client_id"),),
    ),
    "hapag": Line(
        "Hapag-Lloyd", "https://api.hlag.com/hlag/external/v2/events", ("hapag", "hlag"), ("HLCU",),
        None, (("X-IBM-Client-Id", "client_id"), ("X-IBM-Client-Secret", "client_secret")),
    ),
    "cma": Line(
        "CMA CGM", "https://apis.cma-cgm.net/operation/trackandtrace/v1/events", ("cma", "cgm"), ("CMDU",),
        None, (("keyId", "client_secret"),),
    ),
    "dcsa": Line("Another line", None, (), ()),
}  # fmt: skip


def check_setup(config: dict[str, Any], hidden: dict[str, str], need: Callable[[Any, str], None]) -> None:
    line = LINES.get(config.get("provider") or "")
    need(line, "Choose the shipping line.")
    if any(secret == "client_id" for _, secret in line.headers):
        need(hidden.get("client_id"), f"Fill in the client ID from the {line.name} developer site.")
    need(hidden.get("client_secret"), "Fill in the key.")
    if line.url is None:
        need(hidden.get("url"), "Fill in the address of their tracking service, ending in /events.")
        need(config.get("carrier"), "Fill in the name of the line, as it stands on your shipments.")
        need(config.get("header_name"), "Fill in the header their key goes in.")


# --- Asking ------------------------------------------------------------------------------------------


class _Desk:
    """One line, signed in once for a whole round."""

    def __init__(self, connection: Connection, hidden: dict[str, str]):
        self.line = LINES[connection.config["provider"]]
        self.name = connection.config.get("carrier") or self.line.name
        self.url = self.line.url or hidden.get("url") or ""
        self.hidden = hidden
        self.headers = {header: hidden.get(secret, "") for header, secret in self.line.headers}
        if self.line.url is None:
            self.headers[connection.config["header_name"]] = hidden.get("client_secret", "")
        self._signed_in = self.line.token_url is None

    def _sign_in(self) -> None:
        if self._signed_in:
            return
        form = {
            "grant_type": "client_credentials",
            "client_id": self.hidden.get("client_id", ""),
            "client_secret": self.hidden.get("client_secret", ""),
        }
        answer = outbound.request("POST", self.line.token_url, headers=self.headers, data=form)
        token = answer.json().get("access_token") if answer.status == 200 else None
        if not token:
            raise outbound.Unreachable(f"{self.name} did not accept the key", answer.status)
        self.headers["Authorization"] = f"Bearer {token}"
        self._signed_in = True

    def events(self, **reference: str) -> list[dict[str, Any]]:
        """Empty when they do not know the number."""
        self._sign_in()
        found: list[dict[str, Any]] = []
        params: dict[str, Any] = {**reference, "limit": 100}
        for _ in range(MAX_PAGES):
            answer = outbound.request("GET", self.url, headers=self.headers, params=params)
            if answer.status in (204, 404):
                break
            if answer.status in (401, 403):
                raise outbound.Unreachable(f"{self.name} did not accept the key ({answer.status})", answer.status)
            if answer.status == 400:  # a number that is not shaped like one of theirs
                break
            if answer.status != 200:
                raise outbound.Unreachable(f"{self.name} answered with an error ({answer.status})", answer.status)
            body = answer.json()
            rows = body.get("events", []) if isinstance(body, dict) else body
            found += [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
            cursor = answer.headers.get("Next-Page")
            if cursor and "cursor=" in cursor:  # a link or only the value; both are in use
                cursor = outbound.httpx.URL(cursor).params.get("cursor")
            if not cursor or not rows or cursor == params.get("cursor"):
                break
            params["cursor"] = cursor
        return found


def _references(shipment: Shipment, desk: _Desk) -> list[dict[str, str]]:
    """A B/L or booking first: a container is used again for the next cargo."""
    found = []
    if bl := shipments._code(shipment.bl_no or ""):
        if desk.line is LINES["maersk"]:  # they want it without their own four letters
            bl = re.sub(rf"^(?:{'|'.join(desk.line.codes)})(?=\d)", "", bl)
        found.append({"transportDocumentReference": bl})
    if booking := shipments._code(shipment.booking_no or ""):
        found.append({"carrierBookingReference": booking})
    box = next(iter(sorted(shipments._containers(shipment.container_no))), None)
    if box and shipments.container_check(box):
        found.append({"equipmentReference": box})
    return found


def fetch(shipment: Shipment, desk: _Desk) -> list[dict[str, Any]]:
    for reference in _references(shipment, desk):
        if raw := desk.events(**reference):
            found = [e for e in map(read, raw) if e]
            if "equipmentReference" in reference:
                start = min(shipment.created_at.date(), shipment.etd or date.max) - timedelta(days=30)
                found = [e for e in found if e["on"] >= start.isoformat()]
            if found:
                return found
    return []


# --- Reading what they say ------------------------------------------------------------------------------

_BOXES = {
    "LOAD": "Loaded",
    "DISC": "Unloaded",
    "GTIN": "Gated in",
    "GTOT": "Gated out",
    "PICK": "Picked up",
    "DROP": "Dropped off",
    "STUF": "Packed",
    "STRP": "Unpacked",
    "INSP": "Inspected",
}
_PAPERS = {
    "CUS": "customs inspection",
    "SRM": "release",
    "TRD": "B/L",
    "BKG": "booking",
    "SHI": "shipping instructions",
}
_PAPERS |= {"CBR": "booking request", "ARN": "arrival notice", "VGM": "verified weight", "CAS": "cargo survey"}


def _get(row: Any, *names: str) -> Any:
    """The same field under different capitals."""
    if not isinstance(row, dict):
        return None
    lower = {k.lower(): v for k, v in row.items()}
    return next((lower[n.lower()] for n in names if lower.get(n.lower()) not in (None, "")), None)


def read(row: dict[str, Any]) -> Optional[dict[str, Any]]:
    """One of theirs, in our words. None for what is of no use, such as an event without a time."""
    try:
        when = datetime.fromisoformat(str(_get(row, "eventDateTime")).replace("Z", "+00:00"))
        told = datetime.fromisoformat(str(_get(row, "eventCreatedDateTime") or when.isoformat()).replace("Z", "+00:00"))
    except ValueError:
        return None
    kind = _get(row, "eventType")
    code = _get(row, "transportEventTypeCode", "equipmentEventTypeCode", "shipmentEventTypeCode")
    if kind not in ("TRANSPORT", "EQUIPMENT", "SHIPMENT") or not code:
        return None
    call = _get(row, "transportCall") or {}
    spots = [_get(row, "eventLocation"), _get(call, "location"), call]
    port = next((p for x in spots if (p := _get(x, "UNLocationCode"))), None)
    names = [_get(x, "locationName") for x in spots] + [_get(_get(x, "address"), "cityName") for x in spots]
    names += [_get(call, "otherFacility")]
    names = [rate_reader._text(n)[:120] for n in names if n]
    vessel = _get(_get(call, "vessel"), "vesselName")
    empty = _get(row, "emptyIndicatorCode") == "EMPTY"
    if kind == "TRANSPORT":
        what = {"ARRI": "Arrived", "DEPA": "Departed"}.get(code, code)
    elif kind == "EQUIPMENT":
        what = _BOXES.get(code, code) + (", empty" if empty else "")
    else:
        paper = _PAPERS.get(_get(row, "documentTypeCode") or "", "shipment")
        what = {"HOLD": f"On hold: {paper}", "RELS": f"Released: {paper}"}.get(code)
        if what is None:
            return None  # drafts and approvals of papers are not about where the cargo is
    voyage = _get(call, "exportVoyageNumber", "importVoyageNumber", "carrierVoyageNumber")
    return {
        "type": kind,
        "code": code,
        "sure": _get(row, "eventClassifierCode") or "ACT",
        "at": to_naive_utc(when).isoformat(timespec="minutes"),
        "on": when.date().isoformat(),  # the day it is there, not in UTC
        "told": to_naive_utc(told).isoformat(timespec="seconds"),
        "text": what,
        "place": _place(port, names),
        "port": port,
        "names": names[:4],
        "by": _get(call, "modeOfTransport"),
        "vessel": f"{vessel} {voyage}" if vessel and voyage else vessel,
        "box": _get(row, "equipmentReference"),
        "empty": empty,
        "paper": _get(row, "documentTypeCode"),
        "why": rate_reader._text(_get(row, "reason", "changeRemark"))[:200] or None,
    }


def _place(port: Optional[str], names: list[str]) -> Optional[str]:
    known = rate_reader.city(port) if port else None
    if known and known != port:
        return known
    return next((n.title() if n.isupper() else n for n in names if n != port), port)


def _is_at(event: dict[str, Any], place: Optional[str]) -> bool:
    if not place:
        return False
    wanted = rate_reader.city(place)
    if event["port"] and rate_reader.city(event["port"]) != event["port"]:  # a port code we know settles it
        return _same_place(rate_reader.city(event["port"]), wanted)
    return any(_same_place(wanted, name) for name in event["names"])


def _pick(events: list[dict], code: str, place: Optional[str], *sure: str, **want: Any) -> list[dict]:
    return [
        e
        for e in events
        if e["code"] == code
        and e["sure"] in sure
        and all(e[k] == v for k, v in want.items())
        and _is_at(e, place)
        and (e["sure"] != "ACT" or e["at"] <= (utcnow() + timedelta(days=1)).isoformat())
    ]


def _expected(events: list[dict], code: str, place: Optional[str]) -> Optional[dict]:
    """The latest word on it. An estimate says more than the plan."""
    found = _pick(events, code, place, "EST", type="TRANSPORT") or _pick(events, code, place, "PLN", type="TRANSPORT")
    return max(found, key=lambda e: e["told"], default=None)


# --- Acting on it -----------------------------------------------------------------------------------------


def apply(db: Session, shipment: Shipment, tracking: Tracking, events: list[dict[str, Any]], name: str) -> None:
    """Takes over only what they changed since last time, so a date somebody corrected here stays corrected."""
    actor, said = Actor.agent(KEY), dict(tracking.said or {})
    waiting = shipment.status in ("planned", "booked")
    left = min(_pick(events, "DEPA", shipment.origin, "ACT", type="TRANSPORT"), key=lambda e: e["at"], default=None)
    there = min(
        _pick(events, "ARRI", shipment.destination, "ACT", type="TRANSPORT"), key=lambda e: e["at"], default=None
    )
    there = there or min(_pick(events, "DISC", shipment.destination, "ACT"), key=lambda e: e["at"], default=None)

    changes: dict[str, Any] = {}
    leaving, coming = _expected(events, "DEPA", shipment.origin), _expected(events, "ARRI", shipment.destination)
    if leaving and waiting and not left and said.get("etd") != leaving["on"]:
        said["etd"] = leaving["on"]
        changes["etd"] = date.fromisoformat(leaving["on"])
    if coming and not there and shipments.RANK.get(shipment.status, 9) < shipments.RANK["arrived"]:
        if said.get("eta") != coming["on"]:
            said["eta"] = coming["on"]
            changes["eta"] = date.fromisoformat(coming["on"])
    boxes = list(dict.fromkeys(e["box"] for e in events if e["box"]))
    if not shipment.container_no and boxes:
        changes["container_no"] = ", ".join(boxes[:20])
    ship = (left or leaving or {}).get("vessel")
    if ship and said.get("vessel") != ship:
        said["vessel"] = ship
        changes["vessel"] = ship[:255]
    if changes:
        try:
            with db.begin_nested():
                shipments.update(db, shipment, changes, actor)
        except HTTPException as exc:  # their dates contradict ours, for a person to sort out
            log.info("Tracking dates for %s not used: %s", shipment.ref, exc.detail)
            db.refresh(shipment)

    out = [e for e in _pick(events, "GTOT", shipment.destination, "ACT", empty=False)]
    all_out = out and {e["box"] for e in out} >= set(boxes)
    steps = [
        ("departed", left),
        ("arrived", there),
        ("out_for_delivery", max(out, key=lambda e: e["at"]) if all_out else None),
    ]
    done = dict(said.get("done") or {})
    for code, event in steps:
        step = shipments._milestone(shipment, code)
        if event is None or step is None or done.get(code) == event["at"]:
            continue
        done[code] = event["at"]
        if step.done_at is None:
            at = datetime.fromisoformat(event["at"])
            shipments.complete_milestone(
                db, shipment, code, done_at=min(at, utcnow()), note=f"Reported by {name}", actor=actor
            )
    said["done"] = done
    _box_is_in(shipment, events)
    _troubles(db, shipment, tracking, events, said, name, bool(left or there), actor)
    tracking.said = said
    db.flush()


def _box_is_in(shipment: Shipment, events: list[dict[str, Any]]) -> None:
    """The full box is through the gate, so that cut-off is met."""
    cut = (shipment.cutoffs or {}).get("cy") or {}
    inside = _pick(events, "GTIN", shipment.origin, "ACT", empty=False)
    if cut.get("due_on") and not cut.get("done_at") and inside:
        shipment.cutoffs = {**shipment.cutoffs, "cy": {**cut, "done_at": min(e["at"] for e in inside)}}


def _troubles(
    db: Session,
    shipment: Shipment,
    tracking: Tracking,
    events: list[dict],
    said: dict,
    name: str,
    moving: bool,
    actor: Actor,
) -> None:
    late = agent_config.options(db, KEY)["late_days"]
    found: Optional[tuple[str, str]] = None
    papers = sorted((e for e in events if e["type"] == "SHIPMENT"), key=lambda e: e["at"])
    last = {e["paper"]: e for e in papers}
    held = next((e for e in last.values() if e["code"] == "HOLD"), None)
    if held:
        why = f" ({held['why']})" if held["why"] else ""
        kind = "customs" if held["paper"] == "CUS" else "other"
        found = (kind, f"{name}: {held['text'][0].lower()}{held['text'][1:]}{why}")
    elif (
        shipment.status in ("planned", "booked")
        and shipment.etd
        and not moving
        and shipment.etd < utcnow().date() - timedelta(days=late)
        and any(_is_at(e, shipment.origin) for e in events)
    ):
        found = (
            "missed_departure",
            f"{name} shows no departure from {shipment.origin}. It was planned for {shipments.day(shipment.etd)}",
        )

    ours = shipment.exception is not None and shipment.exception == tracking.raised
    if found and found[1] != said.get("trouble") and (shipment.exception is None or ours):
        shipments.update(db, shipment, {"exception": found[1], "exception_kind": found[0]}, actor)
        tracking.raised = said["trouble"] = shipment.exception
    elif not found and ours:
        shipments.update(db, shipment, {"exception": None}, actor)
        tracking.raised = None
    if not found:
        said.pop("trouble", None)


# --- Which line, and when ------------------------------------------------------------------------------------


def desk_for(shipment: Shipment, connections: list[Connection]) -> Optional[Connection]:
    """The line this shipment is with. None rather than a guess."""
    if shipment.mode not in (None, "sea") or shipment.status in shipments.CLOSED:
        return None
    carrier = f" {re.sub(r'[^a-z0-9]+', ' ', (shipment.carrier or '').lower())} "
    number = shipments._code(shipment.bl_no or "") or shipments._code(shipment.booking_no or "")
    for c in connections:
        line = LINES[c.config["provider"]]
        words = line.words or (re.sub(r"[^a-z0-9]+", " ", (c.config.get("carrier") or "").lower()).strip(),)
        codes = line.codes or ((c.config["scac"],) if c.config.get("scac") else ())
        by_vendor = c.config.get("partner_id") and c.config["partner_id"] == shipment.partner_id
        if by_vendor or any(w and f" {w} " in carrier for w in words) or (codes and number.startswith(codes)):
            return c
    return None


def lines(db: Session) -> list[Connection]:
    if not plans.has(db.get(Workspace, tenancy.required(db)), "integrations"):
        return []
    query = select(Connection).where(Connection.kind == "carrier", Connection.active.is_(True)).order_by(Connection.id)
    return list(db.scalars(query))


def _row(db: Session, shipment: Shipment) -> Tracking:
    row = db.scalar(select(Tracking).where(Tracking.shipment_id == shipment.id))
    if row is None:
        row = Tracking(shipment_id=shipment.id, events=[], said={})
        db.add(row)
        db.flush()
    return row


def check(db: Session, shipment: Shipment, connection: Connection, desk: _Desk) -> Tracking:
    """Commits. Nothing is locked while the line is thinking. Raises Unreachable."""
    db.commit()
    found = fetch(shipment, desk)
    shipment_id = shipment.id
    db.expire_all()
    shipment = shipments.get(db, shipment_id)  # somebody may have worked on it meanwhile
    row = _row(db, shipment)
    row.connection_id, row.checked_at = connection.id, utcnow()
    row.next_at = utcnow() + timedelta(hours=max(1, agent_config.options(db, KEY)["every_hours"]))
    row.error = None if found else f"{desk.name} does not know this B/L, booking or container yet"
    if found:
        row.events = sorted(found, key=lambda e: e["at"], reverse=True)[:KEEP]
        if shipment.status not in shipments.CLOSED:
            apply(db, shipment, row, found, desk.name)
    db.commit()
    return row


def run(db: Session, keep_going=lambda: True) -> int:
    """Commits. Asks about the shipments whose turn it is."""
    from app.services import connections as setup

    if agent_config.mode(db, KEY) == "off":
        return 0
    now = utcnow()
    open_lines = [c for c in lines(db) if c.next_try_at is None or c.next_try_at <= now]
    if not open_lines:
        return 0
    numbered = or_(Shipment.bl_no.is_not(None), Shipment.booking_no.is_not(None), Shipment.container_no.is_not(None))
    query = (
        select(Shipment.id)
        .outerjoin(Tracking, Tracking.shipment_id == Shipment.id)
        .where(Shipment.status.not_in(shipments.CLOSED), numbered)
        .where(or_(Tracking.id.is_(None), Tracking.next_at.is_(None), Tracking.next_at <= now))
        .order_by(Tracking.next_at.is_not(None), Tracking.next_at, Shipment.id)
    )
    desks: dict[int, _Desk] = {}
    asked = 0
    for shipment_id in db.scalars(query).all():
        if asked >= BATCH or not open_lines or not keep_going():
            break
        shipment = shipments.get(db, shipment_id)
        connection = desk_for(shipment, open_lines)
        if connection is None:
            continue
        asked += 1
        connection_id = connection.id
        try:
            if connection_id not in desks:
                desks[connection_id] = _Desk(connection, setup.unlock(db, connection))
            check(db, shipment, connection, desks[connection_id])
            connection = db.get(Connection, connection_id)
            connection.last_ok_at, connection.last_error = utcnow(), None
            connection.failures, connection.next_try_at = 0, None
        except outbound.Unreachable as exc:
            db.rollback()
            connection = db.get(Connection, connection_id)
            wait = RETRY_HOURS[min(connection.failures, len(RETRY_HOURS) - 1)]
            connection.last_error, connection.failures = str(exc), connection.failures + 1
            connection.next_try_at = utcnow() + timedelta(hours=wait)
            open_lines = [c for c in open_lines if c.id != connection_id]
        except Exception:
            log.exception("Tracking failed for shipment %s", shipment_id)
            db.rollback()
            row = _row(db, shipments.get(db, shipment_id))
            row.error, row.next_at = "Something went wrong while reading their answer", utcnow() + timedelta(hours=12)
        db.commit()
    return asked


def check_now(db: Session, shipment: Shipment) -> None:
    """Somebody pressed the button. Raises a message for them."""
    from app.services import connections as setup

    connection = desk_for(shipment, lines(db))
    if connection is None:
        raise HTTPException(
            409,
            "None of your connected shipping lines carries this shipment. Fill in the carrier, or add the line in Settings.",
        )
    if not _references(shipment, desk := _Desk(connection, setup.unlock(db, connection))):
        raise HTTPException(409, "Add the B/L, booking or container number first")
    try:
        check(db, shipment, connection, desk)
    except outbound.Unreachable as exc:
        raise HTTPException(502, f"{exc}.") from None


def try_out(db: Session, connection: Connection, hidden: dict[str, str]) -> tuple[bool, str]:
    desk = _Desk(connection, hidden)
    mine = [x for x in shipments.active(db) if desk_for(x, [connection]) and _references(x, desk)][:3]
    db.commit()
    try:
        for shipment in mine:
            if found := fetch(shipment, desk):
                return True, f"It works. {desk.name} knows {shipment.ref} and reports {len(found)} events."
        if not mine:
            desk.events(equipmentReference="MSKU0000006")  # belongs to nobody; only shows whether the key is accepted
            return True, f"{desk.name} accepted the key. You have no open shipment with them to look up yet."
    except outbound.Unreachable as exc:
        return False, f"{exc}."
    return True, f"{desk.name} accepted the key, but does not know any of your open shipments with them yet."


def _shown(events: list[dict[str, Any]]) -> list[s.TrackingEvent]:
    """Thirty boxes loaded on one day are one line."""
    groups: dict[tuple, list[dict]] = {}
    for e in events:
        groups.setdefault((e["on"], e["sure"], e["text"], e["place"], e["vessel"]), []).append(e)
    result = []
    for (on, sure, text, place, vessel), same in groups.items():
        boxes = {e["box"] for e in same if e["box"]}
        which = f"{len(boxes)} containers" if len(boxes) > 1 else next(iter(boxes), None)
        result.append(s.TrackingEvent(on=on, sure=sure, text=text, place=place, vessel=vessel, box=which))
    return result


def to_out(db: Session, shipment: Shipment) -> Optional[s.TrackingOut]:
    """None when no connected line carries this shipment."""
    row = db.scalar(select(Tracking).where(Tracking.shipment_id == shipment.id))
    connection = desk_for(shipment, lines(db))
    if connection is None and (row is None or not row.events):
        return None
    if connection is None and row.connection_id:
        connection = db.get(Connection, row.connection_id)
    name = (
        (connection.config.get("carrier") or LINES[connection.config["provider"]].name) if connection else "The carrier"
    )
    return s.TrackingOut(
        carrier=name,
        checked_at=row.checked_at if row else None,
        error=(row.error if row else None) or (connection.last_error if connection and connection.failures else None),
        events=_shown(row.events if row else []),
        can_check=connection is not None and connection.active,
    )
