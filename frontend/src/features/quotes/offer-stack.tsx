import { Pencil } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtMoney, fmtPct } from "@/lib/format";
import { IconButton } from "@/ui";
import { LaneMark } from "./lane-mark";
import { chargeRows } from "./money";
import { BaseTotal, OfferActions, type OffersProps, OfferTags, sourceText, validText } from "./offer-parts";

/** The comparison on a phone: cheapest first, one under the other, each saying what it leaves out. */
export function OfferStack({ quote, editable, chosen, onChoose, onOpen }: OffersProps) {
  const { base_currency: base, lane } = quote;
  const rows = chargeRows(quote.offers);
  const offers = [...quote.offers].sort((a, b) => (a.total_base ?? Infinity) - (b.total_base ?? Infinity));
  return (
    <ul className="divide-y divide-line">
      {offers.map((o) => {
        const facts = [
          o.transit_days != null && [quote.kind === "supply" ? "Lead time" : "Transit", `${o.transit_days} days`],
          o.free_days != null && ["Free days", o.free_days],
          validText(o) && ["Valid until", validText(o)],
          (o.carrier || o.routing) && ["Carrier and route", [o.carrier, o.routing].filter(Boolean).join(", ")],
          o.partner_on_time_pct != null && ["On time before", fmtPct(o.partner_on_time_pct)],
        ].filter(Boolean) as [string, string][];
        return (
          <li key={o.id} className={cn("px-4 py-4", chosen === o.id && "bg-action-soft/60")}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-md font-medium">{o.partner.company}</p>
                <p className={cn("text-sm", o.needs_review ? "text-flag-text" : "text-muted")}>{sourceText(o)}</p>
              </div>
              <div className="shrink-0 text-right">
                <p className="num font-head text-2xl font-semibold leading-tight">{fmtMoney(o.total_base ?? o.total, o.total_base == null ? o.currency : base)}</p>
                <BaseTotal offer={o} base={base} />
              </div>
            </div>
            <div className="mt-2 flex flex-wrap gap-1 empty:hidden"><OfferTags offer={o} /></div>
            <dl className="mt-3 space-y-1 text-sm">
              {rows.map((r) => {
                const value = r.amounts.get(o.id);
                return <div key={r.key} className="flex justify-between gap-4"><dt className="min-w-0 break-words">{r.label}</dt><dd className={cn("num shrink-0", value == null && "italic text-muted", value != null && o.needs_review && "rounded-sm border border-dashed border-edge px-1")}>{value == null ? "Not included" : fmtMoney(value, o.currency)}</dd></div>;
              })}
            </dl>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 border-t border-line pt-3 text-sm">
              {facts.map(([label, value]) => <div key={label}><dt className="text-xs text-muted">{label}</dt><dd>{value}</dd></div>)}
              {lane.sample >= 2 && <div><dt className="text-xs text-muted">Against past offers</dt><dd><LaneMark total={o.total_base} lane={lane} base={base} /></dd></div>}
            </dl>
            {o.notes && <p className="mt-2 whitespace-pre-wrap text-sm text-muted">{o.notes}</p>}
            <div className="mt-3 flex items-center gap-2 [&>button:first-child]:h-11 [&>button:first-child]:flex-1">
              <OfferActions offer={o} chosen={chosen} editable={editable} onChoose={onChoose} onOpen={onOpen} size="md" />
              {editable && !o.needs_review && <IconButton label={`Edit the offer from ${o.partner.company}`} size="lg" variant="secondary" onClick={() => onOpen(o)}><Pencil /></IconButton>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
