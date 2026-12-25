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

/** Vendors across, the price and the choice first, then why: charges down. A charge someone left out says so: it is a question to ask, not a saving. */
export function OfferTable({ quote, editable, chosen, onChoose, onOpen }: OffersProps) {
  const { offers, base_currency: base, lane } = quote;
  const rows = chargeRows(offers);
  const mixed = offers.some((o) => o.currency !== base);
  const cell = (o: Offer, className?: string) => cn("px-3 py-2 text-right @3xl:px-4 align-top", o.id === mark && "bg-action-soft", className);
  // One column stands out: the offer in use, or until then the one we would take.
  const mark = chosen ?? offers.find((o) => o.tags.includes("recommended"))?.id;
  const head = "sticky left-0 z-10 bg-inherit py-2 pr-4 text-left align-top font-normal text-muted";
  const row = (label: string, render: (o: Offer) => ReactNode, className?: string) => (
    <tr className={cn("border-b border-line", className)}><th scope="row" className={head}>{label}</th>{offers.map((o) => <td key={o.id} className={cell(o)}>{render(o)}</td>)}</tr>
  );
  const supply = quote.kind === "supply";
  const some = (pick: (o: Offer) => unknown) => offers.some((o) => pick(o) != null && pick(o) !== "");

  return (
    <div className="scroll-thin overflow-x-auto" tabIndex={offers.length > 5 ? 0 : undefined} role="region" aria-label="Offers side by side">
      <table className="w-full table-fixed border-collapse bg-inherit text-base" style={{ minWidth: 112 + offers.length * 164 }}>
        <colgroup><col className="w-[112px] @3xl:w-[150px]" />{offers.map((o) => <col key={o.id} />)}</colgroup>
        <thead>
          <tr className="border-b border-line">
            <td className={head} />
            {offers.map((o) => (
              <th key={o.id} scope="col" className={cell(o, "rounded-t-md pb-5 pt-4 text-left font-normal")}>
                <span className="flex items-start justify-between gap-1">
                  <Link to={`/vendors/${o.partner.id}`} className="min-w-0 text-md font-semibold leading-snug hover:underline">{o.partner.company}</Link>
                  {editable && <IconButton label={`Edit the offer from ${o.partner.company}`} size="sm" className="-mr-2 -mt-1 text-muted [&_svg]:size-3.5" onClick={() => onOpen(o)}><Pencil /></IconButton>}
                </span>
                <span className={cn("num mt-2 inline-block whitespace-nowrap font-head text-lg @3xl:text-2xl", o.needs_review && "rounded-sm border border-dashed border-edge px-1.5")}>{fmtMoney(o.total_base ?? o.total, o.total_base == null ? o.currency : base)}</span>
                <span className="block min-h-5"><BaseTotal offer={o} base={base} /></span>
                <span className={cn("block text-sm", o.needs_review ? "text-flag-text" : "text-muted")}>{sourceText(o)}</span>
                <span className="mt-2 flex min-h-[52px] flex-wrap content-start @3xl:min-h-6 gap-1"><OfferTags offer={o} /></span>
                <span className="mt-3 block"><OfferActions offer={o} chosen={chosen} editable={editable} onChoose={onChoose} onOpen={onOpen} className="w-full px-2" /></span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lane.sample >= 2 && row("Against past offers", (o) => <LaneMark total={o.total_base} lane={lane} base={base} className="ml-auto max-w-40" />)}
          {some((o) => o.transit_days) && row(supply ? "Lead time" : "Transit", (o) => (o.transit_days == null ? NONE : <span className="num">{fmtNumber(o.transit_days)} days</span>))}
          {some((o) => o.free_days) && row("Free days", (o) => (o.free_days == null ? NONE : <span className="num">{o.free_days}</span>))}
          {some((o) => o.valid_until) && row("Valid until", (o) => (validText(o) ? <span className={o.tags.some((t) => t.startsWith("expire")) ? "font-medium text-over" : undefined}>{validText(o)}</span> : NONE))}
          <tr><th scope="colgroup" colSpan={1} className={cn(head, "pb-1 pt-5 font-semibold text-ink")}>What is in it</th>{offers.map((o) => <td key={o.id} className={cell(o)} />)}</tr>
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
          {some((o) => o.carrier || o.routing) && row("Carrier and route", (o) => (o.carrier || o.routing ? <span className="text-sm">{[o.carrier, o.routing].filter(Boolean).join(", ")}</span> : NONE))}
          {some((o) => o.partner_on_time_pct) && row("On time before", (o) => (o.partner_on_time_pct == null ? <span className="text-muted">No jobs yet</span> : <span className="num">{fmtPct(o.partner_on_time_pct)}</span>))}
          {some((o) => o.notes) && row("Notes", (o) => (o.notes ? <span className="line-clamp-4 whitespace-pre-wrap text-left text-sm" title={o.notes}>{o.notes}</span> : ""))}
        </tbody>
      </table>
    </div>
  );
}
