import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import type { S } from "@/api/client";
import { useCustomers, usePartners, useTeam } from "@/api/hooks";
import { readAddress, showAddress, typeAddress } from "@/lib/address";
import { fmtDate, fmtNumber } from "@/lib/format";
import { MODE } from "@/lib/labels";
import { ContainerNo } from "@/ui";
import { ContainerHint } from "./container-field";
import type { ShipmentActions } from "./data";
import { InlineField } from "./inline-field";

type Shipment = S["ShipmentOut"];
type Patch = S["ShipmentPatch"];
type TextKey = "shipper" | "consignee" | "carrier" | "vessel" | "bl_no" | "booking_no" | "customer_ref" | "external_ref" | "contact_name" | "contact_email"
  | "commodity" | "packages" | "equipment" | "hs_code" | "incoterm" | "origin" | "destination" | "origin_country" | "destination_country" | "pickup_address" | "delivery_address" | "special_instructions";

export function Details({ shipment: s, actions, canEdit }: { shipment: Shipment; actions: ShipmentActions; canEdit: boolean }) {
  const customers = useCustomers({ limit: 500 }).data?.items;
  const vendors = usePartners({ limit: 500 }).data?.items;
  const team = useTeam().data;
  const save = (patch: Patch) => actions.patch.mutateAsync(patch);
  const text = (key: TextKey, label: string, extra: { mono?: boolean; type?: "long" | "email"; show?: ReactNode } = {}) =>
    <InlineField label={label} value={s[key] ?? ""} canEdit={canEdit} onSave={(v) => save({ [key]: v || null })} {...extra} />;
  const amount = (key: "weight_kg" | "volume_cbm", label: string, unit: string) =>
    <InlineField label={label} type="number" value={s[key]?.toString() ?? ""} show={`${fmtNumber(s[key], 3)} ${unit}`} canEdit={canEdit}
      hint={(typed) => (Number.isFinite(Number(typed.replace(/,/g, ""))) ? unit : "Numbers only")}
      onSave={(v) => { const n = Number(v.replace(/,/g, "")); return Number.isFinite(n) ? save({ [key]: v ? n : null }) : Promise.reject(new Error("not a number")); }} />;
  const day = (key: "etd" | "eta", label: string) =>
    <InlineField label={label} type="date" value={s[key] ?? ""} show={fmtDate(s[key])} canEdit={canEdit} onSave={(v) => save({ [key]: v || null })} />;
  const pick = (key: "customer_id" | "partner_id" | "owner_id", label: string, current: { id: number; name: string } | null, options: { id: number; name: string }[] | undefined, none: string, href?: string) => {
    const known = options ?? [];
    const all = current && !known.some((o) => o.id === current.id) ? [current, ...known] : known;
    return (
      <div className="relative">
        <InlineField label={label} value={current ? String(current.id) : ""} show={<span className={href ? "pr-6" : ""}>{current?.name}</span>} canEdit={canEdit}
          options={[{ value: "", label: none }, ...all.map((o) => ({ value: String(o.id), label: o.name }))]} onSave={(v) => save({ [key]: v ? Number(v) : null })} />
        {href && current && <Link to={`${href}/${current.id}`} aria-label={`Open ${current.name}`} className="absolute right-6 top-0.5 grid size-7 place-items-center rounded text-action hover:bg-action-soft max-md:top-2"><ArrowUpRight className="size-4" /></Link>}
      </div>
    );
  };
  const air = s.mode === "air";

  return (
    <>
        <Group title="Transport">
          {!air && s.mode !== "road" && (
            <InlineField label="Container" value={s.container_no ?? ""} mono canEdit={canEdit} hint={(typed) => <ContainerHint value={typed} />} onSave={(v) => save({ container_no: v || null })}
              show={<span className="flex flex-wrap gap-x-3 gap-y-1">{s.container_no?.split(/,\s*/).map((n) => <ContainerNo key={n} value={n} />)}</span>} />
          )}
          {text("bl_no", air ? "Air waybill" : "B/L", { mono: true })}
          {text("booking_no", "Booking", { mono: true })}
          {text("carrier", "Carrier")}
          {text("vessel", air ? "Flight" : s.mode === "road" ? "Truck" : "Vessel")}
          {day("etd", "Departure")}
          {day("eta", "Arrival")}
          {text("equipment", "Equipment")}
          <InlineField label="Mode" value={s.mode ?? ""} show={s.mode ? MODE[s.mode] : undefined} canEdit={canEdit} options={[{ value: "", label: "Not known" }, ...Object.entries(MODE).map(([value, label]) => ({ value, label }))]}
            onSave={(v) => save({ mode: (v || null) as Patch["mode"] })} />
        </Group>
        <Group title="People">
          {pick("customer_id", "Customer", s.customer, customers, "No customer", "/customers")}
          {text("contact_name", "Contact")}
          <InlineField label="Email or WhatsApp" value={typeAddress(s.contact_email ?? "")} show={s.contact_email ? showAddress(s.contact_email) : undefined} canEdit={canEdit} onSave={(v) => save({ contact_email: readAddress(v) || null })} />
          {text("customer_ref", "Their reference", { mono: true })}
          {text("external_ref", "In your TMS", { mono: true })}
          {pick("partner_id", "Vendor", s.partner && { id: s.partner.id, name: s.partner.company }, vendors?.map((v) => ({ id: v.id, name: v.company })), "No vendor", "/vendors")}
          {pick("owner_id", "Handled by", s.owner, team?.filter((u) => u.active), "Nobody yet")}
        </Group>
        <Group title="Cargo">
          {text("commodity", "Goods")}
          {text("packages", "Packages")}
          {amount("weight_kg", "Weight", "kg")}
          {amount("volume_cbm", "Volume", "cbm")}
          {text("hs_code", "HS code", { mono: true })}
          {text("incoterm", "Incoterm")}
        </Group>
        <Group title="Places">
          {text("origin", "From")}
          {text("origin_country", "Origin country")}
          {text("destination", "To")}
          {text("destination_country", "Dest. country")}
          {text("shipper", "Shipper")}
          {text("consignee", "Consignee")}
          {text("pickup_address", "Pickup", { type: "long" })}
          {text("delivery_address", "Delivery", { type: "long" })}
          {text("special_instructions", "Instructions", { type: "long" })}
        </Group>
    </>
  );
}

const Group = ({ title, children }: { title: string; children: ReactNode }) => (
  <section>
    <h2>{title}</h2>
    <div>{children}</div>
  </section>
);
