/** Which cargo fields a request shows, how each is edited, and how it reads. */
import type { S } from "@/api/client";
import { fmtDate, fmtMoney, fmtNumber } from "@/lib/format";
import { CARGO_FIELD, CURRENCIES, MODE } from "@/lib/labels";

export type CargoName = Exclude<keyof S["Cargo"], "cargo_currency">;
export type FieldType = "text" | "number" | "date" | "mode" | "yesno" | "money" | "long";

const TYPES: Partial<Record<CargoName, FieldType>> = {
  mode: "mode", weight_kg: "number", volume_cbm: "number", ready_on: "date", hazardous: "yesno", cargo_value: "money",
  pickup_address: "long", delivery_address: "long", special_instructions: "long",
};
export const fieldType = (name: CargoName): FieldType => TYPES[name] ?? "text";

const ALL: CargoName[] = [
  "origin", "origin_country", "destination", "destination_country", "mode", "service", "commodity", "equipment", "packages", "weight_kg",
  "volume_cbm", "dimensions", "ready_on", "incoterm", "hs_code", "cargo_value", "hazardous", "temperature", "pickup_address", "delivery_address",
  "special_instructions",
];
/** Always on screen, filled or not. The rest appear once they have a value, or are missing. */
const USUAL: Record<S["QuoteOut"]["kind"], CargoName[]> = {
  freight: ["origin", "destination", "mode", "commodity", "equipment", "packages", "weight_kg", "volume_cbm", "ready_on", "incoterm"],
  customs: ["origin", "destination", "commodity", "hs_code", "cargo_value", "packages", "weight_kg", "incoterm"],
  supply: ["destination", "delivery_address", "incoterm"],
};

export const fieldLabel = (name: CargoName) => CARGO_FIELD[name] ?? name;
const filled = (cargo: S["Cargo"], name: CargoName) => (name === "hazardous" ? cargo.hazardous : cargo[name] != null && cargo[name] !== "");

export function visibleFields(quote: S["QuoteOut"], added: CargoName[]) {
  const missing = new Set<string>(quote.missing.map((m) => (m === "cargo_currency" ? "cargo_value" : m)));
  const shown = ALL.filter((n) => USUAL[quote.kind].includes(n) || filled(quote, n) || missing.has(n) || added.includes(n) || quote.field_meta[n]?.verified === false);
  return { shown, hidden: ALL.filter((n) => !shown.includes(n)), missing };
}

export function fieldText(cargo: S["Cargo"], name: CargoName): string {
  switch (name) {
    case "mode": return cargo.mode ? MODE[cargo.mode] : "";
    case "weight_kg": return fmtNumber(cargo.weight_kg, 2);
    case "volume_cbm": return fmtNumber(cargo.volume_cbm, 3);
    case "ready_on": return fmtDate(cargo.ready_on);
    case "hazardous": return cargo.hazardous ? "Yes" : "No";
    case "cargo_value": return cargo.cargo_value == null ? "" : cargo.cargo_currency ? fmtMoney(cargo.cargo_value, cargo.cargo_currency) : fmtNumber(cargo.cargo_value, 2);
    default: return (cargo[name] as string | null | undefined) ?? "";
  }
}

/** What the edit box starts with. */
export const rawValue = (cargo: S["Cargo"], name: CargoName) => (name === "hazardous" ? (cargo.hazardous ? "yes" : "no") : String(cargo[name] ?? ""));

export function patchFor(name: CargoName, text: string): S["QuotePatch"] | null {
  const value = text.trim();
  const type = fieldType(name);
  if (type === "yesno") return { hazardous: value === "yes" };
  if (!value) return { [name]: null };
  if (type === "number" || type === "money") {
    const n = Number(value.replace(/,/g, ""));
    return Number.isFinite(n) && n >= 0 ? { [name]: n } : null;
  }
  return { [name]: value };
}

/** Filled fields as rows of label and value, for the pages vendors and customers see. */
export function cargoRows(cargo: S["Cargo"], skip: CargoName[] = []): { name: CargoName; label: string; text: string }[] {
  const label: Partial<Record<CargoName, string>> = { weight_kg: "Weight", volume_cbm: "Volume" };
  const unit: Partial<Record<CargoName, string>> = { weight_kg: " kg", volume_cbm: " cbm" };
  return ALL.filter((n) => !skip.includes(n) && filled(cargo, n)).map((n) => ({ name: n, label: label[n] ?? fieldLabel(n), text: fieldText(cargo, n) + (unit[n] ?? "") }));
}

export const place = (city?: string | null, country?: string | null) =>
  city && country && !city.toLowerCase().includes(country.toLowerCase()) ? `${city}, ${country}` : city || country || null;

export const currencyOptions = (...extra: (string | null | undefined)[]) => [...new Set([...extra.filter((c): c is string => !!c), ...CURRENCIES])];
