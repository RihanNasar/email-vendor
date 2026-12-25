/** What vendors usually charge for, so the form is mostly filled in before anyone types. */
import type { S } from "@/api/client";
import { fmtNumber } from "@/lib/format";

const FREIGHT: Record<S["QuoteOut"]["mode"] & string, string[]> = {
  sea: ["Ocean freight", "Origin terminal handling", "Destination terminal handling", "Documentation", "Delivery order", "Trucking"],
  air: ["Air freight", "Fuel surcharge", "Security surcharge", "Terminal handling", "Air waybill fee", "Delivery"],
  road: ["Trucking", "Fuel surcharge", "Border fees", "Waiting time", "Loading and unloading"],
  rail: ["Rail freight", "Terminal handling", "Documentation", "First mile trucking", "Last mile trucking"],
};
const CUSTOMS = ["Customs clearance", "Documentation", "Inspection fee", "Port charges", "Delivery"];
const SUPPLY = ["Packing", "Delivery", "Export documents"];

type Request = Pick<S["PublicRateRequest"], "kind" | "items"> & { mode?: S["QuoteOut"]["mode"] };

export function chargeSuggestions({ kind, mode }: Request): string[] {
  if (kind === "customs") return CUSTOMS;
  if (kind === "supply") return SUPPLY;
  return mode ? FREIGHT[mode] : ["Freight", "Terminal handling", "Documentation", "Trucking"];
}

/** Lines to start from: the main charge, or one line per item for goods. */
export function startingLines(request: Request): S["ChargeLine"][] {
  if (request.kind === "supply" && request.items.length)
    return request.items.slice(0, 40).map((i) => ({ label: `${i.description.slice(0, 160)}, ${fmtNumber(i.quantity, 2)} ${i.unit}`, amount: 0 }));
  return [{ label: chargeSuggestions(request)[0], amount: 0 }];
}
