import { useState } from "react";
import { Plus, Scale } from "lucide-react";
import { call, client } from "@/api/client";
import { Button, Empty, Panel } from "@/ui";
import { plural } from "@/lib/format";
import { type Offer, type Quote, useQuoteAction } from "./hooks";
import { LaneSummary } from "./lane-mark";
import { OfferDialog } from "./offer-dialog";
import { OfferRows } from "./offer-rows";
import { OfferStack } from "./offer-stack";
import { OfferTable } from "./offer-table";

export function OffersSection({ quote, editable, chosen, onChoose }: { quote: Quote; editable: boolean; chosen: number | null; onChoose: (offer: Offer) => void }) {
  const [compare, setCompare] = useState(false);
  const [open, setOpen] = useState<Offer | "new" | null>(null);
  const waiting = quote.rate_requests.filter((r) => ["queued", "sent", "viewed"].includes(r.status)).length;
  const props = { quote, editable, chosen, onChoose, onOpen: setOpen };
  const contract = useQuoteAction(quote.id, (_, path) => call(client.POST("/api/v1/quotes/{quote_id}/contract-rates", { params: { path } })));
  const hasContract = quote.offers.some((o) => o.source === "sheet");
  return (
    <Panel flush title={<>Offers {quote.offers.length > 0 && <span className="num ml-1 font-sans text-sm font-normal text-muted">{quote.offers.length}{waiting ? `, ${waiting} still to come` : ""}</span>}</>}
      actions={editable && quote.offers.length === 0 && <Button size="sm" icon={<Plus className="size-4" />} onClick={() => setOpen("new")}>Add an offer</Button>}>
      {quote.offers.length === 0 ? (
        <Empty icon={<Scale />} title="No offers yet" className="py-8">
          {waiting ? `${plural(waiting, "vendor")} still to answer. Prices sent through the link or by email land here side by side.` : "Ask vendors for rates, or type in a price you got by phone."}
          {editable && <Button className="mt-5" loading={contract.isPending} onClick={() => contract.mutate()}>Look in our rate sheets</Button>}
        </Empty>
      ) : (
        <>
          <OfferRows {...props} />
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pb-2 pt-4 text-sm text-muted">
            <button type="button" aria-expanded={compare} onClick={() => setCompare(!compare)} className="link hover:text-ink">{compare ? "Hide the comparison" : "Compare every charge"}</button>
            {editable && <button type="button" onClick={() => setOpen("new")} className="link hover:text-ink">Add an offer</button>}
            {editable && !hasContract && quote.kind === "freight" && <button type="button" disabled={contract.isPending} onClick={() => contract.mutate()} className="link hover:text-ink">Look in our rate sheets</button>}
          </div>
          {compare && (
            <div className="pt-4">
              <p className="pb-4 text-muted"><LaneSummary lane={quote.lane} base={quote.base_currency} /></p>
              <div className="hidden md:block"><OfferTable {...props} /></div>
              <div className="md:hidden"><OfferStack {...props} /></div>
            </div>
          )}
        </>
      )}
      {open && <OfferDialog quote={quote} offer={open === "new" ? undefined : open} onClose={() => setOpen(null)} />}
    </Panel>
  );
}
