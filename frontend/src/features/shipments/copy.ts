import type { S } from "@/api/client";
import { showAddress } from "@/lib/address";
import { MODE, SHIPMENT_STATUS } from "@/lib/labels";

/** The whole job as two columns, so it pastes into a spreadsheet or beside another system without retyping. Empty fields are left out. */
export function asTable(s: S["ShipmentOut"]): string {
  const rows: [string, unknown][] = [
    ["Reference", s.ref], ["Status", SHIPMENT_STATUS[s.status].label], ["Mode", s.mode && MODE[s.mode]], ["Customer", s.customer?.name], ["Customer reference", s.customer_ref],
    ["Contact", s.contact_name], ["Contact address", s.contact_email && showAddress(s.contact_email)], ["Shipper", s.shipper], ["Consignee", s.consignee], ["Vendor", s.partner?.company],
    ["Origin", s.origin], ["Origin country", s.origin_country], ["Destination", s.destination], ["Destination country", s.destination_country], ["Pickup address", s.pickup_address], ["Delivery address", s.delivery_address],
    ["Carrier", s.carrier], ["Vessel", s.vessel], ["Booking number", s.booking_no], ["B/L number", s.bl_no], ["Container", s.container_no], ["Equipment", s.equipment], ["ETD", s.etd], ["ETA", s.eta],
    ...s.cutoffs.map((c): [string, unknown] => [`${c.label} cut-off`, c.due_on && [c.due_on, c.due_time].filter(Boolean).join(" ")]),
    ["Goods", s.commodity], ["HS code", s.hs_code], ["Packages", s.packages], ["Weight, kg", s.weight_kg], ["Volume, cbm", s.volume_cbm], ["Incoterm", s.incoterm], ["Service", s.service],
    ["Cargo value", s.cargo_value], ["Cargo currency", s.cargo_currency], ["Free days", s.free_days], ["Instructions", s.special_instructions],
  ];
  return rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => `${k}\t${String(v).replace(/\s+/g, " ").trim()}`).join("\n");
}
