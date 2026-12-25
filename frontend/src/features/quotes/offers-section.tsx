import { useState } from "react";
import { Plus, Scale } from "lucide-react";
import { Button, Empty, Panel } from "@/ui";
import { plural } from "@/lib/format";
import type { Offer, Quote } from "./hooks";
import { LaneSummary } from "./lane-mark";
import { OfferDialog } from "./offer-dialog";
import { OfferStack } from "./offer-stack";
import { OfferTable } from "./offer-table";

export function OffersSection({ quote, editable, chosen, onChoose }: { quote: Quote; editable: boolean; chosen: number | null; onChoose: (offer: Offer) => void }) {
  const [open, setOpen] = useState<Offer | "new" | null>(null);
  const waiting = quote.rate_requests.filter((r) => ["queued", "sent", "viewed"].includes(r.status)).length;
  const best = quote.offers.find((o) => o.tags.includes("recommended"));
  const unchecked = quote.offers.filter((o) => o.needs_review).length;
  const props = { quote, editable, chosen, onChoose, onOpen: setOpen };
  return (
    <Panel flush title={<>Offers {quote.offers.length > 0 && <span className="num ml-1 font-sans text-sm font-normal text-muted">{quote.offers.length}{waiting ? `, ${waiting} still to come` : ""}</span>}</>}
      actions={editable && <Button size="sm" icon={<Plus className="size-4" />} onClick={() => setOpen("new")}>Add an offer</Button>}>
      {quote.offers.length === 0 ? (
        <Empty icon={<Scale />} title="No offers yet" className="py-8">
          {waiting ? `${plural(waiting, "vendor")} still to answer. Prices sent through the link or by email land here side by side.` : "Ask vendors for rates, or type in a price you got by phone."}
        </Empty>
      ) : (
        <>
          <div className="space-y-1 border-b border-line px-4 py-2.5 text-sm text-muted">
            {best?.tag_reason && <p><strong className="font-semibold text-ink">{best.partner.company} looks best.</strong> {best.tag_reason}{unchecked > 0 && ` Not counting ${plural(unchecked, "offer")} nobody has checked yet.`}</p>}
            <p><LaneSummary lane={quote.lane} base={quote.base_currency} /></p>
          </div>
          <div className="hidden md:block"><OfferTable {...props} /></div>
          <div className="md:hidden"><OfferStack {...props} /></div>
        </>
      )}
      {open && <OfferDialog quote={quote} offer={open === "new" ? undefined : open} onClose={() => setOpen(null)} />}
    </Panel>
  );
}
