"""For the client's own TMS or ERP, with a key from Settings instead of a login.

It can read shipments and vendor bills, keep shipments up to date, and hand in EDI invoices. It cannot send mail, set or
approve a price, or approve a bill: those stay with a person. The one thing it may say about money is that a bill
somebody approved here has been paid.
"""

import base64
import json
import zlib
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi import File as FormFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db, to_naive_utc
from app.core.security import RateLimiter, client_ip
from app.domain import plans
from app.domain import schemas as s
from app.domain.events import Actor
from app.domain.models import ApiKey, Connection, CustomerInvoice, Invoice, Partner, Shipment, Workspace
from app.services import (
    cargowise,
    connections,
    customers,
    edi_invoices,
    files,
    invoices,
    partners,
    receivables,
    shipments,
)

_bearer = HTTPBearer(auto_error=False)
key_limiter = RateLimiter(limit=300, seconds=60)
wrong_key_limiter = RateLimiter(limit=20, seconds=300)


def _given(request: Request) -> str:
    """Bearer, or the password of a Basic login: CargoWise and many others only know user name and password."""
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    if kind.lower() == "basic":
        try:
            return base64.b64decode(value).decode().partition(":")[2]
        except ValueError:
            return ""
    return value.strip() if kind.lower() == "bearer" else ""


def machine(
    request: Request,
    _: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),  # so the API description says it needs one
    db: Session = Depends(get_db),
) -> ApiKey:
    given = _given(request)
    key = connections.key_owner(db, given) if given else None
    if key is None:
        wrong_key_limiter.check(client_ip(request))
        raise HTTPException(401, "This key is not valid. Make one in Settings, Connections.")
    key_limiter.check(str(key.id))
    if not plans.has(db.get(Workspace, key.workspace_id), "integrations"):
        raise HTTPException(402, "The API is not part of this plan")
    if request.method not in ("GET", "HEAD"):
        if not key.can_write:
            raise HTTPException(403, "This key can only read")
        if plans.ended(db.get(Workspace, key.workspace_id)):
            raise HTTPException(402, "The trial or subscription has ended")
    return key


router = APIRouter(prefix="/system")


def _actor(key: ApiKey) -> Actor:
    return Actor("system", key.name)


def _shipment(db: Session, ref: str) -> Shipment:
    """Our number or theirs. Ours wins, should the two ever be alike."""
    rows = db.scalars(
        select(Shipment).where(or_(Shipment.ref == ref.upper(), Shipment.external_ref == ref)).options(*shipments.LOAD)
    ).all()
    found = [x for x in rows if x.ref == ref.upper()] or rows
    if not found:
        raise HTTPException(404, f"There is no shipment {ref}")
    if len(found) > 1:
        raise HTTPException(409, f"More than one shipment has the number {ref}. Use the S- number.")
    return found[0]


def _page(
    db: Session, query, model, after: Optional[str], since: Optional[datetime], limit: int
) -> tuple[list, Optional[str]]:
    """Oldest change first. Asking again with the last `next` picks up what changed since."""
    if since:
        query = query.where(model.updated_at >= to_naive_utc(since))
    if after:
        try:
            at, row_id = json.loads(base64.urlsafe_b64decode(after.encode()))
            at = datetime.fromisoformat(at)
            row_id = int(row_id)
        except (ValueError, TypeError):
            raise HTTPException(400, "after is not one of ours") from None
        query = query.where(or_(model.updated_at > at, and_(model.updated_at == at, model.id > row_id)))
    rows = list(db.scalars(query.order_by(model.updated_at, model.id).limit(limit + 1)).unique())
    more, rows = len(rows) > limit, rows[:limit]
    if not more:
        return rows, None
    last = json.dumps([rows[-1].updated_at.isoformat(), rows[-1].id])
    return rows, base64.urlsafe_b64encode(last.encode()).decode()


@router.get("/shipments", response_model=s.SystemPage[s.SystemShipment])
def read_shipments(
    updated_since: Optional[datetime] = None,
    status: Optional[s.ShipmentStatus] = None,
    after: Optional[str] = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    key: ApiKey = Depends(machine),
):
    query = select(Shipment).options(*shipments.LOAD)
    if status:
        query = query.where(Shipment.status == status)
    rows, following = _page(db, query, Shipment, after, updated_since, limit)
    return {"items": [connections.system_shipment(x) for x in rows], "next": following}


@router.get("/shipments/{ref}", response_model=s.SystemShipment)
def read_shipment(ref: str, db: Session = Depends(get_db), key: ApiKey = Depends(machine)):
    """ref: S-1001, or the number in your own system."""
    return connections.system_shipment(_shipment(db, ref))


def _changes(body: s.SystemShipmentPatch) -> dict:
    sent = body.model_dump(exclude_unset=True, include=set(s.SystemShipmentPatch.model_fields))
    if "problem" in sent:
        sent["exception"] = sent.pop("problem")
    return sent


@router.post("/shipments", response_model=s.SystemShipment)
def create_shipment(body: s.SystemShipmentIn, db: Session = Depends(get_db), key: ApiKey = Depends(machine)):
    """Sent twice with the same external_ref, the second time changes the first."""
    actor = _actor(key)
    row = db.scalar(select(Shipment).where(Shipment.external_ref == body.external_ref).options(*shipments.LOAD))
    changes = _changes(body)
    route = body.model_dump(
        exclude_unset=True,
        include={
            "mode",
            "origin",
            "origin_country",
            "destination",
            "destination_country",
            "incoterm",
            "commodity",
            "equipment",
        },
    )
    if row:
        shipments.update(db, row, {**changes, **route}, actor)
        db.commit()
        return connections.system_shipment(row)
    vendor = None
    if body.vendor_email:
        vendor = partners.find_by_email(db, body.vendor_email)
        if vendor is None:
            raise HTTPException(400, f"There is no vendor with the address {body.vendor_email}. Add them first.")
    customer = (
        customers.resolve(db, email=body.customer_email, name=body.customer_name) if body.customer_email else None
    )
    problem = changes.pop("exception", None)
    row = shipments.create(
        db,
        fields={**changes, **route},
        customer=customer,
        partner=vendor,
        contact_name=body.customer_name,
        contact_email=body.customer_email,
        actor=actor,
    )
    if problem:
        shipments.update(db, row, {"exception": problem}, actor)
    db.commit()
    return connections.system_shipment(row)


@router.patch("/shipments/{ref}", response_model=s.SystemShipment)
def change_shipment(
    ref: str, body: s.SystemShipmentPatch, db: Session = Depends(get_db), key: ApiKey = Depends(machine)
):
    """Only the fields you send change. null empties one."""
    row = _shipment(db, ref)
    shipments.update(db, row, _changes(body), _actor(key))
    db.commit()
    return connections.system_shipment(row)


@router.post("/shipments/{ref}/milestones", response_model=s.SystemShipment)
def complete_step(ref: str, body: s.SystemMilestoneIn, db: Session = Depends(get_db), key: ApiKey = Depends(machine)):
    row = _shipment(db, ref)
    shipments.complete_milestone(db, row, body.code, done_at=body.done_at, note=body.note, actor=_actor(key))
    db.commit()
    return connections.system_shipment(row)


@router.get("/invoices", response_model=s.SystemPage[s.SystemInvoice])
def read_invoices(
    status: Optional[s.InvoiceStatus] = None,
    updated_since: Optional[datetime] = None,
    after: Optional[str] = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    key: ApiKey = Depends(machine),
):
    """status=approved is what may be paid."""
    query = select(Invoice).options(*invoices.LOAD)
    if status:
        query = query.where(Invoice.status == status)
    rows, following = _page(db, query, Invoice, after, updated_since, limit)
    return {"items": [connections.system_invoice(x) for x in rows], "next": following}


@router.post("/invoices/{invoice_id}/paid", response_model=s.SystemInvoice)
def mark_paid(invoice_id: int, db: Session = Depends(get_db), key: ApiKey = Depends(machine)):
    """Only a bill that a person approved here."""
    row = invoices.get(db, invoice_id)
    if row.status not in ("approved", "paid"):
        raise HTTPException(409, f"This invoice is {row.status}. Somebody has to approve it first.")
    invoices.update(db, row, {"status": "paid"}, _actor(key))
    db.commit()
    return connections.system_invoice(row)


@router.get("/customer-invoices", response_model=s.SystemPage[s.SystemCustomerInvoice])
def read_customer_invoices(
    status: Optional[Literal["open", "paid", "void"]] = None,
    updated_since: Optional[datetime] = None,
    after: Optional[str] = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    key: ApiKey = Depends(machine),
):
    """Your own invoices to customers, for the books. Drafts are left out."""
    query = select(CustomerInvoice).where(CustomerInvoice.status != "draft").options(*receivables.LOAD)
    if status:
        query = query.where(CustomerInvoice.status == status)
    rows, following = _page(db, query, CustomerInvoice, after, updated_since, limit)
    return {"items": [connections.system_customer_invoice(x) for x in rows], "next": following}


@router.post("/customer-invoices/{ref}/paid", response_model=s.SystemCustomerInvoice)
def customer_has_paid(ref: str, body: s.PaidIn, db: Session = Depends(get_db), key: ApiKey = Depends(machine)):
    """ref: the number on the invoice. Ends the reminders."""
    row = db.scalar(select(CustomerInvoice).where(CustomerInvoice.number == ref).options(*receivables.LOAD))
    if row is None:
        raise HTTPException(404, f"There is no invoice {ref}")
    receivables.mark_paid(db, row, body.paid_on, _actor(key))
    db.commit()
    return connections.system_customer_invoice(row)


@router.post("/invoices/edi", response_model=s.SystemEdiResult)
def hand_in_edi(
    vendor_email: s.Email = Form(),
    file: UploadFile = FormFile(),
    db: Session = Depends(get_db),
    key: ApiKey = Depends(machine),
):
    """X12 210 and 310, and EDIFACT INVOIC, for whoever receives them over AS2 or a network."""
    vendor = db.scalar(select(Partner).where(func.lower(Partner.email) == vendor_email.lower()))
    if vendor is None:
        raise HTTPException(400, f"There is no vendor with the address {vendor_email}. Add them first.")
    row = files.store_upload(db, file, source="user", partner_id=vendor.id)
    added, left_out = edi_invoices.add_all(db, vendor, row, source="system", actor=_actor(key))
    if added:
        db.commit()
    else:
        db.rollback()
    return s.SystemEdiResult(invoices=[connections.system_invoice(i) for i in added], left_out=left_out)


async def _body(request: Request) -> bytes:
    """Read before the database is touched, and never more than we are willing to hold."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > cargowise.MAX_BYTES:
            raise HTTPException(413, "The message is too large")
    if request.headers.get("content-encoding", "").lower() == "gzip":
        opened = zlib.decompressobj(31)
        try:
            data = opened.decompress(bytes(data), cargowise.MAX_BYTES)
        except zlib.error:
            raise HTTPException(400, "The message is not valid gzip") from None
        if opened.unconsumed_tail:
            raise HTTPException(413, "The message is too large")
    return bytes(data)


@router.post("/cargowise", response_class=Response)
def from_cargowise(
    body: bytes = Depends(_body), db: Session = Depends(get_db), key: ApiKey = Depends(machine)
) -> Response:
    """The address for CargoWise's outbound eAdaptor: UniversalShipment and UniversalEvent. Any user name, the key as password.

    Answers in CargoWise's own form. A shipment that is new here is added; news about one we do not know is passed over."""

    def answer(status: str, log: str) -> Response:
        return Response(cargowise.response(status, log), media_type="application/xml")

    setup = db.scalar(select(Connection).where(Connection.kind == "cargowise").order_by(Connection.id).limit(1))
    try:
        found = cargowise.read(body, setup.config if setup else {})
    except ValueError as exc:
        return answer("ERR", str(exc))
    log, failed = [], False
    for item in found:
        try:
            with db.begin_nested():
                log.append(f"{item.key}: {cargowise.take_in(db, item, _actor(key))}")
        except HTTPException as exc:
            failed = True
            log.append(f"{item.key}: not taken over. {exc.detail}")
    db.commit()
    return answer("ERR" if failed else "PRS", "\n".join(log) or "Nothing in it for us")
