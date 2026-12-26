"""What other systems and channels can ask to hear about, and writing down who has to be told."""

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.core import tenancy
from app.domain import plans
from app.domain.models import Connection, Delivery, Event, Invoice, Workspace

# Alerts for people. Every other kind of connection is an integration, and not in every plan.
CHAT = ("slack", "whatsapp")

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

DELAY_DAYS = 2

TOPICS = {
    "shipment.problem": "A shipment has a problem",
    "shipment.solved": "A problem is solved",
    "shipment.delay": f"Arrival moves {DELAY_DAYS} days or more",
    "shipment.free_time": "Free time is running out",
    "invoice.difference": "A vendor bill does not match what was agreed",
    "shipment.created": "New shipment",
    "shipment.milestone": "A step is done or planned anew",
    "shipment.status": "The status is changed by hand",
    "shipment.dates": "Departure or arrival date changes",
    "shipment.updated": "Other details change",
    "shipment.document": "A document comes in or is checked",
    "quote.won": "A quote is won",
    "quote.lost": "A quote is lost",
    "invoice.added": "A vendor bill comes in",
    "invoice.approved": "A vendor bill is approved",
    "invoice.paid": "A vendor bill is marked as paid",
    "customer_invoice.issued": "An invoice to a customer is made",
    "customer_invoice.paid": "A customer has paid",
    "customer_invoice.void": "An invoice to a customer is cancelled",
}
# What needs a person. The rest is for systems.
ALERTS = ("shipment.problem", "shipment.delay", "shipment.free_time", "invoice.difference")

_SIMPLE = {
    ("shipment", "exception"): "shipment.problem",
    ("shipment", "resolved"): "shipment.solved",
    ("shipment", "free_time"): "shipment.free_time",
    ("shipment", "created"): "shipment.created",
    ("shipment", "milestone"): "shipment.milestone",
    ("shipment", "status"): "shipment.status",
    ("shipment", "etd_changed"): "shipment.dates",
    ("shipment", "eta_changed"): "shipment.dates",
    ("shipment", "updated"): "shipment.updated",
    ("shipment", "document"): "shipment.document",
    ("quote", "won"): "quote.won",
    ("quote", "lost"): "quote.lost",
    ("invoice", "created"): "invoice.added",
    ("customer_invoice", "issued"): "customer_invoice.issued",
    ("customer_invoice", "paid"): "customer_invoice.paid",
    ("customer_invoice", "void"): "customer_invoice.void",
}


def of(db: "Session", event: Event) -> list[str]:
    """The most telling one first."""
    found, data = [], event.data or {}
    if (event.entity_type, event.verb) == ("shipment", "eta_changed") and data.get("from") and data.get("to"):
        if (date.fromisoformat(data["to"]) - date.fromisoformat(data["from"])).days >= DELAY_DAYS:
            found.append("shipment.delay")
    if event.entity_type == "invoice":
        invoice = db.get(Invoice, event.entity_id)
        if event.verb == "created" and invoice and invoice.findings:
            found.append("invoice.difference")
        if event.verb == "status" and data.get("status") in ("approved", "paid"):
            found.append(f"invoice.{data['status']}")
    if simple := _SIMPLE.get((event.entity_type, event.verb)):
        found.append(simple)
    return found


def announce(db: "Session", event: Event) -> None:
    """In the same transaction as the event itself: either both are saved or neither."""
    if event.entity_type not in ("shipment", "quote", "invoice", "customer_invoice"):
        return
    about = of(db, event)
    if not about:
        return
    listening = select(Connection.id, Connection.topics).where(
        Connection.active.is_(True), Connection.kind != "carrier"
    )
    if not plans.has(db.get(Workspace, tenancy.required(db)), "integrations"):
        listening = listening.where(Connection.kind.in_(CHAT))
    rows = [
        Delivery(connection_id=connection_id, event_id=event.id, topic=topic)
        for connection_id, wanted in db.execute(listening).all()
        if (topic := next((t for t in about if t in (wanted or [])), None))
    ]
    if rows:
        db.add_all(rows)
        db.flush()
