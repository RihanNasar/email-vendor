import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "@/api/client";
import { useCan } from "@/api/hooks";
import { buttonClass, Empty, ErrorState, PageBody, Skeleton } from "@/ui";
import { isClosed, type Offer, type Quote, useQuote } from "./hooks";
import type { Section } from "./next-step";
import { OffersSection } from "./offers-section";
import { OutcomeSection } from "./outcome-section";
import { QuoteHeader, QuoteSteps } from "./quote-header";
import { PriceSection } from "./price-section";
import { RequestSection } from "./request-section";
import { QuoteSide } from "./side";
import { VendorsSection } from "./vendors-section";

export function QuotePage({ id: given }: { id?: number }) {
  const param = Number(useParams().id);
  const id = given ?? param;
  const quote = useQuote(id);
  if (quote.isPending) return <Loading />;
  if (quote.isError) {
    if (quote.error instanceof ApiError && quote.error.status === 404)
      return <Empty title="This quote is not here" action={<Link to="/quotes" className={buttonClass()}>All quotes</Link>}>It may have been removed, or the link is wrong.</Empty>;
    return <ErrorState error={quote.error} retry={() => void quote.refetch()} />;
  }
  return <Workspace key={id} quote={quote.data} embedded={given != null} />;
}

/** The question of the moment comes first: what do they want, which offer, what price, what did they say. The rest stands beside it. */
function Workspace({ quote, embedded }: { quote: Quote; embedded: boolean }) {
  const canEdit = useCan("quotes");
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
    <div ref={(el) => { refs.current[name] = el; }} tabIndex={-1} className="scroll-mt-[84px] rounded focus-visible:ring-offset-ground @3xl:scroll-mt-[132px] @6xl:scroll-mt-[84px]">{children}</div>
  );

  const using = building ? chosen : quote.selected_offer_id;
  const priced = quote.sell_total != null;
  const settled = priced || quote.offers.length > 0 || isClosed(quote);
  const request = part("request", <RequestSection quote={quote} editable={editable} aside={settled} />);
  const vendors = part("vendors", <VendorsSection quote={quote} editable={editable} />);
  const offers = part("offers", <OffersSection quote={quote} editable={editable} chosen={using} onChoose={choose} />);
  const price = part("price", <PriceSection quote={quote} editable={editable} chosen={using} building={building} setBuilding={(on) => { setChosen(quote.selected_offer_id); setBuilding(on); }} />);
  const outcome = part("outcome", <OutcomeSection quote={quote} editable={editable} />);
  return (
    <div className="@container">
      <QuoteHeader quote={quote} embedded={embedded} />
      <QuoteSteps quote={quote} editable={editable} go={go} />
      <PageBody className="grid items-start gap-8 @4xl:grid-cols-[minmax(0,1fr)_300px] @7xl:grid-cols-[minmax(0,1fr)_380px] @7xl:gap-10">
        <div className="min-w-0 space-y-10 @container">
          {isClosed(quote) ? <>{outcome}{price}{offers}{vendors}</>
            : priced ? <>{price}{outcome}{offers}{vendors}</>
            : settled ? <>{offers}{price}{vendors}{outcome}</>
            : <>{request}{vendors}{offers}{price}{outcome}</>}
        </div>
        <QuoteSide quote={quote} editable={editable} request={settled && request} />
      </PageBody>
    </div>
  );
}

function Loading() {
  return (
    <div role="status" aria-label="Loading">
      <div className="h-[250px] space-y-3 bg-hull px-4 py-12 md:px-8"><Skeleton className="h-9 w-80 max-w-full" /><Skeleton className="h-4 w-52" /></div>
      <PageBody className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4"><Skeleton className="h-56" /><Skeleton className="h-40" /><Skeleton className="h-72" /></div>
        <Skeleton className="h-72" />
      </PageBody>
    </div>
  );
}
