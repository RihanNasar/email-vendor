import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "@/api/client";
import { useCanEdit } from "@/api/hooks";
import { buttonClass, Empty, ErrorState, PageBody, Skeleton } from "@/ui";
import { isClosed, type Offer, type Quote, useQuote } from "./hooks";
import type { Section } from "./next-step";
import { OffersSection } from "./offers-section";
import { OutcomeSection } from "./outcome-section";
import { PriceSection } from "./price-section";
import { RequestSection } from "./request-section";
import { QuoteSide } from "./side";
import { SummaryBar } from "./summary-bar";
import { VendorsSection } from "./vendors-section";

export function QuotePage() {
  const id = Number(useParams().id);
  const quote = useQuote(id);
  if (quote.isPending) return <Loading />;
  if (quote.isError) {
    if (quote.error instanceof ApiError && quote.error.status === 404)
      return <Empty title="This quote is not here" action={<Link to="/quotes" className={buttonClass()}>All quotes</Link>}>It may have been removed, or the link is wrong.</Empty>;
    return <ErrorState error={quote.error} retry={() => void quote.refetch()} />;
  }
  return <Workspace key={id} quote={quote.data} />;
}

/** Everything about one request, top to bottom in the order the work happens. */
function Workspace({ quote }: { quote: Quote }) {
  const canEdit = useCanEdit();
  const editable = canEdit && !isClosed(quote);
  const [chosen, setChosen] = useState<number | null>(quote.selected_offer_id);
  const [building, setBuilding] = useState(false);
  const refs = useRef<Partial<Record<Section, HTMLDivElement | null>>>({});

  useEffect(() => {
    const before = document.title;
    document.title = `${quote.ref} | FortunePro`;
    return () => { document.title = before; };
  }, [quote.ref]);

  const go = (section: Section) => {
    const el = refs.current[section];
    if (!el) return;
    el.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    el.focus({ preventScroll: true });
  };
  const choose = (offer: Offer) => {
    setChosen(offer.id);
    setBuilding(true);
    // After the price form has replaced what was there.
    requestAnimationFrame(() => go("price"));
  };
  const part = (name: Section, children: ReactNode) => (
    <div ref={(el) => { refs.current[name] = el; }} tabIndex={-1} className="scroll-mt-[128px] rounded focus-visible:ring-offset-ground md:scroll-mt-[176px]">{children}</div>
  );

  return (
    <>
      <SummaryBar quote={quote} editable={editable} go={go} />
      <PageBody className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-4">
          {part("request", <RequestSection quote={quote} editable={editable} />)}
          {part("vendors", <VendorsSection quote={quote} editable={editable} />)}
          {part("offers", <OffersSection quote={quote} editable={editable} chosen={building ? chosen : quote.selected_offer_id} onChoose={choose} />)}
          {part("price", <PriceSection quote={quote} editable={editable} chosen={building ? chosen : quote.selected_offer_id} building={building} setBuilding={(on) => { setChosen(quote.selected_offer_id); setBuilding(on); }} />)}
          {part("outcome", <OutcomeSection quote={quote} editable={editable} />)}
        </div>
        <QuoteSide quote={quote} editable={editable} />
      </PageBody>
    </>
  );
}

function Loading() {
  return (
    <div role="status" aria-label="Loading">
      <div className="space-y-3 border-b border-line bg-panel px-4 py-5 md:px-6"><Skeleton className="h-7 w-72" /><Skeleton className="h-4 w-52" /><Skeleton className="h-8 w-full" /></div>
      <PageBody className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4"><Skeleton className="h-56" /><Skeleton className="h-40" /><Skeleton className="h-72" /></div>
        <Skeleton className="h-72" />
      </PageBody>
    </div>
  );
}
