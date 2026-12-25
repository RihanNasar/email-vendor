/** What is being shipped, cleared or bought, as an outsider reads it. */
import type { ReactNode } from "react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { ModeIcon } from "@/ui";
import { type CargoName, cargoRows } from "@/features/quotes/fields";
import { ArrowRight } from "lucide-react";

const PLACES: CargoName[] = ["origin", "origin_country", "destination", "destination_country", "mode"];

function Place({ city, country, before }: { city?: string | null; country?: string | null; before?: string }) {
  const name = city || country;
  return (
    <span className="min-w-0">
      <span className="block font-head text-2xl font-semibold leading-tight">{before}{name}</span>
      {city && country && !city.toLowerCase().includes(country.toLowerCase()) && <span className="block text-sm text-muted">{country}</span>}
    </span>
  );
}

export function PortalRoute({ cargo, kind, className }: { cargo: S["Cargo"]; kind: S["PublicQuote"]["kind"]; className?: string }) {
  const from = cargo.origin || cargo.origin_country, to = cargo.destination || cargo.destination_country;
  if (!from && !to) return null;
  const word = kind === "supply" ? "Deliver to " : kind === "customs" ? "Clear at " : "To ";
  return (
    <div className={cn("flex items-start gap-x-3", className)}>
      {cargo.mode && <span className="grid h-[30px] place-items-center"><ModeIcon mode={cargo.mode} className="size-6" /></span>}
      {from && <Place city={cargo.origin} country={cargo.origin_country} before={to ? undefined : "From "} />}
      {from && to && <span className="grid h-[30px] place-items-center"><ArrowRight className="size-5 text-muted" aria-label="to" /></span>}
      {to && <Place city={cargo.destination} country={cargo.destination_country} before={from ? undefined : word} />}
    </div>
  );
}

export function CargoList({ cargo, columns = "sm:grid-cols-2", skip = [] }: { cargo: S["Cargo"]; columns?: string; skip?: CargoName[] }) {
  const rows = cargoRows(cargo, [...PLACES, ...skip]);
  if (!rows.length) return null;
  return (
    <dl className={cn("grid grid-cols-2 gap-x-5 gap-y-3", columns)}>
      {rows.map((r) => (
        <div key={r.name} className={cn("min-w-0", r.text.length > 48 && "col-span-full")}>
          <dt className="text-sm text-muted">{r.label}</dt>
          <dd className="whitespace-pre-wrap break-words font-medium">{r.name === "hazardous" ? "Yes, dangerous goods" : r.text}</dd>
        </div>
      ))}
    </dl>
  );
}

export function ItemList({ items, heading }: { items: S["SupplyItem"][]; heading?: ReactNode }) {
  if (!items.length) return null;
  return (
    <div>
      {heading}
      <ul className="divide-y divide-line border-y border-line">
        {items.map((item, i) => (
          <li key={i} className="flex items-baseline justify-between gap-4 py-2">
            <span className="min-w-0 break-words"><span className="font-medium">{item.description}</span>{item.sku && <span className="ml-2 font-ref text-xs text-muted">{item.sku}</span>}</span>
            <span className="num shrink-0">{item.quantity.toLocaleString("en-US")} {item.unit}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
