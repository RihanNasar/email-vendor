"""CargoWise, both ways, in its own Universal XML over the HTTP eAdaptor. No program in between.

Out: a UniversalEvent for each step and each new date, on the CargoWise shipment whose number stands on ours.
In:  CargoWise posts its shipments and events to /api/v1/system/cargowise, and ours follow.

Only departure and arrival have a code everywhere (DEP, ARV). Which code a company uses for the other steps is set up in
their CargoWise, so those stay unsent until somebody fills them in.
"""

import base64
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional
from xml.etree import ElementTree as ET

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import outbound
from app.core.db import to_naive_utc, utcnow
from app.domain.events import Actor
from app.domain.models import Event, Shipment
from app.services import shipments

NAMESPACE = "http://www.cargowise.com/Schemas/Universal/2011/11"
CODES = {"departed": "DEP", "arrived": "ARV"}
TOPICS = ("shipment.milestone", "shipment.dates", "shipment.problem")
MAX_BYTES = 10 * 1024 * 1024
MODES = {"SEA": "sea", "AIR": "air", "ROA": "road", "RAI": "rail"}


class Refused(Exception):
    """They got it and will not take it. The message is for the person who set up the connection."""


# --- Out -----------------------------------------------------------------------------------------------


def _add(parent: ET.Element, name: str, text: Any = None) -> ET.Element:
    child = ET.SubElement(parent, f"{{{NAMESPACE}}}{name}")
    if text is not None:
        child.text = re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(text))
    return child


def event_xml(
    config: dict[str, Any], key: str, code: str, at: datetime, *, estimate: bool, reference: str = ""
) -> bytes:
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}UniversalEvent", {"version": "1.1"})
    event = _add(root, "Event")
    context = _add(event, "DataContext")
    target = _add(_add(context, "DataTargetCollection"), "DataTarget")
    _add(target, "Type", config.get("target") or "ForwardingShipment")
    _add(target, "Key", key)
    if config.get("company"):
        _add(_add(context, "Company"), "Code", config["company"])
    for name in ("enterprise", "server"):
        if config.get(name):
            _add(context, f"{name.title()}ID", config[name])
    _add(event, "EventTime", at.isoformat(timespec="seconds"))
    _add(event, "EventType", code)
    if reference:
        _add(event, "EventReference", reference[:200])
    _add(event, "IsEstimate", "true" if estimate else "false")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def message(db: Session, config: dict[str, Any], event: Event) -> Optional[bytes]:
    """None when there is nothing for them in it: another kind of event, no code, or a shipment they do not know."""
    row = db.get(Shipment, event.entity_id) if event.entity_type == "shipment" else None
    # What came from a system by key is most likely what CargoWise itself just told us.
    if row is None or not row.external_ref or event.actor_type == "system":
        return None
    codes, data = {**CODES, **(config.get("event_codes") or {})}, event.data or {}
    if event.verb in ("etd_changed", "eta_changed"):
        code = codes.get("departed" if event.verb == "etd_changed" else "arrived")
        if not code or not data.get("to"):
            return None
        at = datetime.fromisoformat(data["to"])
        return event_xml(config, row.external_ref, code, at, estimate=True, reference=event.text)
    if event.verb == "milestone":
        step = shipments._milestone(row, data.get("code") or "")
        code = codes.get(data.get("code") or "")
        if step is None or step.done_at is None or not code:
            return None
        return event_xml(config, row.external_ref, code, step.done_at, estimate=False, reference=event.text)
    if event.verb == "exception" and codes.get("problem"):
        return event_xml(
            config, row.external_ref, codes["problem"], event.created_at, estimate=False, reference=event.text
        )
    return None


def send(hidden: dict[str, str], body: bytes) -> outbound.Answer:
    """Raises Refused when they answer 200 and say in the body that it failed, which is how CargoWise does it."""
    login = base64.b64encode(f"{hidden.get('username', '')}:{hidden.get('password', '')}".encode()).decode()
    headers = {
        "Authorization": f"Basic {login}",
        "Content-Type": "application/xml; charset=utf-8",
        "Accept": "application/xml",
    }
    answer = outbound.request("POST", hidden["url"], headers=headers, content=body, timeout=60)
    if 200 <= answer.status < 300 and answer.content.strip():
        try:
            status, log = outcome(answer.content)
        except ValueError:
            return answer
        if status and status.upper() != "PRS":  # processed
            raise Refused(f"CargoWise did not take it ({status}){f': {log}' if log else ''}")
    return answer


def outcome(content: bytes) -> tuple[Optional[str], str]:
    root = parse(content)
    log = " ".join((_text(root, "ProcessingLog") or "").split())
    return _text(root, "Status"), log[:400]


# --- In --------------------------------------------------------------------------------------------------


def parse(content: bytes) -> ET.Element:
    """Raises ValueError. A document that declares entities is refused: that is how small files are made to explode."""
    if len(content) > MAX_BYTES:
        raise ValueError("The message is too large")
    head = content[:4096].replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise ValueError("The message has a DOCTYPE, which we do not accept")
    try:
        return ET.fromstring(content)
    except ET.ParseError:
        raise ValueError("That is not well-formed XML") from None


def _name(node: ET.Element) -> str:
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""


def _child(node: Optional[ET.Element], *path: str) -> Optional[ET.Element]:
    """Straight down, whatever the namespace."""
    for step in path:
        if node is None:
            return None
        node = next((c for c in node if _name(c) == step), None)
    return node


def _text(node: Optional[ET.Element], *path: str) -> Optional[str]:
    """The text of a child, or of a grandchild called Code or Name when the child only wraps one."""
    found = _child(node, *path)
    text = " ".join((found.text or "").split()) if found is not None else ""
    return text or None


def _all(node: ET.Element, name: str) -> list[ET.Element]:
    return [n for n in node.iter() if _name(n) == name]


def _under(node: ET.Element, holder: str, name: str) -> list[ET.Element]:
    inside = _child(node, holder)
    return [] if inside is None else _all(inside, name)


@dataclass
class Incoming:
    key: str
    fields: dict[str, Any] = field(default_factory=dict)  # Shipment columns
    done: dict[str, datetime] = field(default_factory=dict)  # step -> when
    create: bool = False  # a whole shipment, not only news about one


def _keys(node: ET.Element, wanted: str) -> Optional[str]:
    for kind in ("DataSource", "DataTarget"):
        for source in _under(node, "DataContext", kind):
            if _text(source, "Type") == wanted and _text(source, "Key"):
                return _text(source, "Key")
    return None


def _moment(text: Optional[str]) -> Optional[datetime]:
    try:
        found = datetime.fromisoformat(text) if text else None
    except ValueError:
        return None
    return found if found and found.year > 1901 else None  # they write 1 January 1900 for "not known"


def _number(text: Optional[str]) -> Optional[float]:
    try:
        return float(text) if text and float(text) > 0 else None
    except ValueError:
        return None


def _port(node: ET.Element, *names: str) -> Optional[str]:
    return next((v for n in names if (v := _text(node, n, "Name") or _text(node, n, "Code"))), None)


def _party(node: ET.Element, *kinds: str) -> Optional[str]:
    for address in _under(node, "OrganizationAddressCollection", "OrganizationAddress"):
        if _text(address, "AddressType") in kinds and _text(address, "CompanyName"):
            return _text(address, "CompanyName")
    return None


def _shipment(node: ET.Element, target: str, above: Optional[ET.Element] = None) -> Optional[Incoming]:
    """above: the consol it travels in, which knows the ship and the containers."""
    key = _keys(node, target)
    if key is None:
        return None
    around = [n for n in (node, above) if n is not None]

    def first(*path: str) -> Optional[str]:
        return next((v for n in around if (v := _text(n, *path))), None)

    weight, volume = _number(_text(node, "TotalWeight")), _number(_text(node, "TotalVolume"))
    if weight and _text(node, "TotalWeightUnit", "Code") == "LB":
        weight *= 0.45359237
    if volume and _text(node, "TotalVolumeUnit", "Code") == "CF":
        volume *= 0.0283168466
    packs = _number(_text(node, "OuterPacks")) or _number(_text(node, "TotalNoOfPacks"))
    kind = _text(node, "OuterPacksPackageType", "Code") or _text(node, "TotalNoOfPacksPackageType", "Code")
    vessel, voyage = first("VesselName"), first("VoyageFlightNo")
    # Its own boxes. Those of the consol only when it does not name any: they are shared with others.
    boxes = next(
        (
            b
            for n in around
            if (b := [v for c in _under(n, "ContainerCollection", "Container") if (v := _text(c, "ContainerNumber"))])
        ),
        [],
    )
    fields = {
        "mode": MODES.get(first("TransportMode", "Code") or ""),
        "origin": _port(node, "PortOfOrigin", "PortOfLoading"),
        "destination": _port(node, "PortOfDestination", "PortOfDischarge"),
        "incoterm": _text(node, "ShipmentIncoTerm", "Code"),
        "commodity": _text(node, "GoodsDescription"),
        "packages": f"{packs:g} {kind or 'packages'}" if packs else None,
        "weight_kg": round(weight, 3) if weight else None,
        "volume_cbm": round(volume, 3) if volume else None,
        "shipper": _party(node, "ConsignorDocumentaryAddress", "ConsignorPickupDeliveryAddress"),
        "consignee": _party(node, "ConsigneeDocumentaryAddress", "ConsigneePickupDeliveryAddress"),
        "carrier": next((v for n in reversed(around) if (v := _party(n, "ShippingLineAddress", "Carrier"))), None),
        "vessel": f"{vessel} {voyage}" if vessel and voyage else vessel or voyage,
        "bl_no": (_text(above, "WayBillNumber") if above is not None else None) or _text(node, "WayBillNumber"),
        "booking_no": first("BookingConfirmationReference"),
        "container_no": ", ".join(dict.fromkeys(boxes)) or None,
    }
    result = Incoming(key, create=True)
    _dates(result, around)
    result.fields = {k: v for k, v in fields.items() if v is not None} | result.fields
    return result


def _dates(result: Incoming, around: list[ET.Element]) -> None:
    """From the legs of the main journey when they are there, else from the list of dates."""
    legs = [leg for n in around for leg in _under(n, "TransportLegCollection", "TransportLeg")]
    legs.sort(key=lambda leg: _number(_text(leg, "LegOrder")) or 0)
    for name, step, leg in (("Departure", "departed", legs[:1]), ("Arrival", "arrived", legs[-1:])):
        planned = _moment(_text(leg[0], f"Estimated{name}")) if leg else None
        actual = _moment(_text(leg[0], f"Actual{name}")) if leg else None
        for entry in [d for n in around for d in _under(n, "DateCollection", "Date")]:
            if _text(entry, "Type") == name and (value := _moment(_text(entry, "Value"))):
                if (_text(entry, "IsEstimate") or "true").lower() == "false":
                    actual = actual or value
                else:
                    planned = planned or value
        if planned:
            result.fields["etd" if step == "departed" else "eta"] = planned.date()
        if actual:
            result.done[step] = actual


def _event(node: ET.Element, target: str, codes: dict[str, str]) -> Optional[Incoming]:
    key, code, at = _keys(node, target), _text(node, "EventType"), _moment(_text(node, "EventTime"))
    step = next((s for s, c in codes.items() if c == code), None)
    if key is None or step is None or step == "problem" or at is None:
        return None
    if (_text(node, "IsEstimate") or "false").lower() == "true":
        name = {"departed": "etd", "arrived": "eta"}.get(step)
        return Incoming(key, fields={name: at.date()}) if name else None
    return Incoming(key, done={step: at})


def read(content: bytes, config: dict[str, Any]) -> list[Incoming]:
    """Raises ValueError."""
    root, target = parse(content), config.get("target") or "ForwardingShipment"
    codes = {**CODES, **(config.get("event_codes") or {})}
    found: list[Optional[Incoming]] = []
    for wrapper in [n for n in root.iter() if _name(n) == "UniversalShipment"]:
        for node in [c for c in wrapper if _name(c) == "Shipment"]:
            found.append(_shipment(node, target))
            found += [_shipment(sub, target, node) for sub in _all(node, "SubShipment")]
    for wrapper in [n for n in root.iter() if _name(n) == "UniversalEvent"]:
        found += [_event(node, target, codes) for node in wrapper if _name(node) == "Event"]
    return [x for x in found if x]


def take_in(db: Session, item: Incoming, actor: Actor) -> str:
    """ "created", "changed" or "unknown". Fills and moves, and never empties anything we have."""
    row = db.scalar(select(Shipment).where(Shipment.external_ref == item.key).options(*shipments.LOAD))
    if row is None:
        if not item.create or not (item.fields.get("origin") and item.fields.get("destination")):
            return "unknown"
        row, said = shipments.create(db, fields={**item.fields, "external_ref": item.key}, actor=actor), "created"
    else:
        said = "changed"
        shipments.update(db, row, dict(item.fields), actor)
    for code, at in item.done.items():
        step = shipments._milestone(row, code)
        if step and step.done_at is None and row.status != "cancelled":
            shipments.complete_milestone(db, row, code, done_at=min(to_naive_utc(at), utcnow()), actor=actor)
    return said


def response(status: str, log: str) -> bytes:
    """The answer in their own form, so it shows up in CargoWise's log."""
    ET.register_namespace("", NAMESPACE)
    root = ET.Element(f"{{{NAMESPACE}}}UniversalResponse", {"version": "1.1"})
    _add(root, "Status", status)
    _add(root, "ProcessingLog", log)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def check_setup(config: dict[str, Any], hidden: dict[str, str]) -> None:
    if not (hidden.get("url") and hidden.get("username") and hidden.get("password")):
        raise HTTPException(400, "Fill in the eAdaptor address, the user name and the password.")


def try_out(hidden: dict[str, str], config: dict[str, Any]) -> tuple[bool, str]:
    """Asks about a shipment that cannot exist. "Not found" is the answer we want: it proves the login works."""
    body = event_xml(
        config, "PURSER-TEST-0", "DEP", datetime.combine(date(2000, 1, 1), datetime.min.time()), estimate=True
    )
    try:
        answer = send(hidden, body)
    except Refused as exc:
        return True, f"The login works. As expected, CargoWise did not find our test shipment. It said: {exc}"
    except outbound.Unreachable as exc:
        return False, f"{exc}."
    if answer.status in (401, 403):
        return False, "CargoWise did not accept the user name and password."
    return (
        (True, "The login works.")
        if 200 <= answer.status < 300
        else (False, f"CargoWise answered with an error ({answer.status}).")
    )
