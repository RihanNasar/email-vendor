"""API contract. The frontend's TypeScript types are generated from these models.

Naming: XOut is a full object, XBrief is what other objects embed, XRow is a list entry,
XIn creates, XPatch updates (only the fields that are sent change).
"""

from datetime import UTC, date, datetime
from typing import Annotated, Any, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

T = TypeVar("T")


# Columns hold naive UTC; the API always says so explicitly.
def _utc_text(moment: datetime) -> str:
    # One shape is often built from another, and by then the time already carries its zone.
    naive = moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment
    return naive.isoformat(timespec="seconds") + "Z"


Utc = Annotated[datetime, PlainSerializer(_utc_text, return_type=str)]
Money = Annotated[float, Field(ge=0, le=1e12, allow_inf_nan=False)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
Email = Annotated[str, Field(pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$", max_length=255)]

Role = Literal["owner", "admin", "operator", "sales", "operations", "accounts", "viewer"]
Permission = Literal["manage", "mail", "quotes", "contacts", "shipments", "invoices"]
ThreadState = Literal["open", "waiting", "snoozed", "done", "spam"]
Category = Literal[
    "quote_request", "customs", "status_check", "rate_reply", "document", "invoice", "question", "other", "spam"
]
Priority = Literal["urgent", "normal", "low"]
PartnerKind = Literal["carrier", "forwarder", "trucker", "customs_broker", "warehouse", "supplier", "dealer", "other"]
Mode = Literal["sea", "air", "road", "rail"]
QuoteKind = Literal["freight", "customs", "supply"]
QuoteStage = Literal["new", "sourcing", "quoted", "won", "lost"]
RateRequestStatus = Literal["queued", "sent", "viewed", "answered", "declined", "closed"]
ShipmentStatus = Literal["planned", "booked", "in_transit", "arrived", "customs", "delivered", "cancelled"]
DocType = Literal[
    "commercial_invoice",
    "packing_list",
    "bill_of_lading",
    "air_waybill",
    "certificate_of_origin",
    "customs_declaration",
    "proof_of_delivery",
    "vendor_invoice",
    "other",
]
DocStatus = Literal["missing", "received", "verified", "rejected"]
InvoiceStatus = Literal["received", "approved", "disputed", "paid"]
OutboxStatus = Literal["pending", "scheduled", "sending", "sent", "dismissed", "failed"]
OutboxKind = Literal[
    "reply",
    "missing_info",
    "rate_request",
    "rate_reminder",
    "quote",
    "quote_followup",
    "status_update",
    "document_request",
    "cutoff_reminder",
    "vendor_request",
    "replacement_request",
    "invoice_dispute",
    "outcome_notice",
    "customer_invoice",
    "payment_reminder",
]
AgentMode = Literal["off", "ask", "auto"]
AgentKey = Literal[
    "triage",
    "intake",
    "rate_finder",
    "rate_buyer",
    "price_builder",
    "rate_chaser",
    "status_responder",
    "document_chaser",
    "customer_updates",
    "cutoff_watch",
    "quote_followup",
    "free_time_watch",
    "invoice_auditor",
    "biller",
    "payment_chaser",
    "carrier_tracking",
    "disruption_watch",
    "vendor_chaser",
]
ProblemKind = Literal[
    "driver",
    "vehicle",
    "road",
    "weather",
    "port",
    "missed_pickup",
    "missed_departure",
    "customs",
    "late_addition",
    "damage",
    "documents",
    "other",
]
ConnectionKind = Literal["webhook", "slack", "whatsapp", "whatsapp_inbox", "carrier", "cargowise", "sap"]
Topic = Literal[
    "shipment.problem",
    "shipment.solved",
    "shipment.delay",
    "shipment.free_time",
    "invoice.difference",
    "shipment.created",
    "shipment.milestone",
    "shipment.status",
    "shipment.dates",
    "shipment.updated",
    "shipment.document",
    "quote.won",
    "quote.lost",
    "invoice.added",
    "invoice.approved",
    "invoice.paid",
    "customer_invoice.issued",
    "customer_invoice.paid",
    "customer_invoice.void",
]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int


class Ok(BaseModel):
    ok: bool = True


class ChargeLine(BaseModel):
    label: str = Field(max_length=200)
    amount: float = Field(ge=-1e12, le=1e12, allow_inf_nan=False)


# --- Auth and team ---------------------------------------------------------------------


class UserOut(Out):
    id: int
    login: str
    name: str
    role: Role
    active: bool
    must_change_password: bool
    last_seen_at: Optional[Utc]


class UserBrief(Out):
    id: int
    name: str


class LoginIn(In):
    login: str
    password: str


class SetupIn(In):
    name: str = Field(min_length=1, max_length=255)
    login: Email
    password: str = Field(min_length=10, max_length=200)
    company_name: str = Field(min_length=1, max_length=255)


class SessionOut(BaseModel):
    token: str
    user: UserOut


class TokenOut(BaseModel):
    token: str


class SwitchIn(In):
    workspace_id: int


class RoleOut(BaseModel):
    key: Role
    label: str
    description: str
    permissions: list[Permission]


class AuthStatus(BaseModel):
    needs_setup: bool


class PasswordIn(In):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class UserIn(In):
    login: Email
    name: str = Field(min_length=1, max_length=255)
    role: Role = "operator"
    password: str = Field(min_length=10, max_length=200)


class UserPatch(In):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    role: Optional[Role] = None
    active: Optional[bool] = None
    new_password: Optional[str] = Field(None, min_length=10, max_length=200)


# --- Shared small pieces ----------------------------------------------------------------


class CustomerBrief(Out):
    id: int
    name: str


class PartnerBrief(Out):
    id: int
    company: str
    contact_name: Optional[str]
    kind: PartnerKind


class LabelOut(Out):
    id: int
    name: str
    description: str
    keywords: list[str]
    color: str
    active: bool


class LabelIn(In):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    keywords: list[str] = []
    color: str = Field("#2f6f8f", pattern=r"^#[0-9a-fA-F]{6}$")
    active: bool = True


class TemplateOut(Out):
    id: int
    name: str
    body: str


class TemplateIn(In):
    name: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1)


class FileOut(Out):
    id: int
    filename: str
    content_type: str
    size: int
    content_id: Optional[str]
    inline: bool
    doc_type: Optional[DocType]
    doc_confidence: Optional[float]
    extracted: dict[str, Any]
    source: str
    created_at: Utc
    # Signed, expires after a few hours; works in <img>, <iframe> and downloads.
    url: Optional[str] = None


class EventOut(Out):
    id: int
    entity_type: str
    entity_id: int
    actor_type: Literal["user", "agent", "partner", "customer", "system"]
    actor_name: str
    verb: str
    text: str
    data: dict[str, Any]
    created_at: Utc


class NoteIn(In):
    text: str = Field(min_length=1, max_length=10000)


# --- Quotes -----------------------------------------------------------------------------


class Cargo(BaseModel):
    mode: Optional[Mode] = None
    service: Optional[str] = None
    incoterm: Optional[str] = None
    origin: Optional[str] = None
    origin_country: Optional[str] = None
    destination: Optional[str] = None
    destination_country: Optional[str] = None
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None
    commodity: Optional[str] = None
    packages: Optional[str] = None
    weight_kg: Optional[Money] = None
    volume_cbm: Optional[Money] = None
    dimensions: Optional[str] = None
    equipment: Optional[str] = None
    cargo_value: Optional[Money] = None
    cargo_currency: Optional[Currency] = None
    hs_code: Optional[str] = None
    ready_on: Optional[date] = None
    hazardous: bool = False
    temperature: Optional[str] = None
    special_instructions: Optional[str] = None


class SupplyItem(BaseModel):
    description: str = Field(max_length=1000)
    sku: Optional[str] = None
    quantity: float = 1
    unit: str = "pcs"


class FieldMeta(BaseModel):
    """Where a value came from. verified=True once a person set or confirmed it."""

    source: Literal["email", "document", "user", "v1"]
    confidence: Optional[float] = None
    evidence: Optional[str] = None  # exact words in the source, for highlighting
    verified: bool = False


class QuoteIn(In, Cargo):
    kind: QuoteKind = "freight"
    customer_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_email: Optional[Email] = None
    items: list[SupplyItem] = []
    due_at: Optional[datetime] = None


class QuotePatch(In):
    """Cargo fields sent here are marked verified."""

    kind: Optional[QuoteKind] = None
    customer_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_email: Optional[Email] = None
    items: Optional[list[SupplyItem]] = None
    due_at: Optional[datetime] = None
    owner_id: Optional[int] = None
    terms: Optional[str] = None
    mode: Optional[Mode] = None
    service: Optional[str] = None
    incoterm: Optional[str] = None
    origin: Optional[str] = None
    origin_country: Optional[str] = None
    destination: Optional[str] = None
    destination_country: Optional[str] = None
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None
    commodity: Optional[str] = None
    packages: Optional[str] = None
    weight_kg: Optional[Money] = None
    volume_cbm: Optional[Money] = None
    dimensions: Optional[str] = None
    equipment: Optional[str] = None
    cargo_value: Optional[Money] = None
    cargo_currency: Optional[Currency] = None
    hs_code: Optional[str] = None
    ready_on: Optional[date] = None
    hazardous: Optional[bool] = None
    temperature: Optional[str] = None
    special_instructions: Optional[str] = None


class ConfirmFieldsIn(In):
    """Mark AI-read values as checked without changing them. Empty list: all of them."""

    fields: list[str] = []


class QuoteFromTextIn(In):
    """Anything pasted: a WhatsApp message, call notes, a forwarded mail."""

    text: str = Field(min_length=5, max_length=50000)
    contact_name: Optional[str] = None
    contact_email: Optional[Email] = None


class QuoteBrief(Out):
    id: int
    ref: str
    kind: QuoteKind
    stage: QuoteStage
    origin: Optional[str]
    destination: Optional[str]
    commodity: Optional[str]


class QuoteDraft(BaseModel):
    id: int
    kind: Literal["rate_request", "quote"]


class QuoteRow(QuoteBrief):
    mode: Optional[Mode]
    customer: Optional[CustomerBrief]
    contact_name: Optional[str]
    contact_email: Optional[str]
    owner: Optional[UserBrief]
    due_at: Optional[Utc]
    created_at: Utc
    sent_at: Optional[Utc]
    valid_until: Optional[date]
    sell_currency: Currency
    sell_total: Optional[float]
    cost_total: Optional[float]
    missing: list[str]  # names of required fields still empty
    asked_count: int  # partners asked for a rate, or about to be
    drafts: list[QuoteDraft]  # emails about it that wait in Approvals
    offer_count: int
    best_offer: Optional[float]  # lowest offer, in the workspace currency
    best_offer_needs_review: bool  # it was read by AI and nobody has checked it
    offers_to_check: int
    goods: Optional[str]  # commodity, or the first item of a supply request and how many more


class RateRequestOut(Out):
    id: int
    partner: PartnerBrief
    status: RateRequestStatus
    respond_by: Optional[Utc]
    sent_at: Optional[Utc]
    viewed_at: Optional[Utc]
    responded_at: Optional[Utc]
    reminder_count: int
    decline_reason: Optional[str]
    portal_url: str
    needs_approval: bool  # an agent wrote it and it waits in Approvals


class OfferIn(In):
    partner_id: int
    currency: Currency
    lines: list[ChargeLine] = Field(min_length=1)  # total is the sum of the lines
    carrier: Optional[str] = None
    routing: Optional[str] = None
    transit_days: Optional[int] = Field(None, ge=0, le=365)
    free_days: Optional[int] = Field(None, ge=0, le=365)
    valid_until: Optional[date] = None
    notes: Optional[str] = None


class OfferPatch(In):
    """Saving an AI-read offer, even unchanged, clears needs_review."""

    currency: Optional[Currency] = None
    lines: Optional[list[ChargeLine]] = None
    carrier: Optional[str] = None
    routing: Optional[str] = None
    transit_days: Optional[int] = Field(None, ge=0, le=365)
    free_days: Optional[int] = Field(None, ge=0, le=365)
    valid_until: Optional[date] = None
    notes: Optional[str] = None


class OfferOut(Out):
    id: int
    partner: PartnerBrief
    source: Literal["portal", "email", "user", "sheet"]
    rate_ref: Optional["RateRef"]
    currency: Currency
    lines: list[ChargeLine]
    total: float
    total_base: Optional[float]  # in the workspace currency; null when there is no exchange rate
    carrier: Optional[str]
    routing: Optional[str]
    transit_days: Optional[int]
    free_days: Optional[int]
    valid_until: Optional[date]
    notes: Optional[str]
    needs_review: bool
    evidence: Optional[str]
    message_id: Optional[int]
    created_at: Utc
    selected: bool
    tags: list[Literal["cheapest", "fastest", "recommended", "expired", "expires_before_ready"]]
    tag_reason: Optional[str]  # one sentence behind "recommended"
    partner_on_time_pct: Optional[float]


class LaneStats(BaseModel):
    """What this lane cost before, from every offer on file. In the workspace currency."""

    sample: int
    low: Optional[float] = None
    median: Optional[float] = None
    high: Optional[float] = None
    last_total: Optional[float] = None
    last_partner: Optional[str] = None
    last_at: Optional[Utc] = None


class QuoteOut(QuoteRow, Cargo):
    items: list[SupplyItem]
    field_meta: dict[str, FieldMeta]
    sell_lines: list[ChargeLine]
    terms: Optional[str]
    viewed_at: Optional[Utc]
    decided_at: Optional[Utc]
    lost_reason: Optional[str]
    thread_id: Optional[int]
    shipment_id: Optional[int]
    selected_offer_id: Optional[int]
    customer_url: str
    base_currency: Currency
    default_markup_pct: float  # the customer's own, or the workspace default
    rate_requests: list[RateRequestOut]
    offers: list[OfferOut]
    lane: LaneStats


class PartnerSuggestion(BaseModel):
    partner: PartnerBrief
    reasons: list[str]  # "Runs Shanghai to Jeddah", "Answered 9 of 10 requests"
    already_asked: bool
    blocked_reason: Optional[str]  # expired insurance or licence


class RequestRatesIn(In):
    partner_ids: list[int] = Field(min_length=1, max_length=30)
    respond_by: Optional[datetime] = None
    note: Optional[str] = Field(None, max_length=2000)


class PriceIn(In):
    """Builds the customer price. Saved as a draft; nothing is sent."""

    offer_id: Optional[int] = None  # None: priced without a vendor offer
    currency: Currency
    lines: list[ChargeLine] = Field(min_length=1)
    valid_until: Optional[date] = None
    terms: Optional[str] = None


class SendQuoteIn(In):
    message: Optional[str] = None  # None: use the standard wording


class QuoteOutcomeIn(In):
    outcome: Literal["won", "lost"]
    reason: Optional[str] = Field(None, max_length=255)
    notify_partners: bool = True  # queues a short "awarded / not this time" note to each


# --- Shipments --------------------------------------------------------------------------


class MilestoneOut(Out):
    id: int
    code: str
    label: str
    planned_on: Optional[date]
    done_at: Optional[Utc]
    note: Optional[str]
    updated_by: Optional[str]


class MilestonePatch(In):
    planned_on: Optional[date] = None
    done_at: Optional[datetime] = None  # send null to reopen
    note: Optional[str] = None


class DocumentIssue(BaseModel):
    field: str
    expected: str
    found: str


class DocumentSlotOut(Out):
    id: int
    doc_type: DocType
    required: bool
    status: DocStatus
    issues: list[DocumentIssue]
    file: Optional[FileOut]


class DocumentSlotPatch(In):
    required: Optional[bool] = None
    status: Optional[DocStatus] = None
    file_id: Optional[int] = None


class FreeTime(BaseModel):
    """Demurrage clock. Only present once the box has arrived and free days are known."""

    last_free_day: date
    days_left: int  # negative once over
    stopped: bool
    exposure: Optional[float]  # charges run up so far; null when no daily rate is set
    currency: Currency


CutoffCode = Literal["si", "vgm", "cy"]


class CutoffOut(BaseModel):
    """The last day, and perhaps time, the carrier accepts something. Port local time, exactly as they wrote it."""

    code: CutoffCode
    label: str
    due_on: Optional[date] = None
    due_time: Optional[str] = None  # "17:00"
    done_at: Optional[Utc] = None
    source: Optional[Literal["email", "user"]] = None  # email: read by software, nobody has checked it
    evidence: Optional[str] = None


class CutoffPatch(In):
    """Saving anything also confirms a date that was read from an email."""

    due_on: Optional[date] = None
    due_time: Optional[str] = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    done: Optional[bool] = None


class ShipmentBrief(Out):
    id: int
    ref: str
    status: ShipmentStatus
    origin: Optional[str]
    destination: Optional[str]


class ShipmentRow(ShipmentBrief):
    mode: Optional[Mode]
    commodity: Optional[str]
    customer: Optional[CustomerBrief]
    contact_name: Optional[str]
    partner: Optional[PartnerBrief]
    owner: Optional[UserBrief]
    container_no: Optional[str]
    bl_no: Optional[str]
    etd: Optional[date]
    eta: Optional[date]
    exception: Optional[str]
    exception_kind: Optional[ProblemKind]
    free_time: Optional[FreeTime]
    milestones: list[MilestoneOut]
    docs_missing: int
    docs_required: int
    next_step: str  # "Confirm departure", "Get packing list"
    next_step_on: Optional[date]
    created_at: Utc


class TrackingEvent(BaseModel):
    on: date  # the day at that place
    sure: Literal["ACT", "EST", "PLN"]  # it happened, is expected, is planned
    text: str  # "Departed"
    place: Optional[str]
    vessel: Optional[str]
    box: Optional[str]


class TrackingOut(BaseModel):
    """What the shipping line's own system reports, newest first."""

    carrier: str
    checked_at: Optional[Utc]  # None: not asked yet
    error: Optional[str]
    events: list[TrackingEvent]
    can_check: bool  # the connection is on, so asking now makes sense


class ShipmentOut(ShipmentRow, Cargo):
    contact_email: Optional[str]
    shipper: Optional[str]
    consignee: Optional[str]
    carrier: Optional[str]
    vessel: Optional[str]
    booking_no: Optional[str]
    customer_ref: Optional[str]
    external_ref: Optional[str]  # its number in the client's own TMS or ERP
    exception_at: Optional[Utc]
    free_days: Optional[int]
    free_time_from: Optional[date]
    free_time_stopped_on: Optional[date]
    demurrage_per_day: Optional[float]
    currency: Currency
    cost_lines: list[ChargeLine]
    cost_total: Optional[float]
    sell_total: Optional[float]
    billed_total: Optional[float]  # vendor invoices so far, in shipment currency
    delivered_at: Optional[Utc]
    quote: Optional[QuoteBrief]
    thread_id: Optional[int]
    documents: list[DocumentSlotOut]
    cutoffs: list[CutoffOut]
    files: list[FileOut]
    invoices: list["InvoiceRow"]
    customer_invoices: list["CustomerInvoiceRow"]  # ours to them
    profit: Optional["JobProfit"]
    tracking_url: str
    tracking: Optional[TrackingOut]  # None: no connected line carries it
    can_ask_vendor: bool


class ShipmentIn(In, Cargo):
    customer_id: Optional[int] = None
    partner_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_email: Optional[Email] = None
    container_no: Optional[str] = None
    bl_no: Optional[str] = None
    etd: Optional[date] = None
    eta: Optional[date] = None


class ShipmentPatch(In):
    status: Optional[ShipmentStatus] = None
    exception: Optional[str] = None  # send null to clear
    exception_kind: Optional[ProblemKind] = None
    customer_id: Optional[int] = None
    partner_id: Optional[int] = None
    owner_id: Optional[int] = None
    contact_name: Optional[str] = None
    contact_email: Optional[Email] = None
    shipper: Optional[str] = None
    consignee: Optional[str] = None
    carrier: Optional[str] = None
    vessel: Optional[str] = None
    container_no: Optional[str] = None
    bl_no: Optional[str] = None
    booking_no: Optional[str] = None
    customer_ref: Optional[str] = None
    external_ref: Optional[str] = None
    etd: Optional[date] = None
    eta: Optional[date] = None
    free_days: Optional[int] = Field(None, ge=0, le=365)
    free_time_from: Optional[date] = None
    free_time_stopped_on: Optional[date] = None
    demurrage_per_day: Optional[Money] = None
    mode: Optional[Mode] = None
    service: Optional[str] = None
    incoterm: Optional[str] = None
    origin: Optional[str] = None
    origin_country: Optional[str] = None
    destination: Optional[str] = None
    destination_country: Optional[str] = None
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None
    commodity: Optional[str] = None
    packages: Optional[str] = None
    weight_kg: Optional[Money] = None
    volume_cbm: Optional[Money] = None
    equipment: Optional[str] = None
    hs_code: Optional[str] = None
    cargo_value: Optional[Money] = None
    cargo_currency: Optional[Currency] = None
    special_instructions: Optional[str] = None


class JobSheetChoice(In):
    """What a person set right after looking. Left out: as it was recognised."""

    tab: Optional[str] = Field(None, max_length=100)
    columns: Optional[dict[int, str]] = None  # column number -> field, only the ones that count
    day_first: Optional[bool] = None


class JobSheetColumn(BaseModel):
    index: int
    letter: str
    title: str
    field: Optional[str]
    examples: list[str]


class JobSheetField(BaseModel):
    key: str
    label: str


class JobSheetRow(BaseModel):
    row: int
    action: Literal["new", "changed", "same", "skipped"]
    ref: Optional[str]
    title: str
    says: list[str]  # "Arrival: 12 Jan 2027 → 15 Jan 2027"
    notes: list[str]


class JobSheetOut(BaseModel):
    file_id: int
    filename: str
    tabs: list[str]
    tab: str
    columns: list[JobSheetColumn]
    fields: list[JobSheetField]
    day_first: bool
    dates_sure: bool  # false: 05/02 could be either, and a person should say
    problem: Optional[str]  # has to be put right before anything can be taken over
    new: int
    changed: int
    same: int
    skipped: int
    rows: list[JobSheetRow]  # not the ones that stay the same
    more: int


class JobSheetSkipped(BaseModel):
    row: int
    title: str
    why: str


class JobSheetResult(BaseModel):
    created: int
    updated: int
    same: int
    skipped: list[JobSheetSkipped]
    left: int  # more than fits in one go: ask again with the same choice


# --- Invoices ---------------------------------------------------------------------------


class RateRef(BaseModel):
    """The one cell in a carrier's rate sheet that a figure comes from."""

    sheet_id: int
    filename: str
    tab: str
    row: int
    cell: Optional[str] = None
    how: Optional[str] = None  # "2 x 1,850"


class InvoiceFinding(BaseModel):
    kind: Literal["new_charge", "amount", "currency", "duplicate"]
    label: str
    expected: Optional[float] = None
    billed: Optional[float] = None
    message: str
    rate_ref: Optional[RateRef] = None
    billed_text: Optional[str] = None  # the line on their invoice, word for word


class InvoiceRow(Out):
    id: int
    number: str
    status: InvoiceStatus
    partner: PartnerBrief
    shipment: Optional[ShipmentBrief]
    currency: Currency
    total: float
    expected_total: Optional[float]
    overcharge: Optional[float]  # total - expected_total
    findings: list[InvoiceFinding]
    issued_on: Optional[date]
    due_on: Optional[date]
    source: str
    created_at: Utc


class ExpectedLine(ChargeLine):
    ref: Optional[RateRef] = None


class InvoiceOut(InvoiceRow):
    lines: list[ChargeLine]
    expected_lines: list[ExpectedLine]
    agreed_from: Optional[str]  # "Contract rates, Gulf Q1.xlsx"
    reminder: Optional[str]  # "There is no proof of delivery on S-1005 yet."
    note: Optional[str]
    paid_at: Optional[Utc]
    file: Optional[FileOut]


class InvoiceIn(In):
    number: str = Field(min_length=1, max_length=100)
    partner_id: int
    shipment_id: Optional[int] = None
    currency: Currency
    lines: list[ChargeLine] = Field(min_length=1)
    issued_on: Optional[date] = None
    due_on: Optional[date] = None
    file_id: Optional[int] = None
    note: Optional[str] = None


class EdiResult(Out):
    invoices: list[InvoiceRow]
    left_out: list[str]  # ready to show: what was not added, and why


class InvoicePatch(In):
    number: Optional[str] = Field(None, min_length=1, max_length=100)
    status: Optional[InvoiceStatus] = None
    shipment_id: Optional[int] = None
    lines: Optional[list[ChargeLine]] = None
    due_on: Optional[date] = None
    note: Optional[str] = None


# --- Our invoices to customers -----------------------------------------------------------


class ExtraCharge(BaseModel):
    """Something this job cost on top that is on none of our invoices yet."""

    label: str
    amount: Optional[float]  # in the currency of the invoice. None: no exchange rate
    why: str


class JobProfit(BaseModel):
    currency: Currency
    billed: float
    cost: float
    profit: float
    expected: bool  # no vendor bill yet, so the cost is what was agreed


class CustomerInvoiceRow(BaseModel):
    id: int
    number: Optional[str]  # none while it is a draft
    status: Literal["draft", "open", "paid", "void"]
    overdue: bool
    who: str
    customer: Optional[CustomerBrief]
    shipment: Optional[ShipmentBrief]
    currency: Currency
    total: float
    issued_on: Optional[date]
    due_on: Optional[date]
    sent_at: Optional[Utc]
    viewed_at: Optional[Utc]
    paid_on: Optional[date]
    created_at: Utc


class CustomerInvoiceOut(CustomerInvoiceRow):
    lines: list[ChargeLine]
    subtotal: float
    tax_label: str
    tax_pct: float
    tax_amount: float
    bill_to: Optional[str]
    contact_name: Optional[str]
    contact_email: Optional[str]
    reference: Optional[str]
    note: Optional[str]
    void_reason: Optional[str]
    payment_terms_days: int
    extras: list[ExtraCharge]
    settings_missing: list[str]  # "your bank details": has to be filled in before it can go out
    profit: Optional[JobProfit]
    file: Optional[FileOut]
    public_url: Optional[str]


class CustomerInvoiceIn(In):
    shipment_id: Optional[int] = None
    customer_id: Optional[int] = None


class CustomerInvoicePatch(In):
    customer_id: Optional[int] = None
    currency: Optional[Currency] = None
    lines: Optional[list[ChargeLine]] = Field(None, max_length=200)
    tax_pct: Optional[float] = Field(None, ge=0, le=100)
    due_on: Optional[date] = None
    bill_to: Optional[str] = Field(None, max_length=1500)
    contact_name: Optional[str] = Field(None, max_length=255)
    contact_email: Optional[Email] = None
    reference: Optional[str] = Field(None, max_length=100)
    note: Optional[str] = Field(None, max_length=2000)


class PaidIn(In):
    paid_on: Optional[date] = None  # None: today


class CancelInvoiceIn(In):
    reason: str = Field(min_length=1, max_length=255)


class Receivables(BaseModel):
    """What customers owe, in the company's own currency."""

    currency: Currency
    open: float
    overdue: float
    over_30: float
    count: int
    overdue_count: int
    left_out: int  # no exchange rate


# --- Partners and customers ---------------------------------------------------------------


class Lane(BaseModel):
    origin: str = ""
    destination: str = ""


class Scorecard(BaseModel):
    """Measured from real activity. A percentage is null until there is something to measure."""

    requests: int
    answered: int
    response_rate_pct: Optional[float]
    median_response_hours: Optional[float]
    offers: int
    wins: int
    win_rate_pct: Optional[float]
    price_index: Optional[float]  # average of offer / cheapest offer on the same quote; 1.0 is always cheapest
    shipments: int
    on_time_pct: Optional[float]
    invoices: int
    invoice_accuracy_pct: Optional[float]
    score: Optional[int]  # 0-100; null below 3 answered requests or 3 delivered shipments


class PartnerRow(PartnerBrief):
    email: str
    phone: Optional[str]
    modes: list[Mode]
    lanes: list[Lane]
    preferred: bool
    active: bool
    rating: Optional[int]
    license_expires_on: Optional[date]
    insurance_expires_on: Optional[date]
    compliance: Literal["ok", "expiring", "expired", "unknown"]  # expiring: within 30 days
    scorecard: Scorecard
    open_requests: int


class PartnerOut(PartnerRow):
    address: Optional[str]
    currency: Currency
    payment_terms_days: Optional[int]
    license_number: Optional[str]
    erp_code: Optional[str]
    write_to: Literal["email", "whatsapp"]
    notes: Optional[str]
    portal_url: str
    created_at: Utc


class PartnerIn(In):
    company: str = Field(min_length=1, max_length=255)
    email: Optional[Email] = None  # may only be missing for a vendor who is written to on WhatsApp
    contact_name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    kind: PartnerKind = "other"
    modes: list[Mode] = []
    lanes: list[Lane] = []
    currency: Currency = "USD"
    payment_terms_days: Optional[int] = Field(None, ge=0, le=365)
    rating: Optional[int] = Field(None, ge=1, le=5)
    preferred: bool = False
    active: bool = True
    license_number: Optional[str] = None
    erp_code: Optional[str] = Field(None, max_length=40)  # its number in your ERP, such as SAP
    write_to: Literal["email", "whatsapp"] = "email"
    license_expires_on: Optional[date] = None
    insurance_expires_on: Optional[date] = None
    notes: Optional[str] = None


class PartnerPatch(In):
    company: Optional[str] = Field(None, min_length=1, max_length=255)
    email: Optional[Email] = None
    contact_name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    kind: Optional[PartnerKind] = None
    modes: Optional[list[Mode]] = None
    lanes: Optional[list[Lane]] = None
    currency: Optional[Currency] = None
    payment_terms_days: Optional[int] = Field(None, ge=0, le=365)
    rating: Optional[int] = Field(None, ge=1, le=5)
    preferred: Optional[bool] = None
    active: Optional[bool] = None
    license_number: Optional[str] = None
    erp_code: Optional[str] = Field(None, max_length=40)  # its number in your ERP, such as SAP
    write_to: Optional[Literal["email", "whatsapp"]] = None
    license_expires_on: Optional[date] = None
    insurance_expires_on: Optional[date] = None
    notes: Optional[str] = None


class RateSheetRow(Out):
    id: int
    partner: PartnerBrief
    filename: str
    status: Literal["draft", "active", "retired"]
    source: Literal["user", "email"]
    valid_from: Optional[date]
    valid_until: Optional[date]
    ended: bool
    lane_count: int  # ready to use
    check_count: int  # waiting for a person
    skipped_count: int
    activated_at: Optional[Utc]
    activated_by: Optional[str]
    created_at: Utc


class RateCharge(BaseModel):
    label: str
    amount: Optional[float]  # null only in a row that is still to check
    per: Literal["container", "kg", "cbm", "shipment"]
    size: Optional[str] = None
    cell: str


class RateBreak(BaseModel):
    from_kg: int = Field(alias="from")
    amount: float
    cell: str


class RateLane(BaseModel):
    index: int
    check: Optional[str] = None  # why a person has to look at it. Until then it counts for nothing
    out: bool = False  # left out by a person
    by: Optional[str] = None  # who checked or added it
    tab: str
    row: int
    origin: str
    destination: str
    mode: Optional[Mode]
    equipment: Optional[str]
    unit: str
    currency: Optional[str]
    charges: list[RateCharge]
    breaks: list[RateBreak]
    minimum: Optional[float]
    transit_days: Optional[int]
    free_days: Optional[int]
    valid_from: Optional[date]
    valid_until: Optional[date]
    carrier: Optional[str]
    remarks: Optional[str]


class RateGeneral(BaseModel):
    index: int
    check: Optional[str] = None
    out: bool = False
    by: Optional[str] = None
    tab: str
    row: int
    currency: Optional[str]
    charges: list[RateCharge]


class RateSkipped(BaseModel):
    tab: str
    row: int
    why: str


class RateSheetOut(RateSheetRow):
    rows: list[RateLane]
    general: list[RateGeneral]
    notes: list[str]
    skipped: list[RateSkipped]
    file: Optional[FileOut]


class RateChargeIn(In):
    label: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0, le=1e9, allow_inf_nan=False)
    per: Literal["container", "kg", "cbm", "shipment"]


class RateBreakIn(In):
    from_kg: int = Field(ge=0, le=100_000)
    amount: float = Field(gt=0, le=1e9, allow_inf_nan=False)


class RateRowIn(In):
    """One row put right, added (no index), or left out. tab and row have to match, so nobody edits another row by accident."""

    index: Optional[int] = Field(None, ge=0)
    tab: Optional[str] = None
    row: Optional[int] = None
    out: Optional[bool] = None
    origin: Optional[str] = Field(None, max_length=120)
    destination: Optional[str] = Field(None, max_length=120)
    mode: Optional[Mode] = None
    equipment: Optional[str] = Field(None, max_length=20)
    currency: Optional[Currency] = None
    charges: Annotated[list[RateChargeIn], Field(max_length=30)] = []
    breaks: Annotated[list[RateBreakIn], Field(max_length=12)] = []
    minimum: Optional[float] = Field(None, gt=0, le=1e9)
    general: bool = False  # a charge for every lane


class RateConfirmIn(In):
    indexes: list[int] = Field(min_length=1, max_length=3000)


class RateSheetPatch(In):
    status: Optional[Literal["active", "retired"]] = None
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None


class ImportResult(BaseModel):
    created: int
    updated: int
    errors: list[str]  # "Row 4: no email address"


class CustomerRow(CustomerBrief):
    contact_name: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    quotes: int
    won: int
    win_rate_pct: Optional[float]
    active_shipments: int
    revenue_base: float  # won quotes, in the workspace currency
    last_contact_at: Optional[Utc]


class CustomerOut(CustomerRow):
    domain: Optional[str]
    default_markup_pct: Optional[float]
    payment_terms_days: Optional[int]
    billing_address: Optional[str]
    tax_number: Optional[str]
    notes: Optional[str]
    recent_quotes: list[QuoteRow]
    recent_shipments: list[ShipmentRow]


class CustomerIn(In):
    name: str = Field(min_length=1, max_length=255)
    contact_name: Optional[str] = None
    email: Optional[Email] = None
    domain: Optional[str] = None
    phone: Optional[str] = None
    default_markup_pct: Optional[float] = Field(None, ge=0, le=500)
    payment_terms_days: Optional[int] = Field(None, ge=0, le=365)
    billing_address: Optional[str] = Field(None, max_length=1000)
    tax_number: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None


class CustomerPatch(In):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    contact_name: Optional[str] = None
    email: Optional[Email] = None
    domain: Optional[str] = None
    phone: Optional[str] = None
    default_markup_pct: Optional[float] = Field(None, ge=0, le=500)
    payment_terms_days: Optional[int] = Field(None, ge=0, le=365)
    billing_address: Optional[str] = Field(None, max_length=1000)
    tax_number: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None


# --- Inbox --------------------------------------------------------------------------------


class ThreadWarning(BaseModel):
    kind: Literal["lookalike_domain", "bank_change", "reply_to_mismatch"]
    message: str


class ThreadRow(Out):
    id: int
    subject: str
    state: ThreadState
    category: Category
    priority: Priority
    unread: bool
    needs_reply: bool
    summary: Optional[str]
    preview: Optional[str]
    contact_name: Optional[str]
    contact_email: Optional[str]
    channel: Literal["email", "whatsapp"]
    message_count: int
    has_files: bool
    warnings: list[ThreadWarning]
    last_message_at: Utc
    reply_due_at: Optional[Utc]
    snoozed_until: Optional[Utc]
    assignee: Optional[UserBrief]
    label: Optional[LabelOut]
    customer: Optional[CustomerBrief]
    partner: Optional[PartnerBrief]
    quote: Optional[QuoteBrief]
    shipment: Optional[ShipmentBrief]


class MessageOut(Out):
    id: int
    direction: Literal["in", "out"]
    from_name: Optional[str]
    from_email: str
    to_emails: list[str]
    cc_emails: list[str]
    subject: str
    body_text: str
    body_html: Optional[str]
    sent_at: Utc
    source: str
    files: list[FileOut]


class OutboxOut(Out):
    id: int
    status: OutboxStatus
    author: str  # "user" or an agent key
    kind: OutboxKind
    title: str
    reason: Optional[str]
    to_emails: list[str]
    cc_emails: list[str]
    bcc_emails: list[str]
    subject: str
    body: str
    edited: bool
    files: list[FileOut]
    send_at: Optional[Utc]
    sent_at: Optional[Utc]
    error: Optional[str]
    created_at: Utc
    thread_id: Optional[int]
    quote: Optional[QuoteBrief]
    shipment: Optional[ShipmentBrief]
    partner: Optional[PartnerBrief]
    first_time_recipient: bool  # never mailed or heard from before: worth a second look


class ThreadOut(ThreadRow):
    ai_reason: Optional[str]
    ai_confidence: Optional[float]
    whatsapp_until: Optional[Utc]  # until then WhatsApp takes free text from us, after that only a template
    messages: list[MessageOut]
    outbox: list[OutboxOut]  # drafts and mail on its way, for this thread
    events: list[EventOut]


class ThreadCounts(BaseModel):
    needs_reply: int
    open: int
    waiting: int
    snoozed: int
    unassigned: int
    mine: int
    by_category: dict[str, int]  # open and waiting threads


class ThreadPatch(In):
    state: Optional[ThreadState] = None
    category: Optional[Category] = None
    priority: Optional[Priority] = None
    unread: Optional[bool] = None
    assignee_id: Optional[int] = None  # null unassigns
    label_id: Optional[int] = None
    customer_id: Optional[int] = None
    partner_id: Optional[int] = None
    quote_id: Optional[int] = None
    shipment_id: Optional[int] = None
    snoozed_until: Optional[datetime] = None  # setting it also sets state to snoozed


class BulkThreadsIn(In):
    ids: list[int] = Field(min_length=1, max_length=500)
    patch: ThreadPatch


class ReplyIn(In):
    body: str = Field(min_length=1, max_length=100000)
    to: Optional[list[Email]] = None  # default: whoever wrote last
    cc: list[Email] = []
    bcc: list[Email] = []
    file_ids: list[int] = []


class ComposeIn(In):
    to: list[Email] = Field(min_length=1)
    cc: list[Email] = []
    bcc: list[Email] = []
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=100000)
    file_ids: list[int] = []


class DraftIn(In):
    """What the reply should say, in a few words. Empty: let the AI decide."""

    instruction: str = Field("", max_length=2000)


class DraftOut(BaseModel):
    body: str
    ai: bool  # False: built from a template because no AI key is set


class OutboxPatch(In):
    to: Optional[list[Email]] = Field(None, min_length=1)
    cc: Optional[list[Email]] = None
    subject: Optional[str] = None
    body: Optional[str] = Field(None, min_length=1)


class BulkIdsIn(In):
    ids: list[int] = Field(min_length=1, max_length=200)


class BulkResult(BaseModel):
    done: list[int]
    skipped: dict[int, str]  # id -> why


# --- Agents, desk, reports, settings ---------------------------------------------------------


class AgentOut(BaseModel):
    key: AgentKey
    name: str
    description: str
    mode: AgentMode
    allowed_modes: list[AgentMode]
    options: dict[str, float]
    option_labels: dict[str, str]
    pending: int
    sent_30d: int
    approved_unedited_30d: int
    approved_edited_30d: int
    dismissed_30d: int
    last_activity: Optional[EventOut]


class AgentPatch(In):
    mode: Optional[AgentMode] = None
    options: Optional[dict[str, float]] = None


class DeskItem(BaseModel):
    """One thing to do. `group` is the section, `severity` its colour, `href` a route in the app."""

    key: str
    group: Literal["overdue", "decide", "award", "shipments", "money"]
    severity: Literal["over", "soon", "info"]
    title: str
    detail: str
    party: Optional[str] = None
    due_at: Optional[Utc] = None
    amount: Optional[float] = None
    currency: Optional[Currency] = None
    action: str  # button text: "Reply", "Compare 3 offers"
    href: str


class DeskOut(BaseModel):
    items: list[DeskItem]
    handled: list[EventOut]  # what agents did in the last 24 hours
    pending_approvals: int
    quotes_open: int
    shipments_active: int
    median_quote_hours_30d: Optional[float]


class NameValue(BaseModel):
    name: str
    value: float
    count: int = 0


class WeekPoint(BaseModel):
    week: date
    requests: int
    quoted: int
    won: int
    median_quote_hours: Optional[float]


class ReportOut(BaseModel):
    days: int
    base_currency: Currency
    requests: int
    quoted: int
    won: int
    lost: int
    win_rate_pct: Optional[float]
    median_quote_hours: Optional[float]
    revenue: float
    cost: float
    margin: float
    margin_pct: Optional[float]
    overcharges_found: float
    owed: Receivables  # by customers, today
    demurrage_exposure: float
    weekly: list[WeekPoint]
    lost_reasons: list[NameValue]
    top_customers: list[NameValue]
    top_lanes: list[NameValue]
    mail_by_category: list[NameValue]
    ai_cost_usd: float
    ai_calls: int
    ai_by_operation: list[NameValue]


class CompanySettings(BaseModel):
    company_name: str = ""
    signature_name: str = ""
    signature_title: str = ""
    phone: str = ""
    base_currency: Currency = "USD"
    default_markup_pct: float = Field(15, ge=0, le=500)
    quote_valid_days: int = Field(14, ge=1, le=365)
    reply_target_hours: float = Field(4, gt=0, le=720)
    rate_request_hours: float = Field(24, gt=0, le=720)
    undo_seconds: int = Field(15, ge=0, le=300)
    invoice_tolerance_pct: float = Field(2, ge=0, le=100)
    # On our invoices to customers
    address: str = Field("", max_length=500)
    tax_number: str = Field("", max_length=50)
    tax_label: str = Field("VAT", min_length=1, max_length=20)
    tax_pct: float = Field(0, ge=0, le=100)
    payment_details: str = Field("", max_length=1000)  # bank, account, IBAN, SWIFT
    payment_terms_days: int = Field(30, ge=0, le=365)
    invoice_prefix: str = Field("INV", pattern=r"^[A-Z0-9]{1,10}$")
    # How many units of base currency one unit is worth: {"AED": 0.2723}
    exchange_rates: dict[Currency, Annotated[float, Field(gt=0)]] = {}
    exchange_rates_checked_on: Optional[date] = None


class MailboxOut(BaseModel):
    connected: bool
    email_address: str
    imap_server: str
    imap_port: int
    smtp_server: str
    smtp_port: int
    has_password: bool  # the password itself never leaves the server
    provider: Literal["password", "microsoft"]
    signed_in_as: Optional[str]  # with Microsoft: who signed in. Another address than email_address when it is shared
    microsoft_available: bool  # whether this installation can offer it
    transport: Literal["smtp", "console"]
    last_sync_at: Optional[Utc]
    last_error: Optional[str]


class MailboxIn(In):
    email_address: Email
    password: Optional[str] = None  # None: keep the saved one
    imap_server: str = Field(max_length=255)
    imap_port: int = Field(993, ge=1, le=65535)
    smtp_server: str = Field(max_length=255)
    smtp_port: int = Field(587, ge=1, le=65535)


class MicrosoftStartIn(In):
    # An address several people share. None: the mailbox of whoever signs in.
    shared_address: Optional[Email] = None


class MicrosoftStart(BaseModel):
    url: str  # send the browser here
    approval_url: str  # for the IT team, where only they may allow a new app


class MicrosoftFinishIn(In):
    code: str = Field(min_length=1, max_length=4000)
    state: str = Field(min_length=1, max_length=200)


class MailboxTest(BaseModel):
    ok: bool
    message: str


class ReplacementIn(In):
    partner_ids: list[int] = Field(min_length=1, max_length=12)
    note: Optional[str] = Field(None, max_length=2000)


# --- Connections to other systems ---------------------------------------------------------

HeaderName = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]*$", max_length=60)]
Secret = Annotated[str, Field(max_length=2000, pattern=r"^[\x20-\x7e]*$")]


CargoWiseStep = Literal[
    "picked_up", "departed", "arrived", "customs_cleared", "out_for_delivery", "delivered", "problem"
]


class ConnectionPatch(In):
    """Secrets are never sent back. Leave them out to keep what is saved."""

    name: Optional[str] = Field(None, min_length=1, max_length=120)
    active: Optional[bool] = None
    topics: Optional[list[Topic]] = None
    url: Optional[Secret] = None
    # A system behind a gateway often wants a key of its own in a header. Also for "another line".
    header_name: Optional[HeaderName] = None
    header_value: Optional[Secret] = None
    # WhatsApp Business (Cloud API)
    phone_number_id: Optional[str] = Field(None, pattern=r"^\d{5,20}$")
    token: Optional[Secret] = None
    app_secret: Optional[Secret] = None  # as an inbox: proves that a message comes from them
    to_numbers: Optional[list[Annotated[str, Field(pattern=r"^\+?\d{7,15}$")]]] = Field(None, max_length=10)
    template: Optional[str] = Field(None, pattern=r"^[a-z0-9_]{1,512}$")
    language: Optional[str] = Field(None, pattern=r"^[a-z]{2,3}(_[A-Z]{2})?$")
    # Shipping lines
    provider: Optional[Literal["maersk", "hapag", "cma", "dcsa"]] = None
    carrier: Optional[str] = Field(None, max_length=120)
    scac: Optional[str] = Field(None, pattern=r"^([A-Z]{4})?$")
    partner_id: Optional[int] = None
    client_id: Optional[Secret] = None
    client_secret: Optional[Secret] = None
    # CargoWise and SAP
    username: Optional[Secret] = None
    password: Optional[Secret] = None
    # CargoWise
    enterprise: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,10}$")
    server: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,10}$")
    company: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,10}$")
    target: Optional[Literal["ForwardingShipment", "ForwardingConsol", "CustomsDeclaration"]] = None
    event_codes: Optional[dict[CargoWiseStep, Annotated[str, Field(pattern=r"^([A-Z0-9]{3})?$")]]] = None
    # SAP
    client: Optional[str] = Field(None, pattern=r"^(\d{3})?$")
    company_code: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,4}$")
    gl_account: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,10}$")
    cost_center: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9_-]{0,10}$")
    tax_code: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9]{0,2}$")
    post: Optional[bool] = None  # false: SAP parks the bill, and somebody posts it there


class ConnectionIn(ConnectionPatch):
    kind: ConnectionKind
    name: str = Field(min_length=1, max_length=120)


class RefusedOut(BaseModel):
    what: str
    why: str
    at: Utc


class ConnectionOut(BaseModel):
    id: int
    kind: ConnectionKind
    name: str
    active: bool
    topics: list[Topic]
    host: Optional[str] = None  # never the whole address: for Slack that is the key
    header_name: Optional[str] = None
    phone_number_id: Optional[str] = None
    to_numbers: Optional[list[str]] = None
    template: Optional[str] = None
    language: Optional[str] = None
    # WhatsApp as an inbox: what to fill in at Meta, and what we learned from them
    hook_path: Optional[str] = None
    verify_token: Optional[str] = None
    own_number: Optional[str] = None
    heard_at: Optional[str] = None
    provider: Optional[Literal["maersk", "hapag", "cma", "dcsa"]] = None
    carrier: Optional[str] = None
    scac: Optional[str] = None
    partner_id: Optional[int] = None
    enterprise: Optional[str] = None
    server: Optional[str] = None
    company: Optional[str] = None
    target: Optional[str] = None
    event_codes: Optional[dict[str, str]] = None
    client: Optional[str] = None
    company_code: Optional[str] = None
    gl_account: Optional[str] = None
    cost_center: Optional[str] = None
    tax_code: Optional[str] = None
    post: Optional[bool] = None
    last_ok_at: Optional[Utc]
    last_error: Optional[str]
    next_try_at: Optional[Utc]
    waiting: int  # messages still to go
    failed: int  # given up on, in the last 30 days
    refused: list[RefusedOut]  # the latest of those
    created_at: Utc


class ConnectionMade(ConnectionOut):
    signing_secret: Optional[str]  # shown this once


class SigningSecret(BaseModel):
    signing_secret: str


class TopicOut(BaseModel):
    key: Topic
    label: str
    alert: bool  # needs a person; the rest is for systems


class ApiKeyIn(In):
    name: str = Field(min_length=1, max_length=120)
    can_write: bool = False


class ApiKeyOut(Out):
    id: int
    name: str
    start: str
    can_write: bool
    created_by: Optional[str]
    last_used_at: Optional[Utc]
    created_at: Utc


class ApiKeyMade(ApiKeyOut):
    key: str  # shown this once


# What another system sees and may send. Separate from the app's own shapes, so those can change freely.


class SystemMilestone(Out):
    code: str
    label: str
    planned_on: Optional[date]
    done_at: Optional[Utc]


class SystemShipment(BaseModel):
    ref: str
    external_ref: Optional[str]
    status: ShipmentStatus
    mode: Optional[Mode]
    customer: Optional[str]
    customer_ref: Optional[str]
    vendor: Optional[str]
    shipper: Optional[str]
    consignee: Optional[str]
    origin: Optional[str]
    origin_country: Optional[str]
    destination: Optional[str]
    destination_country: Optional[str]
    incoterm: Optional[str]
    commodity: Optional[str]
    packages: Optional[str]
    weight_kg: Optional[float]
    volume_cbm: Optional[float]
    equipment: Optional[str]
    carrier: Optional[str]
    vessel: Optional[str]
    container_no: Optional[str]
    bl_no: Optional[str]
    booking_no: Optional[str]
    etd: Optional[date]
    eta: Optional[date]
    delivered_at: Optional[Utc]
    problem: Optional[str]
    problem_kind: Optional[ProblemKind]
    currency: Currency
    cost_total: Optional[float]
    sell_total: Optional[float]
    milestones: list[SystemMilestone]
    created_at: Utc
    updated_at: Utc
    url: str


class SystemShipmentPatch(In):
    external_ref: Optional[str] = Field(None, max_length=100)
    customer_ref: Optional[str] = Field(None, max_length=100)
    shipper: Optional[str] = Field(None, max_length=255)
    consignee: Optional[str] = Field(None, max_length=255)
    carrier: Optional[str] = Field(None, max_length=255)
    vessel: Optional[str] = Field(None, max_length=255)
    container_no: Optional[str] = Field(None, max_length=255)
    bl_no: Optional[str] = Field(None, max_length=100)
    booking_no: Optional[str] = Field(None, max_length=100)
    etd: Optional[date] = None
    eta: Optional[date] = None
    packages: Optional[str] = Field(None, max_length=255)
    weight_kg: Optional[Money] = None
    volume_cbm: Optional[Money] = None
    problem: Optional[str] = Field(None, max_length=1000)  # null: solved


class SystemShipmentIn(SystemShipmentPatch):
    """external_ref makes sending it twice harmless."""

    external_ref: str = Field(min_length=1, max_length=100)
    mode: Optional[Mode] = None
    origin: str = Field(min_length=1, max_length=255)
    origin_country: Optional[str] = Field(None, max_length=100)
    destination: str = Field(min_length=1, max_length=255)
    destination_country: Optional[str] = Field(None, max_length=100)
    incoterm: Optional[str] = Field(None, max_length=10)
    commodity: Optional[str] = None
    equipment: Optional[str] = Field(None, max_length=100)
    customer_name: Optional[str] = Field(None, max_length=255)
    customer_email: Optional[Email] = None
    vendor_email: Optional[Email] = None  # one of your vendors here


class SystemMilestoneIn(In):
    code: Literal["booked", "picked_up", "departed", "arrived", "customs_cleared", "out_for_delivery", "delivered"]
    done_at: Optional[datetime] = None  # None: now
    note: Optional[str] = Field(None, max_length=500)


class SystemInvoice(BaseModel):
    id: int
    number: str
    status: InvoiceStatus
    vendor: str
    vendor_email: str
    shipment_ref: Optional[str]
    shipment_external_ref: Optional[str]
    currency: Currency
    total: float
    expected_total: Optional[float]
    lines: list[ChargeLine]
    differences: list[str]
    issued_on: Optional[date]
    due_on: Optional[date]
    paid_at: Optional[Utc]
    updated_at: Utc
    url: str


class SystemCustomerInvoice(BaseModel):
    number: str
    status: Literal["open", "paid", "void"]
    customer: Optional[str]
    customer_tax_number: Optional[str]
    shipment_ref: Optional[str]
    shipment_external_ref: Optional[str]
    reference: Optional[str]
    currency: Currency
    lines: list[ChargeLine]
    subtotal: float
    tax_pct: float
    tax_amount: float
    total: float
    issued_on: Optional[date]
    due_on: Optional[date]
    paid_on: Optional[date]
    updated_at: Utc
    url: str


class SystemPage(BaseModel, Generic[T]):
    items: list[T]
    next: Optional[str]  # pass as after= for the next page; null on the last


class SystemEdiResult(BaseModel):
    invoices: list[SystemInvoice]
    left_out: list[str]


class SearchHit(BaseModel):
    type: Literal["thread", "quote", "shipment", "partner", "customer", "invoice", "customer_invoice"]
    id: int
    title: str
    detail: str
    href: str


class AskIn(In):
    question: str = Field(min_length=2, max_length=2000)


class AskAction(In):
    """Something the assistant suggests. Post it back to /ask/act when a person agrees."""

    kind: Literal["ask_vendors", "remind_vendors", "ask_missing_details", "request_documents", "send_status_update"]
    target_id: int
    partner_ids: list[int] = Field(default_factory=list, max_length=20)
    label: str = Field("", max_length=2000)


class ActionDone(BaseModel):
    text: str
    href: str


class AskOut(BaseModel):
    answer: str
    sources: list[SearchHit]
    actions: list[AskAction] = []


class WorkspaceChoice(BaseModel):
    id: int
    name: str
    role: Role


class PlanStanding(BaseModel):
    key: Literal["managed", "trial", "starter", "team", "fleet"]
    name: str
    ended: bool  # view only until they choose a plan
    trial_days_left: Optional[int]
    payment_failed: bool
    features: list[str]


class MeOut(BaseModel):
    plan: PlanStanding
    user: UserOut
    workspace: WorkspaceChoice
    workspaces: list[WorkspaceChoice]  # every company this login works for
    permissions: list[Permission]
    platform_admin: bool
    support: bool  # a platform admin looking into a client's workspace, view only
    company: CompanySettings
    ai_enabled: bool
    mailbox_connected: bool
    pending_approvals: int
    has_shipments: bool
    has_data: bool


# --- Platform: the client companies ----------------------------------------------------------


class WorkspaceIn(In):
    name: str = Field(min_length=1, max_length=255)
    owner_name: str = Field(min_length=1, max_length=255)
    owner_login: Email
    owner_password: Optional[str] = Field(None, min_length=10, max_length=200)  # not for a login that exists
    ai_budget_usd: Optional[float] = Field(None, ge=0, le=100_000)
    note: Optional[str] = Field(None, max_length=2000)


class MemberAdded(UserOut):
    existing_login: bool  # they signed in elsewhere before, and keep that password


class WorkspacePatch(In):
    plan: Optional[Literal["managed", "trial"]] = None  # paid plans follow Stripe
    trial_ends_at: Optional[datetime] = None
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    active: Optional[bool] = None
    ai_budget_usd: Optional[float] = Field(None, ge=0, le=100_000)
    note: Optional[str] = Field(None, max_length=2000)


class WorkspaceOut(BaseModel):
    id: int
    name: str
    plan: Literal["managed", "trial", "starter", "team", "fleet"]
    trial_ends_at: Optional[Utc]
    subscription_status: Optional[str]
    active: bool
    ai_budget_usd: Optional[float]
    note: Optional[str]
    created_at: Utc
    people: int
    last_seen_at: Optional[Utc]
    mails_30d: int
    quotes_30d: int
    shipments_30d: int
    agent_mails_30d: int
    ai_cost_month_usd: float
    mailbox_error: Optional[str]
    mailbox_synced_at: Optional[Utc]


class WorkspaceCreated(WorkspaceOut):
    owner_existing_login: bool


# --- Plans, sign-up and payment --------------------------------------------------------------

PlanKey = Literal["starter", "team", "fleet"]
Interval = Literal["month", "year"]


class PlanOut(BaseModel):
    key: PlanKey
    name: str
    about: str
    month: int  # whole units of the currency
    year: int
    points: list[str]


class PublicPlans(BaseModel):
    signup_open: bool
    trial_days: int
    currency: Currency
    contact_email: Optional[str]
    contact_phone: Optional[str]
    plans: list[PlanOut]


class BillingOut(PlanStanding):
    interval: Optional[Interval]
    status: Optional[str]
    trial_ends_at: Optional[Utc]
    paid_until: Optional[Utc]
    cancelled: bool
    has_invoices: bool
    people: int
    people_limit: Optional[int]
    card_payment: bool  # false: no payment service connected
    contact_email: Optional[str]
    currency: Currency
    plans: list[PlanOut]


class PlanChoice(In):
    plan: PlanKey
    interval: Interval


class BillingStep(BaseModel):
    url: Optional[str]  # go there to pay; null when the plan changed straight away
    billing: BillingOut


class CancelIn(In):
    cancel: bool


class UrlOut(BaseModel):
    url: str


class SignupIn(In):
    company: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    email: Email
    plan: PlanKey = "team"  # what they looked at, offered again when the trial ends
    interval: Interval = "month"


class MailSent(BaseModel):
    dev_link: Optional[str]  # only on a developer's machine, where no mail is sent


class TokenIn(In):
    token: str = Field(max_length=4000)


class NewPasswordIn(TokenIn):
    password: str = Field(min_length=10, max_length=200)


class SignupLook(BaseModel):
    company: str
    name: str
    email: str


class SignupDone(SessionOut):
    plan: PlanKey
    interval: Interval


class ForgotIn(In):
    email: str = Field(max_length=255)


class Done(BaseModel):
    done: bool = True


# --- Links that work without a login ---------------------------------------------------------


class PublicCompany(BaseModel):
    name: str
    phone: str
    email: str


class PublicRateRequest(BaseModel):
    """What a vendor sees. Never the customer's name, other vendors or any price of ours."""

    company: PublicCompany
    ref: str
    kind: QuoteKind
    status: RateRequestStatus
    partner_company: str
    currency: Currency
    respond_by: Optional[Utc]
    cargo: Cargo
    items: list[SupplyItem]
    note: Optional[str]
    my_offer: Optional["PublicOffer"]
    outcome: Optional[Literal["won", "lost"]]
    hub_url: str


class PublicOffer(In):
    currency: Currency
    lines: list[ChargeLine] = Field(min_length=1, max_length=50)
    carrier: Optional[str] = Field(None, max_length=255)
    routing: Optional[str] = Field(None, max_length=255)
    transit_days: Optional[int] = Field(None, ge=0, le=365)
    free_days: Optional[int] = Field(None, ge=0, le=365)
    valid_until: Optional[date] = None
    notes: Optional[str] = Field(None, max_length=5000)


class PublicDeclineIn(In):
    reason: str = Field("", max_length=255)


class PublicHubRequest(BaseModel):
    ref: str
    status: RateRequestStatus
    outcome: Optional[Literal["won", "lost"]]
    origin: Optional[str]
    destination: Optional[str]
    commodity: Optional[str]
    respond_by: Optional[Utc]
    url: str


class PublicHubJob(BaseModel):
    ref: str
    shipment_id: int
    status: ShipmentStatus
    origin: Optional[str]
    destination: Optional[str]
    commodity: Optional[str]
    eta: Optional[date]
    milestones: list[MilestoneOut]
    agreed_total: Optional[float]
    currency: Currency
    problem: Optional[str]  # only what this vendor reported


class PublicProblemIn(In):
    """A vendor says something went wrong."""

    shipment_id: int
    kind: Literal[
        "driver",
        "vehicle",
        "road",
        "weather",
        "port",
        "missed_pickup",
        "missed_departure",
        "customs",
        "damage",
        "other",
    ]
    note: Optional[str] = Field(None, max_length=500)
    new_date: Optional[date] = None  # when the next step will happen instead


class PublicHubInvoice(BaseModel):
    number: str
    shipment_ref: Optional[str]
    status: InvoiceStatus
    currency: Currency
    total: float
    due_on: Optional[date]
    paid_at: Optional[Utc]
    note: Optional[str]


class PublicHub(BaseModel):
    """A vendor's own page: open requests, jobs, whether their bills are paid, how they score."""

    company: PublicCompany
    partner_company: str
    clears_customs: bool  # only a customs broker may confirm that step
    currency: Currency
    scorecard: Scorecard
    requests: list[PublicHubRequest]
    jobs: list[PublicHubJob]
    invoices: list[PublicHubInvoice]
    license_expires_on: Optional[date]
    insurance_expires_on: Optional[date]


class PublicMilestoneIn(In):
    shipment_id: int
    code: str
    done_at: Optional[datetime] = None  # None: now
    note: Optional[str] = Field(None, max_length=500)


class PublicInvoiceIn(In):
    number: str = Field(min_length=1, max_length=100)
    shipment_id: Optional[int] = None
    currency: Currency
    lines: list[ChargeLine] = Field(min_length=1, max_length=50)
    due_on: Optional[date] = None


class PublicQuote(BaseModel):
    """What the customer sees. Never cost, margin or vendors."""

    company: PublicCompany
    ref: str
    status: Literal["open", "accepted", "declined", "expired"]
    customer_name: Optional[str]
    kind: QuoteKind
    cargo: Cargo
    items: list[SupplyItem]
    currency: Currency
    lines: list[ChargeLine]
    total: float
    transit_days: Optional[int]
    valid_until: Optional[date]
    terms: Optional[str]
    tracking_url: Optional[str]


class PublicInvoice(BaseModel):
    company: PublicCompany
    address: str
    tax_number: str
    tax_label: str
    payment_details: str
    number: str
    status: Literal["open", "paid", "cancelled"]
    overdue: bool
    bill_to: Optional[str]
    reference: Optional[str]
    job: Optional[str]
    currency: Currency
    lines: list[ChargeLine]
    subtotal: float
    tax_pct: float
    tax_amount: float
    total: float
    issued_on: Optional[date]
    due_on: Optional[date]
    pdf_url: Optional[str]
    tracking_url: Optional[str]


class PublicDecisionIn(In):
    decision: Literal["accept", "decline"]
    note: str = Field("", max_length=1000)


class PublicTracking(BaseModel):
    company: PublicCompany
    ref: str
    status: ShipmentStatus
    mode: Optional[Mode]
    origin: Optional[str]
    destination: Optional[str]
    commodity: Optional[str]
    container_no: Optional[str]
    bl_no: Optional[str]
    vessel: Optional[str]
    etd: Optional[date]
    eta: Optional[date]
    delivered_at: Optional[Utc]
    on_hold: bool  # an exception is open; its internal wording is not shown
    milestones: list[MilestoneOut]
    documents_needed: list[DocType]
    updated_at: Utc


ShipmentOut.model_rebuild()
OfferOut.model_rebuild()
PublicRateRequest.model_rebuild()
