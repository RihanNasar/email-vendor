import type { S } from "@/api/client";

type Tone = "neutral" | "flag" | "over" | "clear" | "transit" | "action";

export const CATEGORY: Record<S["ThreadRow"]["category"], string> = {
  quote_request: "Quote request",
  customs: "Customs",
  status_check: "Status check",
  rate_reply: "Vendor rate",
  document: "Documents",
  invoice: "Invoice",
  question: "Question",
  other: "Other",
  spam: "Spam",
};

export const PARTNER_KIND: Record<S["PartnerBrief"]["kind"], string> = {
  carrier: "Carrier",
  forwarder: "Forwarder",
  trucker: "Trucker",
  customs_broker: "Customs broker",
  warehouse: "Warehouse",
  supplier: "Supplier",
  dealer: "Dealer",
  other: "Other",
};

export const MODE: Record<NonNullable<S["QuoteRow"]["mode"]>, string> = { sea: "Sea", air: "Air", road: "Road", rail: "Rail" };

export const QUOTE_KIND: Record<S["QuoteBrief"]["kind"], string> = { freight: "Freight", customs: "Customs", supply: "Goods" };

export const QUOTE_STAGE: Record<S["QuoteBrief"]["stage"], { label: string; tone: Tone }> = {
  new: { label: "New", tone: "neutral" },
  sourcing: { label: "Getting rates", tone: "transit" },
  quoted: { label: "With customer", tone: "action" },
  won: { label: "Won", tone: "clear" },
  lost: { label: "Lost", tone: "neutral" },
};

export const RATE_REQUEST: Record<S["RateRequestOut"]["status"], { label: string; tone: Tone }> = {
  queued: { label: "Sending", tone: "neutral" },
  sent: { label: "Sent", tone: "neutral" },
  viewed: { label: "Opened", tone: "transit" },
  answered: { label: "Answered", tone: "clear" },
  declined: { label: "Declined", tone: "neutral" },
  closed: { label: "Closed", tone: "neutral" },
};

export const SHIPMENT_STATUS: Record<S["ShipmentBrief"]["status"], { label: string; tone: Tone }> = {
  planned: { label: "Planned", tone: "neutral" },
  booked: { label: "Booked", tone: "neutral" },
  in_transit: { label: "In transit", tone: "transit" },
  arrived: { label: "Arrived", tone: "action" },
  customs: { label: "In customs", tone: "action" },
  delivered: { label: "Delivered", tone: "clear" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};

export const INVOICE_STATUS: Record<S["InvoiceRow"]["status"], { label: string; tone: Tone }> = {
  received: { label: "To check", tone: "neutral" },
  approved: { label: "Approved", tone: "action" },
  disputed: { label: "Disputed", tone: "over" },
  paid: { label: "Paid", tone: "clear" },
};

export const DOC_TYPE: Record<NonNullable<S["FileOut"]["doc_type"]>, string> = {
  commercial_invoice: "Commercial invoice",
  packing_list: "Packing list",
  bill_of_lading: "Bill of lading",
  air_waybill: "Air waybill",
  certificate_of_origin: "Certificate of origin",
  customs_declaration: "Customs declaration",
  proof_of_delivery: "Proof of delivery",
  vendor_invoice: "Vendor invoice",
  other: "Other",
};

export const DOC_STATUS: Record<S["DocumentSlotOut"]["status"], { label: string; tone: Tone }> = {
  missing: { label: "Missing", tone: "flag" },
  received: { label: "Received", tone: "transit" },
  verified: { label: "Verified", tone: "clear" },
  rejected: { label: "Rejected", tone: "over" },
};

export const OUTBOX_KIND: Record<S["OutboxOut"]["kind"], string> = {
  reply: "Reply",
  missing_info: "Missing details",
  rate_request: "Rate request",
  rate_reminder: "Rate reminder",
  quote: "Quote",
  quote_followup: "Quote follow-up",
  status_update: "Status update",
  document_request: "Document request",
  cutoff_reminder: "Cut-off reminder",
  vendor_request: "Question to the vendor",
  replacement_request: "Request to take over",
  invoice_dispute: "Invoice query",
  outcome_notice: "Outcome note",
  customer_invoice: "Invoice",
  payment_reminder: "Payment reminder",
};

export const PROBLEM_KIND: Record<NonNullable<S["ShipmentRow"]["exception_kind"]>, string> = {
  driver: "No driver",
  vehicle: "Vehicle trouble",
  road: "Road closed or blocked",
  weather: "Bad weather",
  port: "Trouble at the port",
  missed_pickup: "Pickup missed",
  missed_departure: "Missed the departure",
  customs: "Held at customs",
  late_addition: "Customer wants to add cargo",
  damage: "Damage",
  documents: "Papers are not in order",
  other: "Something else",
};

/** Cargo fields in the order people read them. */
export const CARGO_FIELD: Record<string, string> = {
  origin: "From",
  origin_country: "Origin country",
  destination: "To",
  destination_country: "Destination country",
  mode: "Mode",
  service: "Service",
  equipment: "Equipment",
  commodity: "Goods",
  packages: "Packages",
  weight_kg: "Weight (kg)",
  volume_cbm: "Volume (cbm)",
  dimensions: "Dimensions",
  ready_on: "Ready on",
  incoterm: "Incoterm",
  hs_code: "HS code",
  cargo_value: "Cargo value",
  cargo_currency: "Value currency",
  hazardous: "Dangerous goods",
  temperature: "Temperature",
  pickup_address: "Pickup address",
  delivery_address: "Delivery address",
  special_instructions: "Instructions",
  items: "Items",
};

export const CURRENCIES = ["USD", "EUR", "GBP", "AED", "SAR", "QAR", "KWD", "OMR", "BHD", "INR", "PKR", "CNY", "TRY", "EGP", "SGD", "HKD", "JPY", "CAD", "AUD", "ZAR"];
