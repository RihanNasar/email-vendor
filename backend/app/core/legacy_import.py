"""One-time copy of v1 data into the v2 tables.

Reads the old tables with plain SQL and only the columns that exist, because live v1 databases
differ from each other. Never writes to them. Runs in one transaction: it all arrives or none of it does.
"""

import hashlib
import logging
import re
from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import utcnow
from app.core.security import verify_password
from app.domain import settings_store
from app.domain.events import record
from app.domain.models import (
    AICall,
    Customer,
    DocumentSlot,
    File,
    Label,
    Membership,
    Message,
    Milestone,
    Partner,
    Shipment,
    Thread,
    User,
    Workspace,
)
from app.domain.refs import next_ref
from app.services import workspaces

log = logging.getLogger(__name__)

# The password every v1 install shipped with. It is in the public source, so it has to be changed.
V1_DEFAULT_PASSWORD = "fortunepro@emailvendor"

CATEGORY = {
    "freight_quote": "quote_request",
    "shipping_request": "quote_request",
    "customs_inquiry": "customs",
    "clearance_request": "customs",
    "documentation": "document",
    "query": "question",
    "logistics_inquiry": "question",
    "spam": "spam",
}
STATUS = {
    "draft": "planned",
    "documentation_pending": "planned",
    "submitted": "booked",
    "in_transit": "in_transit",
    "customs_processing": "customs",
    "customs_hold": "customs",
    "cleared": "customs",
    "released": "customs",
    "delivered": "delivered",
    "cancelled": "cancelled",
}
STEPS = [
    ("booked", "Booked"),
    ("picked_up", "Picked up"),
    ("departed", "Departed"),
    ("arrived", "Arrived"),
    ("customs_cleared", "Customs cleared"),
    ("out_for_delivery", "Out for delivery"),
    ("delivered", "Delivered"),
]
STEPS_DONE = {"booked": 1, "in_transit": 3, "customs": 4, "delivered": 7}
KIND = {
    "broker": "customs_broker",
    "customs_broker": "customs_broker",
    "customs": "customs_broker",
    "freight_forwarder": "forwarder",
    "forwarder": "forwarder",
    "freight": "forwarder",
    "carrier": "carrier",
    "shipping_line": "carrier",
    "airline": "carrier",
    "trucking": "trucker",
    "transporter": "trucker",
    "warehouse": "warehouse",
    "supplier": "supplier",
    "dealer": "dealer",
}
FREE_MAIL = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "aol.com",
    "proton.me", "protonmail.com", "qq.com", "163.com", "126.com", "mail.ru", "yandex.com", "gmx.com",
}  # fmt: skip


def _rows(db: Session, table: str) -> list[dict[str, Any]]:
    if not inspect(db.get_bind()).has_table(table):
        return []
    rows = [dict(r) for r in db.execute(text(f'SELECT * FROM "{table}" ORDER BY id')).mappings()]
    if db.get_bind().dialect.name == "sqlite":  # raw SQL gives strings for dates and JSON there
        import json

        for row in rows:
            for key, value in row.items():
                if isinstance(value, str):
                    if key.endswith(("_at", "_date", "timestamp")):
                        try:
                            row[key] = datetime.fromisoformat(value)
                        except ValueError:
                            row[key] = None
                    elif key in {"value", "attachment_info", "keywords"}:
                        row[key] = json.loads(value)
    return rows


def _number(value: Any) -> float | None:
    match = re.search(r"\d[\d,]*\.?\d*", str(value or ""))
    return float(match.group().replace(",", "")) if match else None


def _weight_kg(value: Any) -> float | None:
    number, unit = _number(value), str(value or "").lower()
    if number is None:
        return None
    if re.search(r"\b(lbs?|pounds?)\b", unit):
        return round(number * 0.45359237, 2)
    if re.search(r"\d\s*(t|mt|tons?|tonnes?)\b", unit):
        return number * 1000
    return number


def _mode(value: Any) -> str | None:
    value = str(value or "").lower()
    for word, mode in (
        ("air", "air"),
        ("sea", "sea"),
        ("ocean", "sea"),
        ("road", "road"),
        ("truck", "road"),
        ("rail", "rail"),
    ):
        if word in value:
            return mode
    return None


def _cut(value: Any, size: int) -> str | None:
    value = str(value).strip() if value not in (None, "") else ""
    return value[:size] or None


def run(db: Session) -> None:
    if settings_store.platform_get(db, "v1_import") is not None:
        return
    tables = set(inspect(db.get_bind()).get_table_names())
    if not {"emails", "vendors"} <= tables:
        settings_store.platform_put(db, "v1_import", {"found": False})
        db.commit()
        return

    log.info("Importing data from v1")
    workspaces.create(db, "My company")
    _settings(db)
    partners = _vendors(db)
    labels = _labels(db)
    threads, customers = _mail(db, labels, partners)
    shipments = _jobs(db, threads, customers, partners)
    _usage(db, threads)
    summary = {
        "found": True,
        "at": utcnow().isoformat(),
        "partners": len(partners),
        "threads": len({t.id for t in threads.values()}),
        "shipments": shipments,
    }
    settings_store.platform_put(db, "v1_import", summary)
    record(
        db, "workspace", 0, "imported",
        f"Brought over {summary['threads']} conversations, {len(partners)} vendors and {shipments} shipments "
        "from the previous version",
    )  # fmt: skip
    db.commit()
    log.info("v1 import finished: %s", summary)


def _settings(db: Session) -> None:
    config = {r["key"]: r["value"] for r in _rows(db, "system_config")}
    mail = config.get("email_config") or {}
    if mail:
        company = settings_store.company(db)
        company.company_name = mail.get("company_name") or ""
        company.signature_name = mail.get("user_name") or ""
        company.signature_title = mail.get("user_position") or ""
        settings_store.save_company(db, company)
        db.get(Workspace, tenancy.required(db)).name = company.company_name or "My company"
    if mail.get("email_address"):
        settings_store.save_mailbox(
            db,
            password=mail.get("email_password"),
            **{
                k: mail[k]
                for k in ("email_address", "imap_server", "imap_port", "smtp_server", "smtp_port")
                if mail.get(k)
            },
        )
    username, password_hash = config.get("admin_username"), config.get("admin_password_hash")
    if username and password_hash and not db.scalar(select(User.id).limit(1)):
        user = User(
            login=username,
            name=mail.get("user_name") or username,
            platform_admin=True,
            password_hash=password_hash,
            must_change_password=verify_password(V1_DEFAULT_PASSWORD, password_hash),
        )
        db.add(Membership(workspace_id=tenancy.required(db), user=user, role="owner"))
        db.flush()


def _vendors(db: Session) -> dict[int, Partner]:
    result: dict[int, Partner] = {}
    seen: dict[str, Partner] = {p.email.lower(): p for p in db.scalars(select(Partner))}
    for row in _rows(db, "vendors"):
        email = row["email"].strip().lower()
        if email in seen:
            result[row["id"]] = seen[email]
            continue
        rating = row.get("rating")
        partner = Partner(
            company=row.get("company") or row["name"],
            contact_name=row["name"],
            email=email,
            phone=row.get("phone"),
            address=row.get("address"),
            kind=KIND.get(str(row.get("vendor_type") or "").lower().replace(" ", "_").replace("-", "_"), "other"),
            rating=rating if rating and 1 <= rating <= 5 else None,
            notes=row.get("description"),
            active=row.get("active") is not False and row.get("active") != 0,
            legacy_id=row["id"],
            created_at=row.get("created_at") or utcnow(),
        )
        db.add(partner)
        result[row["id"]] = seen[email] = partner
    db.flush()
    return result


def _labels(db: Session) -> dict[str, Label]:
    labels = {}
    for row in _rows(db, "custom_categories"):
        color = row.get("color") or ""
        label = Label(
            name=row["name"],
            description=row.get("description") or "",
            keywords=row.get("keywords") or [],
            color=color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#2f6f8f",
            active=bool(row.get("active", True)),
        )
        db.add(label)
        labels[row["name"].lower()] = label
    db.flush()
    return labels


def _mail(db: Session, labels: dict[str, Label], partners: dict[int, Partner]):
    own = settings_store.mailbox(db).email_address.lower()
    partner_by_email = {p.email.lower(): p for p in partners.values()}
    customers: dict[str, Customer] = {}
    threads: dict[int, Thread] = {}  # v1 email id -> thread
    by_root: dict[str, Thread] = {}
    replies = defaultdict(list)
    for r in _rows(db, "email_responses"):
        replies[r["email_id"]].append(r)

    def customer_for(address: str, name: str | None) -> Customer:
        domain = address.rsplit("@", 1)[-1]
        key = address if domain in FREE_MAIL else domain
        if key not in customers:
            company = re.sub(r"[-_.]+", " ", domain.split(".")[0]).title()
            customers[key] = Customer(
                name=(name or address) if domain in FREE_MAIL else company,
                contact_name=_cut(name, 255),
                email=address,
                domain=None if domain in FREE_MAIL else domain,
            )
            db.add(customers[key])
            db.flush()
        return customers[key]

    for row in _rows(db, "emails"):
        address = row["sender_email"].strip().lower()
        category = CATEGORY.get(str(row.get("category") or "").lower(), "other")
        partner = partner_by_email.get(address)
        root = row.get("thread_id") or row["message_id"]
        # v1 sometimes filed unrelated mail under one id taken from a forwarded body, so also match the people.
        thread = by_root.get(f"{root}|{address}")
        if thread is None:
            thread = Thread(
                root_ref=root,
                subject=row.get("subject") or "",
                category=category,
                contact_name=_cut(row.get("sender_name"), 255),
                contact_email=address,
                partner=partner,
                customer=None
                if partner or category in ("spam", "other")
                else customer_for(address, row.get("sender_name")),
                label=labels.get(str(row.get("custom_category") or "").lower()),
                last_message_at=row["received_at"],
                created_at=row["received_at"],
                unread=False,
            )
            db.add(thread)
            by_root[f"{root}|{address}"] = thread
        threads[row["id"]] = thread
        # v1 numbered messages by mailbox position, which is not unique over time.
        ref = row["message_id"] if "@" in row["message_id"] else f"<v1-{row['id']}@legacy>"
        body = row.get("body") or ""
        message = Message(
            thread=thread, direction="in", message_ref=ref, from_name=_cut(row.get("sender_name"), 255),
            from_email=address, to_emails=[own] if own else [], subject=row.get("subject") or "", body_text=body,
            body_html=row.get("body_html"), sent_at=row["received_at"], source="v1", legacy_id=row["id"],
        )  # fmt: skip
        db.add(message)
        db.flush()
        _touch(thread, "in", row["received_at"], body)
        info = row.get("attachment_info") or {}
        for f in (info.get("files") if isinstance(info, dict) else info) or []:
            if isinstance(f, dict) and f.get("filename"):
                analysis = f.get("analysis")
                db.add(File(
                    filename=f["filename"][:500], content_type=(f.get("content_type") or "application/octet-stream")[:255],
                    size=int(f.get("size") or 0), message_id=message.id, source="v1",
                    extracted=analysis if isinstance(analysis, dict) else {},
                ))  # fmt: skip
                thread.has_files = True
        for reply in replies[row["id"]]:
            sent = reply.get("sent_at") or row["received_at"]
            reply_ref = reply.get("response_message_id")
            if not reply_ref or db.scalar(select(Message.id).where(Message.message_ref == reply_ref)):
                reply_ref = f"<v1-reply-{reply['id']}@legacy>"
            db.add(Message(
                thread=thread, direction="out", message_ref=reply_ref, in_reply_to=ref, from_email=own or "us",
                to_emails=[address], subject=reply.get("subject") or f"Re: {row.get('subject') or ''}",
                body_text=reply.get("body") or "", sent_at=sent, source="v1", legacy_id=reply["id"],
            ))  # fmt: skip
            _touch(thread, "out", sent, reply.get("body") or "")
        db.flush()

    for thread in by_root.values():
        answered = thread.last_outbound_at and thread.last_outbound_at >= (thread.last_inbound_at or datetime.min)
        # Old mail should not greet anyone as a wall of overdue replies.
        thread.state = "spam" if thread.category == "spam" else "waiting" if answered else "done"
    db.flush()
    return threads, customers


def _touch(thread: Thread, direction: str, at: datetime, body: str) -> None:
    thread.message_count = (thread.message_count or 0) + 1
    if direction == "in":
        thread.last_inbound_at = max(at, thread.last_inbound_at or at)
    else:
        thread.last_outbound_at = max(at, thread.last_outbound_at or at)
    if at >= thread.last_message_at:
        thread.last_message_at = at
        thread.preview = re.sub(r"\s+", " ", body)[:300]


def _jobs(db: Session, threads: dict[int, Thread], customers: dict, partners: dict[int, Partner]) -> int:
    count = 0
    for row in _rows(db, "clearance_jobs") or _rows(db, "shipment_sessions"):
        thread = threads.get(row.get("email_id"))
        status = STATUS.get(str(row.get("status") or "").lower(), "planned")
        partner = partners.get(row.get("vendor_id"))

        # Column names changed during v1's life; either may hold the value.
        def first(*names: str, row=row):
            return next((row[n] for n in names if row.get(n) not in (None, "")), None)

        eta, etd = first("estimated_arrival_date", "delivery_date"), first("shipment_date", "pickup_date")
        updated = row.get("updated_at") or row.get("created_at") or utcnow()
        shipment = Shipment(
            ref=next_ref(db, "S"), status=status, legacy_id=row["id"],
            customer_id=thread.customer_id if thread else None, partner=partner, thread_id=thread.id if thread else None,
            contact_name=thread.contact_name if thread else None, contact_email=thread.contact_email if thread else None,
            shipper=_cut(row.get("sender_name"), 255), consignee=_cut(row.get("recipient_name"), 255),
            origin=_cut(first("sender_city", "sender_country"), 255), origin_country=_cut(row.get("sender_country"), 100),
            destination=_cut(first("recipient_city", "recipient_country"), 255),
            destination_country=_cut(row.get("recipient_country"), 100),
            pickup_address=_cut(row.get("sender_address"), 5000), delivery_address=_cut(row.get("recipient_address"), 5000),
            commodity=_cut(first("cargo_description", "package_description"), 5000),
            weight_kg=_weight_kg(first("cargo_weight", "package_weight")),
            dimensions=_cut(first("cargo_dimensions", "package_dimensions"), 255),
            cargo_value=_number(first("cargo_value", "package_value")),
            mode=_mode(row.get("transport_mode")), service=_cut(row.get("service_type"), 100),
            incoterm=_cut(row.get("incoterm"), 10), hs_code=_cut(row.get("hs_code"), 100),
            bl_no=_cut(first("bill_of_lading", "tracking_number"), 100), booking_no=_cut(row.get("booking_number"), 100),
            customer_ref=_cut(row.get("reference_number"), 100),
            etd=etd.date() if etd else None, eta=eta.date() if eta else None,
            exception="Held at customs" if str(row.get("status")).lower() == "customs_hold" else None,
            exception_at=updated if str(row.get("status")).lower() == "customs_hold" else None,
            delivered_at=(row.get("completed_at") or updated) if status == "delivered" else None,
            created_at=row.get("created_at") or utcnow(),
        )  # fmt: skip
        done = STEPS_DONE.get(status, 0)
        if str(row.get("status")).lower() in ("cleared", "released"):
            done = 5
        shipment.milestones = [
            # v1 never recorded when a step happened, only the latest status.
            Milestone(
                position=i,
                code=code,
                label=label,
                done_at=updated if i < done else None,
                updated_by="v1 import" if i < done else None,
            )
            for i, (code, label) in enumerate(STEPS)
        ]
        transport_doc = "air_waybill" if shipment.mode == "air" else "bill_of_lading"
        shipment.documents = [
            DocumentSlot(doc_type=d, status="missing", required=status not in ("delivered", "cancelled"))
            for d in ("commercial_invoice", "packing_list", transport_doc)
        ]
        db.add(shipment)
        db.flush()
        if thread and thread.shipment_id is None:
            thread.shipment_id = shipment.id
        if row.get("vendor_reply_content"):
            record(
                db,
                "shipment",
                shipment.id,
                "note",
                f"Vendor reply kept from the previous version:\n{row['vendor_reply_content'][:4000]}",
            )
        count += 1
    return count


def _usage(db: Session, threads: dict[int, Thread]) -> None:
    for row in _rows(db, "ai_usage_logs"):
        thread = threads.get(row.get("email_id"))
        db.add(AICall(
            operation=row["operation_type"][:60], model=row["model"][:60], input_tokens=row["input_tokens"],
            output_tokens=row["output_tokens"], cost_usd=row.get("cost"), thread_id=thread.id if thread else None,
            created_at=row.get("timestamp") or utcnow(),
        ))  # fmt: skip


def fingerprint(db: Session) -> str:
    """Hash of every v1 row. Tests use it to prove the import leaves the old tables alone."""
    digest = hashlib.sha256()
    for table in (
        "vendors",
        "emails",
        "email_responses",
        "clearance_jobs",
        "custom_categories",
        "system_config",
        "ai_usage_logs",
    ):
        for row in _rows(db, table):
            digest.update(repr(sorted((k, str(v)) for k, v in row.items())).encode())
    return digest.hexdigest()
