import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { NAME } from "@/lib/brand";
import { ApiError } from "@/api/client";
import { useCan, useCompany } from "@/api/hooks";
import { buttonClass, Empty, ErrorState, Fold, PageBody, Skeleton } from "@/ui";
import { isClosed, type Offer, type Quote, useQuote } from "./hooks";
import type { Section } from "./next-step";
import { OffersSection } from "./offers-section";
import { OutcomeSection } from "./outcome-section";
import { QuoteHeader, QuoteSteps, stages } from "./quote-header";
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

/** The question of the moment is in front: what do they want, which offer, what price, what did they say. The rest is one line each. */
function Workspace({ quote, embedded }: { quote: Quote; embedded: boolean }) {
  const canEdit = useCan("quotes");
  const editable = canEdit && !isClosed(quote);
  const [chosen, setChosen] = useState<number | null>(quote.selected_offer_id);
  const [building, setBuilding] = useState(false);
  const refs = useRef<Partial<Record<Section, HTMLDivElement | null>>>({});

  useEffect(() => {
    const before = document.title;
    document.title = `${quote.ref} | ${NAME}`;
    return () => { document.title = before; };
  }, [quote.ref]);

  const [opened, setOpened] = useState<Partial<Record<Section, boolean>>>({});
  const go = (section: Section) => {
    setOpened((now) => ({ ...now, [section]: true }));
    // After the part has unfolded.
    requestAnimationFrame(() => show(section));
  };
  const show = (section: Section) => {
    const el = refs.current[section];
    if (!el) return;
    el.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    el.focus({ preventScroll: true });
  };
  const choose = (offer: Offer) => {
    setChosen(offer.id);
    setBuilding(true);
    go("price");
  };
  const base = useCompany()?.base_currency ?? quote.base_currency;
  const using = building ? chosen : quote.selected_offer_id;
  const priced = quote.sell_total != null;
  const parts: Record<Section, ReactNode> = {
    request: <RequestSection quote={quote} editable={editable} />,
    vendors: <VendorsSection quote={quote} editable={editable} />,
    offers: <OffersSection quote={quote} editable={editable} chosen={using} onChoose={choose} />,
    price: <PriceSection quote={quote} editable={editable} chosen={using} building={building} setBuilding={(on) => { setChosen(quote.selected_offer_id); setBuilding(on); }} />,
    outcome: <OutcomeSection quote={quote} editable={editable} />,
  };
  // One part is in front. It stays there while you work on it, so nothing jumps when a price is saved.
  const [front] = useState<Section>(() => (isClosed(quote) || quote.sent_at ? "outcome" : priced ? "price" : quote.offers.length ? "offers" : "request"));
  return (
    <div className="@container">
      <QuoteHeader quote={quote} embedded={embedded} />
      <QuoteSteps quote={quote} editable={editable} go={go} />
      <PageBody className="max-w-[920px]">
        <div ref={(el) => { refs.current[front] = el; }} tabIndex={-1} className="relief mb-8 scroll-mt-32 px-5 py-3 @container md:px-8 md:py-5">{parts[front]}</div>
        {stages(quote, base).filter((s) => s.id !== front).map((s) => (
          <div key={s.id} ref={(el) => { refs.current[s.id] = el; }} tabIndex={-1} className="scroll-mt-32 rounded-sm @container">
            <Fold title={s.id === "outcome" ? "Customer's answer" : s.label} note={s.note} open={opened[s.id] ?? false} onOpenChange={(on) => setOpened((now) => ({ ...now, [s.id]: on }))}>{parts[s.id]}</Fold>
          </div>
        ))}
        <QuoteSide quote={quote} editable={editable} />
      </PageBody>
    </div>
  );
}

function Loading() {
  return (
    <div role="status" aria-label="Loading">
      <PageBody className="max-w-[920px] pt-10"><Skeleton className="h-11 w-96 max-w-full" /><Skeleton className="mb-14 mt-4 h-4 w-52" /><Skeleton className="h-80 rounded-lg" /></PageBody>
    </div>
  );
}
