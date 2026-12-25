import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { keys } from "@/api/hooks";
import { fmtDate, fmtMoney, plural } from "@/lib/format";
import { ErrorState, Panel, SkeletonRows, Tag } from "@/ui";

const SOURCE: Record<S["OfferOut"]["source"], string> = { portal: "Through their link", email: "Read from email", user: "Typed in by your team" };

export function VendorOffers({ id }: { id: number }) {
  const offers = useQuery({ queryKey: [...keys.partners, id, "offers"], queryFn: () => call(client.GET("/api/v1/partners/{partner_id}/offers", { params: { path: { partner_id: id } } })) });
  const chosen = offers.data?.filter((o) => o.selected).length ?? 0;
  return (
    <Panel title="Recent offers" actions={!!offers.data?.length && <span className="text-sm text-muted">{chosen} of {offers.data.length} chosen</span>} flush>
      {offers.isPending ? <SkeletonRows rows={4} />
        : offers.isError ? <ErrorState error={offers.error} retry={() => void offers.refetch()} />
        : !offers.data.length ? <p className="p-4 text-sm text-muted">No offers yet. Ask them for a rate from any open quote.</p>
        : <ul className="divide-y divide-line">{offers.data.map((o) => <Offer key={o.id} offer={o} />)}</ul>}
    </Panel>
  );
}

function Offer({ offer: o }: { offer: S["OfferOut"] }) {
  const terms = [o.carrier, o.routing, o.transit_days != null && `${plural(o.transit_days, "day")} transit`, o.free_days != null && `${plural(o.free_days, "free day")}`].filter(Boolean);
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3">
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-medium">{terms.join(", ") || o.lines.map((l) => l.label).slice(0, 3).join(", ") || "Offer"}</p>
        <p className="text-sm text-muted">{fmtDate(o.created_at)}, {SOURCE[o.source].toLowerCase()}{o.valid_until && `, valid to ${fmtDate(o.valid_until)}`}</p>
      </div>
      <div className="flex items-center gap-3 sm:w-[270px] sm:justify-end">
        {o.needs_review ? <Tag tone="flag">Check this reading</Tag> : o.selected ? <Tag tone="clear">Chosen</Tag> : <span className="text-sm text-muted">Not chosen</span>}
        <span className="num text-md font-medium sm:w-32 sm:text-right">{fmtMoney(o.total, o.currency)}</span>
      </div>
    </li>
  );
}
