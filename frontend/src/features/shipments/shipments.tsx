import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Columns3, Map as MapIcon, Plus, Rows3, Ship, X } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { plural } from "@/lib/format";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { RouteMap, shipmentLane } from "@/map";
import { useDebounced } from "@/lib/use-debounced";
import { Button, buttonClass, Empty, ErrorState, PageBody, PageHeader, SearchBox, Segmented, Skeleton } from "@/ui";
import { useShipments, type View } from "./data";
import { NewShipment } from "./new-shipment";
import { VoyagePlan } from "./voyage-plan";
import { ShipmentBoard, ShipmentCards, ShipmentTable } from "./shipment-table";

const VIEWS: View[] = ["active", "attention", "delivered", "all"];
const LAYOUTS = ["plan", "list", "board"] as const;
const PAGE = 100;
const MOST = 500; // the most the API gives at once

const NONE: Record<View, { title: string; text: string }> = {
  active: { title: "No active shipments", text: "A shipment starts by itself when a quote is won. You can also add one by hand." },
  attention: { title: "Everything is on plan", text: "Shipments show up here when a step is late, free time is running out, documents are missing near arrival, or someone reports a problem." },
  delivered: { title: "Nothing delivered yet", text: "Finished shipments are kept here." },
  all: { title: "No shipments yet", text: "A shipment starts by itself when a quote is won. You can also add one by hand." },
};

export function Shipments() {
  const [params, setParams] = useSearchParams();
  const canEdit = useCan("shipments");
  const view = VIEWS.find((v) => v === params.get("view")) ?? "active";
  const layout = LAYOUTS.find((l) => l === params.get("layout")) ?? "plan";
  const q = params.get("q") ?? "";
  const status = params.get("status") as S["ShipmentBrief"]["status"] | null;
  const partner = Number(params.get("vendor")) || undefined;
  const customer = Number(params.get("customer")) || undefined;
  const [typed, setTyped] = useState(q);
  const [limit, setLimit] = useState(PAGE);
  const settled = useDebounced(typed.trim());

  const set = (changes: Record<string, string | null>, replace = false) =>
    setParams((now) => {
      const next = new URLSearchParams(now);
      for (const [key, value] of Object.entries(changes)) if (value) next.set(key, value); else next.delete(key);
      return next;
    }, { replace });

  useEffect(() => {
    if (settled !== q) set({ q: settled }, true);
    // Only what was typed moves the address, never the other way round.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  const filters = { status: status && status in SHIPMENT_STATUS ? status : undefined, partner_id: partner, customer_id: customer, q: q || undefined };
  const list = useShipments({ view, ...filters, limit });
  const attention = useShipments({ view: "attention", limit: 1 }).data?.total;
  const rows = useMemo(() => list.data?.items ?? [], [list.data]);
  // Finished ones would bury the lanes that still move.
  const lanes = useMemo(() => rows.filter((r) => view === "delivered" || !["delivered", "cancelled"].includes(r.status)).map((r) => shipmentLane(r)), [rows, view]);
  const filtered = Boolean(q || filters.status || partner || customer);
  const clear = () => { setTyped(""); set({ q: null, status: null, vendor: null, customer: null }); };
  const creating = canEdit && params.get("new") === "1";

  return (
    <>
      <PageHeader title="Shipments"
        actions={canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}><span>New<span className="max-sm:hidden"> shipment</span></span></Button>}>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented label="Which shipments" value={view} onChange={(v) => { setLimit(PAGE); set({ view: v === "active" ? null : v }); }}
            options={[{ value: "active", label: "Active" }, { value: "attention", label: "Needs attention", count: attention }, { value: "delivered", label: "Delivered" }, { value: "all", label: "All" }]} />
          <SearchBox className="w-full sm:w-80" value={typed} onChange={setTyped} placeholder="Reference, container, customer, port" />
          {filtered && (
            <button type="button" onClick={clear} className="inline-flex h-9 items-center gap-1.5 rounded px-2 font-semibold hover:bg-ink/[0.07]">
              <X className="size-4" aria-hidden />
              {partner ? "One vendor only" : customer ? "One customer only" : filters.status ? `Only ${SHIPMENT_STATUS[filters.status].label.toLowerCase()}` : "Clear search"}
            </button>
          )}
          <div className="ml-auto hidden items-center gap-3 md:flex">
            {list.data && <span className="num text-hull-muted" aria-live="polite">{plural(list.data.total, "shipment")}</span>}
            <Segmented label="Layout" value={layout} onChange={(v) => set({ layout: v === "plan" ? null : v }, true)}
              options={[{ value: "plan", label: <><MapIcon className="size-4" aria-hidden />Plan</> }, { value: "list", label: <><Rows3 className="size-4" aria-hidden />List</> }, { value: "board", label: <><Columns3 className="size-4" aria-hidden />Board</> }]} />
          </div>
        </div>
      </PageHeader>
      {layout === "plan" && lanes.length > 0 && (
        <div className="border-t border-hull-deep">
          <RouteMap lanes={lanes} frame className="h-[220px] md:h-[clamp(280px,42vh,460px)]" inset={{ top: 36, left: 90, right: 100, bottom: 56 }} label={`Map of ${plural(rows.length, "shipment")}. The same shipments are listed below.`} />
        </div>
      )}
      <PageBody>
        {list.isPending ? <LoadingRows />
          : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
          : !rows.length ? (
            filtered
              ? <Empty icon={<Ship />} title="No shipment matches" action={<Button onClick={clear}>Clear the filter</Button>}>{q ? `Nothing found for "${q}" in this view.` : "Try another view."}</Empty>
              : <Empty icon={<Ship />} title={NONE[view].title}
                  action={canEdit && (view === "active" || view === "all") && <><Button onClick={() => set({ new: "1" })}>New shipment</Button><Link to="/quotes" className={buttonClass("ghost")}>Open quotes</Link></>}>
                  {NONE[view].text}
                </Empty>
          ) : (
            <>
              {layout === "plan" && <div className="hidden md:block"><VoyagePlan rows={rows} dim={list.isPlaceholderData} /><p className="mt-2 text-sm text-muted">Positions are worked out from the dates, not tracked live.</p></div>}
              {layout === "board" && <div className="hidden md:block"><ShipmentBoard rows={rows} showDelivered={view === "delivered" || view === "all"} /></div>}
              {layout === "list" && <div className="hidden lg:block"><ShipmentTable rows={rows} dim={list.isPlaceholderData} /></div>}
              <div className={layout === "list" ? "lg:hidden" : "md:hidden"}><ShipmentCards rows={rows} dim={list.isPlaceholderData} /></div>
              {list.data.total > rows.length && (
                <div className="mt-4 text-center text-sm text-muted">
                  {limit < MOST
                    ? <Button loading={list.isPlaceholderData} onClick={() => setLimit(limit + PAGE)}>Show more ({list.data.total - rows.length} left)</Button>
                    : `Showing the first ${rows.length} of ${list.data.total}. Search to narrow it down.`}
                </div>
              )}
            </>
          )}
      </PageBody>
      <NewShipment open={creating} onOpenChange={(open) => { if (!open) set({ new: null }, true); }} />
    </>
  );
}

const LoadingRows = () => (
  <div className="divide-y divide-line sheet" role="status" aria-label="Loading shipments">
    {Array.from({ length: 7 }, (_, i) => (
      <div key={i} className="flex h-[58px] items-center gap-6 px-3">
        <div className="w-32 space-y-2"><Skeleton className="h-3 w-14" /><Skeleton className="h-3 w-28" /></div>
        <Skeleton className="h-3 w-40" /><Skeleton className="hidden h-2 w-32 md:block" /><Skeleton className="ml-auto hidden h-3 w-16 md:block" /><Skeleton className="hidden h-3 w-32 lg:block" />
      </div>
    ))}
  </div>
);
