import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowRight, Check, PauseCircle, Upload } from "lucide-react";
import { call, client, form, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { daysUntil, fmtAgo, fmtDate, plural } from "@/lib/format";
import { progressOf, RouteMap } from "@/map";
import { locate } from "@/map/places";
import { DOC_TYPE } from "@/lib/labels";
import { ContainerNo, MilestoneRail, Panel } from "@/ui";
import { PortalError, PortalLoading, PortalShell } from "./portal-shell";
import { UploadButton } from "./upload-button";

type Tracking = S["PublicTracking"];
type DocType = Tracking["documents_needed"][number];

export function TrackPortal() {
  const { token = "" } = useParams();
  const path = { token };
  const query = useQuery({
    queryKey: ["track", token],
    queryFn: () => call(client.GET("/api/v1/public/track/{token}", { params: { path } })),
    refetchInterval: 60_000,
    refetchOnWindowFocus: "always",
  });
  if (query.isPending) return <PortalLoading title="Your shipment" />;
  if (query.isError && !query.data) return <PortalError error={query.error} retry={() => void query.refetch()} />;
  return <Page token={token} t={query.data} stale={query.isError} />;
}

/** The state of things in one sentence, the way you would say it on the phone. */
function sentence(t: Tracking): string {
  const [from, to] = [t.origin ?? "the origin", t.destination ?? "its destination"];
  switch (t.status) {
    case "planned": return "Being arranged";
    case "booked": return t.etd && daysUntil(t.etd) >= 0 ? `Booked, leaves ${from} ${dayWords(t.etd)}` : `Booked, about to leave ${from}`;
    case "in_transit": return `On the way to ${to}`;
    case "arrived": return t.milestones.some((m) => m.code === "out_for_delivery" && m.done_at) ? "Out for delivery" : `Arrived in ${to}`;
    case "customs": return `In customs in ${to}`;
    case "delivered": return `Delivered ${t.delivered_at ? `on ${fmtDate(t.delivered_at)}` : ""}`.trim();
    case "cancelled": return "This shipment was cancelled";
  }
}

function dayWords(day: string): string {
  const days = daysUntil(day);
  return days === 0 ? "today" : days === 1 ? "tomorrow" : `on ${fmtDate(day)}`;
}

function Page({ token, t, stale }: { token: string; t: Tracking; stale: boolean }) {
  const facts: [string, React.ReactNode][] = [
    ["Goods", t.commodity],
    ["Container", t.container_no && <span className="flex flex-wrap gap-x-4 gap-y-1">{t.container_no.split(/,\s*/).map((n) => <ContainerNo key={n} value={n} />)}</span>],
    [t.mode === "air" ? "Air waybill" : "Bill of lading", t.bl_no && <span className="break-all font-ref text-sm">{t.bl_no}</span>],
    [t.mode === "air" ? "Flight" : t.mode === "road" ? "Truck" : "Vessel", t.vessel],
    ["Departure", fmtDate(t.etd)],
  ];
  const mapped = t.status !== "cancelled" && locate(t.origin) && locate(t.destination);
  const shown = facts.filter(([, value]) => value);
  return (
    <PortalShell company={t.company} title={sentence(t)}
      banner={mapped && <RouteMap lanes={[{ key: 1, from: t.origin, to: t.destination, mode: t.mode, progress: progressOf(t), held: t.on_hold, strong: true }]} className="h-[220px] md:h-[320px]" inset={{ left: 70, right: 100 }} label={`Map of the usual route from ${t.origin} to ${t.destination}`} />}
      meta={<><span className="font-ref text-sm text-ink">{t.ref}</span><span role="status">{stale ? "Trying to reconnect. Last" : "Last"} changed {fmtAgo(t.updated_at)}</span></>}>
      <div className="space-y-4">
        {t.on_hold && (
          <div className="flex gap-3 rounded border border-over/40 bg-over-soft px-4 py-3.5">
            <PauseCircle className="mt-0.5 size-5 shrink-0 text-over" aria-hidden />
            <div><p className="font-medium text-over">There is a hold-up</p><p>We know about it and are working on it. The dates below may change, and we will write to you as soon as it is solved.</p></div>
          </div>
        )}
        {t.status !== "cancelled" && (
          <section aria-label="Journey" className="sheet">
            <div className="flex flex-col gap-x-8 gap-y-5 pb-5 pt-5 sm:flex-row sm:items-end sm:justify-between">
              <p className="min-w-0 font-head text-3xl leading-none sm:flex sm:flex-wrap sm:items-center sm:gap-x-3 sm:text-4xl">
                <span className="block break-words">{t.origin ?? "Origin"}</span>
                <ArrowDown className="my-1.5 size-6 text-transit sm:hidden" aria-label="to" />
                <ArrowRight className="hidden size-8 shrink-0 text-transit sm:block" aria-hidden />
                <span className="block break-words">{t.destination ?? "Destination"}</span>
              </p>
              <Arrival t={t} />
            </div>
            <div className="border-t border-line py-5"><MilestoneRail milestones={t.milestones} held={t.on_hold} labels /></div>
          </section>
        )}
        <div className="grid items-start gap-4 lg:grid-flow-col lg:auto-cols-fr">
          <Documents token={token} needed={t.documents_needed} />
          {shown.length > 0 && (
            <Panel title="Details">
              <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
                {shown.map(([label, value]) => <div key={label} className="min-w-0"><dt className="text-sm text-muted">{label}</dt><dd className="text-md">{value}</dd></div>)}
              </dl>
            </Panel>
          )}
        </div>
        <p className="px-1 text-sm text-muted">This page updates by itself.{mapped ? " The place on the map is worked out from the dates." : ""} Keep the link to check it any time.</p>
      </div>
    </PortalShell>
  );
}

function Arrival({ t }: { t: Tracking }) {
  const arrived = t.milestones.find((m) => m.code === "arrived")?.done_at;
  if (t.status === "delivered" || !(arrived ?? t.eta)) return null;
  const days = t.eta ? daysUntil(t.eta) : 0;
  const passed = !arrived && days < 0;
  return (
    <div className="shrink-0 sm:text-right">
      <p className="text-sm text-muted">{arrived ? "Arrived" : passed ? "Was expected" : "Expected arrival"}</p>
      <p className="num font-head text-3xl leading-tight">{fmtDate(arrived ?? t.eta)}</p>
      {!arrived && <p className={cn("text-sm", passed ? "font-medium text-over" : "text-muted")}>{passed ? "We are confirming the new date" : days === 0 ? "Today" : days === 1 ? "Tomorrow" : `In ${plural(days, "day")}`}</p>}
    </div>
  );
}

function Documents({ token, needed }: { token: string; needed: DocType[] }) {
  const qc = useQueryClient();
  const [sent, setSent] = useState<DocType[]>([]);
  const upload = useAction<{ file: File; doc_type: DocType }, Tracking>({
    run: (u) => call(client.POST("/api/v1/public/track/{token}/files", { params: { path: { token } }, ...form({ file: u.file, doc_type: u.doc_type }) })),
    onDone: (next, { doc_type }) => { qc.setQueryData(["track", token], next); setSent((s) => [...s.filter((d) => d !== doc_type), doc_type]); },
  });
  const done = sent.filter((d) => !needed.includes(d));
  if (!needed.length && !done.length) return null;
  return (
    <section aria-label="Documents" className={cn("rounded border bg-panel", needed.length ? "border-flag" : "border-line")}>
      <div className={cn("px-4 py-3 md:px-6", needed.length ? "bg-flag-soft" : "")}>
        <h2 className="text-xl">{needed.length ? `We need ${needed.length === 1 ? "a document" : `${needed.length} documents`} from you` : "Thank you, we have everything"}</h2>
        {needed.length > 0 && <p className="text-sm">Without {needed.length === 1 ? "it" : "them"} your cargo can be delayed at customs. A PDF or a clear photo is fine.</p>}
      </div>
      <ul className="divide-y divide-line border-t border-line">
        {needed.map((doc) => (
          <li key={doc} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 md:px-6">
            <span className="text-md font-medium">{DOC_TYPE[doc]}</span>
            <UploadButton accept="image/*,application/pdf,.doc,.docx,.xls,.xlsx" label={`Upload ${DOC_TYPE[doc].toLowerCase()}`} icon={<Upload className="size-4" aria-hidden />}
              busy={upload.isPending && upload.variables?.doc_type === doc} onFile={(file) => upload.mutate({ file, doc_type: doc })}>Upload</UploadButton>
          </li>
        ))}
        {done.map((doc) => (
          <li key={doc} className="flex min-h-14 items-center gap-2.5 px-4 py-3 text-muted md:px-6"><Check className="size-5 text-clear" strokeWidth={2.5} aria-hidden /><span><span className="font-medium text-ink">{DOC_TYPE[doc]}</span> received</span></li>
        ))}
      </ul>
    </section>
  );
}
