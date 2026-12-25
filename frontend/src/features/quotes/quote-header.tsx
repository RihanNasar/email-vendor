import { Link } from "react-router-dom";
import { Check, ChevronLeft, Mail } from "lucide-react";
import { useCompany } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtMoney, plural } from "@/lib/format";
import { QUOTE_STAGE } from "@/lib/labels";
import { LaneHeader } from "@/map/lane-header";
import { Button, buttonClass, Deadline, Ref, Tag } from "@/ui";
import { isClosed, type Quote } from "./hooks";
import { nextStep, type Section, uncheckedFields } from "./next-step";
import { answered, customerOf, MarginText, StepText } from "./quote-list";

export function QuoteHeader({ quote, embedded }: { quote: Quote; embedded?: boolean }) {
  const stage = QUOTE_STAGE[quote.stage];
  const goods = quote.kind === "supply" && !quote.origin;
  return (
    <LaneHeader lane={{ key: quote.id, from: quote.origin, to: quote.destination, mode: quote.mode }}
      back={!embedded && <Link to="/quotes" className="-ml-1 inline-flex min-h-7 items-center gap-0.5 rounded-sm pr-1 font-medium hover:text-hull-ink"><ChevronLeft className="size-4" aria-hidden />Quotes</Link>}
      title={goods ? `${quote.goods || "Goods"}${quote.destination ? ` to ${quote.destination}` : ""}` : `${quote.origin ?? "Origin not known"} to ${quote.destination ?? "destination not known"}`}
      meta={
        <>
          <Ref className="text-hull-ink">{quote.ref}</Ref><Tag tone={stage.tone}>{stage.label}</Tag>
          {quote.customer ? <Link to={`/customers/${quote.customer.id}`} className="link">{quote.customer.name}</Link> : <span>{customerOf(quote)}</span>}
          {quote.goods && !goods && <span>{quote.goods}</span>}
          {quote.thread_id && <Link to={`/inbox/${quote.thread_id}`} className="link inline-flex items-center gap-1.5"><Mail className="size-4" aria-hidden />Conversation</Link>}
        </>
      }>
      <div className="mt-5 flex flex-wrap items-end gap-x-8 gap-y-2">
        {quote.sell_total != null && (
          <div><p className="text-sm text-hull-muted">Your price</p><p className="num font-head text-3xl">{fmtMoney(quote.sell_total, quote.sell_currency)}</p></div>
        )}
        {quote.sell_total != null && quote.cost_total != null && <div className="pb-1"><MarginText sell={quote.sell_total} cost={quote.cost_total} /></div>}
        {!isClosed(quote) && quote.stage !== "quoted" && quote.due_at && <div className="rounded bg-panel px-3 py-1.5 text-ink"><span className="text-sm text-muted">Answer due </span><Deadline at={quote.due_at} className="font-semibold" /></div>}
      </div>
    </LaneHeader>
  );
}

function stages(quote: Quote, base: string): { id: Section; label: string; note: string; done: boolean }[] {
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

/** Stays on top while scrolling: how far it is, and the one thing to do next. */
export function QuoteSteps({ quote, editable, go }: { quote: Quote; editable: boolean; go: (section: Section) => void }) {
  const step = nextStep(quote);
  const base = useCompany()?.base_currency ?? quote.base_currency;
  return (
    <div className="sticky top-0 z-30 border-b border-line bg-ground @container">
      <div className="mx-auto flex max-w-[1504px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 md:px-8">
        <nav aria-label="Parts of this quote" className="order-last hidden min-w-0 basis-full @3xl:block @6xl:order-none @6xl:flex-1 @6xl:basis-0">
          <ol className="flex">
            {stages(quote, base).map((r, i) => {
              const current = r.id === step.section;
              return (
                <li key={r.id} className={cn("flex min-w-0 items-center", i > 0 && "flex-1")}>
                  {i > 0 && <span aria-hidden className={cn("mr-3 h-0.5 min-w-3 flex-1 rounded-full", r.done || current ? "bg-ink" : "bg-line")} />}
                  <button type="button" onClick={() => go(r.id)} aria-current={current ? "step" : undefined} className="group mr-3 flex min-w-0 shrink-0 items-center gap-2.5 rounded text-left">
                    <span aria-hidden className={cn("grid size-6 shrink-0 place-items-center rounded-full border-2 text-xs font-bold", r.done ? "border-ink bg-ink text-panel" : current ? "border-ink" : "border-edge/60 text-muted")}>{r.done ? <Check className="size-3.5" strokeWidth={3.5} /> : i + 1}</span>
                    <span className="min-w-0"><span className={cn("block font-semibold leading-tight group-hover:underline", !r.done && !current && "text-muted")}>{r.label}</span><span className="num block truncate text-xs text-muted">{r.note}</span></span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>
        <div className="flex min-w-0 flex-1 items-center justify-between gap-4 @6xl:flex-none">
          <StepText wrap step={step} className="text-md font-semibold @6xl:max-w-[300px]" />
          {quote.stage === "won" && quote.shipment_id ? <Link to={`/shipments/${quote.shipment_id}`} className={buttonClass("primary")}>Open the shipment</Link>
            : editable && step.to ? <Link to={step.to} className={buttonClass("primary")}>{step.action}</Link>
            : editable && <Button variant={step.kind === "act" ? "primary" : "secondary"} onClick={() => go(step.section)}>{step.action}</Button>}
        </div>
      </div>
    </div>
  );
}
