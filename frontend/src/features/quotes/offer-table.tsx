import type { ReactNode } from "react";
import { Pencil } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { fmtMoney, fmtNumber, fmtPct } from "@/lib/format";
import { IconButton } from "@/ui";
import type { Offer } from "./hooks";
import { LaneMark } from "./lane-mark";
import { chargeRows } from "./money";
import { BaseTotal, OfferActions, type OffersProps, OfferTags, sourceText, validText } from "./offer-parts";

const amount = (n: number) => n.toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 });
const NONE = <span className="text-muted">Not given</span>;

/** Vendors across, charges down. A charge someone left out says so: it is a question to ask, not a saving. */
export function OfferTable({ quote, editable, chosen, onChoose, onOpen }: OffersProps) {
  const { offers, base_currency: base, lane } = quote;
  const rows = chargeRows(offers);
  const mixed = offers.some((o) => o.currency !== base);
  const cell = (o: Offer, className?: string) => cn("border-l border-line px-3 py-1.5 text-right align-top", chosen === o.id && "bg-action-soft/60", className);
  const head = "sticky left-0 z-10 bg-panel px-4 py-1.5 text-left align-top text-sm font-normal text-muted";
  const row = (label: string, render: (o: Offer) => ReactNode, className?: string) => (
    <tr className={cn("border-b border-line", className)}><th scope="row" className={head}>{label}</th>{offers.map((o) => <td key={o.id} className={cell(o)}>{render(o)}</td>)}</tr>
  );
  const supply = quote.kind === "supply";
  const some = (pick: (o: Offer) => unknown) => offers.some((o) => pick(o) != null && pick(o) !== "");

  return (
    <div className="scroll-thin overflow-x-auto" tabIndex={offers.length > 5 ? 0 : undefined} role="region" aria-label="Offers side by side">
      <table className="w-full border-collapse text-base" style={{ minWidth: 148 + offers.length * 148 }}>
        <colgroup><col className="w-[148px]" />{offers.map((o) => <col key={o.id} />)}</colgroup>
        <thead>
          <tr className="border-b border-line">
            <td className={head} />
            {offers.map((o) => (
              <th key={o.id} scope="col" className={cell(o, "py-2.5 text-left font-normal")}>
                <span className="flex items-start justify-between gap-1">
                  <Link to={`/vendors/${o.partner.id}`} className="min-w-0 font-medium leading-snug hover:text-action hover:underline">{o.partner.company}</Link>
                  {editable && <IconButton label={`Edit the offer from ${o.partner.company}`} size="sm" className="-mr-1.5 -mt-1 text-muted [&_svg]:size-3.5" onClick={() => onOpen(o)}><Pencil /></IconButton>}
                </span>
                <span className={cn("block text-xs", o.needs_review ? "text-flag-text" : "text-muted")}>{sourceText(o)}</span>
                <span className="mt-1.5 flex flex-wrap gap-1 empty:hidden"><OfferTags offer={o} /></span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <th scope="row" className={head}><span className="break-words text-ink">{r.label}</span></th>
              {offers.map((o) => {
                const value = r.amounts.get(o.id);
                return (
                  <td key={o.id} className={cell(o)}>
                    {value == null ? <span className="text-sm italic text-muted">Not included</span>
                      : <span className={cn("num inline-block", o.needs_review && "rounded-sm border border-dashed border-edge px-1.5")}>{mixed && o.currency !== base && <span className="text-sm text-muted">{o.currency} </span>}{amount(value)}</span>}
                  </td>
                );
              })}
            </tr>
          ))}
          <tr className="border-b border-t border-line border-t-edge">
            <th scope="row" className={cn(head, "py-2.5 font-medium text-ink")}>Total</th>
            {offers.map((o) => (
              <td key={o.id} className={cell(o, "py-2.5")}>
                <span className={cn("num inline-block font-head text-xl font-semibold leading-tight", o.needs_review && "rounded-sm border border-dashed border-edge px-1.5")}>{fmtMoney(o.total_base ?? o.total, o.total_base == null ? o.currency : base)}</span>
                <span className="block empty:hidden"><BaseTotal offer={o} base={base} /></span>
              </td>
            ))}
          </tr>
          {lane.sample >= 2 && row("Against past offers", (o) => <LaneMark total={o.total_base} lane={lane} base={base} className="ml-auto max-w-40" />)}
          {some((o) => o.transit_days) && row(supply ? "Lead time" : "Transit", (o) => (o.transit_days == null ? NONE : <span className="num">{fmtNumber(o.transit_days)} days</span>))}
          {some((o) => o.free_days) && row("Free days", (o) => (o.free_days == null ? NONE : <span className="num">{o.free_days}</span>))}
          {some((o) => o.valid_until) && row("Valid until", (o) => (validText(o) ? <span className={o.tags.some((t) => t.startsWith("expire")) ? "font-medium text-over" : undefined}>{validText(o)}</span> : NONE))}
          {some((o) => o.carrier || o.routing) && row("Carrier and route", (o) => (o.carrier || o.routing ? <span className="text-sm">{[o.carrier, o.routing].filter(Boolean).join(", ")}</span> : NONE))}
          {some((o) => o.partner_on_time_pct) && row("On time before", (o) => (o.partner_on_time_pct == null ? <span className="text-muted">No jobs yet</span> : <span className="num">{fmtPct(o.partner_on_time_pct)}</span>))}
          {some((o) => o.notes) && row("Notes", (o) => (o.notes ? <span className="line-clamp-4 whitespace-pre-wrap text-left text-sm" title={o.notes}>{o.notes}</span> : ""))}
          <tr>
            <td className={head} />
            {offers.map((o) => <td key={o.id} className={cell(o, "py-2.5")}><OfferActions offer={o} chosen={chosen} editable={editable} onChoose={onChoose} onOpen={onOpen} /></td>)}
          </tr>
        </tbody>
      </table>
    </div>
  );
}
