"""Connections to the client's other systems: a TMS or ERP that wants to know what happens, and chat channels for
the few things that need a person. Carriers we ask for tracking are set up here too; services/carriers.py does the asking.

What has to be told is written down together with the event (domain/topics.py). This module sends it, oldest first,
and tries again when the other side is down. A system may get the same event twice, never a gap.
"""

import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlsplit

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, undefer

from app.core import outbound
from app.core.config import settings
from app.core.db import utcnow
from app.domain import schemas as s
from app.domain import settings_store, topics
from app.domain.events import Actor, record
from app.domain.models import ApiKey, Connection, CustomerInvoice, Delivery, Event, Invoice, Partner, Quote, Shipment
from app.services import cargowise, checks, sap, whatsapp

log = logging.getLogger(__name__)

SLACK_HOSTS = ("hooks.slack.com", "hooks.slack-gov.com")
GRAPH = "https://graph.facebook.com"
BATCH = 50
MAX_ATTEMPTS = 12
WAITS = (60, 300, 1800, 7200, 21600)  # seconds; the last one repeats, so about two days in all
ALERT_HOURS = 24  # yesterday's alarm in a chat only confuses
KEEP_DAYS = 30
MAX_CONNECTIONS = 20
MAX_KEYS = 20

# What each kind stores, and which of it is secret.
_CONFIG = {
    "webhook": ("header_name",),
    "slack": (),
    "whatsapp": ("phone_number_id", "to_numbers", "template", "language"),
    "whatsapp_inbox": ("phone_number_id", "template", "language"),
    "carrier": ("provider", "carrier", "scac", "header_name", "partner_id"),
    "cargowise": ("enterprise", "server", "company", "target", "event_codes"),
    "sap": ("client", "company_code", "gl_account", "cost_center", "tax_code", "post"),
}
_SECRET = {
    "webhook": ("url", "header_value", "signing_secret"),
    "slack": ("url",),
    "whatsapp": ("token",),
    "whatsapp_inbox": ("token", "app_secret"),
    "carrier": ("url", "client_id", "client_secret"),
    "cargowise": ("url", "username", "password"),
    "sap": ("url", "username", "password"),
}


# These hear about what they can use, and nobody has to choose.
FIXED = {"cargowise": cargowise.TOPICS, "sap": sap.TOPICS}


# --- Setting them up --------------------------------------------------------------------------------


def get(db: Session, connection_id: int) -> Connection:
    row = db.scalar(select(Connection).where(Connection.id == connection_id).options(undefer(Connection.secrets)))
    if row is None:
        raise HTTPException(404, "No such connection")
    return row


def unlock(db: Session, connection: Connection) -> dict[str, str]:
    if not connection.secrets:
        return {}
    try:
        return json.loads(settings_store._fernet(db).decrypt(connection.secrets.encode()))
    except InvalidToken:  # the secret key of this installation changed
        return {}


def _lock(db: Session, connection: Connection, values: dict[str, str]) -> None:
    connection.secrets = settings_store.encrypt(db, json.dumps({k: v for k, v in values.items() if v}))


def _host(url: Optional[str]) -> Optional[str]:
    return urlsplit(url).hostname if url else None


def _check(kind: str, config: dict[str, Any], hidden: dict[str, str], topics_: list[str]) -> None:
    """Raises 400 with what is still needed."""
    from app.services import carriers

    def need(ok: Any, message: str) -> None:
        if not ok:
            raise HTTPException(400, message)

    url = hidden.get("url")
    if url:
        try:
            host = outbound.check_url(url)
        except ValueError as exc:
            raise HTTPException(400, f"{exc}.") from None
    if kind in FIXED:
        need(url, "Fill in the address.")
        {"cargowise": cargowise, "sap": sap}[kind].check_setup(config, hidden)
        return
    if kind == whatsapp.KIND:
        need(config.get("phone_number_id") and hidden.get("token"), "Fill in the phone number ID and the access token.")
        need(hidden.get("app_secret"), "Fill in the app secret. It proves that a message really comes from WhatsApp.")
        return
    if kind != "carrier":
        need(topics_, "Choose at least one thing to be told about.")
    if kind == "webhook":
        need(url, "Fill in the address of your system.")
        need(bool(config.get("header_name")) == bool(hidden.get("header_value")), "A header needs a name and a value.")
    elif kind == "slack":
        need(
            url and host in SLACK_HOSTS, "Paste the webhook address from Slack. It starts with https://hooks.slack.com"
        )
    elif kind == "whatsapp":
        need(config.get("phone_number_id") and hidden.get("token"), "Fill in the phone number ID and the access token.")
        need(config.get("to_numbers"), "Add at least one phone number to write to.")
        need(config.get("template"), "Fill in the name of your approved message template.")
    else:
        carriers.check_setup(config, hidden, need)


def save(db: Session, connection: Optional[Connection], sent: dict[str, Any], actor: Actor) -> Connection:
    """sent: only what the form sent. Secrets that are not sent stay as they are."""
    if connection is None:
        if (db.scalar(select(func.count(Connection.id))) or 0) >= MAX_CONNECTIONS:
            raise HTTPException(409, f"You can have up to {MAX_CONNECTIONS} connections. Remove one first.")
        connection = Connection(kind=sent["kind"], name=sent["name"], active=True, topics=[], config={}, failures=0)
        hidden: dict[str, str] = {}
        if connection.kind == "webhook":
            hidden["signing_secret"] = f"whsec_{secrets.token_urlsafe(32)}"
        if connection.kind == whatsapp.KIND:
            connection.config = {"hook": whatsapp.new_hook(), "verify_token": secrets.token_urlsafe(16)}
        db.add(connection)
        said = "added"
    else:
        hidden, said = unlock(db, connection), "changed"
    kind = connection.kind
    if sent.get("partner_id") is not None:
        checks.linked(db, Partner, sent["partner_id"], "vendor")

    before = _host(hidden.get("url"))
    moved = sent.get("url") and before and _host(sent["url"]) != before
    provider = sent.get("provider")
    if moved or (provider and provider != connection.config.get("provider")):
        # The old key must not go to whoever runs the new address.
        hidden = {k: v for k, v in hidden.items() if k == "signing_secret"}
    hidden |= {k: sent[k] for k in _SECRET[kind] if k != "signing_secret" and sent.get(k)}
    config = {**connection.config, **{k: sent[k] for k in _CONFIG[kind] if k in sent}}
    if "header_name" in sent and not sent["header_name"]:
        hidden.pop("header_value", None)
    config["host"] = _host(hidden.get("url"))
    if config.get("phone_number_id") != connection.config.get("phone_number_id"):
        config.pop("own_number", None)
    if sent.get("topics") is not None:
        connection.topics = [t for t in topics.TOPICS if t in sent["topics"]]
    if kind in FIXED:
        connection.topics = list(FIXED[kind])
    if sent.get("name"):
        connection.name = sent["name"]
    _check(kind, config, hidden, connection.topics)
    connection.config = config
    _lock(db, connection, hidden)
    connection.failures, connection.next_try_at, connection.last_error = 0, None, None
    db.flush()
    if sent.get("active") is not None and sent["active"] != connection.active:
        connection.active = sent["active"]
        said = "switched on" if connection.active else "switched off"
        if not connection.active:
            _skip(db, connection, "The connection was switched off")
    db.flush()
    record(db, "workspace", 0, "settings", f"Connection {connection.name} {said}", actor)
    return connection


def remove(db: Session, connection: Connection, actor: Actor) -> None:
    record(db, "workspace", 0, "settings", f"Connection {connection.name} removed", actor)
    db.delete(connection)
    db.flush()


def new_signing_secret(db: Session, connection: Connection, actor: Actor) -> str:
    if connection.kind != "webhook":
        raise HTTPException(400, "Only a connection to another system has a signing secret")
    value = f"whsec_{secrets.token_urlsafe(32)}"
    _lock(db, connection, {**unlock(db, connection), "signing_secret": value})
    record(db, "workspace", 0, "settings", f"New signing secret for {connection.name}", actor)
    db.flush()
    return value


def _skip(db: Session, connection: Connection, why: str) -> None:
    db.execute(
        update(Delivery)
        .where(Delivery.connection_id == connection.id, Delivery.status == "pending")
        .values(status="skipped", error=why)
        .execution_options(synchronize_session=False)
    )


def to_out(db: Session, connection: Connection) -> s.ConnectionOut:
    counts = dict(
        db.execute(
            select(Delivery.status, func.count(Delivery.id))
            .where(Delivery.connection_id == connection.id)
            .group_by(Delivery.status)
        ).all()
    )
    shown = {k: v for k, v in connection.config.items() if k in s.ConnectionOut.model_fields}
    if connection.kind == whatsapp.KIND:
        shown["hook_path"] = whatsapp.hook_path(connection)
    return s.ConnectionOut(
        **shown,
        **{k: getattr(connection, k) for k in ("id", "kind", "name", "active", "topics", "last_ok_at", "last_error")},
        next_try_at=connection.next_try_at if connection.failures else None,
        waiting=counts.get("pending", 0),
        failed=counts.get("failed", 0),
        refused=[
            s.RefusedOut(what=event.text, why=row.error or "", at=row.created_at)
            for row, event in db.execute(
                select(Delivery, Event)
                .join(Event, Event.id == Delivery.event_id)
                .where(Delivery.connection_id == connection.id, Delivery.status == "failed")
                .order_by(Delivery.id.desc())
                .limit(10)
            )
        ]
        if counts.get("failed")
        else [],
        created_at=connection.created_at,
    )


# --- What is said ------------------------------------------------------------------------------------


def _link(path: str) -> str:
    return f"{settings.public_app_url.rstrip('/')}{path}"


def system_shipment(shipment: Shipment) -> s.SystemShipment:
    plain = {
        name: getattr(shipment, name)
        for name in s.SystemShipment.model_fields
        if name not in ("customer", "vendor", "problem", "problem_kind", "milestones", "url", "sell_currency")
    }
    return s.SystemShipment(
        **plain,
        customer=shipment.customer.name if shipment.customer else shipment.contact_name,
        vendor=shipment.partner.company if shipment.partner else None,
        problem=shipment.exception,
        problem_kind=shipment.exception_kind,
        milestones=[s.SystemMilestone.model_validate(m) for m in shipment.milestones],
        url=_link(f"/shipments/{shipment.id}"),
    )


def system_invoice(invoice: Invoice) -> s.SystemInvoice:
    plain = ("id", "number", "status", "currency", "total", "expected_total", "issued_on", "due_on", "paid_at", "lines")
    return s.SystemInvoice(
        **{name: getattr(invoice, name) for name in plain},
        updated_at=invoice.updated_at,
        vendor=invoice.partner.company,
        vendor_email=invoice.partner.email,
        shipment_ref=invoice.shipment.ref if invoice.shipment else None,
        shipment_external_ref=invoice.shipment.external_ref if invoice.shipment else None,
        differences=[f["message"] for f in invoice.findings or []],
        url=_link(f"/invoices/{invoice.id}"),
    )


def system_customer_invoice(row: CustomerInvoice) -> s.SystemCustomerInvoice:
    plain = (
        "number",
        "status",
        "currency",
        "lines",
        "subtotal",
        "tax_pct",
        "tax_amount",
        "total",
        "issued_on",
        "due_on",
    )
    return s.SystemCustomerInvoice(
        **{name: getattr(row, name) for name in (*plain, "paid_on", "reference", "updated_at")},
        customer=row.customer.name if row.customer else None,
        customer_tax_number=row.customer.tax_number if row.customer else None,
        shipment_ref=row.shipment.ref if row.shipment else None,
        shipment_external_ref=row.shipment.external_ref if row.shipment else None,
        url=_link(f"/invoices/customers/{row.id}"),
    )


def _quote(quote: Quote) -> dict[str, Any]:
    plain = ("ref", "stage", "kind", "origin", "destination", "commodity", "sell_currency", "sell_total", "cost_total")
    return {name: getattr(quote, name) for name in plain} | {
        "customer": quote.customer.name if quote.customer else quote.contact_name,
        "shipment_ref": quote.shipment.ref if quote.shipment else None,
        "url": _link(f"/quotes/{quote.id}"),
    }


def payload(db: Session, event: Event, topic: str) -> Optional[dict[str, Any]]:
    """How things stand now, which may be later than the event. None when what it was about is gone."""
    models = {"shipment": Shipment, "invoice": Invoice, "quote": Quote, "customer_invoice": CustomerInvoice}
    model = models[event.entity_type]
    row = db.get(model, event.entity_id)
    if row is None:
        return None
    body = {
        "id": f"evt_{event.id}",
        "topic": topic,
        "at": s._utc_text(event.created_at),
        "text": event.text,
        "by": {"type": event.actor_type, "name": event.actor_name},
        "data": event.data or {},
    }
    if event.entity_type == "shipment":
        return body | {"shipment": system_shipment(row).model_dump(mode="json")}
    if event.entity_type == "invoice":
        return body | {"invoice": system_invoice(row).model_dump(mode="json")}
    if event.entity_type == "customer_invoice":
        return body | {"customer_invoice": system_customer_invoice(row).model_dump(mode="json")}
    return body | {"quote": _quote(row)}


def alert(db: Session, event: Event) -> Optional[tuple[str, str, str]]:
    """(what it is about, what happened, where to look)."""
    if event.entity_type == "shipment" and (row := db.get(Shipment, event.entity_id)):
        way = " to ".join(x for x in (row.origin, row.destination) if x)
        return f"{row.ref}{f', {way}' if way else ''}", event.text, _link(f"/shipments/{row.id}")
    if event.entity_type == "invoice" and (bill := db.get(Invoice, event.entity_id)):
        job = f", {bill.shipment.ref}" if bill.shipment else ""
        return f"{bill.partner.company}{job}", event.text, _link(f"/invoices/{bill.id}")
    if event.entity_type == "customer_invoice" and (ours := db.get(CustomerInvoice, event.entity_id)):
        who = ours.customer.name if ours.customer else ours.contact_name or "Customer"
        return f"{who}, {ours.number}", event.text, _link(f"/invoices/customers/{ours.id}")
    if event.entity_type == "quote" and (quote := db.get(Quote, event.entity_id)):
        return quote.ref, event.text, _link(f"/quotes/{quote.id}")
    return None


def _one_line(text: str, size: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= size else f"{text[: size - 3]}..."


# --- Sending ------------------------------------------------------------------------------------------


def sign(secret: str, body: bytes, at: Optional[int] = None) -> str:
    """ "t=1767225600,v1=..." over "<t>.<body>", so an old message cannot be played back later."""
    at = at or int(time.time())
    return f"t={at},v1={hmac.new(secret.encode(), f'{at}.'.encode() + body, hashlib.sha256).hexdigest()}"


def _post(url: str, body: dict[str, Any], headers: dict[str, str]) -> outbound.Answer:
    content = json.dumps(body, ensure_ascii=False).encode()
    return outbound.request("POST", url, headers={"Content-Type": "application/json", **headers}, content=content)


def _to_system(hidden: dict[str, str], config: dict[str, Any], body: dict[str, Any]) -> outbound.Answer:
    content = json.dumps(body, ensure_ascii=False).encode()
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Purser-Event": body["id"],
        "Purser-Topic": body["topic"],
        "Purser-Signature": sign(hidden["signing_secret"], content),
    }
    if config.get("header_name"):
        headers = {config["header_name"]: hidden["header_value"], **headers}
    return outbound.request("POST", hidden["url"], headers=headers, content=content)


def _to_slack(hidden: dict[str, str], about: tuple[str, str, str]) -> outbound.Answer:
    def safe(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    title, text, link = about
    message = f"*{safe(_one_line(title, 200))}*\n{safe(_one_line(text, 1500))}\n<{link}|Open>"
    return _post(hidden["url"], {"text": message, "unfurl_links": False}, {})


def _to_whatsapp(hidden: dict[str, str], config: dict[str, Any], about: tuple[str, str, str]) -> outbound.Answer:
    """Outside a running chat WhatsApp only takes templates it has approved. Ours has one gap, for the whole message."""
    title, text, link = about
    line = _one_line(f"{title}: {text} {link}", 900)
    url = f"{GRAPH}/{settings.whatsapp_api_version}/{config['phone_number_id']}/messages"
    answer = None
    for number in config["to_numbers"]:
        body = {
            "messaging_product": "whatsapp",
            "to": number,
            "type": "template",
            "template": {
                "name": config["template"],
                "language": {"code": config.get("language") or "en"},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": line}]}],
            },
        }
        this = _post(url, body, {"Authorization": f"Bearer {hidden['token']}"})
        if answer is None or this.status >= 400:
            answer = this
    return answer


def _why(answer: outbound.Answer, host: str) -> str:
    if answer.status in (401, 403):
        return f"{host} did not accept the key ({answer.status})"
    if answer.status in (404, 410):
        return f"{host} says this address does not exist ({answer.status})"
    said = ""
    try:
        found = json.loads(answer.content)
        error = found.get("error") if isinstance(found, dict) else None
        said = error.get("message", "") if isinstance(error, dict) else str(error or "")
    except ValueError:
        pass
    said = _one_line(re.sub(r"[^\x20-\x7e]", " ", said), 200)
    return f"{host} answered with an error ({answer.status}){f': {said}' if said else ''}"


def _give_up(status: int) -> bool:
    """This one message is refused for what is in it, and sending it again will not help. A wrong key or address is
    something a person can put right, so for those the message waits."""
    return 400 <= status < 500 and status not in (401, 403, 404, 408, 409, 410, 425, 429)


def _send(
    db: Session, connection: Connection, hidden: dict[str, str], event: Event, topic: str
) -> Optional[outbound.Answer]:
    """None: there is nothing left to say. Reads first and lets go of the database before it calls anyone."""
    if connection.kind == "webhook":
        body = payload(db, event, topic)
        db.commit()
        return _to_system(hidden, connection.config, body) if body else None
    if connection.kind == "cargowise":
        xml = cargowise.message(db, connection.config, event)
        db.commit()
        return cargowise.send(hidden, xml) if xml else None
    if connection.kind == "sap":
        bill = sap.message(db, connection.config, event, utcnow().date())
        db.commit()
        return sap.send(hidden, connection.config, bill) if bill else None
    about = alert(db, event)
    db.commit()
    if about is None:
        return None
    if connection.kind == "slack":
        return _to_slack(hidden, about)
    return _to_whatsapp(hidden, connection.config, about)


def due(db: Session) -> list[int]:
    now = utcnow()
    query = (
        select(Connection.id)
        .where(
            Connection.active.is_(True),
            Connection.kind != "carrier",
            or_(Connection.next_try_at.is_(None), Connection.next_try_at <= now),
            select(Delivery.id).where(Delivery.connection_id == Connection.id, Delivery.status == "pending").exists(),
        )
        .order_by(Connection.id)
    )
    return list(db.scalars(query))


def deliver_due(db: Session, keep_going=lambda: True) -> int:
    """Commits. Only the process that holds the worker's lease calls this."""
    sent = 0
    for connection_id in due(db):
        sent += _deliver(db, get(db, connection_id), keep_going)
    return sent


def _deliver(db: Session, connection: Connection, keep_going) -> int:
    hidden, sent = unlock(db, connection), 0
    host = connection.config.get("host") or _host(GRAPH)
    if not hidden:
        connection.last_error = "The saved key can no longer be read. Fill it in again."
        connection.failures, connection.next_try_at = connection.failures + 1, utcnow() + timedelta(hours=6)
        db.commit()
        return 0
    waiting = (
        select(Delivery)
        .where(Delivery.connection_id == connection.id, Delivery.status == "pending")
        .order_by(Delivery.id)
        .limit(BATCH)
    )
    for row in db.scalars(waiting).all():
        if not keep_going():
            break
        if connection.kind in ("slack", "whatsapp") and row.created_at < utcnow() - timedelta(hours=ALERT_HOURS):
            row.status, row.error = "skipped", "Too old to be useful"
            db.commit()
            continue
        event, problem, refused = db.get(Event, row.event_id), None, False
        try:
            answer = _send(db, connection, hidden, event, row.topic)
            if answer is not None and not 200 <= answer.status < 300:
                problem, refused = _why(answer, host), _give_up(answer.status)
        except outbound.Unreachable as exc:
            problem = str(exc)
        except cargowise.Refused as exc:
            problem, refused = str(exc), True
        row.attempts += 1
        if problem is None:
            row.status, row.sent_at, row.error = "sent", utcnow(), None
            connection.last_ok_at, connection.last_error = utcnow(), None
            connection.failures, connection.next_try_at = 0, None
            sent += 1
        else:
            row.error = connection.last_error = problem
            if refused or row.attempts >= MAX_ATTEMPTS:
                row.status = "failed"
            if not refused:
                wait = WAITS[min(connection.failures, len(WAITS) - 1)]
                connection.failures += 1
                connection.next_try_at = utcnow() + timedelta(seconds=wait)
        db.commit()
        if problem and not refused:
            break  # the rest waits, so that everything arrives in order
    db.execute(
        delete(Delivery)
        .where(
            Delivery.connection_id == connection.id,
            Delivery.status != "pending",
            Delivery.created_at < utcnow() - timedelta(days=KEEP_DAYS),
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return sent


def retry(db: Session, connection: Connection, actor: Actor) -> int:
    """Once a person has put right what was wrong."""
    again = db.execute(
        update(Delivery)
        .where(Delivery.connection_id == connection.id, Delivery.status == "failed")
        .values(status="pending", attempts=0, error=None)
        .execution_options(synchronize_session=False)
    ).rowcount
    connection.failures, connection.next_try_at, connection.last_error = 0, None, None
    if again:
        record(db, "workspace", 0, "settings", f"Sending {again} refused to {connection.name} again", actor)
    db.flush()
    return again


def test(db: Session, connection: Connection) -> s.MailboxTest:
    """Really sends something, clearly marked as a test."""
    from app.services import carriers

    hidden = unlock(db, connection)
    host = connection.config.get("host") or _host(GRAPH)
    if connection.kind == "carrier":
        ok, message = carriers.try_out(db, connection, hidden)
    elif connection.kind == whatsapp.KIND:
        ok, message = whatsapp.try_out(db, connection, hidden)
    elif connection.kind in FIXED:
        db.commit()
        ok, message = {"cargowise": cargowise, "sap": sap}[connection.kind].try_out(hidden, connection.config)
    else:
        db.commit()
        about = ("Test from Purser", "This connection works. Nothing is wrong with any shipment.", _link("/"))
        body = {"id": "evt_test", "topic": "test", "at": s._utc_text(utcnow()), "text": about[1], "data": {}}
        try:
            if connection.kind == "webhook":
                answer = _to_system(hidden, connection.config, body)
            elif connection.kind == "slack":
                answer = _to_slack(hidden, about)
            else:
                answer = _to_whatsapp(hidden, connection.config, about)
            ok = 200 <= answer.status < 300
            message = "The test arrived." if ok else f"{_why(answer, host)}."
        except outbound.Unreachable as exc:
            ok, message = False, str(exc)
        except KeyError:
            ok, message = False, "The saved key can no longer be read. Fill it in again."
    if ok:
        connection.last_ok_at, connection.last_error = utcnow(), None
        connection.failures, connection.next_try_at = 0, None
    else:
        connection.last_error = message
    db.commit()
    return s.MailboxTest(ok=ok, message=message)


# --- Keys for the other direction -----------------------------------------------------------------------


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(db: Session, name: str, can_write: bool, actor: Actor) -> tuple[ApiKey, str]:
    """The key itself is shown once and never kept."""
    if (db.scalar(select(func.count(ApiKey.id)).where(ApiKey.active.is_(True))) or 0) >= MAX_KEYS:
        raise HTTPException(409, f"You can have up to {MAX_KEYS} keys. Remove one first.")
    key = f"pur_{secrets.token_urlsafe(32)}"
    row = ApiKey(name=name, start=key[:10], key_hash=_hash(key), can_write=can_write, created_by=actor.name[:255])
    db.add(row)
    db.flush()
    record(db, "workspace", 0, "settings", f"API key {name} made", actor)
    return row, key


def revoke_key(db: Session, key_id: int, actor: Actor) -> None:
    row = db.get(ApiKey, key_id)
    if row and row.active:
        row.active = False
        record(db, "workspace", 0, "settings", f"API key {row.name} removed", actor)
        db.flush()


def key_owner(db: Session, key: str) -> Optional[ApiKey]:
    """The session then works for the company the key belongs to."""
    from app.services import links

    if not key.startswith("pur_") or len(key) > 100:
        return None
    row = links.open_link(db, select(ApiKey).where(ApiKey.key_hash == _hash(key), ApiKey.active.is_(True)))
    if row and (row.last_used_at is None or utcnow() - row.last_used_at > timedelta(minutes=5)):
        row.last_used_at = utcnow()
        db.commit()
    return row


def updated_since(column, since: Optional[datetime]):
    return column >= since if since else column.is_not(None)
