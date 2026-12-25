import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { fmtDateTime, timeLeft } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Panel } from "@/ui";
import { PortalError, PortalLoading, PortalShell } from "./portal-shell";
import { RateForm } from "./rate-form";
import { RateResult } from "./rate-result";
import { CargoList, ItemList, PortalRoute } from "./request-summary";

type Request = S["PublicRateRequest"];
const ASK: Record<Request["kind"], string> = { freight: "Rate request", customs: "Clearance request", supply: "Price request" };

/** Where a vendor lands from the email: what we need moved, and boxes for a price. Under a minute, no login. */
export function RatePortal() {
  const token = useParams().token ?? "";
  const qc = useQueryClient();
  const key = ["public", "rate", token];
  const request = useQuery({ queryKey: key, queryFn: () => call(client.GET("/api/v1/public/rate/{token}", { params: { path: { token } } })), refetchOnWindowFocus: false });
  const [editing, setEditing] = useState(false);
  const [justSent, setJustSent] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => { if (justSent) { window.scrollTo({ top: 0 }); top.current?.focus({ preventScroll: true }); } }, [justSent]);

  if (request.isPending) return <PortalLoading title="Rate request" />;
  if (request.isError) return <PortalError error={request.error} retry={() => void request.refetch()} />;
  const r = request.data;
  const closed = r.status === "closed" || r.outcome != null;
  const answered = r.my_offer != null || r.status === "declined";
  const form = !closed && (editing || !answered);
  const saved = (next: Request) => { qc.setQueryData(key, next); setEditing(false); setJustSent(true); };

  return (
    <PortalShell company={r.company} title={`${ASK[r.kind]} ${r.ref}`} meta={<><span>For {r.partner_company}</span>{form && r.respond_by && <Due at={r.respond_by} />}</>}>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)] lg:gap-6">
        <div className={cn("space-y-4 lg:sticky lg:top-6", !form && "order-last lg:order-none")}>
          <Panel>
            <PortalRoute cargo={r.cargo} kind={r.kind} />
            <div className="mt-4 space-y-4 empty:hidden">
              <ItemList items={r.items} />
              <CargoList cargo={r.cargo} />
            </div>
          </Panel>
          {r.note && <div className="border-l-[3px] border-action pl-3"><p className="text-sm text-muted">Note from {r.company.name}</p><p className="whitespace-pre-wrap">{r.note}</p></div>}
          <a href={r.hub_url} className="hidden min-h-11 items-center gap-1.5 text-action hover:underline lg:inline-flex">All your requests and jobs with us<ArrowRight className="size-4" aria-hidden /></a>
        </div>
        <div ref={top} tabIndex={-1} className="min-w-0 focus-visible:ring-0 focus-visible:ring-offset-0">
          {form ? <RateForm request={r} token={token} onSaved={saved} onCancel={answered ? () => setEditing(false) : undefined} onClosed={() => void request.refetch()} />
            : <RateResult request={r} justSent={justSent} onEdit={closed ? undefined : () => { setJustSent(false); setEditing(true); }} />}
          <a href={r.hub_url} className="mt-4 inline-flex min-h-11 items-center gap-1.5 text-action hover:underline lg:hidden">All your requests and jobs with us<ArrowRight className="size-4" aria-hidden /></a>
        </div>
      </div>
    </PortalShell>
  );
}

function Due({ at }: { at: string }) {
  const left = timeLeft(at);
  if (left.level === "over") return <span className="font-medium text-flag-text">We asked for this by {fmtDateTime(at)}. You can still send it.</span>;
  return <span className={left.level === "soon" ? "font-medium text-flag-text" : "font-medium text-ink"}>Answer by {fmtDateTime(at)} ({left.text})</span>;
}
