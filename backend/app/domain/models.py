"""The whole data model.

Table names never collide with the v1 tables (emails, vendors, clearance_jobs, ...),
so an upgrade can copy old rows across and leave the originals untouched.

Statuses are plain strings, validated by the Literal types in schemas.py. v1 used
Postgres enums, which needed a hand-written repair script for every new value.
"""

import secrets
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, declared_attr, deferred, mapped_column, relationship

from app.core.db import Base, utcnow
from app.domain import channels


def new_token() -> str:
    """Unguessable token for links that work without a login."""
    return secrets.token_urlsafe(24)


def fk(target: str, *, cascade: bool = False, **kw):
    return mapped_column(ForeignKey(target, ondelete="CASCADE" if cascade else "SET NULL"), index=True, **kw)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# --- Clients, and who works for them --------------------------------------------------


class Workspace(Timestamps, Base):
    """One client company. Everything it owns points back here."""

    __tablename__ = "workspaces"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # Agents and AI reading pause for the rest of the month at this amount. Null: no limit.
    ai_budget_usd: Mapped[Optional[float]] = mapped_column(Float)
    note: Mapped[Optional[str]] = mapped_column(Text)  # for the platform team, never shown to the client
    # See domain/plans.py. What Stripe says is copied here by services/billing.py and nowhere else.
    plan: Mapped[str] = mapped_column(String(20), default="managed", server_default="managed")
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    billing_interval: Mapped[Optional[str]] = mapped_column(String(10))  # month|year
    subscription_status: Mapped[Optional[str]] = mapped_column(String(30))  # active|trialing|past_due|unpaid|canceled
    paid_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True)
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(String(100))


class Owned:
    """Belongs to one workspace. core/tenancy.py filters and stamps these; nothing else sets workspace_id."""

    @declared_attr
    def workspace_id(cls) -> Mapped[int]:
        return mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), index=True, nullable=False)


class Membership(Timestamps, Base):
    """A person can work for several companies, with a different role in each."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = fk("workspaces.id", cascade=True)
    user_id: Mapped[int] = fk("users.id", cascade=True)
    role: Mapped[str] = mapped_column(String(20), default="operator")  # see core/roles.py
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    user: Mapped["User"] = relationship(back_populates="memberships")
    workspace: Mapped[Workspace] = relationship()


class User(Timestamps, Base):
    """A login. What it may do is decided per workspace by its membership."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    # An email address, or the v1 username for the imported admin.
    login: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    # Runs the platform: adds client companies. Says nothing about what they may see inside one.
    platform_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    password_hash: Mapped[str] = mapped_column(String(255))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Bumped on password change or deactivation: older sessions stop working.
    session_version: Mapped[int] = mapped_column(Integer, default=1)
    # Not a column: the role in the workspace this request is for. Set by core.security.current_user.
    role = "viewer"

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Customer(Owned, Timestamps, Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    # Company mail domain, so colleagues land on one customer. Never a free-mail domain.
    domain: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50))
    default_markup_pct: Mapped[Optional[float]] = mapped_column(Float)
    # For our invoices to them. Null terms: the company's own.
    payment_terms_days: Mapped[Optional[int]] = mapped_column(Integer)
    billing_address: Mapped[Optional[str]] = mapped_column(Text)
    tax_number: Mapped[Optional[str]] = mapped_column(String(50))
    notes: Mapped[Optional[str]] = mapped_column(Text)


class Partner(Owned, Timestamps, Base):
    """Anyone we buy from: carriers, truckers, brokers, warehouses, suppliers, dealers."""

    __tablename__ = "partners"
    __table_args__ = (UniqueConstraint("workspace_id", "email"), UniqueConstraint("workspace_id", "legacy_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(255), index=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50))
    write_to: Mapped[str] = mapped_column(String(10), default="email", server_default="email")  # email|whatsapp
    address: Mapped[Optional[str]] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(30), default="other", index=True)
    modes: Mapped[list[str]] = mapped_column(JSON, default=list)
    # [{"origin": "Shanghai", "destination": "Jeddah"}]; either side may be "".
    lanes: Mapped[list[dict]] = mapped_column(JSON, default=list)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    payment_terms_days: Mapped[Optional[int]] = mapped_column(Integer)
    rating: Mapped[Optional[int]] = mapped_column(Integer)  # 1-5, set by hand
    preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    license_number: Mapped[Optional[str]] = mapped_column(String(100))
    erp_code: Mapped[Optional[str]] = mapped_column(String(40))  # its number in the client's ERP
    license_expires_on: Mapped[Optional[date]] = mapped_column(Date)
    insurance_expires_on: Mapped[Optional[date]] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    portal_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    legacy_id: Mapped[Optional[int]] = mapped_column(Integer)


# --- Mail -----------------------------------------------------------------------------


class Label(Owned, Timestamps, Base):
    __tablename__ = "labels"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    color: Mapped[str] = mapped_column(String(20), default="#2f6f8f")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Thread(Owned, Timestamps, Base):
    __tablename__ = "threads"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Message-ID of the first mail in the conversation.
    root_ref: Mapped[Optional[str]] = mapped_column(String(500), index=True)
    subject: Mapped[str] = mapped_column(Text, default="")
    # open|waiting|snoozed|done|spam. "waiting": the ball is in the other side's court.
    state: Mapped[str] = mapped_column(String(20), default="open", index=True)
    # quote_request|customs|status_check|rate_reply|document|invoice|question|other|spam
    category: Mapped[str] = mapped_column(String(30), default="other", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # urgent|normal|low
    unread: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_reply: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    ai_confidence: Mapped[Optional[float]] = mapped_column(Float)
    ai_reason: Mapped[Optional[str]] = mapped_column(Text)
    # Fraud checks: [{"kind": "lookalike_domain|bank_change|reply_to_mismatch", "message": "..."}]
    warnings: Mapped[list[dict]] = mapped_column(JSON, default=list)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    preview: Mapped[Optional[str]] = mapped_column(String(300))
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    has_files: Mapped[bool] = mapped_column(Boolean, default=False)
    snoozed_until: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    reply_due_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    last_inbound_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_outbound_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_message_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    assignee_id: Mapped[Optional[int]] = fk("users.id")
    label_id: Mapped[Optional[int]] = fk("labels.id")
    customer_id: Mapped[Optional[int]] = fk("customers.id")
    partner_id: Mapped[Optional[int]] = fk("partners.id")
    # What the conversation is about. A quote has its own thread; vendor replies point here too.
    quote_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("quotes.id", ondelete="SET NULL", use_alter=True, name="fk_threads_quote"), index=True
    )
    shipment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("shipments.id", ondelete="SET NULL", use_alter=True, name="fk_threads_shipment"), index=True
    )

    assignee: Mapped[Optional[User]] = relationship()
    label: Mapped[Optional[Label]] = relationship()
    customer: Mapped[Optional[Customer]] = relationship()
    partner: Mapped[Optional[Partner]] = relationship()
    quote: Mapped[Optional["Quote"]] = relationship(foreign_keys=[quote_id])
    shipment: Mapped[Optional["Shipment"]] = relationship(foreign_keys=[shipment_id])

    @property
    def channel(self) -> str:
        return channels.of(self.contact_email)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="thread", order_by="Message.sent_at, Message.id", cascade="all, delete-orphan"
    )


class Message(Owned, Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("workspace_id", "message_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = fk("threads.id", cascade=True)
    direction: Mapped[str] = mapped_column(String(3))  # in|out
    # RFC 5322 Message-ID. Unique, so syncing the same mailbox twice is harmless.
    message_ref: Mapped[Optional[str]] = mapped_column(String(500))
    in_reply_to: Mapped[Optional[str]] = mapped_column(String(500))
    from_name: Mapped[Optional[str]] = mapped_column(String(255))
    from_email: Mapped[str] = mapped_column(String(255), index=True)
    to_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    cc_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(Text, default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    body_html: Mapped[Optional[str]] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    source: Mapped[str] = mapped_column(String(20), default="mailbox")  # mailbox|whatsapp|user|agent|paste|v1
    legacy_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    thread: Mapped[Thread] = relationship(back_populates="messages")
    files: Mapped[list["File"]] = relationship(back_populates="message")


class File(Owned, Base):
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(255), default="application/octet-stream")
    size: Mapped[int] = mapped_column(Integer, default=0)
    content_id: Mapped[Optional[str]] = mapped_column(String(255))
    inline: Mapped[bool] = mapped_column(Boolean, default=False)
    # commercial_invoice|packing_list|bill_of_lading|air_waybill|certificate_of_origin|
    # customs_declaration|proof_of_delivery|vendor_invoice|other
    doc_type: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    doc_confidence: Mapped[Optional[float]] = mapped_column(Float)
    extracted: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    text: Mapped[Optional[str]] = deferred(mapped_column(Text))
    # Null for files from v1, which only ever lived in the mailbox.
    data: Mapped[Optional[bytes]] = deferred(mapped_column(LargeBinary))
    source: Mapped[str] = mapped_column(String(20), default="mailbox")  # mailbox|whatsapp|user|partner|customer|v1
    message_id: Mapped[Optional[int]] = fk("messages.id")
    quote_id: Mapped[Optional[int]] = fk("quotes.id")
    shipment_id: Mapped[Optional[int]] = fk("shipments.id")
    partner_id: Mapped[Optional[int]] = fk("partners.id")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    message: Mapped[Optional[Message]] = relationship(back_populates="files")


# --- Quotes ---------------------------------------------------------------------------


class CargoFields:
    """What is moving and where. A won quote copies these onto its shipment."""

    mode: Mapped[Optional[str]] = mapped_column(String(10))  # sea|air|road|rail
    service: Mapped[Optional[str]] = mapped_column(String(100))  # FCL, LCL, door-to-door...
    incoterm: Mapped[Optional[str]] = mapped_column(String(10))
    origin: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    origin_country: Mapped[Optional[str]] = mapped_column(String(100))
    destination: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    destination_country: Mapped[Optional[str]] = mapped_column(String(100))
    pickup_address: Mapped[Optional[str]] = mapped_column(Text)
    delivery_address: Mapped[Optional[str]] = mapped_column(Text)
    commodity: Mapped[Optional[str]] = mapped_column(Text)
    packages: Mapped[Optional[str]] = mapped_column(String(255))
    weight_kg: Mapped[Optional[float]] = mapped_column(Float)
    volume_cbm: Mapped[Optional[float]] = mapped_column(Float)
    dimensions: Mapped[Optional[str]] = mapped_column(String(255))
    equipment: Mapped[Optional[str]] = mapped_column(String(100))  # "2 x 40HC", "13.6m tautliner"
    cargo_value: Mapped[Optional[float]] = mapped_column(Float)
    cargo_currency: Mapped[Optional[str]] = mapped_column(String(3))
    hs_code: Mapped[Optional[str]] = mapped_column(String(100))
    ready_on: Mapped[Optional[date]] = mapped_column(Date)
    hazardous: Mapped[bool] = mapped_column(Boolean, default=False)
    temperature: Mapped[Optional[str]] = mapped_column(String(100))
    special_instructions: Mapped[Optional[str]] = mapped_column(Text)


class Quote(Owned, CargoFields, Timestamps, Base):
    """One customer request, from first mail to won or lost."""

    __tablename__ = "quotes"
    __table_args__ = (UniqueConstraint("workspace_id", "ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(20), index=True)  # Q-1042
    kind: Mapped[str] = mapped_column(String(20), default="freight")  # freight|customs|supply
    # new|sourcing|quoted|won|lost. Missing info and rates received are derived, not stages.
    stage: Mapped[str] = mapped_column(String(20), default="new", index=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    # For kind=supply: [{"description", "sku", "quantity", "unit"}]
    items: Mapped[list[dict]] = mapped_column(JSON, default=list)
    # {"weight_kg": {"confidence": 0.92, "evidence": "approx 12 tons", "source": "email"}}
    # source is email|document|user|v1
    field_meta: Mapped[dict[str, dict]] = mapped_column(JSON, default=dict)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)

    # Selling side
    sell_currency: Mapped[str] = mapped_column(String(3), default="USD")
    # [{"label": "Ocean freight", "amount": 1850.0}]
    sell_lines: Mapped[list[dict]] = mapped_column(JSON, default=list)
    sell_total: Mapped[Optional[float]] = mapped_column(Float)
    # Cost of the selected offer, in sell_currency, frozen when the price is built.
    cost_total: Mapped[Optional[float]] = mapped_column(Float)
    valid_until: Mapped[Optional[date]] = mapped_column(Date)
    terms: Mapped[Optional[str]] = mapped_column(Text)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    lost_reason: Mapped[Optional[str]] = mapped_column(String(255))
    public_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)

    customer_id: Mapped[Optional[int]] = fk("customers.id")
    owner_id: Mapped[Optional[int]] = fk("users.id")
    thread_id: Mapped[Optional[int]] = fk("threads.id")
    selected_offer_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("offers.id", ondelete="SET NULL", use_alter=True, name="fk_quotes_selected_offer")
    )

    customer: Mapped[Optional[Customer]] = relationship()
    owner: Mapped[Optional[User]] = relationship()
    thread: Mapped[Optional[Thread]] = relationship(foreign_keys=[thread_id])
    rate_requests: Mapped[list["RateRequest"]] = relationship(
        back_populates="quote", order_by="RateRequest.id", cascade="all, delete-orphan"
    )
    offers: Mapped[list["Offer"]] = relationship(
        back_populates="quote", foreign_keys="Offer.quote_id", order_by="Offer.id", cascade="all, delete-orphan"
    )
    selected_offer: Mapped[Optional["Offer"]] = relationship(foreign_keys=[selected_offer_id], post_update=True)
    shipment: Mapped[Optional["Shipment"]] = relationship(back_populates="quote", uselist=False)


class RateRequest(Owned, Timestamps, Base):
    """One quote sent to one partner for pricing."""

    __tablename__ = "rate_requests"
    __table_args__ = (UniqueConstraint("quote_id", "partner_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = fk("quotes.id", cascade=True)
    partner_id: Mapped[int] = fk("partners.id", cascade=True)
    status: Mapped[str] = mapped_column(
        String(20), default="queued", index=True
    )  # queued|sent|viewed|answered|declined|closed
    token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    message_ref: Mapped[Optional[str]] = mapped_column(String(500), index=True)  # to match email replies
    respond_by: Mapped[Optional[datetime]] = mapped_column(DateTime)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    reminder_count: Mapped[int] = mapped_column(Integer, default=0)
    last_reminder_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    decline_reason: Mapped[Optional[str]] = mapped_column(String(255))
    note: Mapped[Optional[str]] = mapped_column(Text)  # our message to this round of partners
    # won|lost, told to the partner when the quote closes so nobody is left guessing.
    outcome: Mapped[Optional[str]] = mapped_column(String(10))

    quote: Mapped[Quote] = relationship(back_populates="rate_requests")
    partner: Mapped[Partner] = relationship()


class Offer(Owned, Timestamps, Base):
    __tablename__ = "offers"
    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = fk("quotes.id", cascade=True)
    partner_id: Mapped[int] = fk("partners.id", cascade=True)
    rate_request_id: Mapped[Optional[int]] = fk("rate_requests.id")
    message_id: Mapped[Optional[int]] = fk("messages.id")
    source: Mapped[str] = mapped_column(String(20), default="user")  # portal|email|user|sheet
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    lines: Mapped[list[dict]] = mapped_column(JSON, default=list)  # [{"label", "amount"}]
    total: Mapped[float] = mapped_column(Float)
    carrier: Mapped[Optional[str]] = mapped_column(String(255))
    routing: Mapped[Optional[str]] = mapped_column(String(255))
    transit_days: Mapped[Optional[int]] = mapped_column(Integer)
    free_days: Mapped[Optional[int]] = mapped_column(Integer)
    valid_until: Mapped[Optional[date]] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    # Where a price from a rate sheet came from: {"sheet_id", "filename", "tab", "row", "cells"}.
    rate_ref: Mapped[Optional[dict]] = mapped_column(JSON)
    # Read out of an email by AI and not yet confirmed by a person.
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence: Mapped[Optional[str]] = mapped_column(Text)

    quote: Mapped[Quote] = relationship(back_populates="offers", foreign_keys=[quote_id])
    partner: Mapped[Partner] = relationship()


# --- Shipments ------------------------------------------------------------------------


class Shipment(Owned, CargoFields, Timestamps, Base):
    __tablename__ = "shipments"
    __table_args__ = (UniqueConstraint("workspace_id", "ref"), UniqueConstraint("workspace_id", "legacy_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(20), index=True)  # S-2031
    # planned|booked|in_transit|arrived|customs|delivered|cancelled
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    # Set while something is wrong ("Held at customs: HS code mismatch"). Null means on track.
    exception: Mapped[Optional[str]] = mapped_column(Text)
    exception_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    # What sort of trouble, see services/disruptions.py. Null: a person described it in their own words.
    exception_kind: Mapped[Optional[str]] = mapped_column(String(30))
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    shipper: Mapped[Optional[str]] = mapped_column(String(255))
    consignee: Mapped[Optional[str]] = mapped_column(String(255))
    carrier: Mapped[Optional[str]] = mapped_column(String(255))
    vessel: Mapped[Optional[str]] = mapped_column(String(255))  # vessel/voyage, flight or truck plate
    container_no: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    bl_no: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    booking_no: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    customer_ref: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    external_ref: Mapped[Optional[str]] = mapped_column(
        String(100), index=True
    )  # its number in the client's TMS or ERP
    etd: Mapped[Optional[date]] = mapped_column(Date)
    eta: Mapped[Optional[date]] = mapped_column(Date, index=True)
    # Demurrage clock: runs from arrival until the box leaves the terminal.
    free_days: Mapped[Optional[int]] = mapped_column(Integer)
    free_time_from: Mapped[Optional[date]] = mapped_column(Date)
    free_time_stopped_on: Mapped[Optional[date]] = mapped_column(Date)
    demurrage_per_day: Mapped[Optional[float]] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    cost_total: Mapped[Optional[float]] = mapped_column(Float)
    cost_lines: Mapped[list[dict]] = mapped_column(JSON, default=list)
    sell_total: Mapped[Optional[float]] = mapped_column(Float)
    # {"si"|"vgm"|"cy": {"due_on", "due_time", "done_at", "source": "email"|"user", "evidence"}}, see services/cutoffs.py
    cutoffs: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # What the team's own Excel sheet said last time, so only a cell somebody changed counts. services/job_sheets.py
    sheet_said: Mapped[dict] = deferred(mapped_column(JSON, default=dict, server_default="{}", nullable=False))
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    public_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    legacy_id: Mapped[Optional[int]] = mapped_column(Integer)

    quote_id: Mapped[Optional[int]] = fk("quotes.id")
    customer_id: Mapped[Optional[int]] = fk("customers.id")
    partner_id: Mapped[Optional[int]] = fk("partners.id")
    owner_id: Mapped[Optional[int]] = fk("users.id")
    thread_id: Mapped[Optional[int]] = fk("threads.id")

    quote: Mapped[Optional[Quote]] = relationship(back_populates="shipment")
    customer: Mapped[Optional[Customer]] = relationship()
    partner: Mapped[Optional[Partner]] = relationship()
    owner: Mapped[Optional[User]] = relationship()
    milestones: Mapped[list["Milestone"]] = relationship(order_by="Milestone.position", cascade="all, delete-orphan")
    documents: Mapped[list["DocumentSlot"]] = relationship(order_by="DocumentSlot.id", cascade="all, delete-orphan")


class Milestone(Owned, Base):
    __tablename__ = "milestones"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = fk("shipments.id", cascade=True)
    position: Mapped[int] = mapped_column(Integer)
    # booked|picked_up|departed|arrived|customs_cleared|out_for_delivery|delivered
    code: Mapped[str] = mapped_column(String(40))
    label: Mapped[str] = mapped_column(String(100))
    planned_on: Mapped[Optional[date]] = mapped_column(Date)
    done_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    note: Mapped[Optional[str]] = mapped_column(String(500))
    updated_by: Mapped[Optional[str]] = mapped_column(String(255))


class DocumentSlot(Owned, Base):
    """One line of a shipment's document checklist."""

    __tablename__ = "document_slots"
    __table_args__ = (UniqueConstraint("shipment_id", "doc_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = fk("shipments.id", cascade=True)
    doc_type: Mapped[str] = mapped_column(String(40))
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="missing")  # missing|received|verified|rejected
    # Differences between this document and the shipment: [{"field","expected","found"}]
    issues: Mapped[list[dict]] = mapped_column(JSON, default=list)
    file_id: Mapped[Optional[int]] = fk("files.id")
    file: Mapped[Optional[File]] = relationship()


class Invoice(Owned, Timestamps, Base):
    """A bill from a partner, checked against the rate they agreed to."""

    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="received", index=True)  # received|approved|disputed|paid
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    lines: Mapped[list[dict]] = mapped_column(JSON, default=list)
    total: Mapped[float] = mapped_column(Float)
    expected_total: Mapped[Optional[float]] = mapped_column(Float)  # in invoice currency
    # [{"kind": "new_charge|amount|currency|duplicate", "label", "expected", "billed", "message"}]
    findings: Mapped[list[dict]] = mapped_column(JSON, default=list)
    issued_on: Mapped[Optional[date]] = mapped_column(Date)
    due_on: Mapped[Optional[date]] = mapped_column(Date, index=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    note: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="user")  # email|portal|user
    partner_id: Mapped[int] = fk("partners.id", cascade=True)
    shipment_id: Mapped[Optional[int]] = fk("shipments.id")
    file_id: Mapped[Optional[int]] = fk("files.id")
    partner: Mapped[Partner] = relationship()
    shipment: Mapped[Optional[Shipment]] = relationship()
    file: Mapped[Optional[File]] = relationship()


class CustomerInvoice(Owned, Timestamps, Base):
    """Our own invoice to a customer. See services/receivables.py. Bills from vendors are in Invoice."""

    __tablename__ = "customer_invoices"
    __table_args__ = (UniqueConstraint("workspace_id", "number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[Optional[str]] = mapped_column(String(40))  # only once it goes out, so there are no gaps
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|open|paid|void
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    lines: Mapped[list[dict]] = mapped_column(JSON, default=list)
    subtotal: Mapped[float] = mapped_column(Float, default=0)
    tax_pct: Mapped[float] = mapped_column(Float, default=0)
    tax_amount: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)
    bill_to: Mapped[Optional[str]] = mapped_column(Text)  # name, address and tax number, as printed
    contact_name: Mapped[Optional[str]] = mapped_column(String(255))
    contact_email: Mapped[Optional[str]] = mapped_column(String(255))
    reference: Mapped[Optional[str]] = mapped_column(String(100))  # theirs
    note: Mapped[Optional[str]] = mapped_column(Text)  # printed at the end
    # Who we were on the day it went out: name, address, tax number, bank details.
    sender: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    issued_on: Mapped[Optional[date]] = mapped_column(Date)
    due_on: Mapped[Optional[date]] = mapped_column(Date, index=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    paid_on: Mapped[Optional[date]] = mapped_column(Date)
    void_reason: Mapped[Optional[str]] = mapped_column(String(255))
    public_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    customer_id: Mapped[Optional[int]] = fk("customers.id")
    shipment_id: Mapped[Optional[int]] = fk("shipments.id")
    file_id: Mapped[Optional[int]] = fk("files.id")
    customer: Mapped[Optional[Customer]] = relationship()
    shipment: Mapped[Optional[Shipment]] = relationship()
    file: Mapped[Optional[File]] = relationship()


class RateSheet(Owned, Timestamps, Base):
    """A carrier's contracted rates, read from their spreadsheet. Counts for nothing until a person activates it.

    Old ones are kept: an invoice for January is checked against the rates of January.
    """

    __tablename__ = "rate_sheets"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = fk("partners.id", cascade=True)
    file_id: Mapped[Optional[int]] = fk("files.id")
    filename: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|active|retired
    source: Mapped[str] = mapped_column(String(20), default="user")  # user|email
    valid_from: Mapped[Optional[date]] = mapped_column(Date)
    valid_until: Mapped[Optional[date]] = mapped_column(Date)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    activated_by: Mapped[Optional[str]] = mapped_column(String(255))
    lane_count: Mapped[int] = mapped_column(Integer, default=0)
    # See services/rate_reader.py for what is in a row.
    rows: Mapped[list[dict]] = deferred(mapped_column(JSON, default=list, nullable=False))
    general: Mapped[list[dict]] = deferred(mapped_column(JSON, default=list, nullable=False))
    notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    skipped: Mapped[list[dict]] = mapped_column(JSON, default=list)
    partner: Mapped[Partner] = relationship()


# --- Other systems --------------------------------------------------------------------


class Connection(Owned, Timestamps, Base):
    """Another system this company uses. See services/connections.py and services/carriers.py."""

    __tablename__ = "connections"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(
        String(20), index=True
    )  # webhook|slack|whatsapp|whatsapp_inbox|carrier|cargowise|sap
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)  # see domain/topics.py
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # may be shown to people who manage settings
    secrets: Mapped[Optional[str]] = deferred(mapped_column(Text))  # encrypted, never shown again
    failures: Mapped[int] = mapped_column(Integer, default=0)  # in a row
    next_try_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_ok_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_error: Mapped[Optional[str]] = mapped_column(Text)


class Delivery(Owned, Base):
    """One event on its way to one connection. Written together with the event, so none can get lost in between."""

    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint("connection_id", "event_id"),
        Index("ix_deliveries_due", "status", "connection_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = fk("connections.id", cascade=True)
    event_id: Mapped[int] = fk("events.id", cascade=True)
    topic: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|sent|failed|skipped
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Incoming(Owned, Base):
    """What WhatsApp told us, written down before anything is done with it. See services/whatsapp.py."""

    __tablename__ = "incoming"
    __table_args__ = (UniqueConstraint("connection_id", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = fk("connections.id", cascade=True)
    external_id: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(20))  # message|echo|failed
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    # pending -> stored (in a conversation, not read yet) -> done, or failed
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_try_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error: Mapped[Optional[str]] = mapped_column(Text)
    message_id: Mapped[Optional[int]] = fk("messages.id")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ApiKey(Owned, Timestamps, Base):
    """Lets the client's own system read and update shipments. Only a hash is kept."""

    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    start: Mapped[str] = mapped_column(String(12))  # the first letters, to tell them apart
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    can_write: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(255))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Tracking(Owned, Base):
    """What the carrier's own system says about a shipment. Apart from the shipment, because asking changes nothing."""

    __tablename__ = "trackings"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), unique=True, index=True)
    connection_id: Mapped[Optional[int]] = fk("connections.id")
    checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    next_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)
    error: Mapped[Optional[str]] = mapped_column(Text)
    events: Mapped[list[dict]] = mapped_column(JSON, default=list)  # newest first, see services/carriers.py
    # The dates they gave last time. A date is only taken over when they change it, so ours can differ on purpose.
    said: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    raised: Mapped[Optional[str]] = mapped_column(Text)  # the problem we put on the shipment, to take it off again


# --- Agents, outbox, history ----------------------------------------------------------


class OutboxItem(Owned, Timestamps, Base):
    """Every email the system sends, whoever wrote it.

    pending   -> waiting for a person to approve
    scheduled -> approved, leaves at send_at (the undo window)
    sending   -> claimed by the worker. If the process dies here it becomes "failed" and is
                 never retried on its own: the mail may already have gone out.
    sent | dismissed | failed
    """

    __tablename__ = "outbox"
    __table_args__ = (Index("ix_outbox_due", "status", "send_at"), UniqueConstraint("workspace_id", "dedupe_key"))
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # "user", or the key of the agent that wrote it.
    author: Mapped[str] = mapped_column(String(40), default="user", index=True)
    # reply|missing_info|rate_request|rate_reminder|quote|quote_followup|status_update|
    # document_request|cutoff_reminder|vendor_request|replacement_request|invoice_dispute|outcome_notice|
    # customer_invoice|payment_reminder
    kind: Mapped[str] = mapped_column(String(30), default="reply")
    title: Mapped[str] = mapped_column(String(255))
    reason: Mapped[Optional[str]] = mapped_column(Text)  # why the agent wants to send this
    to_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    cc_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    bcc_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    original_body: Mapped[Optional[str]] = mapped_column(Text)  # set when a person edits an agent draft
    file_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    # One per real-world event, so a repeated agent run never queues the same mail twice.
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(255))
    send_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    error: Mapped[Optional[str]] = mapped_column(Text)
    thread_id: Mapped[Optional[int]] = fk("threads.id")
    quote_id: Mapped[Optional[int]] = fk("quotes.id")
    shipment_id: Mapped[Optional[int]] = fk("shipments.id")
    partner_id: Mapped[Optional[int]] = fk("partners.id")
    invoice_id: Mapped[Optional[int]] = fk("invoices.id")
    customer_invoice_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("customer_invoices.id", ondelete="SET NULL", name="fk_outbox_customer_invoice"), index=True
    )
    rate_request_id: Mapped[Optional[int]] = fk("rate_requests.id")
    decided_by_id: Mapped[Optional[int]] = fk("users.id")

    thread: Mapped[Optional[Thread]] = relationship()
    quote: Mapped[Optional[Quote]] = relationship()
    shipment: Mapped[Optional[Shipment]] = relationship()
    partner: Mapped[Optional[Partner]] = relationship()
    rate_request: Mapped[Optional[RateRequest]] = relationship()


class AgentConfig(Owned, Base):
    __tablename__ = "agent_configs"
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    mode: Mapped[str] = mapped_column(String(10))  # off|ask|auto
    options: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Event(Owned, Base):
    """Append-only history. Internal notes are events with verb "note"."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_entity", "entity_type", "entity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(
        String(20)
    )  # thread|quote|shipment|partner|customer|invoice|customer_invoice|workspace
    entity_id: Mapped[int] = mapped_column(Integer)
    actor_type: Mapped[str] = mapped_column(String(10))  # user|agent|partner|customer|system
    actor_name: Mapped[str] = mapped_column(String(255))
    verb: Mapped[str] = mapped_column(String(40), index=True)
    text: Mapped[str] = mapped_column(Text)  # ready to show: "Selected Gulf Line at USD 2,450"
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Template(Owned, Timestamps, Base):
    __tablename__ = "templates"
    __table_args__ = (UniqueConstraint("workspace_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)


class AICall(Owned, Base):
    __tablename__ = "ai_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    operation: Mapped[str] = mapped_column(String(60), index=True)
    model: Mapped[str] = mapped_column(String(60))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Optional[float]] = mapped_column(Float)  # null: no known price for the model
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[Optional[str]] = mapped_column(Text)
    thread_id: Mapped[Optional[int]] = fk("threads.id")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Setting(Owned, Base):
    __tablename__ = "settings"
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class PlatformSetting(Base):
    """Shared by every workspace: the key that signs logins."""

    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


class Lease(Base):
    """Lets one process at a time run a background job, however many workers are up."""

    __tablename__ = "leases"
    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    holder: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Counter(Owned, Base):
    """Source of the Q-1001 / S-1001 reference numbers."""

    __tablename__ = "counters"
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(String(20), primary_key=True)
    value: Mapped[int] = mapped_column(Integer)
