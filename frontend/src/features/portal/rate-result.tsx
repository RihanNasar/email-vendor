import type { ReactNode } from "react";
import { Award, Check, CircleSlash, Clock } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney } from "@/lib/format";
import { sumLines } from "@/features/quotes/money";
import { Button, Panel } from "@/ui";

type Request = S["PublicRateRequest"];

/** What happened, in one glance: a mark, a line, and what comes next. */
export function StatusNote({ icon, title, children, good, action }: { icon: ReactNode; title: string; children?: ReactNode; good?: boolean; action?: ReactNode }) {
  return (
    <div role="status" className={cn("mb-4 rounded border p-4 print:hidden", good ? "border-clear/40 bg-clear-soft" : "border-line bg-panel")}>
      <div className="flex gap-3">
        <span className={cn("mt-0.5 shrink-0 [&_svg]:size-6", good ? "text-clear" : "text-muted")} aria-hidden>{icon}</span>
        <div className="min-w-0">
          <p className="font-head text-xl font-semibold leading-tight">{title}</p>
          {children && <div className="mt-1">{children}</div>}
          {action && <div className="mt-3 flex flex-wrap gap-2">{action}</div>}
        </div>
      </div>
    </div>
  );
}

export function RateResult({ request: r, justSent, onEdit }: { request: Request; justSent: boolean; onEdit?: () => void }) {
  const offer = r.my_offer;
  const us = r.company.name;
  const note = r.outcome === "won" ? <StatusNote good icon={<Award />} title="You got the job">{us} chose your offer. They send the booking details next. Please do not start work until you have them.</StatusNote>
    : r.outcome === "lost" ? <StatusNote icon={<CircleSlash />} title="Not this time">{offer ? `${us} went another way on this one. Thank you for your offer.` : "This request has been placed or did not go ahead."}</StatusNote>
    : r.status === "closed" ? <StatusNote icon={<Clock />} title="This request is closed">{us} no longer needs a price for it.</StatusNote>
    : offer ? <StatusNote good icon={<Check strokeWidth={2.5} />} title={justSent ? `Sent. ${us} has your rate.` : `${us} has your rate`}>You will hear by email either way. You can change it until they decide.</StatusNote>
    : <StatusNote icon={<Check strokeWidth={2.5} />} title="Thanks for letting us know" action={onEdit && <Button onClick={onEdit}>I can quote after all</Button>}>We will not remind you about this one.</StatusNote>;
  if (!offer) return note;
  const facts = [
    [r.kind === "supply" ? "Lead time" : "Transit", offer.transit_days != null && `${offer.transit_days} days`], ["Free days", offer.free_days],
    ["Valid until", fmtDate(offer.valid_until)], ["Carrier", offer.carrier], ["Routing", offer.routing],
  ].filter(([, v]) => v != null && v !== false && v !== "");
  return (
    <>
      {note}
      <Panel title="What you sent" actions={onEdit && <Button size="sm" onClick={onEdit}>Change my rate</Button>}>
        <dl className="space-y-1.5">
          {offer.lines.map((l, i) => <div key={i} className="flex justify-between gap-4"><dt className="min-w-0 break-words">{l.label}</dt><dd className="num shrink-0">{fmtMoney(l.amount, offer.currency)}</dd></div>)}
          <div className="flex items-baseline justify-between gap-4 border-t border-edge pt-2"><dt className="font-medium">Total</dt><dd className="num font-head text-2xl font-semibold">{fmtMoney(sumLines(offer.lines), offer.currency)}</dd></div>
        </dl>
        {facts.length > 0 && <dl className="mt-4 grid grid-cols-2 gap-x-5 gap-y-3 border-t border-line pt-4 sm:grid-cols-3">{facts.map(([k, v]) => <div key={String(k)}><dt className="text-sm text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>}
        {offer.notes && <p className="mt-4 whitespace-pre-wrap border-t border-line pt-4 text-muted">{offer.notes}</p>}
      </Panel>
    </>
  );
}
