import type { S } from "@/api/client";
import { fmtDate, fmtMoney } from "@/lib/format";
import { CargoList, ItemList, PortalRoute } from "./request-summary";

export type Document = Pick<S["PublicQuote"], "kind" | "cargo" | "items" | "currency" | "lines" | "total" | "transit_days" | "valid_until" | "terms">;

/** The quote itself: what a customer reads, prints and forwards to whoever signs. Our own preview shows the same thing. */
export function QuoteDocument({ quote: q }: { quote: Document }) {
  return (
    <div className="space-y-6">
      <section aria-label="What this covers">
        <PortalRoute cargo={q.cargo} kind={q.kind} className="mb-4" />
        <div className="space-y-4">
          <ItemList items={q.items} />
          <CargoList cargo={q.cargo} columns="sm:grid-cols-3 print:grid-cols-3" />
        </div>
      </section>
      <section aria-label="Price" className="break-inside-avoid">
        <table className="w-full border-collapse">
          <thead><tr className="border-b border-edge text-sm text-muted"><th scope="col" className="pb-1.5 text-left font-normal">Charge</th><th scope="col" className="pb-1.5 text-right font-normal">Amount</th></tr></thead>
          <tbody>{q.lines.map((l, i) => <tr key={i} className="border-b border-line"><th scope="row" className="break-words py-2.5 pr-4 text-left font-normal">{l.label}</th><td className="num whitespace-nowrap py-2.5 text-right">{fmtMoney(l.amount, q.currency, { cents: q.lines.some((x) => !Number.isInteger(x.amount)) })}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row" className="pt-3 text-left font-head text-xl font-semibold">Total</th><td className="num whitespace-nowrap pt-3 text-right font-head text-3xl font-semibold">{fmtMoney(q.total, q.currency)}</td></tr></tfoot>
        </table>
        <p className="mt-3 text-muted">
          {[q.valid_until && `Valid until ${fmtDate(q.valid_until)}.`, q.transit_days != null && `${q.kind === "supply" ? "Lead time" : "Transit time"} about ${q.transit_days} days.`].filter(Boolean).join(" ")}
        </p>
      </section>
      {q.terms && <section className="break-inside-avoid border-t border-line pt-4"><h2 className="mb-1 text-lg">Terms</h2><p className="max-w-[70ch] whitespace-pre-wrap">{q.terms}</p></section>}
    </div>
  );
}
