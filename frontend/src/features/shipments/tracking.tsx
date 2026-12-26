import type { ReactNode } from "react";
import { RefreshCw } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDate } from "@/lib/format";
import { Button } from "@/ui";
import type { ShipmentActions } from "./data";

type Tracked = S["TrackingOut"];

/** The last thing that really happened. Expected dates are not news. */
export const latest = (t: Tracked) => t.events.find((e) => e.sure === "ACT");

export function trackingNote(t: Tracked): ReactNode {
  if (t.error) return <span className="text-flag-text">Needs a look</span>;
  const last = latest(t);
  return last ? `${last.text}${last.place ? `, ${last.place}` : ""}` : t.checked_at ? "No news yet" : "Not asked yet";
}

export function Tracking({ shipment, tracking: t, actions, canEdit }: { shipment: S["ShipmentOut"]; tracking: Tracked; actions: ShipmentActions; canEdit: boolean }) {
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">What {t.carrier} reports{t.checked_at ? `, asked ${fmtAgo(t.checked_at)}` : ""}. Departure, arrival and dates for {shipment.ref} follow it.</p>
        {canEdit && t.can_check && <Button size="sm" icon={<RefreshCw className="size-3.5" />} loading={actions.track.isPending} onClick={() => actions.track.mutate()}>Check now</Button>}
      </div>
      {t.error && <p role="status" className="mb-3 rounded-sm bg-flag-soft px-3 py-2 text-sm text-flag-text">{t.error}</p>}
      {t.events.length > 0 && (
        <ul className="divide-y divide-line">
          {t.events.map((e, i) => (
            <li key={i} className={cn("grid grid-cols-[88px_minmax(0,1fr)] gap-x-4 py-2.5", e.sure !== "ACT" && "text-muted")}>
              <span className="num text-sm leading-6">{fmtDate(e.on)}</span>
              <span className="min-w-0"><span className={cn("block break-words", e.sure === "ACT" && "font-medium")}>{e.sure === "ACT" ? e.text : `${e.text} (${e.sure === "EST" ? "expected" : "planned"})`}{e.place && `, ${e.place}`}</span>
                {(e.vessel || e.box) && <span className="block text-sm text-muted">{[e.vessel, e.box].filter(Boolean).join(", ")}</span>}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
