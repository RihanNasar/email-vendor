import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChevronDown, FileSpreadsheet, Plus, Ship, X } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { plural } from "@/lib/format";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { RouteMap, shipmentLane } from "@/map";
import { useDebounced } from "@/lib/use-debounced";
import { Button, buttonClass, Empty, ErrorState, Figures, Menu, MenuItem, PageBody, PageHeader, SearchBox, Segmented, Skeleton } from "@/ui";
import { useShipments, type View } from "./data";
import { dayGap, todayIso } from "./dates";
import { downloadSheet, JobSheet } from "./job-sheet";
import { NewShipment } from "./new-shipment";
import { VoyagePlan } from "./voyage-plan";
import { ShipmentBoard, ShipmentList } from "./shipment-table";

const VIEWS: View[] = ["active", "attention", "delivered", "all"];
const LAYOUTS = ["list", "map", "board"] as const;
const PAGE = 100;
const MOST = 500; // the most the API gives at once

const NONE: Record<View, { title: string; text: string }> = {
  active: { title: "No active shipments", text: "A shipment starts by itself when a quote is won. You can also bring in the Excel sheet you keep your jobs in, or add one by hand." },
  attention: { title: "Everything is on plan", text: "Shipments show up here when a step is late, free time is running out, documents are missing near arrival, or someone reports a problem." },
  delivered: { title: "Nothing delivered yet", text: "Finished shipments are kept here." },
  all: { title: "No shipments yet", text: "A shipment starts by itself when a quote is won. You can also bring in the Excel sheet you keep your jobs in, or add one by hand." },
};

export function Shipments() {
  const [params, setParams] = useSearchParams();
  const canEdit = useCan("shipments");
  const view = VIEWS.find((v) => v === params.get("view")) ?? "active";
  const layout = LAYOUTS.find((l) => l === params.get("layout")) ?? "list";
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
  const rows = useMemo(() => list.data?.items ?? [], [list.data]);
  // Finished ones would bury the lanes that still move.
  const lanes = useMemo(() => rows.filter((r) => view === "delivered" || !["delivered", "cancelled"].includes(r.status)).map((r) => shipmentLane(r)), [rows, view]);
  const filtered = Boolean(q || filters.status || partner || customer);
  const clear = () => { setTyped(""); set({ q: null, status: null, vendor: null, customer: null }); };
  const creating = canEdit && params.get("new") === "1";

  return (
    <>
      <PageHeader title="Shipments"
        actions={<>
          <Menu trigger={<Button icon={<FileSpreadsheet className="size-4" />}>Excel</Button>}>
            {canEdit && <MenuItem onSelect={() => set({ sheet: "1" })}>Read your job sheet</MenuItem>}
            <MenuItem onSelect={() => void downloadSheet("active")}>Download active shipments</MenuItem>
            <MenuItem onSelect={() => void downloadSheet("all")}>Download all shipments</MenuItem>
          </Menu>
          {canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}><span>New<span className="max-sm:hidden"> shipment</span></span></Button>}</>}>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented label="Which shipments" value={view} onChange={(v) => { setLimit(PAGE); set({ view: v === "active" ? null : v }); }}
            options={[{ value: "active", label: "Active" }, { value: "attention", label: "Needs attention" }, { value: "delivered", label: "Delivered" }, { value: "all", label: "All" }]} />
          <SearchBox className="min-w-40 flex-1 md:ml-auto md:max-w-56" value={typed} onChange={setTyped} placeholder="Search shipments" />
          <Menu trigger={<Button>{{ list: "List", map: "Map", board: "Board" }[layout]}<ChevronDown className="size-4" aria-hidden /></Button>}>
            {LAYOUTS.map((l) => <MenuItem key={l} checked={l === layout} onSelect={() => set({ layout: l === "list" ? null : l }, true)}>{{ list: "List", map: "Map", board: "Board" }[l]}</MenuItem>)}
          </Menu>
          {filtered && (
            <button type="button" onClick={clear} className="inline-flex h-9 items-center gap-1.5 rounded px-2 hover:bg-sunken">
              <X className="size-4" aria-hidden />
              {partner ? "One vendor only" : customer ? "One customer only" : filters.status ? `Only ${SHIPMENT_STATUS[filters.status].label.toLowerCase()}` : "Clear search"}
            </button>
          )}
        </div>
      </PageHeader>
      {layout === "map" && lanes.length > 0 && (
        <RouteMap lanes={lanes} className="mb-6 h-[240px] md:h-[clamp(320px,52vh,560px)]" inset={{ top: 36, left: 60, right: 80, bottom: 40 }} label={`Map of ${plural(rows.length, "shipment")}. The same shipments are listed below.`} />
      )}
      <PageBody>
        {list.isPending ? <LoadingRows />
          : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
          : !rows.length ? (
            filtered
              ? <Empty icon={<Ship />} title="No shipment matches" action={<Button onClick={clear}>Clear the filter</Button>}>{q ? `Nothing found for "${q}" in this view.` : "Try another view."}</Empty>
              : <div className="card"><Empty icon={<Ship />} title={NONE[view].title} example={[["Shanghai to Jeddah", "Najd Home, 2 containers", "Left on 28 December", "22 Jan"], ["Jebel Ali to Riyadh", "Verde Foods, by truck", "Out for delivery", "Today"], ["Hamburg to Jeddah", "Bluepeak Medical", "Free time ends in 3 days", "Arrived"]]}
                  action={canEdit && (view === "active" || view === "all") && <><Button onClick={() => set({ sheet: "1" })}>Read your job sheet</Button><Button onClick={() => set({ new: "1" })}>New shipment</Button><Link to="/quotes" className={buttonClass("ghost")}>Open quotes</Link></>}>
                  {NONE[view].text}
                </Empty></div>
          ) : (
            <>
              {layout === "list" && view === "active" && !filtered && <Figures items={[
                { label: "Under way", value: rows.filter((r) => r.status === "in_transit").length, note: `Of ${list.data.total} active`, onClick: () => set({ layout: "map" }) },
                { label: "Need attention", value: rows.filter((r) => r.exception).length, note: "Held, late or in trouble", tone: rows.some((r) => r.exception) ? "over" : undefined, onClick: () => set({ view: "attention" }) },
                { label: "Arrive this week", value: rows.filter((r) => r.eta && ["planned", "booked", "in_transit"].includes(r.status) && dayGap(todayIso(), r.eta) >= 0 && dayGap(todayIso(), r.eta) <= 7).length, note: "In the next seven days" },
                { label: "Papers missing", value: rows.reduce((n, r) => n + r.docs_missing, 0), note: `On ${plural(rows.filter((r) => r.docs_missing).length, "shipment")}` },
              ]} />}
              {layout === "map" && <p className="mb-6 text-sm text-muted">Positions are worked out from the dates, not tracked live.</p>}
              {layout === "map" && <div className="hidden md:block"><VoyagePlan rows={rows} dim={list.isPlaceholderData} /></div>}
              {layout === "board" && <div className="hidden md:block"><ShipmentBoard rows={rows} showDelivered={view === "delivered" || view === "all"} /></div>}
              <div className={layout === "list" ? undefined : "md:hidden"}><ShipmentList rows={rows} dim={list.isPlaceholderData} /></div>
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
      <JobSheet open={canEdit && params.get("sheet") === "1"} onOpenChange={(open) => { if (!open) set({ sheet: null }, true); }} />
      <NewShipment open={creating} onOpenChange={(open) => { if (!open) set({ new: null }, true); }} />
    </>
  );
}

const LoadingRows = () => (
  <div className="divide-y divide-line sheet" role="status" aria-label="Loading shipments">
    {Array.from({ length: 7 }, (_, i) => (
      <div key={i} className="flex h-20 items-center gap-6">
        <div className="w-32 space-y-2"><Skeleton className="h-3 w-14" /><Skeleton className="h-3 w-28" /></div>
        <Skeleton className="h-3 w-40" /><Skeleton className="hidden h-2 w-32 md:block" /><Skeleton className="ml-auto hidden h-3 w-16 md:block" /><Skeleton className="hidden h-3 w-32 lg:block" />
      </div>
    ))}
  </div>
);
