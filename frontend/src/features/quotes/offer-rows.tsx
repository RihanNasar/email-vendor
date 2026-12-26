import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { fmtMoney, fmtNumber } from "@/lib/format";
import { RateLink } from "@/features/rates/link";
import { OfferActions, type OffersProps, sourceText } from "./offer-parts";

/** Who, how long, how much, choose. The best one says why in a line; every charge is in the comparison. */
export function OfferRows({ quote, editable, chosen, onChoose, onOpen }: OffersProps) {
  const base = quote.base_currency;
  const rank = (o: OffersProps["quote"]["offers"][number]) => (o.id === chosen ? 0 : o.tags.includes("recommended") ? 1 : 2);
  const offers = [...quote.offers].sort((a, b) => rank(a) - rank(b) || (a.total_base ?? a.total) - (b.total_base ?? b.total));
  return (
    <ul className="divide-y divide-line">
      {offers.map((o) => {
        const best = o.tags.includes("recommended");
        const ended = o.tags.includes("expired") ? "Expired" : o.tags.includes("expires_before_ready") ? "Ends before the cargo is ready" : null;
        const facts = [o.transit_days != null && `${fmtNumber(o.transit_days)} days`, o.free_days != null && `${o.free_days} free days`].filter(Boolean).join(", ");
        return (
          <li key={o.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 py-5">
            <div className="min-w-0 flex-1 basis-52">
              <Link to={`/vendors/${o.partner.id}`} className="text-md font-medium hover:underline">{o.partner.company}</Link>
              <p className="text-sm text-muted">
                {o.needs_review ? <span className="text-flag-text">{sourceText(o)}, not checked yet</span> : best && o.tag_reason ? <>Best choice. {o.tag_reason}</> : facts}
                {o.rate_ref && <span className="mt-1 block">Contract rate, <RateLink at={o.rate_ref} /></span>}
                {ended && <span className="text-over"> {ended}</span>}
              </p>
              {o.source === "sheet" && o.notes && (
                <details className="mt-1 text-sm text-muted"><summary className="w-fit cursor-pointer rounded-sm hover:text-ink">What this price assumes</summary><p className="mt-1.5 max-w-prose">{o.notes}</p></details>
              )}
            </div>
            <span className={cn("num font-head text-xl", o.needs_review && "rounded-sm border border-dashed border-edge px-2")}>{fmtMoney(o.total_base ?? o.total, o.total_base == null ? o.currency : base)}</span>
            <OfferActions offer={o} chosen={chosen} editable={editable} onChoose={onChoose} onOpen={onOpen} className="w-40 max-sm:w-full" />
          </li>
        );
      })}
    </ul>
  );
}
