import { Link } from "react-router-dom";
import { ChevronLeft } from "lucide-react";
import { useCompany } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtMoney, plural } from "@/lib/format";
import { QUOTE_STAGE } from "@/lib/labels";
import { Button, buttonClass, Deadline, Ref, Route, Tag } from "@/ui";
import { isClosed, type Quote } from "./hooks";
import { nextStep, type Section, uncheckedFields } from "./next-step";
import { answered, customerOf, MarginText, StepText } from "./quote-list";

function railNotes(quote: Quote, base: string): { id: Section; label: string; note: string; done: boolean; act?: boolean }[] {
  const unchecked = uncheckedFields(quote).length;
  const review = quote.offers.filter((o) => o.needs_review).length;
  return [
    { id: "request", label: "Request", note: quote.missing.length ? `${quote.missing.length} missing` : unchecked ? `${unchecked} to check` : "Complete", done: !quote.missing.length && !unchecked },
    { id: "vendors", label: "Vendors", note: answered(quote), done: quote.asked_count > 0 || quote.offer_count > 0 },
    { id: "offers", label: "Offers", note: review ? `${review} to check` : quote.best_offer != null ? `Best ${fmtMoney(quote.best_offer, base)}` : quote.offers.length ? plural(quote.offers.length, "offer") : "None yet", done: quote.selected_offer_id != null },
    { id: "price", label: "Price", note: quote.sell_total != null ? fmtMoney(quote.sell_total, quote.sell_currency) : "Not set", done: quote.sent_at != null },
    { id: "outcome", label: "Answer", note: quote.stage === "won" ? "Won" : quote.stage === "lost" ? "Lost" : quote.viewed_at ? "Opened" : quote.sent_at ? "Sent" : "Not sent", done: isClosed(quote) },
  ];
}

/** Stays on top while scrolling: what this is, what it is worth, and the one thing to do next. */
export function SummaryBar({ quote, editable, go }: { quote: Quote; editable: boolean; go: (section: Section) => void }) {
  const step = nextStep(quote);
  const base = useCompany()?.base_currency ?? quote.base_currency;
  const stage = QUOTE_STAGE[quote.stage];
  return (
    <>
      <div className="flex items-center gap-2 bg-panel px-4 pt-3 text-sm md:px-6">
        <Link to="/quotes" className="-ml-1.5 inline-flex items-center gap-0.5 rounded-sm py-0.5 pr-1 text-muted hover:text-ink"><ChevronLeft className="size-4" aria-hidden />Quotes</Link>
      </div>
      <header className="sticky top-0 z-30 border-b border-line bg-panel">
        <div className="px-4 pb-3 pt-1.5 md:px-6">
          <div className="flex items-start gap-x-6 gap-y-2">
            <div className="min-w-0 flex-1">
              <h1 className="flex text-xl md:text-2xl">{quote.kind === "supply" && !quote.origin ? <span className="truncate">{quote.goods || "Goods"}{quote.destination ? ` to ${quote.destination}` : ""}</span> : <Route from={quote.origin} to={quote.destination} mode={quote.mode} className="[&>svg:first-child]:size-5" />}</h1>
              <p className="mt-0.5 flex min-w-0 items-center gap-x-2.5 text-sm text-muted">
                <Ref className="text-ink">{quote.ref}</Ref><Tag tone={stage.tone}>{stage.label}</Tag><span className="truncate">{customerOf(quote)}</span>
                {!isClosed(quote) && quote.stage !== "quoted" && <span className="hidden sm:block"><Deadline at={quote.due_at} /></span>}
              </p>
            </div>
            <div className="shrink-0 text-right">
              {quote.sell_total != null ? <><p className="num font-head text-xl font-semibold leading-tight md:text-2xl">{fmtMoney(quote.sell_total, quote.sell_currency)}</p><MarginText sell={quote.sell_total} cost={quote.cost_total} /></>
                : <p className="pt-1 text-sm text-muted">Not priced yet</p>}
            </div>
          </div>
          <div className="mt-2 flex items-center justify-between gap-3 border-t border-line pt-2">
            <StepText step={step} className="text-base" />
            {quote.stage === "won" && quote.shipment_id ? <Link to={`/shipments/${quote.shipment_id}`} className={buttonClass("secondary", "sm")}>Open the shipment</Link>
              : editable && step.to ? <Link to={step.to} className={buttonClass("primary", "sm")}>{step.action}</Link>
              : editable && <Button size="sm" variant={step.kind === "act" && step.section !== "price" ? "primary" : "secondary"} onClick={() => go(step.section)}>{step.action}</Button>}
          </div>
        </div>
        <nav aria-label="Parts of this quote" className="hidden grid-cols-5 border-t border-line md:grid">
          {railNotes(quote, base).map((r) => (
            <button key={r.id} type="button" onClick={() => go(r.id)} aria-current={r.id === step.section ? "step" : undefined}
              className={cn("relative flex min-w-0 items-baseline gap-2 border-l border-line px-4 py-2 text-left text-sm first:border-l-0 first:pl-6 hover:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0", r.id === step.section && "bg-sunken")}>
              <span aria-hidden className={cn("absolute inset-x-0 top-[-1px] h-[3px]", r.done ? "bg-action" : r.id === step.section ? (step.kind === "act" ? "bg-flag" : "bg-edge") : "bg-transparent")} />
              <span className="shrink-0 font-medium">{r.label}</span><span className="num truncate text-muted">{r.note}</span>
            </button>
          ))}
        </nav>
      </header>
    </>
  );
}
