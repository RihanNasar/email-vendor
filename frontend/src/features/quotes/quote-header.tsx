import { Link } from "react-router-dom";
import { ChevronLeft } from "lucide-react";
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
    <LaneHeader
      back={!embedded && <Link to="/quotes" className="-ml-1 inline-flex min-h-7 items-center gap-0.5 rounded-sm pr-1 hover:text-ink"><ChevronLeft className="size-4" aria-hidden />Quotes</Link>}
      title={goods ? `${quote.goods || "Goods"}${quote.destination ? ` to ${quote.destination}` : ""}` : `${quote.origin ?? "Origin not known"} to ${quote.destination ?? "destination not known"}`}
      meta={
        <>
          <Ref>{quote.ref}</Ref><Tag tone={stage.tone}>{stage.label}</Tag>
          {quote.customer ? <Link to={`/customers/${quote.customer.id}`} className="link">{quote.customer.name}</Link> : <span>{customerOf(quote)}</span>}
          {quote.thread_id && <Link to={`/inbox/${quote.thread_id}`} className="link">Conversation</Link>}
          {!isClosed(quote) && quote.stage !== "quoted" && quote.due_at && <span>Answer due <Deadline at={quote.due_at} /></span>}
        </>
      }>
      {quote.sell_total != null && quote.sent_at && (
        <div className="flex flex-wrap items-baseline gap-x-4">
          <p className="num font-head text-3xl"><span className="sr-only">Your price </span>{fmtMoney(quote.sell_total, quote.sell_currency)}</p>
          {quote.cost_total != null && <MarginText sell={quote.sell_total} cost={quote.cost_total} />}
        </div>
      )}
    </LaneHeader>
  );
}

/** Where each part stands, in two or three words. Shown on the closed lines, where there is room for it. */
export function stages(quote: Quote, base: string): { id: Section; label: string; note: string; done: boolean }[] {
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
    <div className="sticky top-0 z-30 bg-ground @container">
      <div className="mx-auto max-w-[920px] px-5 py-5 md:px-10">
        <div className="flex items-center justify-between gap-5">
          <StepText wrap step={step} className="text-md" />
          {quote.stage === "won" && quote.shipment_id ? <Link to={`/shipments/${quote.shipment_id}`} className={buttonClass("primary")}>Open the shipment</Link>
            : editable && step.to ? <Link to={step.to} className={buttonClass("primary")}>{step.action}</Link>
            : editable && <Button variant={step.kind === "act" ? "primary" : "secondary"} onClick={() => go(step.section)}>{step.action}</Button>}
        </div>
        <nav aria-label="Parts of this quote" className="mt-5 hidden @xl:block">
          <ol className="grid grid-cols-5 gap-2">
            {stages(quote, base).map((r) => {
              const current = r.id === step.section;
              return (
                <li key={r.id}>
                  <button type="button" onClick={() => go(r.id)} aria-current={current ? "step" : undefined} className={cn("block w-full rounded-sm text-left text-sm hover:text-ink", current ? "text-ink" : "text-muted")}>
                    <span aria-hidden className={cn("mb-2 block h-0.5 rounded-full", r.done ? "bg-ink" : current ? "bg-edge" : "bg-line")} />
                    {r.label}{r.done && <span className="sr-only">, done</span>}
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>
      </div>
    </div>
  );
}
